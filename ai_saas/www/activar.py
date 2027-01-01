"""/activar — information page (A1, docs/communication-copy-2027.md §6).

Activation is done by our team, with the customer (decision 2026-12-10). Links from
older emails still land here: the page explains that and opens WhatsApp 84 with the
instance prefilled. Nothing is signed here any more. A valid token only lets the page
name the account; an invalid or missing one still shows the way to ask.
"""

import os

import frappe

no_cache = 1
no_breadcrumbs = 1


def get_context(context):
	from ai_saas.saas.activation import is_valid_token
	from ai_saas.saas.fixed_lines import activation_url
	from ai_saas.saas.settings import HELP_EMAIL, SALES_WHATSAPP, whatsapp_url

	css = os.path.join(os.path.dirname(__file__), "registo", "index.css")
	context.asset_version = int(os.path.getmtime(css)) if os.path.exists(css) else 0

	contract = (frappe.form_dict.get("contract") or "").strip()
	token = (frappe.form_dict.get("token") or "").strip()
	c = None
	if contract and is_valid_token(contract, token):
		c = frappe.db.get_value(
			"Contract", contract, ["name", "party_name", "is_signed", "mz_tenant", "mz_tenant_url"], as_dict=True
		)
	context.already_signed = bool(c and c.is_signed)
	context.site_url = f"https://{c.mz_tenant_url}" if c and c.mz_tenant_url else ""
	context.whatsapp_url = (
		activation_url(c) if c else whatsapp_url(SALES_WHATSAPP, "Olá, quero activar a minha conta MozEconomia Cloud.")
	)
	context.help_email = HELP_EMAIL
	context.title = "A activação é feita com a nossa equipa — MozEconomia Cloud"
	return context
