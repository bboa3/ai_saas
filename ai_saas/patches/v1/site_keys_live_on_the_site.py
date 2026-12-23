"""
The key that links a site to the Patrão app lives only in that site's site_config (mz_app_secret).
Drop the control's copy (MZ Tenant Provisioning.app_secret, encrypted in __Auth), but only where
the site has its own; the others are listed in the Error Log and get a key when mz_connect is
installed on them.
"""

import frappe
from frappe.utils.password import remove_encrypted_password

from ai_saas.saas.patrao import linked_site

DOCTYPE = "MZ Tenant Provisioning"
FIELD = "app_secret"


def execute():
	auth = frappe.qb.Table("__Auth")
	names = (
		frappe.qb.from_(auth)
		.select(auth.name)
		.where((auth.doctype == DOCTYPE) & (auth.fieldname == FIELD))
		.run(pluck=True)
	)
	missing = []
	for name in names:
		site = frappe.db.get_value(DOCTYPE, name, "site_name")
		if linked_site(site):
			remove_encrypted_password(DOCTYPE, name, FIELD)
		else:
			missing.append(f"{name}: {site}")
	if missing:
		frappe.log_error(
			title="Patrão: sites sem chave própria",
			message="Sem mz_app_secret no site_config (instale o mz_connect):\n" + "\n".join(missing),
		)
