"""Helpers exposed to Jinja (hooks.jinja) — usable in Email Templates and Notifications.

Every top-level function here becomes a Jinja global, so keep the module to what the
templates need. The communication language (docs/communication-copy-review.md):
relationship emails greet the person by the time of day and sign with the account
manager's name; formal (billing) emails do neither.
"""

import re

import frappe

from ai_saas.saas.activation import get_activation_url, get_reactivation_url
from ai_saas.saas.activation import plan_summary as mz_plan_summary
from ai_saas.saas.activation import plan_users as mz_plan_users
from ai_saas.saas.content import guide_url as mz_guide_url
from ai_saas.saas.content import unsubscribe_url as mz_unsubscribe_url
from ai_saas.saas.crm import find_contract as mz_find_contract
from ai_saas.saas.fixed_lines import activation_ask as mz_activation_ask
from ai_saas.saas.fixed_lines import activation_promise as mz_activation_promise
from ai_saas.saas.fixed_lines import activation_requested as mz_activation_requested
from ai_saas.saas.fixed_lines import activation_url as mz_activation_url
from ai_saas.saas.fixed_lines import annual_offer as mz_annual_offer
from ai_saas.saas.fixed_lines import como_pagar as mz_como_pagar
from ai_saas.saas.fixed_lines import install_mode as mz_install_mode
from ai_saas.saas.fixed_lines import modo as mz_modo
from ai_saas.saas.fixed_lines import patrao_ask as mz_patrao_ask
from ai_saas.saas.fixed_lines import sms_date as mz_sms_date
from ai_saas.saas.fixed_lines import support_line as mz_support_line
from ai_saas.saas.fixed_lines import usage as mz_usage

__all__ = [
	"get_activation_url",
	"get_reactivation_url",
	"mz_activation_ask",
	"mz_activation_promise",
	"mz_activation_requested",
	"mz_activation_url",
	"mz_annual_offer",
	"mz_como_pagar",
	"mz_find_contract",
	"mz_first_name",
	"mz_greeting",
	"mz_guide_url",
	"mz_install_mode",
	"mz_modo",
	"mz_patrao_ask",
	"mz_plan_summary",
	"mz_plan_users",
	"mz_signature",
	"mz_sms_date",
	"mz_support_line",
	"mz_unsubscribe_url",
	"mz_usage",
]

TEAM = "Equipa MozEconomia Cloud"


def mz_first_name(full_name=None) -> str:
	"""First token of a person's name — '' when nothing usable is given. Accepts a Contact
	ID too ("Ana Silva-Mais Forte, LDA"): the Contract mirrors the Customer's primary
	contact by its ID, and the greeting must still read 'Ana'."""
	if not full_name:
		return ""
	return re.split(r"[ \-]", full_name.strip(), maxsplit=1)[0]


def mz_greeting(full_name=None) -> str:
	"""'Bom dia Ana,' / 'Boa tarde Ana,' / 'Boa noite Ana,' from the site-local sending time
	(Africa/Maputo). Bare 'Bom dia,' when the name is unknown. Scheduled notifications are
	pinned to 08:00 (install.ensure_daily_alerts_hour) so they always read 'Bom dia'."""
	hour = frappe.utils.now_datetime().hour
	salutation = "Bom dia" if hour < 12 else ("Boa tarde" if hour < 19 else "Boa noite")
	first = mz_first_name(full_name)
	return f"{salutation} {first}," if first else f"{salutation},"


def mz_signature(user=None) -> str:
	"""Relationship sign-off: 'Com boas energias,' + account manager + team. `user` is the
	Contract's mz_account_manager; falls back to MZ SaaS Settings.default_sales_user, then
	to the team alone."""
	user = user or frappe.db.get_single_value("MZ SaaS Settings", "default_sales_user")
	full_name = frappe.db.get_value("User", user, "full_name") if user else ""
	person = f"<strong>{frappe.utils.escape_html(full_name)}</strong><br>" if full_name else ""
	return f"<p>Com boas energias,<br>{person}{TEAM}</p>"
