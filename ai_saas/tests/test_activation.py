"""Manual activation (docs/trial-manual-activation.md): the customer asks
(request_activation), the team activates on the MZ Overdue Review (status Activate →
sign_contract, through the Contract save path), billing starts on the activation day.
Subscription creation is real where it matters; provisioning is patched."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, getdate, nowdate

from ai_saas.saas import activation
from ai_saas.saas.contract_lifecycle import compute_billing_start
from ai_saas.tests.helpers import FunnelTestCase

TEST_CUSTOMER = "_Test Cliente AI SaaS E"
TEST_PLAN = "Premium Mensal - MozEconomia Cloud"
TEST_SLUG = "e1-teste"


class TestActivation(FunnelTestCase):
	CUSTOMER = TEST_CUSTOMER

	def setUp(self):
		super().setUp()
		# A real customer has a NUIT; the one case without it has its own test.
		frappe.db.set_value("Customer", TEST_CUSTOMER, "tax_id", "400111222")
		frappe.db.commit()

	def tearDown(self):
		# activation creates a Billing Address through the Customer's Dynamic Links
		for a in frappe.get_all("Dynamic Link", {"link_doctype": "Customer", "link_name": TEST_CUSTOMER, "parenttype": "Address"}, pluck="parent"):
			frappe.delete_doc("Address", a, force=True, ignore_missing=True, ignore_permissions=True)
		super().tearDown()

	def _billing_address(self):
		frappe.get_doc({"doctype": "Address", "address_title": TEST_CUSTOMER, "address_type": "Billing",
		                "address_line1": "Av. 25 de Setembro, 100", "city": "Maputo", "country": "Mozambique",
		                "links": [{"link_doctype": "Customer", "link_name": TEST_CUSTOMER}]}).insert(ignore_permissions=True)

	def _make_trial(self, start_date, prov_status="Active"):
		with patch("ai_saas.saas.provisioning.provision_tenant"):
			doc = frappe.get_doc({
				"doctype": "Contract",
				"party_type": "Customer",
				"party_name": TEST_CUSTOMER,
				"start_date": start_date,
				"contract_terms": "Termos de teste E.",
				"mz_subscription_plan": TEST_PLAN,
				"mz_tenant": TEST_SLUG,
			}).insert(ignore_permissions=True)
			self.track("Contract", doc.name)
			doc.submit()
		frappe.get_doc({
			"doctype": "MZ Tenant Provisioning", "contract": doc.name, "tenant_slug": TEST_SLUG,
			"site_name": f"{TEST_SLUG}.erp.mozeconomia.co.mz", "status": prov_status,
		}).insert(ignore_permissions=True)
		return doc

	def test_activation_refuses_contracts_without_a_usable_site(self):
		self._billing_address()
		for prov_status in ("Archived", "Failed", "Queued"):
			doc = self._make_trial(add_days(nowdate(), 14), prov_status=prov_status)
			with self.assertRaises(frappe.ValidationError):
				activation.sign_contract(doc.name)
			self.assertEqual(frappe.db.get_value("Contract", doc.name, "is_signed"), 0)

	# ---- billing start = the activation day ----------------------------------------

	def test_billing_starts_on_the_activation_day(self):
		today = getdate(nowdate())
		for start in (add_days(nowdate(), 10), add_days(nowdate(), -10), nowdate()):
			self.assertEqual(compute_billing_start(frappe._dict(start_date=start)), today)
		# A contract sold directly with a future start keeps that date.
		future = add_days(nowdate(), 10)
		self.assertEqual(compute_billing_start(frappe._dict(start_date=future, mz_direct=1)), getdate(future))

	# ---- the old self-service door is closed -----------------------------------------

	def test_guest_activation_endpoint_is_gone(self):
		self.assertFalse(hasattr(activation, "activate"))
		self.assertFalse(hasattr(activation, "_activate"))
		doc = self._make_trial(add_days(nowdate(), 14))
		url = activation.get_activation_url(doc.name)   # old links still resolve to the info page
		self.assertIn(f"contract={doc.name}", url)
		self.assertTrue(activation.is_valid_token(doc.name, activation.get_activation_token(doc.name)))

	# ---- the request ------------------------------------------------------------------

	def test_request_opens_one_pending_review_and_moves_the_stage(self):
		from ai_saas.saas.fixed_lines import activation_requested

		doc = self._make_trial(add_days(nowdate(), 14))
		with patch("ai_saas.saas.crm.report_for_contract", return_value=None) as report:
			first = activation.request_activation(doc.name, "WhatsApp", "quero activar")
			second = activation.request_activation(doc.name, "email")
		self.assertTrue(first)
		self.assertEqual(first, second)                      # one pending review per contract
		self.assertEqual(report.call_args[0][1], "Cloud - Activation Requested")
		review = frappe.get_doc("MZ Overdue Review", first)
		self.track("MZ Overdue Review", review.name)
		self.assertEqual((review.review_status, review.origin), ("Pending Review", "Pedido do Cliente"))
		self.assertIn("WhatsApp", review.notes)
		self.assertIn("email", review.notes)
		self.assertTrue(activation_requested(doc.name))      # trial cadence stops chasing them

	# ---- the team activates -----------------------------------------------------------

	def test_activate_on_the_review_signs_bills_today_and_mails(self):
		self._billing_address()
		doc = self._make_trial(add_days(nowdate(), 14))
		with patch("ai_saas.saas.crm.report_for_contract", return_value=None):
			review_name = activation.request_activation(doc.name, "WhatsApp")
		self.track("MZ Overdue Review", review_name)
		with patch("ai_saas.saas.provisioning.provision_tenant"), \
		     patch("ai_saas.saas.activation.send_lifecycle_email") as mail, \
		     patch("ai_saas.saas.whatsapp.send_for_contract") as wa:
			review = frappe.get_doc("MZ Overdue Review", review_name)
			review.review_status = "Activate"
			review.save(ignore_permissions=True)
		mail.assert_called_once_with("activated", doc.name)
		wa.assert_called_once_with("activated", doc.name)

		c = frappe.db.get_value(
			"Contract", doc.name,
			["is_signed", "status", "mz_linked_subscription", "mz_billing_start", "signed_on", "mz_account_manager"],
			as_dict=True,
		)
		self.assertEqual(c.is_signed, 1)
		self.assertEqual(c.status, "Active")                  # native recompute ran -> save path
		from ai_saas.saas.tenant_lifecycle import account_phase
		self.assertEqual(account_phase(doc.name), "Active")
		self.assertTrue(c.mz_linked_subscription)
		self.assertEqual(getdate(c.mz_billing_start), getdate(nowdate()))  # first invoice at activation
		self.assertTrue(c.signed_on)
		self.assertEqual(frappe.db.get_value("Subscription Plan Detail", {"parent": c.mz_linked_subscription}, "qty"), 1)
		# A signed contract cannot be activated twice, nor asked for again.
		with self.assertRaises(frappe.ValidationError):
			activation.sign_contract(doc.name)
		self.assertIsNone(activation.request_activation(doc.name, "email"))
		self.assertEqual(frappe.db.count("Subscription", {"party": TEST_CUSTOMER}), 1)

	def test_activation_needs_a_real_nuit_and_a_billing_address(self):
		doc = self._make_trial(add_days(nowdate(), 14))
		with self.assertRaises(frappe.ValidationError):      # no billing address
			activation.sign_contract(doc.name)
		self._billing_address()
		for missing_or_fake in ("", "111111111", "123456789"):
			frappe.db.set_value("Customer", TEST_CUSTOMER, "tax_id", missing_or_fake)
			with self.assertRaises(frappe.ValidationError):
				activation.sign_contract(doc.name)
		self.assertEqual(frappe.db.get_value("Contract", doc.name, "is_signed"), 0)
		frappe.db.set_value("Customer", TEST_CUSTOMER, "tax_id", "400765432")
		with patch("ai_saas.saas.contract_lifecycle._setup_subscription"), \
		     patch("ai_saas.saas.provisioning.provision_tenant"), \
		     patch("ai_saas.saas.activation.send_lifecycle_email"), \
		     patch("ai_saas.saas.whatsapp.send_for_contract"):
			activation.sign_contract(doc.name, by_user="Administrator")
		self.assertEqual(frappe.db.get_value("Contract", doc.name, "is_signed"), 1)

	def test_activation_while_suspended_reactivates(self):
		self._billing_address()
		doc = self._make_trial(add_days(nowdate(), -3), prov_status="Suspended")
		with patch("ai_saas.saas.contract_lifecycle._setup_subscription"), \
		     patch("ai_saas.saas.provisioning.provision_tenant"), \
		     patch("ai_saas.saas.activation.send_lifecycle_email"), \
		     patch("ai_saas.saas.whatsapp.send_for_contract"), \
		     patch("ai_saas.saas.tenant_lifecycle.reactivate") as react:
			activation.sign_contract(doc.name)
		react.assert_called_once()
		self.assertEqual(react.call_args[0][0], doc.name)
		self.assertEqual(frappe.db.get_value("Contract", doc.name, "is_signed"), 1)
