"""saas/whatsapp.py: incoming messages (link, activation request, opt-out, lost reason,
ToDo) and the silent event sends. Meta is never called."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from ai_saas.saas import whatsapp as wa
from ai_saas.tests.helpers import FunnelTestCase

TEST_CUSTOMER = "_Test Cliente AI SaaS W"
TEST_SLUG = "w1-teste"
MOBILE = "258841230099"


class TestWhatsApp(FunnelTestCase):
	CUSTOMER = TEST_CUSTOMER

	def _make_trial(self):
		with patch("ai_saas.saas.provisioning.provision_tenant"):
			doc = frappe.get_doc({
				"doctype": "Contract", "party_type": "Customer", "party_name": TEST_CUSTOMER,
				"start_date": add_days(nowdate(), 10), "contract_terms": "Termos de teste W.",
				"mz_subscription_plan": "Premium Mensal - MozEconomia Cloud", "mz_tenant": TEST_SLUG,
			}).insert(ignore_permissions=True)
			self.track("Contract", doc.name)
			doc.submit()
		frappe.db.set_value("Contract", doc.name, "mz_contact_mobile", MOBILE, update_modified=False)
		return doc

	def _incoming(self, text, frm=MOBILE, payments=False):
		"""Insert as the webhook does: the after_insert hook (on_incoming) does the work."""
		account = frappe.db.get_value("WhatsApp Account", {}, "name")
		if not account:
			self.skipTest("no WhatsApp Account on this site")
		msg = frappe.get_doc({"doctype": "WhatsApp Message", "type": "Incoming", "from": frm, "message": text,
		                      "message_id": frappe.generate_hash(length=12), "whatsapp_account": account})
		with patch("ai_saas.saas.whatsapp.kind_of_account", return_value=wa.PAYMENTS if payments else wa.SALES), \
		     patch("ai_saas.saas.whatsapp.frappe.log_error", side_effect=AssertionError("on_incoming raised")):
			msg.insert(ignore_permissions=True)
		self.track("WhatsApp Message", msg.name)
		return msg.name

	def test_matching_by_text_then_phone(self):
		doc = self._make_trial()
		self.assertEqual(wa._contract_from_text(f"olá, quero activar a conta {TEST_SLUG} e marcar"), doc.name)
		self.assertEqual(wa._contract_from_text("quero ativar a conta w1-teste."), doc.name)
		self.assertIsNone(wa._contract_from_text("bom dia"))
		for spelling in (MOBILE, "+" + MOBILE, MOBILE[3:], "84 123 0099"):
			self.assertEqual(wa._contract_from_phone(spelling), doc.name, spelling)
		self.assertIsNone(wa._contract_from_phone("123"))

	def test_activation_text_opens_the_request(self):
		doc = self._make_trial()
		with patch("ai_saas.saas.activation.request_activation", return_value="MZ-OVERDUE-X") as req, \
		     patch("ai_saas.saas.crm.find_opportunity", return_value=None):
			self._incoming(f"Olá, quero activar a conta {TEST_SLUG} e marcar a instalação.", frm="258000000000")
		req.assert_called_once()
		self.assertEqual(req.call_args[0][0], doc.name)

	def test_activation_button_is_matched_by_phone(self):
		"""A template quick reply arrives as the bare label ("Quero activar"): no instance in the text,
		so the contract comes from the sender's number."""
		doc = self._make_trial()
		for label in ("Quero activar", "Marcar a instalação"):
			with patch("ai_saas.saas.activation.request_activation", return_value="MZ-OVERDUE-X") as req, \
			     patch("ai_saas.saas.crm.find_opportunity", return_value=None):
				self._incoming(label)
			self.assertEqual(req.call_args[0][0], doc.name, label)

	def test_annual_reply_on_payments_gets_its_own_todo(self):
		self._make_trial()
		with patch("ai_saas.saas.crm.find_opportunity", return_value="OPP-X"), \
		     patch("ai_saas.saas.crm.create_sales_todo") as todo:
			self._incoming("Quero o anual", payments=True)
		self.assertEqual(todo.call_args[0][2], "Quer passar ao plano anual:")

	def test_activation_text_on_the_payments_number_is_not_a_request(self):
		self._make_trial()
		with patch("ai_saas.saas.activation.request_activation") as req, \
		     patch("ai_saas.saas.crm.find_opportunity", return_value=None), \
		     patch("ai_saas.saas.whatsapp._todo_unmatched"):
			self._incoming(f"quero activar a conta {TEST_SLUG}", payments=True)
		req.assert_not_called()

	def test_stop_and_lost_reason(self):
		self._make_trial()
		with patch("ai_saas.saas.crm.find_opportunity", return_value="OPP-X"), \
		     patch("ai_saas.saas.crm.report") as report:
			self._incoming("Parar mensagens")
		self.assertEqual(report.call_args[0], ("OPP-X", "Cloud - Unsubscribed"))

		with patch("ai_saas.saas.crm.find_opportunity", return_value="OPP-X"), \
		     patch("ai_saas.saas.whatsapp._stage_of", return_value="Cloud - Trial Expired"), \
		     patch("ai_saas.saas.whatsapp._record_lost_reason") as lost:
			self._incoming("3")
		lost.assert_called_once_with("OPP-X", "3")

	def test_other_text_becomes_a_todo(self):
		self._make_trial()
		with patch("ai_saas.saas.crm.find_opportunity", return_value="OPP-X"), \
		     patch("ai_saas.saas.crm.create_sales_todo") as todo:
			self._incoming("Como importo os artigos?")
			self._incoming("Segue o comprovativo", payments=True)
		self.assertEqual(todo.call_args_list[0][0][2], "Respondeu no WhatsApp:")
		self.assertEqual(todo.call_args_list[1][0][2], "Respondeu no WhatsApp (pagamentos):")

	def test_event_send_is_silent_until_meta_approves(self):
		doc = self._make_trial()
		self.assertFalse(wa.send("account_ready", doc))  # no template on this site
		self.assertFalse(wa.send("account_ready", frappe._dict(doctype="Contract", name="x")))

	def test_every_template_is_well_formed(self):
		import re

		for key, (kind, category, body, buttons, params, sample) in wa.TEMPLATES.items():
			self.assertIn(kind, (wa.SALES, wa.PAYMENTS), key)
			self.assertIn(category, ("UTILITY", "MARKETING"), key)
			self.assertLessEqual(len(body), 1024, key)
			used = sorted({int(n) for n in re.findall(r"\{\{(\d+)\}\}", body)})
			self.assertEqual(used, list(range(1, len(params) + 1)), key)
			self.assertEqual(len(sample.split(",")), len(params), key)
			if category == "MARKETING" and any(t == "Quick Reply" for t, _label in buttons):
				self.assertIn(("Quick Reply", "Parar mensagens"), buttons, key)   # opt-out on every marketing reply set
		for name, template, *_rest in wa.NOTIFICATIONS:
			self.assertIn(template, wa.TEMPLATES, name)
