"""
Two tax regimes (decision 2026-12-11): "Normal do IVA" and "ISPC".

Lei 10/2025 revoked the VAT exemption and simplified regimes from 1 Jan 2026, and the
old options mixed regimes with rates. Stored values are moved to the new ones:
"Normal (16%)" becomes "Normal do IVA"; every other old value ("Regime Especial/Reduzida",
"Isento", "Não sei") becomes "ISPC", as decided. Empty values stay empty.
"""

import frappe

NEW_VALUES = ("Normal do IVA", "ISPC")
TARGETS = (("MZ Signup", "tax_regime"), ("Lead", "mz_tax_regime"))


def execute():
	for doctype, field in TARGETS:
		if not frappe.db.has_column(doctype, field):
			continue
		table = f"tab{doctype}"
		frappe.db.sql(
			f"UPDATE `{table}` SET `{field}` = 'Normal do IVA' WHERE `{field}` = 'Normal (16%%)'"
		)
		frappe.db.sql(
			f"UPDATE `{table}` SET `{field}` = 'ISPC' "
			f"WHERE IFNULL(`{field}`, '') <> '' AND `{field}` NOT IN %(new)s",
			{"new": NEW_VALUES},
		)
