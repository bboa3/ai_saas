"""VAT groups per sector (Segment Intelligence Map > Grupos de IVA) sent to a new tenant at
provisioning, and the correction of the sign-ups and leads the old two_tax_regimes moved to ISPC
(patches/v1/converted_regimes_to_normal.py). See erpnext_mz docs/iva-regimes-e-isencoes.md."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from ai_saas.saas import provisioning as P

SEG = "_Test Segmento IVA"


class TestSegmentVatGroups(FrappeTestCase):
	def setUp(self):
		frappe.get_doc(
			{
				"doctype": "Segment Intelligence Map",
				"segmento": SEG,
				"grupos_iva": [
					{"vat_group": "Rações"},
					{"vat_group": "Serviços Agrícolas"},
					{"vat_group": "Rações"},
				],
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.db.rollback()

	def test_the_grid_offers_exactly_the_catalogue_of_erpnext_mz(self):
		from erpnext_mz.setup.vat_groups import CATALOGUE

		options = frappe.get_meta("MZ Segment VAT Group").get_field("vat_group").options.split("\n")
		self.assertEqual(options, [name for name, _rate, _reason in CATALOGUE.values()])

	def test_the_keys_of_the_sector_in_order_once(self):
		self.assertEqual(P.vat_groups_for_segment(SEG), ["racoes", "servicos_agricolas"])
		self.assertEqual(P.vat_groups_for_segment(None), [])
		self.assertEqual(P.vat_groups_for_segment("Segmento Inexistente"), [])

	def test_the_profile_always_carries_the_sector_groups(self):
		get_doc = frappe.get_doc

		def contract(*args, **kwargs):
			if args and args[0] == "Contract":
				return frappe._dict(party_name="_Test Cliente IVA", mz_segment=SEG, mz_domain=None)
			return get_doc(*args, **kwargs)

		prov = frappe._dict(contract="_Test Contrato IVA", contact_email=None)
		with patch.object(frappe, "get_doc", side_effect=contract):
			data = P._collect_customer_profile(prov)
		self.assertEqual(data.get("vat_groups"), ["racoes", "servicos_agricolas"])

		def no_segment(*args, **kwargs):
			if args and args[0] == "Contract":
				return frappe._dict(party_name="_Test Cliente IVA", mz_segment=None, mz_domain=None)
			return get_doc(*args, **kwargs)

		with patch.object(frappe, "get_doc", side_effect=no_segment):
			data = P._collect_customer_profile(prov)
		self.assertEqual(data.get("vat_groups"), [])  # sent anyway: the tenant adds the common ones


class TestConvertedRegimes(FrappeTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def lead(self, name, created, modified):
		doc = frappe.get_doc({"doctype": "Lead", "first_name": name, "mz_tax_regime": "ISPC"}).insert(
			ignore_permissions=True
		)
		frappe.db.sql(
			"UPDATE `tabLead` SET creation=%s, modified=%s WHERE name=%s", (created, modified, doc.name)
		)
		return doc.name

	def test_only_records_the_patch_put_in_ispc_go_back_to_normal(self):
		from ai_saas.patches.v1 import converted_regimes_to_normal

		ran = frappe.db.get_value("Patch Log", {"patch": "ai_saas.patches.v1.two_tax_regimes"}, "creation")
		if not ran:
			self.skipTest("two_tax_regimes not run on this site")
		before = frappe.utils.add_days(ran, -30)
		after = frappe.utils.add_days(ran, 3)
		converted = self.lead("_Test Convertido", before, before)
		confirmed = self.lead("_Test Confirmado", before, after)  # edited after the patch
		chosen = self.lead("_Test Escolhido", after, after)  # created with ISPC to choose from
		converted_regimes_to_normal.execute()
		regime = lambda name: frappe.db.get_value("Lead", name, "mz_tax_regime")  # noqa: E731
		self.assertEqual(regime(converted), "Normal do IVA")
		self.assertEqual(regime(confirmed), "ISPC")
		self.assertEqual(regime(chosen), "ISPC")

	def signup(self, email, created, modified):
		doc = frappe.get_doc(
			{"doctype": "MZ Signup", "status": "Started", "email": email, "tax_regime": "ISPC"}
		).insert(ignore_permissions=True, ignore_mandatory=True)
		frappe.db.sql(
			"UPDATE `tabMZ Signup` SET creation=%s, modified=%s WHERE name=%s", (created, modified, doc.name)
		)
		return doc.name

	def test_a_converted_signup_goes_back_even_if_provisioned_since(self):
		from ai_saas.patches.v1 import converted_regimes_to_normal

		ran = frappe.db.get_value("Patch Log", {"patch": "ai_saas.patches.v1.two_tax_regimes"}, "creation")
		if not ran:
			self.skipTest("two_tax_regimes not run on this site")
		before, after = frappe.utils.add_days(ran, -30), frappe.utils.add_days(ran, 3)
		provisioned = self.signup("convertido.teste@example.com", before, after)
		chosen = self.signup("escolhido.teste@example.com", before, after)
		frappe.get_doc(
			{
				"doctype": "Version",
				"ref_doctype": "MZ Signup",
				"docname": chosen,
				"data": frappe.as_json({"changed": [["tax_regime", "Normal do IVA", "ISPC"]]}),
			}
		).insert(ignore_permissions=True)
		converted_regimes_to_normal.execute()
		regime = lambda name: frappe.db.get_value("MZ Signup", name, "tax_regime")  # noqa: E731
		self.assertEqual(regime(provisioned), "Normal do IVA")
		self.assertEqual(regime(chosen), "ISPC")
