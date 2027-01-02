"""Activation — signing is activating, and the team signs (decision 2026-12-10).

The customer asks (WhatsApp 84, an email reply, the Patrão pause sheet); the team
installs, trains and activates through MZ Overdue Review → "Activate", which calls
sign_contract(). The signature goes THROUGH THE DOCUMENT SAVE PATH: frappe.db.set_value
fires no doc_events, so on_contract_signed (Subscription, phase, native status) would
silently never run. /activar is now an information page for old links.

The token is the same HMAC erpnext_mz uses for QR validation and ai_saas for
the Multipay pages: HMAC-SHA256(encryption_key, "Contract|<name>")[:16].
"""

import frappe
from erpnext_mz.qr_code.qr_generator import _generate_validation_hash, validate_document_hash
from frappe.utils import get_url, now_datetime

from ai_saas.saas.lifecycle_mail import send_lifecycle_email

DOCTYPE = "Contract"


# ---------------------------------------------------------------------------
# token + url (the helper C2 / D3 render with)
# ---------------------------------------------------------------------------

def get_activation_token(contract_name: str) -> str:
	return _generate_validation_hash(DOCTYPE, contract_name)


def get_activation_url(contract_name: str) -> str:
	"""Full URL of the activation page for a contract — exposed to Jinja (hooks.jinja)."""
	return get_url(f"/activar?contract={contract_name}&token={get_activation_token(contract_name)}")


def get_reactivation_url(contract_name: str) -> str:
	"""The page where a suspended or closed account asks to come back (G2/G3) — same
	token as activation, so any email we ever sent still opens it."""
	return get_url(f"/reactivar?contract={contract_name}&token={get_activation_token(contract_name)}")


def is_valid_token(contract_name: str, token: str) -> bool:
	return bool(contract_name) and validate_document_hash(DOCTYPE, contract_name, token or "")


def cloud_plans():
	"""The plans self-service offers: Subscription Plans flagged mz_cloud_plan (seeded by
	install.ensure_cloud_plan_flags for the existing 'MozEconomia Cloud' plans)."""
	plans = frappe.get_all(
		"Subscription Plan",
		filters={"mz_cloud_plan": 1},
		fields=["name", "plan_name", "cost", "currency", "billing_interval", "billing_interval_count",
		        "mz_users_included"],
		order_by="cost asc",
	)
	for p in plans:
		p.period = period_label(p.billing_interval, p.billing_interval_count)
	return plans


def period_label(interval, count=1) -> str:
	"""What the plan's cost buys, as the customer reads it after the price: 'mês',
	'ano', 'semestre', 'trimestre', or '{n} meses' for any other count."""
	from frappe.utils import cint

	count = cint(count) or 1
	if interval == "Year":
		return "ano" if count == 1 else f"{count} anos"
	if interval == "Month":
		return {1: "mês", 3: "trimestre", 6: "semestre"}.get(count, f"{count} meses")
	return "período"


def plan_summary(contract_name) -> str:
	"""The contract's plan as the customer should read it in a message — what it costs
	and what it includes: "Premium Mensal - MozEconomia Cloud — 4.499,00 MZN/mês,
	5 utilizadores incluídos"; on a plan billed per user, "… — 5 utilizadores x
	2.999,00 MZN = 14.995,00 MZN/mês". Just the plan's name when it has no price,
	'' when the contract has no plan."""
	from frappe.utils import cint, flt, fmt_money

	c = frappe.db.get_value("Contract", contract_name, ["mz_subscription_plan", "mz_users"], as_dict=True)
	if not c or not c.mz_subscription_plan:
		return ""
	plan = frappe.db.get_value(
		"Subscription Plan", c.mz_subscription_plan,
		["plan_name", "cost", "currency", "billing_interval", "billing_interval_count", "mz_per_user", "mz_users_included"],
		as_dict=True,
	)
	if not plan or not flt(plan.cost):
		return c.mz_subscription_plan
	name = plan.plan_name or c.mz_subscription_plan
	per = period_label(plan.billing_interval, plan.billing_interval_count)
	money = lambda v: fmt_money(v, currency=plan.currency)  # noqa: E731
	if cint(plan.mz_per_user):
		users = max(cint(c.mz_users), 1)
		return f"{name} — {users} utilizador{'es' if users > 1 else ''} × {money(plan.cost)} = {money(flt(plan.cost) * users)}/{per}"  # noqa: RUF001
	included = f", {cint(plan.mz_users_included)} utilizadores incluídos" if cint(plan.mz_users_included) else ""
	return f"{name} — {money(plan.cost)}/{per}{included}"


def plan_users(contract_name) -> int:
	"""How many users the contract's plan gives: the package's included users, or the
	contracted users on a plan billed per user. 0 when unknown."""
	from frappe.utils import cint

	c = frappe.db.get_value("Contract", contract_name, ["mz_subscription_plan", "mz_users"], as_dict=True)
	if not c or not c.mz_subscription_plan:
		return 0
	plan = frappe.db.get_value(
		"Subscription Plan", c.mz_subscription_plan, ["mz_per_user", "mz_users_included"], as_dict=True
	) or frappe._dict()
	return cint(c.mz_users) if cint(plan.mz_per_user) else cint(plan.mz_users_included)


# ---------------------------------------------------------------------------
# the transaction — done by the team (decision 2026-12-10, docs/trial-manual-activation.md)
# ---------------------------------------------------------------------------

def sign_contract(contract_name, by_user=None):
	"""Activate an account: sign the contract THROUGH THE DOCUMENT SAVE PATH, so
	on_contract_signed creates the Subscription (billing starts today, the first invoice
	is issued now), moves the phase to Active and closes the Opportunity as won; then send
	"Conta Activada". Called by the MZ Overdue Review status "Activate" — a person acting
	on a specific record. The customer never signs alone any more: /activar only asks.

	The billing details are corrected by the team on the Customer before activating;
	this only checks the ones every invoice needs."""
	from ai_saas.saas.accounts import is_placeholder_nuit

	c = frappe.get_doc(DOCTYPE, contract_name)
	if c.docstatus != 1 or c.party_type != "Customer":
		frappe.throw("Só um contrato submetido de um Cliente pode ser activado.")
	if c.is_signed:
		frappe.throw(f"O contrato {contract_name} já está activo.")
	if not c.get("mz_subscription_plan"):
		frappe.throw("Escolha o plano no contrato antes de activar.")
	prov_status = frappe.db.get_value("MZ Tenant Provisioning", {"contract": c.name}, "status")
	if prov_status not in ("Active", "Suspended"):
		frappe.throw("A conta não tem um site activo ou suspenso — não pode ser activada.")
	nuit = frappe.db.get_value("Customer", c.party_name, "tax_id")
	if not nuit or is_placeholder_nuit(nuit):
		frappe.throw(f"Indique o NUIT verdadeiro no Cliente {c.party_name} antes de activar — sai em todas as faturas.")
	if not _get_billing_address(c.party_name):
		frappe.throw(f"Indique o endereço de faturação do Cliente {c.party_name} antes de activar.")

	was_suspended = prov_status == "Suspended"
	c.is_signed = 1
	c.signed_on = now_datetime()
	if not c.get("mz_account_manager"):
		c.mz_account_manager = (
			by_user if by_user and by_user not in ("Administrator", "Guest") else None
		) or frappe.db.get_single_value("MZ SaaS Settings", "default_sales_user") or None
	c.signee = frappe.db.get_value("Customer", c.party_name, "customer_name") or c.party_name
	c.flags.ignore_permissions = True
	c.save(ignore_permissions=True)

	# Billing must never start against a site answering 503.
	if was_suspended:
		from ai_saas.saas.tenant_lifecycle import reactivate

		try:
			reactivate(contract_name, notify=False)  # "Conta Activada" below says it all
		except Exception:
			frappe.log_error(title=f"AI SaaS: reactivate after signature failed ({contract_name})",
			                 message=frappe.get_traceback())
			from ai_saas.saas.alerts import notify_ops

			notify_ops(f"Reactivação falhou após assinatura: {contract_name}",
			           "<p>O contrato foi assinado mas o site continua em manutenção. Reactivar à mão.</p>")

	frappe.db.commit()
	send_lifecycle_email("activated", contract_name)
	from ai_saas.saas.whatsapp import send_for_contract

	send_for_contract("activated", contract_name)
	return frappe.db.get_value(DOCTYPE, contract_name, "mz_billing_start")


def request_activation(contract_name, source, note=""):
	"""The customer asked to activate (WhatsApp 84, an email reply, Patrão). Idempotent:
	one pending MZ Overdue Review per contract, origin "Pedido do Cliente", with the request
	appended to its notes; the Opportunity moves to Activation Requested (the trial countdown
	stops chasing them) and the account manager gets a ToDo. Executing the review stays a
	person's act. Returns the review name, or None for a contract already active."""
	from ai_saas.saas import crm

	c = frappe.db.get_value(DOCTYPE, contract_name, ["party_name", "is_signed"], as_dict=True)
	if not c or c.is_signed:
		return None
	line = f"{frappe.utils.format_datetime(now_datetime(), 'dd-MM-yyyy HH:mm')} · pedido de activação ({source})"
	if note:
		line += f": {note}"
	existing = frappe.db.get_value(
		"MZ Overdue Review", {"contract": contract_name, "review_status": "Pending Review"}, ["name", "notes"],
		as_dict=True,
	)
	if existing:
		frappe.db.set_value(
			"MZ Overdue Review", existing.name,
			{"notes": f"{existing.notes or ''}\n{line}".strip(), "origin": "Pedido do Cliente"},
		)
		review = existing.name
	else:
		review = frappe.get_doc({
			"doctype": "MZ Overdue Review",
			"customer": c.party_name,
			"contract": contract_name,
			"origin": "Pedido do Cliente",
			"review_status": "Pending Review",
			"notes": line,
		}).insert(ignore_permissions=True).name
	opportunity = crm.report_for_contract(contract_name, crm.STAGE_ACTIVATION_REQUESTED)
	if opportunity:
		crm.create_sales_todo(
			opportunity,
			f"{c.party_name} pediu a activação ({source}). Conversa em 3 etapas (negócio, instalação, "
			f"plano e preço); depois {review} → Activate.",
			"Pedido de activação:",
		)
	return review


def _get_billing_address(customer_name: str):
	links = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Customer", "link_name": customer_name, "parenttype": "Address"},
		pluck="parent",
	)
	if not links:
		return None
	fields = ["name", "address_line1", "address_line2", "city", "state", "country", "address_type"]
	billing = frappe.db.get_value(
		"Address", {"name": ("in", links), "address_type": "Billing"}, fields, as_dict=True
	)
	return billing or frappe.db.get_value("Address", {"name": ("in", links)}, fields, as_dict=True)
