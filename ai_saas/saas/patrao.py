# Copyright (c) 2026, MozEconomia, SA
"""App Patrão, do lado do controlo: a porta de entrada, a entrega dos
códigos, a lista de telemóveis e a subscrição de cada site.

O modelo é o do Curati, com o controlo no papel do Hub e cada instância no papel
de uma farmácia:

- quem já sabe o endereço entra na sua instância, que cria e confere o código; o controlo só o
  entrega, por WhatsApp ou SMS (como o Hub, que tem as contas de envio);
- quem ainda não o sabe confirma aqui o número; o controlo diz onde está a pessoa e assina,
  com a chave de cada site, uma prova do que confirmou: este número e, se foi preciso, este
  email (mz_connect.gateway). É o site que decide quem é a pessoa e lhe abre a sessão;
- a lista (MZ App Login) é a cópia dos telemóveis e emails dos utilizadores de cada
  site, que cada um envia sempre que muda (como sync_practitioner).

Um site tem Patrão se tiver o mz_connect: está no bench e tem a sua chave
(`mz_app_secret`) no seu site_config. É aí que o controlo a lê, sem guardar cópia. O
provisionamento só diz a subscrição de cada site; um site sem ele (o da MozEconomia, por
exemplo) funciona da mesma forma, sem prazos nem avisos de pagamento.
"""

import hashlib
import json
import os
import re
import time

import frappe
from frappe import _
from frappe.utils import cint, get_sites, now_datetime

from ai_saas.saas.provisioning import ProvisioningError, get_bench_cmd, run_cmd_capture
from mz_connect import codes
from mz_connect.errors import throw_coded
from mz_connect.gateway import sign_entry
from mz_connect.line import SigningError, sign, verify
from mz_connect.phone import is_mz_mobile, normalize_phone

# Cada código custa uma mensagem. Os pedidos já vêm limitados por IP e por destino
# (mz_connect.codes); aqui, o que só o controlo vê: um número com códigos de vários sites, um
# site a pedir de mais, e o total, que trava o custo venham os pedidos de onde vierem. O total
# muda-se com `mz_app_codes_per_day` no site_config.
PHONE_LIMIT_PER_DAY = 10
SITE_LIMIT_PER_DAY = 200
CODES_PER_DAY = 1000

# Depois do código certo, a prova do telemóvel (como o Hub do Curati, que cria a conta
# no verify_otp): serve para confirmar o email e para o registo. 30 minutos dão
# para preencher os passos do registo.
PHONE_PROOF_TTL_SECONDS = 1800
# Dias de experiência para os registos da app (no web continuam os do MZ SaaS Settings).
APP_TRIAL_DAYS = 30
LINK_TIMEOUT = 60

# Com subscrição, a app só abre estas: as outras ainda estão a ser criadas, ou já foram
# arquivadas. Suspensa aparece, para a app mostrar "Conta suspensa".
OPEN_STATUSES = ("Active", "Suspended")


# ---------------------------------------------------------------------------
# Códigos
# ---------------------------------------------------------------------------


def allow_message(phone: str, site: str | None = None) -> None:
	"""Conta mais uma mensagem, ou recusa com `code_rate_limited`."""
	codes.limit(f"mensagens:{phone}", PHONE_LIMIT_PER_DAY, codes.DAY)
	if site:
		codes.limit(f"site:{site}", SITE_LIMIT_PER_DAY, codes.DAY)
	total = cint(frappe.local.conf.get("mz_app_codes_per_day")) or CODES_PER_DAY
	try:
		codes.limit("total", total, codes.DAY)
	except frappe.RateLimitExceededError:
		_alert_daily_total(total)
		raise


def _alert_daily_total(total: int) -> None:
	cache = frappe.cache()
	if not cache.set(cache.make_key("mz_app_codes_total_alert"), 1, ex=codes.DAY, nx=True):
		return
	from ai_saas.saas.alerts import notify_ops

	notify_ops(
		f"Patrão: limite de {total} códigos por dia atingido",
		"<p>Até amanhã, a app não envia mais códigos. Quem já tem sessão não é afetado.</p>"
		"<p>Se for uso normal, suba <code>mz_app_codes_per_day</code> no site_config do controlo. Se não, "
		"alguém está a pedir códigos em massa.</p>",
	)
	frappe.db.commit()  # o pedido vai ser recusado, e o aviso tem de ficar


def number_of_site(site: str, phone: str) -> bool:
	"""O número está na lista deste site? Um site só manda códigos à sua gente."""
	return bool(phone) and bool(frappe.db.exists("MZ App Login", {"site": site, "phone": phone}))


def code_message(code: str, purpose: str = codes.LOGIN, new: bool = False) -> str:
	if purpose == codes.DELETE:
		return f"Patrão: o código para eliminar a sua conta é {code}. Se não pediu, ignore esta mensagem."
	if new:
		return f"Patrão: o seu código para criar a conta é {code}. Não o partilhe com ninguém."
	return f"Patrão: o seu código de entrada é {code}. Não o partilhe com ninguém."


def send_code(
	phone: str, code: str, purpose: str = codes.LOGIN, sms_only: bool = False, new: bool = False
) -> str:
	"""WhatsApp primeiro (modelo de autenticação da Meta, ai_saas.saas.whatsapp_code)
	e SMS como alternativa, pelo SMS Settings do Frappe neste site. `sms_only`: a
	pessoa pediu SMS ("Receber o código por SMS"). Devolve o canal."""
	from ai_saas.saas.whatsapp_code import send_whatsapp_code

	if not sms_only and send_whatsapp_code(phone, code):
		return "whatsapp"
	message = code_message(code, purpose, new)
	try:
		from frappe.core.doctype.sms_settings.sms_settings import send_sms

		if not frappe.db.get_single_value("SMS Settings", "sms_gateway_url"):
			raise ValueError("SMS Settings sem gateway")
		send_sms([phone], message)
		return "sms"
	except Exception as exc:
		if frappe.conf.get("developer_mode"):
			# Só em desenvolvimento, para testar sem gateway. Nunca em produção.
			frappe.logger("ai_saas.patrao").info(f"[dev] código para {phone}: {code}")
			return "dev"
		# O erro do gateway pode trazer o endereço do pedido, com a mensagem. E sem 5xx: o Frappe
		# guardava as variáveis do pedido no Error Log, e o código com elas.
		frappe.log_error(
			title="Patrão: envio do código falhou",
			message=f"{phone[:6]}…: {str(exc).replace(code, '******')}",
		)
		throw_coded(
			"code_send_failed",
			_("Não foi possível enviar o código. Tente outra vez daqui a pouco."),
		)


# ---------------------------------------------------------------------------
# Instâncias e bilhetes
# ---------------------------------------------------------------------------


def _own_config(site: str) -> dict:
	"""O site_config só deste site, sem o common_site_config: a chave é de cada um."""
	path = os.path.join(frappe.local.sites_path, site, "site_config.json")
	try:
		return frappe.get_file_json(path) or {}
	except (OSError, ValueError):
		return {}


def linked_site(site: str | None):
	"""O site, se tem Patrão: está neste bench e tem a sua chave. Senão None.
	O nome vem de fora: só depois de estar na lista do bench chega ao disco."""
	if not site or site not in get_sites(frappe.local.sites_path):
		return None
	conf = _own_config(site)
	secret = conf.get("mz_app_secret")
	if not secret:
		return None
	url = (conf.get("host_name") or site).rstrip("/")
	return frappe._dict(name=site, secret=secret, url=url if "://" in url else f"https://{url}")


def subscription_for(site: str):
	"""A subscrição do site (o seu provisionamento), se houver uma."""
	return frappe.db.get_value(
		"MZ Tenant Provisioning",
		{"site_name": site},
		["name", "site_name", "customer_name", "status", "contract", "contact_email"],
		as_dict=True,
	)


def _accounts(filters: dict, or_filters: list | None = None) -> list[dict]:
	"""Os sites da lista que a app pode abrir. Quem é a pessoa em cada um, decide-o o site."""
	out = {}
	for row in frappe.get_all(
		"MZ App Login",
		filters=filters,
		or_filters=or_filters,
		fields=["site", "company"],
		order_by="creation asc",
	):
		site = row.site not in out and linked_site(row.site)
		sub = site and subscription_for(row.site)
		if not site or (sub and sub.status not in OPEN_STATUSES):
			continue
		out[row.site] = {
			"site": site,
			"company": row.company or (sub and sub.customer_name) or row.site,
			"suspended": bool(sub and sub.status == "Suspended"),
		}
	return list(out.values())


def accounts_for_phone(phone: str) -> list[dict]:
	return _accounts({"phone": phone})


def accounts_for_email(email: str) -> list[dict]:
	return _accounts({"email": email})


def accounts_for_person(phone: str, email: str) -> list[dict]:
	"""As empresas em que o número e o email são do mesmo utilizador, ou em que o utilizador desse
	email ainda não tem telemóvel (o site põe-lhe este)."""
	return _accounts({"email": email}, [["phone", "=", phone], ["phone", "is", "not set"]])


def companies_for_app(accounts: list[dict], proof) -> list[dict]:
	"""As empresas para a app: o endereço e a prova de entrada em cada uma. Uma suspensa vem sem
	prova e com `suspended`. `proof`: o que está confirmado (verify_phone_proof)."""
	return [
		{
			"site": account["site"].name,
			"url": account["site"].url,
			"name": account["company"],
			"suspended": account["suspended"],
			"proof": None
			if account["suspended"]
			else sign_entry(
				account["site"].name, account["site"].secret, proof.phone, proof.challenge, proof.email
			),
		}
		for account in accounts
	]


# ---------------------------------------------------------------------------
# Diretório
# ---------------------------------------------------------------------------


def normalize_email(email: str | None) -> str:
	email = (email or "").strip().lower()
	return email if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) else ""


def replace_directory(site: str, rows: list) -> int:
	"""Substitui as linhas desta instância pela lista que ela mandou. Quem não tem telemóvel
	fica com o email, para o poder ligar (ver "Confirmar o email")."""
	clean = {}
	for row in rows or []:
		row = row or {}
		phone = normalize_phone(row.get("phone"))
		phone = phone if is_mz_mobile(phone) else None
		email = normalize_email(row.get("email")) or None
		if phone or email:
			clean[(phone, email)] = (row.get("company") or "")[:140] or None
	frappe.db.delete("MZ App Login", {"site": site})
	now = now_datetime()
	for (phone, email), company in clean.items():
		frappe.get_doc(
			{
				"doctype": "MZ App Login",
				"phone": phone,
				"email": email,
				"company": company,
				"site": site,
				"synced_on": now,
			}
		).insert(ignore_permissions=True)
	return len(clean)


def _site_rows(site: str) -> list:
	"""A lista que o próprio site dá, lida com `bench execute`: funciona com o agendador do
	site desligado (planos que não são Premium) e sem lhe abrir endereços ao controlo."""
	cmd = [get_bench_cmd(), "--site", site, "execute", "mz_connect.directory.rows"]
	# O registo do comando vai para aqui e perde-se: leva telemóveis e emails.
	scratch = frappe._dict(log="")
	raw = run_cmd_capture(cmd, step="patrao-lista", prov=scratch, timeout=LINK_TIMEOUT).strip()
	return json.loads(raw.splitlines()[-1]) if raw else []


def read_directory(site: str) -> int:
	"""Lê a lista do site e põe-na aqui, no lugar da que havia."""
	if not linked_site(site):
		raise ProvisioningError("o site não tem o mz_connect")
	count = replace_directory(site, _site_rows(site))
	frappe.db.commit()
	return count


def reconcile_directories() -> dict:
	"""Todos os dias: relê a lista de cada site ligado, para corrigir um envio que se perdeu,
	e tira as dos sites que deixaram de ter Patrão. Um site que não responda fica como estava."""
	done, failed = 0, []
	linked = [site for site in get_sites(frappe.local.sites_path) if linked_site(site)]
	for site in linked:
		try:
			read_directory(site)
			done += 1
		except Exception as exc:
			frappe.db.rollback()
			failed.append(f"{site}: {exc}"[:300])
	frappe.db.delete("MZ App Login", {"site": ("not in", linked or [""])})
	frappe.db.commit()
	if failed:
		frappe.log_error(title="Patrão: lista de utilizadores por ler", message="\n".join(failed))
	return {"done": done, "failed": failed}


# ---------------------------------------------------------------------------
# Apagar conta
# ---------------------------------------------------------------------------
# A Apple exige que quem cria a conta na app a possa apagar na app. Reaproveita o
# ciclo de vida que já existe: o dono apaga a conta inteira (suspensão agora, sem
# o email de dívida; arquivo pela regra diária depois do prazo de carência, com o
# backup completo, que guarda os documentos fiscais pelo prazo legal). Um membro
# da equipa só deixa de ter acesso: a instância desativa o seu utilizador.


def is_owner(sub, user: str) -> bool:
	"""O dono é o utilizador do contacto do contrato, o que o registo criou. Sem subscrição
	não há conta para gerir, por isso ninguém é o dono."""
	owner = sub and sub.contact_email
	return bool(owner) and owner.strip().lower() == (user or "").strip().lower()


def delete_account_on_request(sub, user: str) -> None:
	"""O dono pediu, na app e com código, para apagar a conta."""
	from ai_saas.saas.alerts import notify_ops
	from ai_saas.saas.tenant_lifecycle import suspend

	reason = f"Eliminação da conta pedida na app Patrão por {user}"
	if sub.status == "Active":
		suspend(sub.contract, reason=reason, cause="manual", notify=False)
	customer = frappe.db.get_value("Contract", sub.contract, "party_name")
	review = frappe.get_doc(
		{
			"doctype": "MZ Overdue Review",
			"customer": customer,
			"contract": sub.contract,
			"origin": "Pedido do Cliente",
			"review_status": "Pending Review",
			"notes": f"{reason}, confirmada com código. Conta suspensa; é arquivada pela regra diária "
			"depois do prazo de carência. Para desfazer, reative por este registo.",
		}
	).insert(ignore_permissions=True)
	notify_ops(
		f"Patrão: {sub.customer_name} pediu para apagar a conta",
		f"<p>{frappe.utils.escape_html(reason)} ({sub.site_name}). A conta foi suspensa e é arquivada "
		f"depois do prazo de carência.</p><p>Revisão: {review.name}</p>",
		reference_doctype="MZ Overdue Review",
		reference_name=review.name,
	)


# ---------------------------------------------------------------------------
# Estado da conta
# ---------------------------------------------------------------------------
# Calculado sempre a partir do que já existe, nunca guardado: o contrato (assinado
# ou não, start_date = fim da experiência, venda directa), as faturas da
# subscrição (Contract.mz_linked_subscription) e o estado do site. Os prazos são
# os do MZ SaaS Settings: overdue_followup_days (7) para "em pausa" e
# overdue_days_to_suspend (33) para a suspensão.

PLAN_SUFFIX = " - MozEconomia Cloud"


def _plan_label(plan: str | None) -> str | None:
	"""Só o nome do plano ("Premium Mensal"), sem preço: a app não mostra preços."""
	if not plan:
		return None
	name = frappe.db.get_value("Subscription Plan", plan, "plan_name") or plan
	return name.removesuffix(PLAN_SUFFIX).strip()


def derive_state(
	*,
	site_status: str,
	signed: bool,
	direct: bool,
	trial_ends_on,
	oldest_overdue_due,
	suspended_on,
	today,
	pause_days: int,
	suspend_days: int,
) -> dict:
	"""O estado da conta para a app, a partir dos factos. Sem base de dados, para ser testado.

	- suspensa: o site está suspenso;
	- experiencia: contrato por assinar (excepto venda directa), até start_date;
	- em-pausa: fatura da subscrição vencida há `pause_days` dias ou mais;
	- em-atraso: vencida há menos;
	- ativa: o resto.
	"""
	from frappe.utils import add_days, getdate

	today = getdate(today)
	if site_status == "Suspended":
		return {"state": "suspensa", "since": getdate(suspended_on) if suspended_on else None}
	if not signed and not direct:
		ends = getdate(trial_ends_on) if trial_ends_on else None
		return {
			"state": "experiencia",
			"trial_ends_on": ends,
			"days_left": max((ends - today).days, 0) if ends else None,
		}
	if oldest_overdue_due:
		due = getdate(oldest_overdue_due)
		late = (today - due).days
		if late > 0:
			return {
				"state": "em-pausa" if late >= pause_days else "em-atraso",
				"overdue_since": due,
				"paused_on": add_days(due, pause_days),
				"suspends_on": add_days(due, suspend_days),
			}
	return {"state": "ativa"}


def account_state(sub) -> dict:
	"""O estado da conta desta subscrição, mais o plano e as faturas e recibos da
	subscrição (datas e estado, sem valores nem referências de pagamento)."""
	from frappe.utils import nowdate

	if not sub:
		return {"state": "ativa", "plan": None, "invoices": [], "receipts": []}

	from ai_saas.saas.settings import get_settings

	settings = get_settings()
	contract = (
		frappe.db.get_value(
			"Contract",
			sub.contract,
			["is_signed", "start_date", "mz_direct", "mz_subscription_plan", "mz_linked_subscription"],
			as_dict=True,
		)
		or frappe._dict()
	)
	billing = contract.mz_linked_subscription
	invoices = (
		frappe.get_all(
			"Sales Invoice",
			filters={"subscription": billing, "docstatus": 1},
			fields=["name", "posting_date", "due_date", "outstanding_amount", "status"],
			order_by="posting_date desc",
			limit=24,
		)
		if billing
		else []
	)
	open_dues = [inv.due_date for inv in invoices if inv.outstanding_amount > 0 and inv.due_date]
	state = derive_state(
		site_status=sub.status,
		signed=bool(contract.is_signed),
		direct=bool(contract.mz_direct),
		trial_ends_on=contract.start_date,
		oldest_overdue_due=min(open_dues) if open_dues else None,
		suspended_on=frappe.db.get_value("MZ Tenant Provisioning", sub.name, "suspended_on"),
		today=nowdate(),
		pause_days=settings.overdue_followup_days,
		suspend_days=settings.overdue_days_to_suspend,
	)

	receipts = []
	if invoices:
		receipts = frappe.db.sql(
			"""
			SELECT DISTINCT pe.name, pe.posting_date
			FROM `tabPayment Entry` pe
			JOIN `tabPayment Entry Reference` ref ON ref.parent = pe.name
			WHERE pe.docstatus = 1 AND ref.reference_doctype = 'Sales Invoice' AND ref.reference_name IN %(names)s
			ORDER BY pe.posting_date DESC
			""",
			{"names": tuple(inv.name for inv in invoices)},
			as_dict=True,
		)
	return {
		**state,
		"plan": _plan_label(contract.mz_subscription_plan),
		"invoices": [
			{
				"name": inv.name,
				"date": inv.posting_date,
				"due_date": inv.due_date,
				"paid": inv.outstanding_amount <= 0,
			}
			for inv in invoices
		],
		"receipts": [{"name": r.name, "date": r.posting_date} for r in receipts],
	}


# ---------------------------------------------------------------------------
# Confirmar o email
# ---------------------------------------------------------------------------
# O segundo passo, sempre: o número sozinho não mostra empresas, porque um SIM pode ser roubado ou
# passar para outra pessoa. Com os dois do mesmo utilizador, entra; se nenhum tem empresa, segue
# para o registo, já com os dois confirmados.


def send_email_code(email: str, code: str) -> None:
	"""O código vai por email, numa tarefa de fundo, para a app não esperar pelo servidor de email."""
	frappe.enqueue(_send_email_code, queue="short", email=email, sealed=codes.seal(code))


def _send_email_code(email: str, sealed: str) -> None:
	code = codes.unseal(sealed)
	try:
		frappe.sendmail(
			recipients=[email],
			subject=_("Patrão: código para confirmar o seu email"),
			message=(
				f"<p>O seu código é <strong style='font-size:20px;letter-spacing:2px'>{code}</strong>.</p>"
				"<p>Serve para confirmar o seu email na app Patrão. "
				f"Vale {codes.CODE_TTL_SECONDS // 60} minutos. Não o partilhe com ninguém.</p>"
				"<p>Se não pediu este código, ignore este email: sem ele ninguém entra na sua conta.</p>"
			),
			now=True,
		)
	except Exception as exc:
		if frappe.conf.get("developer_mode"):
			# Só em desenvolvimento, para testar sem servidor de email. Nunca em produção.
			frappe.logger("ai_saas.patrao").info(f"[dev] código para {email}: {code}")
		# Não segue para o Frappe: ele guardava as variáveis desta função, e o código com elas.
		frappe.log_error(
			title="Patrão: envio do código por email falhou",
			message=f"{type(exc).__name__}: {str(exc).replace(code, '******')}",
		)


def _link_secret() -> str:
	"""Chave só do controlo, para o token entre os dois códigos."""
	from frappe.utils.password import get_encryption_key

	return hashlib.sha256(f"mz-link:{get_encryption_key()}".encode()).hexdigest()


def sign_phone_proof(phone: str, challenge: str, email: str | None = None) -> str:
	"""Prova de que quem tem a app recebeu o código neste telemóvel (e neste email). Leva a
	impressão do segredo da app, para as provas de entrada que saírem daqui só servirem a ela."""
	return sign(
		{
			"phone": phone,
			"email": email,
			"challenge": challenge,
			"for": "phone",
			"expires_at": int(time.time()) + PHONE_PROOF_TTL_SECONDS,
		},
		_link_secret(),
	)


def verify_phone_proof(proof: str, with_email: bool = False):
	"""O que está confirmado: {phone, challenge, email}. `with_email`: exige também o email."""
	try:
		payload = verify(proof, _link_secret())
	except SigningError:
		payload = {}
	if payload.get("for") != "phone" or (with_email and not payload.get("email")):
		throw_coded(
			"phone_proof_expired", _("Confirme outra vez o seu número."), exc=frappe.AuthenticationError
		)
	return frappe._dict(phone=payload["phone"], challenge=payload["challenge"], email=payload.get("email"))


def default_plan() -> str | None:
	"""O plano dos registos da app: o primeiro do auto-serviço, como na página /registo.
	A app não mostra planos; o plano escolhe-se na ativação, com a equipa."""
	from ai_saas.saas.activation import cloud_plans

	plans = cloud_plans()
	return plans[0].name if plans else None


# ---------------------------------------------------------------------------
# Contabilidade e gestão (regras de negócio › "Contabilidade e gestão", tarefa 9): o pedido
# da app torna-se uma Oportunidade no CRM da MOZ ECONOMIA, do cliente da conta, e a equipa
# é avisada por email e WhatsApp. Fora das fases "Cloud - …", para nenhum email automático disparar.
# ---------------------------------------------------------------------------

ACCOUNTANT_SERVICES = (
	"Contabilidade e Fiscalidade",
	"BPO Financeiro",
	"Gestão e Consultoria Empresarial",
	# Os nomes das apps por atualizar.
	"Contabilidade",
	"Fiscalidade",
	"Folha salarial",
	"Gestão",
)


def _customer_of(sub) -> str | None:
	"""O cliente (Customer) do contrato desta subscrição."""
	party_type, party = frappe.db.get_value("Contract", sub.contract, ["party_type", "party_name"]) or (
		None,
		None,
	)
	return party if party_type == "Customer" and party else None


def accountant_request(
	site: str, sub, user: str, service: str, company: str, contact: str, message: str = ""
) -> str | None:
	"""Avisa a equipa e cria a Oportunidade, do cliente da subscrição. Um site sem subscrição não
	é cliente no CRM: a equipa recebe só o aviso (None)."""
	from frappe.utils import escape_html, get_url_to_form, nowdate

	from ai_saas.saas.alerts import notify_ops
	from ai_saas.saas.contract_lifecycle import _get_company

	lines = [
		f"Serviço: {service}",
		f"Empresa: {company}",
		f"Contacto: {contact}",
		f"Pedido por: {user} ({site})",
	]
	if message:
		lines.append(f"Mensagem: {message}")
	subject = f"Pedido de serviços: {company} ({service})"
	body = (
		"<p>Um cliente pediu serviços na app Patrão. Responda com uma cotação.</p><p>"
		+ "<br>".join(escape_html(line) for line in lines)
		+ "</p>"
	)
	# Só depois de o pedido ficar gravado, e à parte: a Meta em baixo não o trava.
	frappe.enqueue(
		"ai_saas.saas.notices.tell_team",
		queue="short",
		enqueue_after_commit=True,
		service=service,
		company=company,
		contact=contact,
	)
	customer = sub and _customer_of(sub)
	if not customer:
		notify_ops(subject, body)
		return None
	opp = frappe.get_doc(
		{
			"doctype": "Opportunity",
			"opportunity_from": "Customer",
			"party_name": customer,
			"company": _get_company(),
			"transaction_date": nowdate(),
			"opportunity_type": "Vendas" if frappe.db.exists("Opportunity Type", "Vendas") else None,
			"source": "Existing Customer" if frappe.db.exists("Lead Source", "Existing Customer") else None,
			"contact_email": user if normalize_email(user) else None,
			"contact_mobile": contact,
			"customer_name": company,
		}
	)
	opp.insert(ignore_permissions=True)
	opp.add_comment("Comment", "<br>".join(escape_html(line) for line in ["Pedido da app Patrão", *lines]))
	notify_ops(
		subject,
		body
		+ f'<p><a href="{get_url_to_form("Opportunity", opp.name)}">Abrir a Oportunidade {opp.name}</a></p>',
		reference_doctype="Opportunity",
		reference_name=opp.name,
	)
	return opp.name
