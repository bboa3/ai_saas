"""WhatsApp through frappe_whatsapp (docs/communication-copy-2027.md, plan phase E/I).

Three parts, no WhatsApp client of our own:

1. TEMPLATES — the Meta templates, copy from the doc. A template is submitted to Meta the
   moment its WhatsApp Templates record is inserted (frappe_whatsapp after_insert), so they
   are NOT fixtures: `setup(submit=1)` creates them once per site, on purpose, and creates
   the WhatsApp Notification records that send the scheduled ones. Run on the control site:
       bench --site <site> execute ai_saas.saas.whatsapp.setup --kwargs "{'submit': 1}"
   Without submit it only reports what it would do.

2. send(key, doc) — for moments that are events in our code (account ready, account
   activated, trial at risk). Silent until the template exists and Meta approved it.

3. on_incoming — WhatsApp Message after_insert: links the message to the lead, turns
   "quero activar" into an activation request, "Parar mensagens" into an opt-out, a 1-7
   answer into a lost reason, and anything else into a ToDo for the right person.

Numbers: 84 216 7117 = Comercial & Suporte, 87 444 4645 = Pagamentos (settings.py). Each
template names the account it goes out from; a reply lands on the number that sent it.
"""

import re

import frappe
from frappe.utils import cint

from ai_saas.saas.settings import PAYMENTS_WHATSAPP, SALES_WHATSAPP

LANGUAGE = "pt-PT"  # Meta has no pt-MZ; pt_PT is the closest
SALES = "sales"
PAYMENTS = "payments"

# key: (account, category, body, buttons, params, sample)
# params are attributes set by overrides/whatsapp_notification.set_template_values.
TEMPLATES = {
	"mz_conta_pronta": (
		SALES, "UTILITY",
		"Olá {{1}}, a conta da {{2}} na MozEconomia Cloud está pronta. Enviámos o acesso para o seu email. "
		"Guarde este número: é aqui que a nossa equipa responde às suas dúvidas e trata da activação.",
		[("Quick Reply", "Preciso de ajuda")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_patrao": (
		SALES, "MARKETING",
		"Olá {{1}}, a conta da {{2}} funciona também no telemóvel, com o Patrão: faturas em segundos, cotações "
		"ao lado do cliente e despesas registadas com uma foto. Descarregue e entre com o mesmo email.",
		[("Visit Website", "Google Play")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_ainda_nao_entrou": (
		SALES, "MARKETING",
		"Olá {{1}}, a conta da {{2}} está pronta mas ainda não entrou. Se a ligação do email não funcionou, ou "
		"se prefere que a nossa equipa configure consigo, responda a esta mensagem.",
		[("Quick Reply", "Enviem nova ligação"), ("Quick Reply", "Quero ajuda"), ("Quick Reply", "Parar mensagens")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_como_esta_a_correr": (
		SALES, "MARKETING",
		"Olá {{1}}, passou uma semana desde que a {{2}} começou a usar a MozEconomia Cloud. Como está a correr? "
		"Responda a esta mensagem e diga-nos o que está a funcionar e onde precisa de ajuda.",
		[("Quick Reply", "Está a correr bem"), ("Quick Reply", "Preciso de ajuda"), ("Quick Reply", "Parar mensagens")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_conta_parada": (
		SALES, "MARKETING",
		"Olá {{1}}, vimos que a conta da {{2}} está parada há alguns dias. O que o impediu de continuar? "
		"Responda a esta mensagem: se for alguma dificuldade, a nossa equipa resolve consigo.",
		[("Quick Reply", "Falta de tempo"), ("Quick Reply", "Tive uma dificuldade"), ("Quick Reply", "Parar mensagens")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_activacao_3_dias": (
		SALES, "MARKETING",
		"Olá {{1}}, faltam 3 dias para o fim do período de experiência da {{2}}. Vamos marcar a instalação? A "
		"nossa equipa instala nos seus computadores, forma a sua equipa e o plano só começa a contar nesse dia.",
		[("Quick Reply", "Marcar a instalação"), ("Quick Reply", "Parar mensagens")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_activacao_hoje": (
		SALES, "UTILITY",
		"Olá {{1}}, hoje termina o período de experiência da {{2}}. A partir de amanhã a conta fica em pausa: os "
		"dados ficam guardados, mas deixa de poder emitir faturas até à activação. Para continuar, responda a esta "
		"mensagem.",
		[("Quick Reply", "Quero activar")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_conta_activada": (
		SALES, "UTILITY",
		"Olá {{1}}, a conta da {{2}} está activa. Obrigado pela confiança! A fatura do plano chega por email e "
		"pelo nosso número de pagamentos, +258 87 444 4645. Para dúvidas sobre o sistema, continue a escrever-nos aqui.",
		[],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_equipa_entrou": (
		SALES, "UTILITY",
		"Olá {{1}}, ontem instalámos a MozEconomia Cloud na {{2}}. A sua equipa já conseguiu entrar? Se houver "
		"alguma dificuldade, responda a esta mensagem.",
		[],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_conta_em_pausa": (
		SALES, "MARKETING",
		"Olá {{1}}, a conta da {{2}} está em pausa, mas nada se perdeu: tudo o que registou continua lá. "
		"Responda a esta mensagem e a nossa equipa activa a conta consigo.",
		[("Quick Reply", "Quero activar"), ("Quick Reply", "Parar mensagens")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	"mz_motivo": (
		SALES, "MARKETING",
		"Olá {{1}}, a conta da {{2}} continua guardada. Para melhorarmos, pode dizer-nos porque não continuou? "
		"Basta responder com o número: 1 Preço · 2 Falta de tempo · 3 Difícil de usar · 4 Falta uma função · "
		"5 Escolhi outro sistema · 6 Empresa parada · 7 Já não tenho interesse.",
		[("Quick Reply", "Parar mensagens")],
		["mz_wa_first_name", "mz_wa_company"], "Ana,Loja Exemplo",
	),
	# ---- 87 Pagamentos
	"mz_fatura_emitida": (
		PAYMENTS, "UTILITY",
		"Prezado(a) {{1}}, foi emitida a fatura {{2}} da MozEconomia Cloud, no valor de {{3}}, com vencimento a "
		"{{4}}. Os dados de pagamento seguem no email. Depois de pagar, envie o comprovativo para este número.",
		[],
		["mz_wa_company", "name", "mz_wa_amount", "mz_wa_due"], "Loja Exemplo,FT-2027-0001,4.499 MT,07/01/2027",
	),
	"mz_fatura_vence_hoje": (
		PAYMENTS, "UTILITY",
		"Prezado(a) {{1}}, a fatura {{2}} da MozEconomia Cloud, no valor de {{3}}, vence hoje. Se já pagou, envie "
		"o comprovativo para este número e confirmamos no próprio dia útil.",
		[],
		["mz_wa_company", "name", "mz_wa_amount"], "Loja Exemplo,FT-2027-0001,4.499 MT",
	),
	"mz_fatura_em_atraso": (
		PAYMENTS, "UTILITY",
		"Prezado(a) {{1}}, a fatura {{2}} ({{3}}) venceu a {{4}} e ainda não registámos o pagamento. Sem "
		"regularização, o acesso será suspenso a {{5}}. Os seus dados ficam sempre intactos. Se já pagou, envie o "
		"comprovativo para este número.",
		[],
		["mz_wa_company", "name", "mz_wa_amount", "mz_wa_due", "mz_wa_suspend_on"],
		"Loja Exemplo,FT-2027-0001,4.499 MT,07/01/2027,09/02/2027",
	),
	"mz_suspensao_3_dias": (
		PAYMENTS, "UTILITY",
		"Prezado(a) {{1}}, o seu acesso à MozEconomia Cloud será suspenso a {{2}} por falta de pagamento da "
		"fatura {{3}} ({{4}}). Os dados ficam intactos. Para evitar a suspensão, pague e envie o comprovativo para "
		"este número.",
		[],
		["mz_wa_company", "mz_wa_suspend_on", "name", "mz_wa_amount"],
		"Loja Exemplo,09/02/2027,FT-2027-0001,4.499 MT",
	),
	"mz_proposta_anual": (
		PAYMENTS, "MARKETING",
		"Olá {{1}}, a {{2}} completou um mês na MozEconomia Cloud. Obrigado! No plano anual poupa {{3}} por ano, e "
		"o que já pagou deste período é descontado. Responda \"Quero o anual\" e tratamos da troca.",
		[("Quick Reply", "Quero o anual"), ("Quick Reply", "Agora não"), ("Quick Reply", "Parar mensagens")],
		["mz_wa_first_name", "mz_wa_company", "mz_wa_saving"], "Ana,Loja Exemplo,23.998 MT",
	),
	"mz_renovacao_anual": (
		PAYMENTS, "UTILITY",
		"Prezado(a) {{1}}, o seu plano anual da MozEconomia Cloud renova a {{2}}. A fatura de renovação, de "
		"{{3}}, será emitida nesse dia. Para alterar o plano ou os dados de faturação, responda a esta mensagem.",
		[],
		["mz_wa_company", "mz_wa_renews_on", "mz_wa_amount"],
		"Loja Exemplo,01/02/2027,29.990 MT",
	),
}

_TRIAL = "doc.docstatus == 1 and not doc.is_signed and not doc.mz_direct and doc.mz_contact_mobile"
_ACTIVE_SITE = 'frappe.db.get_value("MZ Tenant Provisioning", {"contract": doc.name}, "status") == "Active"'
_NOT_REQUESTED = (
	'not frappe.db.exists("MZ Overdue Review", {"contract": doc.name, "review_status": "Pending Review", '
	'"origin": "Pedido do Cliente"})'
)
_NEVER_LOGGED = (
	'not frappe.db.get_value("MZ Tenant Usage Snapshot", {"contract": doc.name, "probe_ok": 1}, "last_login", '
	'order_by="snapshot_date desc")'
)
_UNPAID = "doc.subscription and not doc.is_return and doc.outstanding_amount > 0 and doc.contact_mobile"
_ANNUAL_SUB = (
	'doc.status == "Active" and frappe.db.get_value("Subscription Plan", frappe.db.get_value("Contract", '
	'{"mz_linked_subscription": doc.name}, "mz_subscription_plan"), "billing_interval") == "Year"'
)

# Scheduled / document-event sends: (name, template, doctype, event, date field, days, condition, phone field)
NOTIFICATIONS = [
	("AI SaaS WA - Patrão D+1", "mz_patrao", "Contract", "Days After", "creation", 1,
	 f"{_TRIAL} and {_ACTIVE_SITE} and frappe.db.get_value('MZ Signup', {{'contract': doc.name}}, 'trial_days') != 30",
	 "mz_contact_mobile"),
	("AI SaaS WA - Ainda não entrou D+3", "mz_ainda_nao_entrou", "Contract", "Days After", "creation", 3,
	 f"{_TRIAL} and {_ACTIVE_SITE} and {_NEVER_LOGGED}", "mz_contact_mobile"),
	("AI SaaS WA - Como está a correr D+7", "mz_como_esta_a_correr", "Contract", "Days After", "creation", 7,
	 f"{_TRIAL} and {_ACTIVE_SITE} and {_NOT_REQUESTED}", "mz_contact_mobile"),
	("AI SaaS WA - Activação 3 dias", "mz_activacao_3_dias", "Contract", "Days Before", "start_date", 3,
	 f"{_TRIAL} and {_ACTIVE_SITE} and {_NOT_REQUESTED}", "mz_contact_mobile"),
	("AI SaaS WA - Activação hoje", "mz_activacao_hoje", "Contract", "Days Before", "start_date", 0,
	 f"{_TRIAL} and {_ACTIVE_SITE} and {_NOT_REQUESTED}", "mz_contact_mobile"),
	("AI SaaS WA - Equipa entrou O1", "mz_equipa_entrou", "Contract", "Days After", "mz_billing_start", 1,
	 "doc.is_signed and not doc.mz_direct and doc.mz_contact_mobile", "mz_contact_mobile"),
	("AI SaaS WA - Proposta anual O30", "mz_proposta_anual", "Contract", "Days After", "mz_billing_start", 30,
	 'doc.is_signed and not doc.mz_direct and doc.mz_contact_mobile and frappe.db.get_value("Subscription Plan", '
	 'doc.mz_subscription_plan, "billing_interval") != "Year"', "mz_contact_mobile"),
	("AI SaaS WA - Fatura emitida", "mz_fatura_emitida", "Sales Invoice", "After Submit", None, 0, _UNPAID,
	 "contact_mobile"),
	("AI SaaS WA - Fatura vence hoje", "mz_fatura_vence_hoje", "Sales Invoice", "Days Before", "due_date", 0, _UNPAID,
	 "contact_mobile"),
	("AI SaaS WA - Fatura em atraso 7", "mz_fatura_em_atraso", "Sales Invoice", "Days After", "due_date", 7, _UNPAID,
	 "contact_mobile"),
	("AI SaaS WA - Suspensão 3 dias", "mz_suspensao_3_dias", "Sales Invoice", "Days After", "due_date", 30, _UNPAID,
	 "contact_mobile"),
]
# Subscription has no phone field: renewal notices are sent by code (send_renewal_notices).
# Opportunity-based ones (expired D+1 / D+7) are sent by code too (send_winback), because
# the phone lives on the Contract.

# Moments that are events in our code → template key.
EVENT_TEMPLATES = {
	"account_ready": "mz_conta_pronta",
	"activated": "mz_conta_activada",
	"at_risk": "mz_conta_parada",
	"expired_d1": "mz_conta_em_pausa",
	"expired_d7": "mz_motivo",
	"renewal": "mz_renovacao_anual",
}

STOP_WORDS = ("parar mensagens", "parar", "stop")
ANNUAL_WORDS = ("quero o anual", "plano anual", "passar a anual", "passar ao anual")
ACTIVATION_WORDS = ("activar a conta", "ativar a conta", "quero activar", "quero ativar", "marcar a instalação")
LOST_REASONS = {
	"1": "Preço",
	"2": "Falta de tempo",
	"3": "Difícil de usar",
	"4": "Falta uma função",
	"5": "Escolhi outro sistema",
	"6": "Empresa parada",
	"7": "Já não tenho interesse",
}
RECOVERABLE = ("1", "2", "3", "4")


# ---------------------------------------------------------------------------
# accounts
# ---------------------------------------------------------------------------


def _digits(v) -> str:
	return re.sub(r"\D", "", v or "")


def account_for(kind: str) -> str | None:
	"""The WhatsApp Account record of our 84 or 87 number (matched by the number in its name)."""
	number = _digits(SALES_WHATSAPP if kind == SALES else PAYMENTS_WHATSAPP)[3:]  # drop 258
	for name in frappe.get_all("WhatsApp Account", filters={"status": "Active"}, pluck="name"):
		if number in _digits(name):
			return name
	return None


def kind_of_account(account: str | None) -> str:
	return PAYMENTS if account and _digits(PAYMENTS_WHATSAPP)[3:] in _digits(account) else SALES


# ---------------------------------------------------------------------------
# 1. setup (per site, on purpose)
# ---------------------------------------------------------------------------


def setup(submit=0):
	"""Create the templates (submitting them to Meta) and the WhatsApp Notifications.
	Idempotent: existing records are left alone. submit=0 only reports."""
	submit = cint(submit)
	report = []
	if submit and not frappe.db.exists("Language", LANGUAGE):
		frappe.get_doc({"doctype": "Language", "language_code": LANGUAGE, "language_name": "Português (Portugal)",
		                "enabled": 1}).insert(ignore_permissions=True)
	from ai_saas.saas.settings import get_settings

	play = get_settings().patrao_play_url  # falls back to the published Play Store link
	for key, (kind, category, body, buttons, _params, sample) in TEMPLATES.items():
		account = account_for(kind)
		if frappe.db.exists("WhatsApp Templates", {"template_name": key}):
			report.append(f"exists   {key}")
			continue
		if not account:
			report.append(f"NO ACCOUNT for {kind}: {key}")
			continue
		report.append(f"{'create' if submit else 'would create'} {key} ({category}, {account})")
		if not submit:
			continue
		rows = []
		for btype, label in buttons:
			row = {"button_type": btype, "button_label": label}
			if btype == "Visit Website":
				row.update({"url_type": "Static", "website_url": play})
			rows.append(row)
		# One template at a time, committed as soon as Meta accepts it: a rejection is reported
		# and the rest go on; an accepted one is never left only on Meta's side.
		try:
			doc = frappe.get_doc({
				"doctype": "WhatsApp Templates",
				"template_name": key,
				"template": body,
				"category": category,
				"language": LANGUAGE,
				"whatsapp_account": account,
				"sample_values": sample,
				"buttons": rows,
			}).insert(ignore_permissions=True)
			frappe.db.commit()
			report[-1] += f" -> {doc.status or 'submitted'}"
		except Exception as e:
			frappe.db.rollback()
			report[-1] += f" -> REJECTED: {str(e)[:300]}"
	for name, template, doctype, event, date_field, days, condition, phone_field in NOTIFICATIONS:
		if frappe.db.exists("WhatsApp Notification", {"notification_name": name}):
			report.append(f"exists   {name}")
			continue
		tpl = frappe.db.get_value("WhatsApp Templates", {"template_name": template}, "name")
		report.append(f"{'create' if submit and tpl else 'would create'} {name}")
		if not (submit and tpl):
			continue
		kind = TEMPLATES[template][0]
		notification = frappe.get_doc({
			"doctype": "WhatsApp Notification",
			"notification_name": name,
			"notification_type": "DocType Event",
			"reference_doctype": doctype,
			"doctype_event": event,
			"date_changed": date_field,
			"days_in_advance": days,
			"template": tpl,
			"condition": condition,
			"field_name": phone_field,
			"whatsapp_account": account_for(kind),
			"fields": [{"field_name": p} for p in TEMPLATES[template][4]],
		})
		notification.insert(ignore_permissions=True)
		frappe.db.commit()
	print("\n".join(report))
	return report


# ---------------------------------------------------------------------------
# 2. sends from our code
# ---------------------------------------------------------------------------


def send(key: str, doc, phone: str | None = None) -> bool:
	"""Send the template behind an event (EVENT_TEMPLATES key, or a template name) for `doc`.
	Silent — returns False — until the template exists and Meta approved it, or when there is
	no phone. Never raises: a WhatsApp problem must not undo the act that triggered it."""
	template = EVENT_TEMPLATES.get(key, key)
	if frappe.local.conf.get("mz_whatsapp_sends_off"):
		return False  # dev/test sites: real customer numbers in the data, never send from here
	try:
		if not frappe.db.exists("DocType", "WhatsApp Templates"):
			return False
		tpl = frappe.db.get_value("WhatsApp Templates", {"template_name": template}, ["name", "status"], as_dict=True)
		if not tpl or (tpl.status or "").upper() != "APPROVED":
			return False
		kind, _category, _body, _buttons, params, _sample = TEMPLATES[template]
		phone = phone or _phone_of(doc)
		if not phone:
			return False
		notification = frappe.get_doc({
			"doctype": "WhatsApp Notification",
			"notification_name": f"AI SaaS WA - {template}",
			"notification_type": "DocType Event",
			"reference_doctype": doc.doctype,
			"doctype_event": "After Save",
			"template": tpl.name,
			"whatsapp_account": account_for(kind),
			"fields": [{"field_name": p} for p in params],
		})
		notification.send_template_message(doc, phone_no=phone, ignore_condition=True)
		return True
	except Exception:
		frappe.log_error(title=f"AI SaaS: WhatsApp {template} for {getattr(doc, 'name', '')} not sent")
		return False


def _phone_of(doc) -> str:
	if doc.doctype == "Contract":
		return doc.get("mz_contact_mobile") or frappe.db.get_value("Customer", doc.party_name, "mobile_no") or ""
	if doc.doctype == "Sales Invoice":
		return doc.get("contact_mobile") or ""
	if doc.doctype == "Subscription":
		contract = frappe.db.get_value("Contract", {"mz_linked_subscription": doc.name}, "mz_contact_mobile")
		return contract or frappe.db.get_value("Customer", doc.party, "mobile_no") or ""
	return ""


def send_for_contract(key: str, contract_name: str) -> bool:
	if not contract_name:
		return False
	return send(key, frappe.get_doc("Contract", contract_name))


def send_daily():
	"""Scheduler (daily): the WhatsApp moments that hang off an Opportunity stage or a
	Subscription date — frappe_whatsapp can only read a phone field on the document itself.
	site_config `mz_whatsapp_sends_off: 1` silences every send from code (dev sites)."""
	if frappe.local.conf.get("mz_whatsapp_sends_off"):
		return
	from frappe.utils import add_days, getdate, nowdate

	from ai_saas.saas.crm import STAGE_TRIAL_EXPIRED, find_contract

	today = getdate(nowdate())
	for days, key in ((1, "expired_d1"), (7, "expired_d7")):
		day = add_days(today, -days)
		for opp in frappe.get_all(
			"Opportunity",
			filters={"sales_stage": STAGE_TRIAL_EXPIRED, "status": ["not in", ["Lost", "Closed"]],
			         "mz_stage_since": ["between", [f"{day} 00:00:00", f"{day} 23:59:59"]]},
			fields=["name", "opportunity_from", "party_name", "mz_signup"],
		):
			send_for_contract(key, find_contract(opp))
	# Annual renewal heads-up, 30 and 7 days before the next period starts.
	for days in (30, 7):
		for sub in frappe.get_all(
			"Subscription", filters={"status": "Active", "current_invoice_start": add_days(today, days)}, pluck="name"
		):
			doc = frappe.get_doc("Subscription", sub)
			plan = frappe.db.get_value("Contract", {"mz_linked_subscription": sub}, "mz_subscription_plan")
			if plan and frappe.db.get_value("Subscription Plan", plan, "billing_interval") == "Year":
				send("renewal", doc)


# ---------------------------------------------------------------------------
# 3. incoming
# ---------------------------------------------------------------------------


def on_incoming(doc, method=None):
	"""WhatsApp Message after_insert (doc_events). Incoming only; never raises."""
	if doc.get("type") != "Incoming":
		return
	try:
		_handle_incoming(doc)
	except Exception:
		frappe.log_error(title=f"AI SaaS: incoming WhatsApp {doc.name}")


def _handle_incoming(msg):
	from ai_saas.saas import crm

	text = (msg.get("message") or "").strip()
	low = text.lower()
	kind = kind_of_account(msg.get("whatsapp_account"))
	contract = _contract_from_text(low) or _contract_from_phone(msg.get("from"))
	opportunity = crm.find_opportunity(contract) if contract else None
	if opportunity and frappe.db.exists("Opportunity", opportunity):
		frappe.db.set_value("WhatsApp Message", msg.name,
		                    {"reference_doctype": "Opportunity", "reference_name": opportunity}, update_modified=False)

	if low in STOP_WORDS:
		if opportunity:
			crm.report(opportunity, crm.STAGE_UNSUBSCRIBED)
		return
	if contract and kind == SALES and any(w in low for w in ACTIVATION_WORDS):
		from ai_saas.saas.activation import request_activation

		if request_activation(contract, f"WhatsApp {SALES_WHATSAPP}", text[:200]):
			return
	if opportunity and low.rstrip(".") in LOST_REASONS:
		if _stage_of(opportunity) in (crm.STAGE_TRIAL_EXPIRED, crm.STAGE_CLOSED):
			_record_lost_reason(opportunity, low.rstrip("."))
			return
	if not opportunity:
		_todo_unmatched(msg, kind, text)
		return
	if kind == PAYMENTS and any(w in low for w in ANNUAL_WORDS):
		marker = "Quer passar ao plano anual:"
	elif kind == PAYMENTS:
		marker = "Respondeu no WhatsApp (pagamentos):"
	else:
		marker = "Respondeu no WhatsApp:"
	crm.create_sales_todo(opportunity, f"{msg.get('from')}: {text[:300]}", marker)


def _stage_of(opportunity: str) -> str | None:
	return frappe.db.get_value("Opportunity", opportunity, "sales_stage")


def _contract_from_text(low: str) -> str | None:
	"""The prefilled texts carry the instance: "…activar a conta <instância>…"."""
	m = re.search(r"a(?:c)?tivar a conta ([a-z0-9][a-z0-9-]{1,40})", low)
	if not m:
		return None
	return frappe.db.get_value("Contract", {"mz_tenant": m.group(1), "docstatus": 1}, "name", order_by="creation desc")


def _contract_from_phone(phone: str | None) -> str | None:
	"""The newest submitted contract whose contact mobile is this number, in any spelling."""
	local = _digits(phone)[-9:]
	if len(local) != 9:
		return None
	rows = frappe.db.sql(
		"""select name from `tabContract` where docstatus = 1 and party_type = 'Customer'
		   and replace(replace(replace(ifnull(mz_contact_mobile, ''), ' ', ''), '+', ''), '-', '') like %s
		   order by creation desc limit 1""",
		(f"%{local}",),
	)
	return rows[0][0] if rows else None


def _record_lost_reason(opportunity: str, number: str):
	from ai_saas.saas import crm

	reason = LOST_REASONS[number]
	if not frappe.db.exists("Opportunity Lost Reason", reason):
		frappe.get_doc({"doctype": "Opportunity Lost Reason", "lost_reason": reason}).insert(ignore_permissions=True)
	opp = frappe.get_doc("Opportunity", opportunity)
	if not any(r.lost_reason == reason for r in opp.get("lost_reasons") or []):
		opp.append("lost_reasons", {"lost_reason": reason})
		opp.flags.ignore_permissions = True
		opp.flags.ignore_mandatory = True
		opp.save()
	opp.add_comment("Comment", f"Motivo indicado no WhatsApp: {number} — {reason}")
	if number in RECOVERABLE:
		crm.create_sales_todo(opportunity, f"Não activou por «{reason}». Recuperável: falar com o cliente.",
		                      "Motivo recuperável:")


def _todo_unmatched(msg, kind, text):
	"""A number we do not know: the default sales user (84) or the ops list (87) sees it."""
	from ai_saas.saas.alerts import notify_ops
	from ai_saas.saas.settings import get_settings

	if kind == PAYMENTS:
		return  # 87 is answered by hand in the WhatsApp Business app
	user = get_settings().default_sales_user
	if not user:
		notify_ops(f"WhatsApp de número desconhecido: {msg.get('from')}", f"<p>{frappe.utils.escape_html(text[:500])}</p>")
		return
	frappe.get_doc({
		"doctype": "ToDo", "status": "Open", "priority": "Medium", "allocated_to": user,
		"reference_type": "WhatsApp Message", "reference_name": msg.name,
		"description": f"WhatsApp de {msg.get('from')} (sem conta): {text[:300]}",
	}).insert(ignore_permissions=True)
