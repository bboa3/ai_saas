"""
Two tax regimes (decision 2026-12-11): "Normal do IVA" and "ISPC".

Lei 10/2025 revoked the VAT exemption and simplified regimes from 1 Jan 2026, and art. 53
moved their taxpayers to the normal regime; the old options mixed regimes with rates. Stored
values are moved to the new ones: "Normal (16%)", "Regime Especial/Reduzida" and "Isento"
become "Normal do IVA"; "Não sei" and anything else unknown become empty, for the team to ask.
ISPC (Lei 9/2025) is a separate tax a company joins by choice, so no old value maps to it.
Until 2026-12-22 every value but "Normal (16%)" went to "ISPC"; converted_regimes_to_normal
corrects the records it reached.
"""

import frappe

NEW_VALUES = ("Normal do IVA", "ISPC")
TO_NORMAL = ("Normal (16%)", "Regime Especial/Reduzida", "Isento")
TARGETS = (("MZ Signup", "tax_regime"), ("Lead", "mz_tax_regime"))


def execute():
	for doctype, field in TARGETS:
		if not frappe.db.has_column(doctype, field):
			continue
		table = f"tab{doctype}"
		frappe.db.sql(
			f"UPDATE `{table}` SET `{field}` = 'Normal do IVA' WHERE `{field}` IN %(old)s",
			{"old": TO_NORMAL},
		)
		frappe.db.sql(
			f"UPDATE `{table}` SET `{field}` = '' "
			f"WHERE IFNULL(`{field}`, '') <> '' AND `{field}` NOT IN %(new)s",
			{"new": NEW_VALUES},
		)
