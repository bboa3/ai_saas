"""The one place configuration is read (decided 2026-08-31, workstream B).

`get_settings()` used to live in tenant_lifecycle and the named constants in
install.py, which forced every other module into function-level imports to break
the cycle. This module imports nothing but frappe, so anyone may import it at
the top of the file.
"""

import frappe
from frappe.utils import cint

# The names the app promises exist on every site (created by install.py, read everywhere).
TRIAL_CUSTOMER_GROUP = "Cloud - Trial"
CONTRACT_TEMPLATE_TITLE = "MozEconomia Cloud"
WELCOME_EMAIL_TEMPLATE = "MozEconomia Cloud - Entrega da Conta"
DEFAULT_BOOKING_URL = "https://calendly.com/arlindoboa/chamada-de-ativacao-mozeconomia"
# The Holiday List the fiscal alert counts business days against (erp.local ships one).
DEFAULT_HOLIDAY_LIST = "Feriado Moçambicano"
GUIDE_EMAIL_TEMPLATE = "MozEconomia Cloud - Guia Sectorial"
# The two tax regimes a company can be in since 1 Jan 2026 (Lei 10/2025 revoked the VAT
# exemption and simplified regimes; Lei 9/2025 sets the ISPC). Signup, leads, the fiscal
# alerts and the tenant profile (erpnext_mz MZ Company Setup) all use these exact values.
TAX_REGIME_NORMAL = "Normal do IVA"
TAX_REGIME_ISPC = "ISPC"
TAX_REGIMES = (TAX_REGIME_NORMAL, TAX_REGIME_ISPC)

# The two MozEconomia WhatsApp numbers (docs/communication-copy-2027.md §2). A reply lands on
# the number that sent the message, so each owns one kind of conversation: 84 = Comercial &
# Suporte (trial, activation, help), 87 = Pagamentos (invoices, arrears, annual upsell).
SALES_WHATSAPP = "+258 84 216 7117"
PAYMENTS_WHATSAPP = "+258 87 444 4645"
HELP_EMAIL = "cloud@mozeconomia.co.mz"
# Payment details we actually take (COMO_PAGAR). M-Pesa is added only when a number exists.
BANK_NAME = "ABSA Moçambique"
BANK_ACCOUNT = "0015102004707"
BANK_NIB = "000200151510200470737"
PATRAO_PLAY_URL = "https://play.google.com/store/apps/details?id=co.mz.mozeconomia.patrao"
PATRAO_APPSTORE_URL = "https://apps.apple.com/mz/app/patr%C3%A3o-fatura%C3%A7%C3%A3o-e-gest%C3%A3o/id6852352515"


def whatsapp_url(number: str, text: str = "") -> str:
	"""wa.me link to one of our numbers, with the message prefilled."""
	from urllib.parse import quote

	digits = "".join(ch for ch in number if ch.isdigit())
	return f"https://wa.me/{digits}" + (f"?text={quote(text)}" if text else "")


def get_settings():
	"""MZ SaaS Settings with fail-safe defaults.

	get_single_value returns None until the Single is saved once — and the
	fail-safe reading of "never configured" must be dry-run ON.
	"""
	raw = frappe._dict(
		(f, frappe.db.get_single_value("MZ SaaS Settings", f))
		for f in (
			"trial_length_days",
			"commercial_customer_group",
			"auto_suspend",
			"auto_archive",
			"overdue_days_to_suspend",
			"grace_days_to_archive",
			"archive_retention_days",
			"prebilling_reminder_days",
			"overdue_followup_days",
			"ops_alert_recipients",
			"usage_report_recipients",
			"default_sales_user",
			"max_concurrent_trials",
			"max_signups_per_day",
			"holiday_list",
			"fiscal_alert_lead_days",
			"auxiliary_max_without_signal",
			"meta_pixel_id",
			"patrao_play_url",
			"patrao_appstore_url",
		)
	)
	return frappe._dict(
		trial_length_days=cint(raw.trial_length_days) or 14,
		commercial_customer_group=raw.commercial_customer_group,
		scheduler_plans=frappe.get_all(
			"MZ Scheduler Plan", {"parent": "MZ SaaS Settings", "parenttype": "MZ SaaS Settings"}, pluck="subscription_plan"
		),
		# None (never saved) must read as OFF: nothing executes until someone ticks the box.
		auto_suspend=cint(raw.auto_suspend),
		auto_archive=cint(raw.auto_archive),
		overdue_days_to_suspend=cint(raw.overdue_days_to_suspend) or 33,
		grace_days_to_archive=cint(raw.grace_days_to_archive) or 30,
		archive_retention_days=cint(raw.archive_retention_days) or 180,
		prebilling_reminder_days=cint(raw.prebilling_reminder_days) or 4,
		overdue_followup_days=cint(raw.overdue_followup_days) or 7,
		ops_alert_recipients=[
			e.strip() for e in (raw.ops_alert_recipients or "").replace("\n", ",").split(",") if e.strip()
		],
		usage_report_recipients=[
			e.strip() for e in (raw.usage_report_recipients or "").replace("\n", ",").split(",") if e.strip()
		],
		default_sales_user=raw.default_sales_user,
		max_concurrent_trials=cint(raw.max_concurrent_trials) or 20,
		max_signups_per_day=cint(raw.max_signups_per_day) or 10,
		# Content layers (docs/content-layers-implementation.md).
		holiday_list=raw.holiday_list or DEFAULT_HOLIDAY_LIST,
		fiscal_alert_lead_days=cint(raw.fiscal_alert_lead_days) or 3,
		auxiliary_max_without_signal=cint(raw.auxiliary_max_without_signal) or 3,
		meta_pixel_id=(raw.meta_pixel_id or "").strip(),
		patrao_play_url=(raw.patrao_play_url or PATRAO_PLAY_URL).strip(),
		patrao_appstore_url=(raw.patrao_appstore_url or PATRAO_APPSTORE_URL).strip(),
	)
