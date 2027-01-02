"""The fixed lines of the customer communication (docs/communication-copy-2027.md §2).

Written once, rendered everywhere: Notifications, Email Templates and code emails call
these through Jinja (utils/jinja.py), so a number, a bank detail or the activation ask
can never drift between messages. Everything returns HTML for email bodies except the
`*_text` helpers, which feed SMS and WhatsApp.
"""

import frappe
from frappe.utils import cint, escape_html, fmt_money, formatdate

from ai_saas.saas.settings import (
	BANK_ACCOUNT,
	BANK_NAME,
	BANK_NIB,
	HELP_EMAIL,
	PAYMENTS_WHATSAPP,
	SALES_WHATSAPP,
	get_settings,
	whatsapp_url,
)

PILL = (
	"display:inline-block;padding:12px 22px;background:#020202;color:#fff;border-radius:8px;"
	"text-decoration:none;font-weight:bold"
)
LINK = "color:#008000;font-weight:bold"
SMALL = "font-size:13px;color:#5a6270"

# Installation mode by segment (§3). Everything not listed installs Gestão; an instance
# created from Patrão always installs Gestão.
POS_SEGMENTS = (
	"Comércio a Retalho",
	"Restauração & Catering",
	"Saúde & Bem-Estar",
	"Hotelaria & Turismo",
	"Distribuição & Atacado",
)
MODE_POS = "POS"
MODE_GESTAO = "Gestão"

# Words the inbound WhatsApp hook looks for (saas/whatsapp_inbound.py).
ACTIVATION_TEXT = "Olá, quero activar a conta {instance} e marcar a instalação."


def _contract(contract):
	if isinstance(contract, str):
		return frappe.db.get_value(
			"Contract", contract, ["name", "party_name", "mz_tenant", "mz_tenant_url", "mz_segment"], as_dict=True
		)
	return contract


def instance_of(contract) -> str:
	"""The instance name the customer knows (the subdomain), used in prefilled texts."""
	c = _contract(contract)
	if not c:
		return ""
	return c.get("mz_tenant") or (c.get("mz_tenant_url") or "").split(".")[0]


def from_patrao(contract) -> bool:
	"""The account was created in the Patrão app (its signups carry the app's trial length)."""
	from ai_saas.saas.patrao import APP_TRIAL_DAYS

	c = _contract(contract)
	if not c:
		return False
	days = frappe.db.get_value("MZ Signup", {"contract": c.get("name")}, "trial_days")
	return cint(days) == APP_TRIAL_DAYS


def install_mode(contract) -> str:
	c = _contract(contract)
	if not c or from_patrao(c):
		return MODE_GESTAO
	return MODE_POS if (c.get("mz_segment") or "") in POS_SEGMENTS else MODE_GESTAO


def modo(contract) -> str:
	"""«MODO»: how the installation is described in a sentence."""
	if install_mode(contract) == MODE_POS:
		return (
			"no modo <strong>Caixa (POS)</strong> para as vendas no balcão, e <strong>Gestão</strong> "
			"no computador do escritório"
		)
	return "no modo <strong>Gestão</strong> — faturas, clientes, compras, stock e relatórios"


def support_line(kind: str = "sales") -> str:
	"""SUPPORT_LINE_SALES / SUPPORT_LINE_BILLING."""
	if kind == "billing":
		return (
			f'<p style="{SMALL}">Dúvidas sobre faturas e pagamentos: WhatsApp '
			f'<a href="{whatsapp_url(PAYMENTS_WHATSAPP)}" style="{LINK}">{PAYMENTS_WHATSAPP}</a> ou '
			f'<a href="mailto:{HELP_EMAIL}" style="{LINK}">{HELP_EMAIL}</a>.</p>'
		)
	return (
		f'<p style="{SMALL}">Responda a este email ou escreva-nos no WhatsApp '
		f'<a href="{whatsapp_url(SALES_WHATSAPP)}" style="{LINK}">{SALES_WHATSAPP}</a>.</p>'
	)


def activation_promise(company: str) -> str:
	company = escape_html(company or "sua empresa")
	return (
		f"<p>Organizamos a faturação e a gestão da <strong>{company}</strong> num único sistema, preparado para o "
		"seu negócio. A nossa equipa instala nos seus computadores e ensina quem vai trabalhar com ele — menos "
		"erros, menos trabalho manual. Não há custo de instalação. O plano começa a contar no dia da activação.</p>"
	)


def activation_url(contract) -> str:
	return whatsapp_url(SALES_WHATSAPP, ACTIVATION_TEXT.format(instance=instance_of(contract)))


def activation_ask(contract, company: str | None = None) -> str:
	"""ACTIVATION_ASK + its button (to 84, the instance prefilled)."""
	c = _contract(contract)
	company = escape_html(company or (c.get("party_name") if c else "") or "sua empresa")
	return (
		f"<p><strong>Responda a esta mensagem e preparamos a {company} para trabalhar com a MozEconomia "
		f"Cloud.</strong></p>"
		f'<p><a href="{activation_url(c)}" style="{PILL}">Preparar a minha empresa</a></p>'
	)


def patrao_ask() -> str:
	s = get_settings()
	buttons = [f'<a href="{s.patrao_play_url}" style="{PILL}">Google Play</a>']
	if s.patrao_appstore_url:
		buttons.append(f'<a href="{s.patrao_appstore_url}" style="{PILL}">App Store</a>')
	return (
		"<p><strong>Descarregue o Patrão e entre com o mesmo email.</strong></p>"
		f"<p>{' '.join(buttons)}</p>"
	)


def como_pagar(invoice: str, instance: str = "") -> str:
	"""COMO_PAGAR — the one payment block (bank + E-Mola + proof button to 87)."""
	invoice = escape_html(invoice or "")
	if not instance and invoice:
		instance = _instance_of_invoice(invoice)
	text = f"Comprovativo da fatura {invoice}" + (f" — {instance}" if instance else "")
	return (
		f"<p><strong>Como pagar</strong> — use sempre o número da fatura <strong>{invoice}</strong> como "
		"referência.</p>"
		'<ul style="padding-left:20px">'
		f"<li>Transferência bancária — {BANK_NAME} · Conta {BANK_ACCOUNT} · NIB {BANK_NIB}</li>"
		f"<li>E-Mola — {PAYMENTS_WHATSAPP}</li>"
		"</ul>"
		f'<p><a href="{whatsapp_url(PAYMENTS_WHATSAPP, text)}" style="{PILL}">Enviar comprovativo pelo '
		"WhatsApp</a></p>"
		"<p>Confirmamos o pagamento no próprio dia útil e enviamos o recibo para este email.</p>"
	)


def _instance_of_invoice(invoice: str) -> str:
	customer = frappe.db.get_value("Sales Invoice", invoice, "customer")
	if not customer:
		return ""
	return (
		frappe.db.get_value(
			"Contract", {"party_name": customer, "docstatus": 1}, "mz_tenant", order_by="creation desc"
		)
		or ""
	)


def usage(contract) -> frappe._dict:
	"""The latest good usage snapshot, as the messages branch on it (§5.0):
	signal (Engaged/Cooling/Cold/''), invoices, logged_in, invoices_30d, users."""
	name = contract if isinstance(contract, str) else (contract or {}).get("name")
	snap = frappe.get_all(
		"MZ Tenant Usage Snapshot",
		filters={"contract": name, "probe_ok": 1},
		fields=["signal", "invoice_count", "invoice_count_30d", "last_login", "active_users_7d", "user_count"],
		order_by="snapshot_date desc",
		limit=1,
	)
	s = snap[0] if snap else frappe._dict()
	return frappe._dict(
		signal=s.get("signal") or "",
		invoices=cint(s.get("invoice_count")),
		invoices_30d=cint(s.get("invoice_count_30d")),
		logged_in=bool(s.get("last_login")),
		users=cint(s.get("user_count")),
	)


def activation_requested(contract) -> bool:
	"""The lead already asked for activation: the trial countdown stops chasing them."""
	name = contract if isinstance(contract, str) else contract.get("name")
	return bool(
		frappe.db.exists(
			"MZ Overdue Review", {"contract": name, "review_status": "Pending Review", "origin": "Pedido do Cliente"}
		)
	)


def annual_offer(contract) -> frappe._dict | None:
	"""The annual plan offer for a non-annual contract (§8): the annual plan of the same tier
	(Básico → Básico Anual, Premium → Premium Anual), its price and the yearly saving against
	the contract's plan. None when the contract is already annual, is billed per user
	(Corporativo, sold by quotation), or its tier has no annual cloud plan — never another
	tier's price."""
	from ai_saas.saas.provisioning import plan_tier

	plan_name = frappe.db.get_value("Contract", contract, "mz_subscription_plan")
	if not plan_name:
		return None
	plan = frappe.db.get_value(
		"Subscription Plan", plan_name,
		["cost", "currency", "billing_interval", "billing_interval_count", "mz_per_user"],
		as_dict=True,
	)
	if not plan or plan.billing_interval != "Month" or cint(plan.mz_per_user):
		return None
	tier = plan_tier(plan_name)
	if not tier:
		return None
	candidates = frappe.get_all(
		"Subscription Plan",
		filters={"mz_cloud_plan": 1, "billing_interval": "Year", "billing_interval_count": 1, "mz_per_user": 0},
		fields=["name", "cost", "currency"],
		order_by="cost asc",
	)
	annual = next((p for p in candidates if plan_tier(p.name) == tier), None)
	if not annual:
		return None
	periods = 12 / (cint(plan.billing_interval_count) or 1)
	saving = plan.cost * periods - annual.cost
	if saving <= 0:
		return None
	label = {1: "mensal", 3: "trimestral", 6: "semestral"}.get(cint(plan.billing_interval_count) or 1, "actual")
	return frappe._dict(
		plan=annual.name,
		annual=fmt_money(annual.cost, currency=annual.currency),
		saving=fmt_money(saving, currency=annual.currency),
		current=label,
	)


def sms_date(value) -> str:
	return formatdate(value, "dd-MM") if value else ""
