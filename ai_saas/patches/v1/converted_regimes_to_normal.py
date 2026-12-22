"""
Undo the "→ ISPC" of two_tax_regimes as it ran until 2026-12-22.

That version moved "Regime Especial/Reduzida", "Isento" and "Não sei" to "ISPC". By the Código
do IVA (Lei 10/2025, art. 53) the former exempt and simplified taxpayers are in the normal
regime. ISPC became an option in the same migrate that ran the patch, so a record created
before it and in ISPC was put there by the patch, unless someone chose ISPC on it afterwards:
- MZ Signup tracks changes: one with no Version that set its regime to ISPC goes to "Normal do
  IVA", even if it was provisioned since (its other changes leave the regime alone);
- Lead does not: only one not edited since the patch goes.
They then get the VAT fiscal alerts again (saas/fiscal_alerts.py). On a site where the patch
runs in its corrected form nothing matches. The instances, including those provisioned from a
converted sign-up, are corrected one by one by the team (erpnext_mz.setup.vat_regime
.regime_report / change_regime).
"""

import frappe


def execute():
	ran = frappe.db.get_value("Patch Log", {"patch": "ai_saas.patches.v1.two_tax_regimes"}, "creation")
	if not ran:
		return
	if frappe.db.has_column("MZ Signup", "tax_regime"):
		for name in frappe.get_all(
			"MZ Signup", filters={"tax_regime": "ISPC", "creation": ("<", ran)}, pluck="name"
		):
			if not _chose_ispc("MZ Signup", name, "tax_regime"):
				frappe.db.set_value("MZ Signup", name, "tax_regime", "Normal do IVA", update_modified=False)
	if frappe.db.has_column("Lead", "mz_tax_regime"):
		frappe.db.sql(
			"UPDATE `tabLead` SET `mz_tax_regime` = 'Normal do IVA' "
			"WHERE `mz_tax_regime` = 'ISPC' AND creation < %(ran)s AND modified <= %(ran)s",
			{"ran": ran},
		)


def _chose_ispc(doctype: str, name: str, field: str) -> bool:
	"""A Version of the record that set the field to ISPC: someone chose it."""
	for data in frappe.get_all(
		"Version",
		filters={"ref_doctype": doctype, "docname": name, "data": ("like", f"%{field}%")},
		pluck="data",
	):
		for change in (frappe.parse_json(data) or {}).get("changed") or []:
			if len(change) == 3 and change[0] == field and change[2] == "ISPC":
				return True
	return False
