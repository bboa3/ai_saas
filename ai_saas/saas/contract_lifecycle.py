import frappe
from frappe.utils import cint, getdate, nowdate

from ai_saas.saas import crm
from ai_saas.saas.settings import get_settings

# The two triggers of the funnel, split along the signature (docs/sales-funnel-implementation.md, B1):
#   contract submitted -> the site is created and the trial begins, signed or not;
#   contract signed    -> the subscription is created and billing begins.
# The account phase is never stored: tenant_lifecycle.account_phase derives it from
# the signature and the site's status, and the Opportunity records the sales stage.


def validate_contract_users(doc, method=None):
	"""A plan billed per user (Corporativo) has no price without a user count: an empty
	field would bill one user in silence. Refused on every save and on submit; a
	package plan needs no number. Also called from on_contract_signed, because
	validate does not run on an update after submit."""
	if doc.party_type != "Customer":
		return
	if is_per_user_plan(doc.get("mz_subscription_plan")) and cint(doc.get("mz_users")) < 1:
		frappe.throw(
			"Este plano fatura por utilizador — indique o Número de Utilizadores antes de guardar o contrato."
		)


def on_contract_submitted(doc, method=None):
	"""Contract on_submit: provision the tenant site regardless of signature.

	The mz_subscription_plan and mz_tenant gates stay exactly as before the
	trigger split — no plan or no subdomain still means no provisioning.
	A contract submitted already signed (the manual sales path) also gets its
	Subscription here, producing exactly the pre-split result.
	"""
	if doc.party_type != "Customer":
		return
	if not doc.get("mz_subscription_plan"):
		return
	if doc.is_signed and not doc.get("mz_linked_subscription"):
		_setup_subscription(doc)
	if doc.is_signed:
		_move_customer_to_commercial_group(doc)
		crm.report_for_contract(doc.name, crm.STAGE_ACTIVATED, status="Converted")
	elif not frappe.db.exists("MZ Signup", {"contract": doc.name}):
		# Desk/manual contracts enter the ledger here. A signup-created contract is
		# reported by the signup path itself, on the Opportunity it owns — reporting
		# here too could touch a different Opportunity of a reused house Customer.
		crm.report_for_contract(doc.name, crm.STAGE_ACCOUNT_CREATED)
	_maybe_provision_tenant(doc)


def on_contract_signed(doc, method=None):
	"""Contract on_update_after_submit: create the Subscription on the is_signed 0->1 transition.

	Fires for every update-after-submit, so it must decide two things:
	- B3 guard: the plan is editable after submit, but only while no Subscription is linked;
	- signature detection: act only when is_signed flipped 0->1 in this save (compared via
	  get_doc_before_save(); when the before-image is unavailable the mz_linked_subscription
	  guard alone keeps this idempotent).
	"""
	if doc.party_type != "Customer":
		return
	validate_contract_users(doc)

	before = doc.get_doc_before_save()

	# B3: never swap the plan under a live subscription.
	if (
		before is not None
		and doc.get("mz_linked_subscription")
		and (before.get("mz_subscription_plan") or "") != (doc.get("mz_subscription_plan") or "")
	):
		frappe.throw(
			"O plano não pode ser alterado depois de a subscrição existir. "
			"Cancele a subscrição ligada antes de mudar o plano."
		)

	# Per-user plans only (Corporativo): mz_users is editable after submit, and a change
	# on a live subscription mirrors into its plan-row qty. This must run BEFORE the
	# is_signed early-returns below — an already-signed contract never gets past them.
	if (
		before is not None
		and doc.get("mz_linked_subscription")
		and cint(before.get("mz_users") or 0) != cint(doc.get("mz_users") or 0)
		and is_per_user_plan(doc.get("mz_subscription_plan"))
	):
		_sync_subscription_seats(doc)

	if not doc.is_signed:
		return
	if before is not None and before.is_signed:
		return  # already signed before this save — not a signature transition
	if not doc.get("mz_subscription_plan"):
		return

	if not doc.get("mz_linked_subscription"):
		_setup_subscription(doc)
	_move_customer_to_commercial_group(doc)
	_apply_scheduler_policy(doc)
	# The signature is the funnel's conversion: the Opportunity closes as won.
	crm.report_for_contract(doc.name, crm.STAGE_ACTIVATED, status="Converted")
	# Legacy safety net: a contract submitted before the trigger split never provisioned
	# unsigned. provision_tenant is idempotent (one record per contract), so this can
	# never create a second site.
	_maybe_provision_tenant(doc)


def _apply_scheduler_policy(doc):
	"""The tenant scheduler runs only for plans listed in MZ SaaS Settings.scheduler_plans. The
	plan can be corrected at activation, so the policy is re-applied at signature. A
	failing bench command must not undo the signature: log it and tell ops."""
	if not doc.get("mz_tenant"):
		return
	try:
		from ai_saas.saas.provisioning import apply_scheduler_policy

		apply_scheduler_policy(doc.name)
	except Exception:
		frappe.log_error(title=f"AI SaaS: scheduler policy not applied ({doc.name})", message=frappe.get_traceback())
		from ai_saas.saas.alerts import notify_ops

		notify_ops(f"Política do agendador não aplicada: {doc.name}",
		           "<p>O contrato foi assinado mas o estado do agendador do site não foi actualizado. Aplicar à mão: "
		           "<code>bench --site &lt;site&gt; enable-scheduler|disable-scheduler</code>.</p>")


def _move_customer_to_commercial_group(doc):
	"""A4/E1: a signed customer leaves the trial group so sales reporting stops
	counting it as a trial. Target: MZ SaaS Settings.commercial_customer_group,
	else Selling Settings' default group; if neither is set, leave it alone."""
	from ai_saas.saas.settings import TRIAL_CUSTOMER_GROUP

	if frappe.db.get_value("Customer", doc.party_name, "customer_group") != TRIAL_CUSTOMER_GROUP:
		return
	target = get_settings().commercial_customer_group or frappe.db.get_single_value(
		"Selling Settings", "customer_group"
	)
	if target and target != TRIAL_CUSTOMER_GROUP and frappe.db.exists("Customer Group", target):
		frappe.db.set_value("Customer", doc.party_name, "customer_group", target)


def _maybe_provision_tenant(doc):
	"""Queue tenant site provisioning if mz_tenant is set. Idempotent."""
	if not doc.get("mz_tenant"):
		return
	try:
		from ai_saas.saas.provisioning import provision_tenant
		provision_tenant(doc.name)
	except frappe.ValidationError:
		raise  # surface invalid-slug errors to the user immediately
	except Exception:
		frappe.log_error(
			title=f"AI SaaS: Falha ao enfileirar provisionamento para {doc.name}",
			message=frappe.get_traceback(),
		)


def is_per_user_plan(plan_name) -> bool:
	"""Subscription Plan.mz_per_user: the plan's cost is a per-user rate (Corporativo).
	Every other plan is a package — its price already contains its users."""
	return bool(plan_name) and bool(cint(frappe.db.get_value("Subscription Plan", plan_name, "mz_per_user")))


def _billed_qty(plan_name, users):
	"""A package plan bills one plan cost, whatever the contract says about users.
	A per-user plan bills one plan cost per contracted user, never below 1."""
	return max(cint(users), 1) if is_per_user_plan(plan_name) else 1


def _sync_subscription_seats(doc):
	"""Per-user plans: Contract.mz_users is the contracted-users source and the linked
	Subscription's plan row mirrors it. Native invoice generation reads qty at
	generation time, so the change lands on the next invoice ERPNext generates — no
	proration. (On a period-start day, a change saved before the daily job lands on
	that day's invoice; after it, on the following period's.)"""
	if cint(doc.get("mz_users")) < 1:
		frappe.throw("Indique pelo menos 1 utilizador — a subscrição fatura por utilizador.")
	qty = _billed_qty(doc.get("mz_subscription_plan"), doc.get("mz_users"))
	sub_name = doc.get("mz_linked_subscription")
	if not frappe.db.exists("Subscription", sub_name):
		return
	sub = frappe.get_doc("Subscription", sub_name)
	for row in sub.plans:
		row.qty = qty
	# No commit: this runs inside the Contract's own save, same rationale as
	# _setup_subscription. Subscription has no doc_events hooked, so no recursion.
	sub.save(ignore_permissions=True)


def on_contract_cancel(doc, method=None):
	"""Cancel the linked Subscription when the contract is cancelled."""
	sub_name = doc.get("mz_linked_subscription")
	if not sub_name or not frappe.db.exists("Subscription", sub_name):
		return
	try:
		sub = frappe.get_doc("Subscription", sub_name)
		if sub.status != "Cancelled":
			sub.cancel_subscription()
			sub.save(ignore_permissions=True)
			frappe.db.commit()
	except Exception:
		frappe.log_error(
			title=f"AI SaaS: Failed to cancel Subscription {sub_name}",
			message=frappe.get_traceback(),
		)



def _setup_subscription(doc):
	"""Create an ERPNext Subscription from the contract's selected Subscription Plan."""
	plan_name = doc.mz_subscription_plan
	if not frappe.db.exists("Subscription Plan", plan_name):
		frappe.log_error(
			title=f"AI SaaS: Subscription Plan '{plan_name}' not found",
			message=f"Contract: {doc.name}",
		)
		return

	company = _get_company()
	if not company:
		frappe.log_error(
			title="AI SaaS: No default company found",
			message=f"Contract: {doc.name} — Set a default company in Global Defaults.",
		)
		return

	billing_start = compute_billing_start(doc)

	# Package plans bill 1; a per-user plan bills its contracted users (see _billed_qty).
	qty = _billed_qty(plan_name, doc.get("mz_users"))

	sub = frappe.get_doc({
		"doctype": "Subscription",
		"party_type": "Customer",
		"party": doc.party_name,
		"company": company,
		"start_date": billing_start,
		"end_date": doc.end_date or None,
		"generate_invoice_at": "Beginning of the current subscription period",
		"submit_invoice": 1,
		"days_until_due": 7,
		"generate_new_invoices_past_due_date": 0,
		"sales_tax_template": _get_default_tax_template(company),
		"plans": [{"plan": plan_name, "qty": qty}],
	})
	# Subscription is not submittable — insert() is sufficient. The controller
	# auto-sets status="Active" during validate. No commit here: this runs inside
	# the Contract's own save, and a later failure in that save must roll it back.
	sub.insert(ignore_permissions=True)

	linked_values = {"mz_linked_subscription": sub.name, "mz_billing_start": billing_start}
	frappe.db.set_value("Contract", doc.name, linked_values, update_modified=False)
	doc.mz_linked_subscription = sub.name
	doc.mz_billing_start = billing_start
	_ensure_customer_primary_contact(doc)

	# E2: when billing starts today, issue the first invoice now instead of waiting
	# for the daily job — invoice generation is a strict equality on one date
	# (subscription.py can_generate_new_invoice), and a period whose start is
	# already past is never invoiced.
	if getdate(billing_start) == getdate(nowdate()):
		try:
			sub.process(posting_date=nowdate())
		except Exception:
			frappe.log_error(
				title=f"AI SaaS: first invoice for {sub.name} not generated",
				message=frappe.get_traceback(),
			)


def compute_billing_start(doc):
	"""Billing starts on the activation day (decision 2026-12-31, docs/trial-manual-activation.md):
	the team activates at the installation, and the visit closes with the first invoice of
	the plan. Remaining trial days are not carried over — the installation and training are
	what the customer gets. A contract signed with a future start date (sold directly, dated
	ahead) still starts on that date."""
	today = getdate(nowdate())
	if doc.get("mz_direct") and doc.start_date and getdate(doc.start_date) > today:
		return getdate(doc.start_date)
	return today


def _ensure_customer_primary_contact(doc):
	"""Safety net (B5): a Customer must leave the funnel pointing at its primary contact
	AND its primary address.

	ERPNext fetches Customer.email_id from the primary contact and Sales Invoice's
	contact_email from that, so without one no notification reaches the customer; print
	formats and party details read customer_primary_address. Contracts made in the desk,
	or before A4 existed, may have neither — both are resolved through Dynamic Link, the
	same way provisioning's _resolve_contact_email does. Whatever is already set stays.
	"""
	from ai_saas.saas.party import ensure_customer_primaries

	if doc.party_name:
		ensure_customer_primaries(doc.party_name)


def _get_company():
	"""Resolve the default company for subscription/invoice generation."""
	return (
		frappe.defaults.get_user_default("company")
		or frappe.db.get_single_value("Global Defaults", "default_company")
	)


def _get_default_tax_template(company):
	"""Return the default Sales Taxes and Charges Template for the company, or None."""
	return frappe.db.get_value(
		"Sales Taxes and Charges Template",
		{"company": company, "is_default": 1},
		"name",
	)
