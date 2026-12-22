# Copyright (c) 2026, MozEconomia, SA
"""API pública da app Patrão no controlo. As regras estão em ai_saas.saas.patrao.

Como no Curati (curati_hub api/auth.py e o PhoneOtpForm do curati-c): um só ecrã de
telemóvel e código, para criar conta e para entrar. request_code manda sempre o
código; verify_code confere-o e devolve as empresas deste telemóvel (cada uma com
um bilhete de 60 segundos, que a app troca por uma sessão na instância, em
erpnext_mz.patrao.auth.redeem) e a prova do telemóvel. Sem empresas, a prova abre
o registo (signup_start … signup_status, sobre a API de registo do ai_saas) ou a
ligação por email de quem já usa o MozEconomia Cloud (request_link_code →
confirm_link).
"""

import frappe
from frappe import _

from ai_saas.api import signup as signup_api
from ai_saas.saas.patrao import (
	APP_TRIAL_DAYS,
	DELETE_PURPOSE,
	LINK_PHONE_PURPOSE,
	_prov_for_site,
	accounts_for_email,
	accounts_for_phone,
	create_code,
	default_plan,
	delete_account_on_request,
	is_control,
	is_mz_mobile,
	is_owner,
	normalize_email,
	normalize_phone,
	phone_for,
	replace_directory,
	review_code,
	send_code,
	send_email_code,
	sign_phone_proof,
	site_secret,
	throw_coded,
	ticket_for,
	verify_phone_proof,
	verify_signed,
)
from ai_saas.saas.patrao import (
	account_state as compute_account_state,
)
from ai_saas.saas.patrao import (
	verify_code as check_code,
)


def _phone_or_throw(phone: str) -> str:
	phone = normalize_phone(phone)
	if not is_mz_mobile(phone):
		throw_coded("phone_invalid", _("Escreva um número de telemóvel moçambicano válido."))
	return phone


@frappe.whitelist(allow_guest=True, methods=["POST"])
def request_code(phone: str, channel: str | None = None):
	"""Manda o código, tenha o número empresa ou não (como o request_otp do Curati).
	Um número novo recebe a mensagem de criar conta. Os limites por IP e por número
	travam quem percorra números."""
	phone = _phone_or_throw(phone)
	new = not accounts_for_phone(phone)
	fixed = review_code(phone)
	code = create_code(phone, "Login", fixed=fixed)
	channel = "review" if fixed else send_code(phone, code, "Login", sms_only=channel == "sms", new=new)
	frappe.db.set_value(
		"MZ App Code", {"phone": phone, "purpose": "Login", "verified": 0}, "channel", channel
	)
	frappe.db.commit()
	return {"phone": phone, "sent": True, "channel": channel}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def verify_code(phone: str, code: str):
	"""Confere o código. Devolve as empresas deste telemóvel (uma suspensa vem sem
	bilhete e com `suspended`, para a app mostrar "Conta suspensa") e a prova do
	telemóvel; sem empresas, a app segue com a prova para o registo ou para ligar o
	número por email."""
	phone = _phone_or_throw(phone)
	check_code(phone, code, "Login")
	companies = _companies(accounts_for_phone(phone))
	frappe.db.commit()
	return {"phone": phone, "companies": companies, "phone_proof": sign_phone_proof(phone)}


def _company_url(prov) -> str:
	"""O endereço da instância. A empresa do controlo e a de teste são o próprio controlo:
	o endereço por onde a app chegou aqui (em desenvolvimento, o IP do computador na rede).
	Pelo nome do site é sempre https, mesmo que o pedido chegue do proxy em http."""
	request = getattr(frappe.local, "request", None)
	if is_control(prov) and request and request.host != prov.site_name:
		return request.host_url.rstrip("/")
	return f"https://{prov.site_name}"


def _companies(accounts: list[dict], set_phone: str | None = None) -> list[dict]:
	"""As empresas para a app, cada uma com o seu bilhete. Uma instância suspensa vem
	sem bilhete e com `suspended`; uma por ligar (link_tenant por correr) fica de fora."""
	companies = []
	for account in accounts:
		prov = account["prov"]
		suspended = prov.status == "Suspended"
		ticket = None if suspended else ticket_for(prov, account["user"], set_phone=set_phone)
		if not suspended and not ticket:
			continue  # instância por ligar: link_tenant ainda não correu
		companies.append(
			{
				"site": prov.site_name,
				"url": _company_url(prov),
				"name": prov.customer_name,
				"suspended": suspended,
				"ticket": ticket,
			}
		)
	return companies


@frappe.whitelist(allow_guest=True, methods=["POST"])
def sync_directory(site: str, signed: str):
	"""Uma instância manda a lista dos seus utilizadores com telemóvel
	(erpnext_mz.patrao.directory.push), assinada com a sua chave."""
	prov = _prov_for_site(site)
	secret = prov and site_secret(prov.name)
	payload = secret and verify_signed(signed, secret)
	if not payload or payload.get("site") != site:
		throw_coded("signature_invalid", _("Assinatura inválida."), exc=frappe.PermissionError)
	count = replace_directory(site, payload.get("rows") or [])
	frappe.db.commit()
	return {"ok": True, "count": count}


def _signed_from_site(site: str, signed: str) -> tuple:
	"""Pedido de uma instância, assinado com a sua chave: devolve (prov, payload)."""
	prov = _prov_for_site(site)
	secret = prov and site_secret(prov.name)
	payload = secret and verify_signed(signed, secret)
	if not payload or payload.get("site") != site or not payload.get("user"):
		throw_coded("signature_invalid", _("Assinatura inválida."), exc=frappe.PermissionError)
	return prov, payload


def _refuse_on_control_company(prov) -> None:
	"""A empresa do controlo (e a de teste): apagar contas ou acessos não se faz pela app."""
	if is_control(prov):
		throw_coded(
			"test_company",
			_("Nesta empresa, as contas e os acessos gerem-se no MozEconomia Cloud."),
			exc=frappe.PermissionError,
		)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def request_delete_code(site: str, signed: str):
	"""A instância pede o código para apagar a conta de um utilizador com sessão
	(erpnext_mz.patrao.account). O código vai para o telemóvel desse utilizador."""
	prov, payload = _signed_from_site(site, signed)
	_refuse_on_control_company(prov)
	phone = phone_for(site, payload["user"])
	if not phone:
		throw_coded("phone_unknown", _("Este utilizador não tem telemóvel associado."))
	code = create_code(phone, DELETE_PURPOSE)
	channel = send_code(phone, code, DELETE_PURPOSE)
	frappe.db.commit()
	return {"sent": True, "channel": channel, "owner": is_owner(prov, payload["user"])}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def confirm_delete(site: str, signed: str):
	"""Confere o código. Dono: a conta inteira é apagada (scope "account").
	Membro da equipa: só o seu acesso (scope "user"), que a instância desativa."""
	prov, payload = _signed_from_site(site, signed)
	_refuse_on_control_company(prov)
	phone = phone_for(site, payload["user"])
	if not phone:
		throw_coded("phone_unknown", _("Este utilizador não tem telemóvel associado."))
	check_code(phone, payload.get("code") or "", DELETE_PURPOSE)
	if is_owner(prov, payload["user"]):
		delete_account_on_request(prov, payload["user"])
		scope = "account"
	else:
		scope = "user"
	frappe.db.commit()
	return {"ok": True, "scope": scope}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def team_limit(site: str, signed: str):
	"""Quantos utilizadores o plano desta conta dá (Conta › Equipa, ao convidar). 0: sem limite
	conhecido (sem plano no contrato, ou a empresa do controlo)."""
	from ai_saas.saas.activation import plan_users

	prov, _payload = _signed_from_site(site, signed)
	return {"allowed": 0 if is_control(prov) or not prov.contract else plan_users(prov.contract)}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def accountant_request(site: str, signed: str):
	"""Contratar contabilista, pedido pela instância (erpnext_mz.patrao.account.request_accountant)."""
	from ai_saas.saas.patrao import ACCOUNTANT_SERVICES
	from ai_saas.saas.patrao import accountant_request as create_request

	prov, payload = _signed_from_site(site, signed)
	signup_api._limit(identity=f"contabilista:{site}:{payload['user']}", limit=5, seconds=3600)
	service = payload.get("service")
	company = (payload.get("company") or "").strip()[:140]
	contact = (payload.get("contact") or "").strip()[:40]
	if service not in ACCOUNTANT_SERVICES or len(company) < 2 or len(contact) < 6:
		frappe.throw(_("Preencha o serviço, a empresa e o contacto."))
	name = create_request(
		prov, payload["user"], service, company, contact, (payload.get("message") or "").strip()[:2000]
	)
	frappe.db.commit()
	return {"ok": True, "opportunity": name}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def account_state(site: str, signed: str):
	"""O estado da conta, pedido pela instância (erpnext_mz.patrao.account.state)
	sempre que a app abre ou volta ao primeiro plano. Dizer se quem pergunta é o dono
	deixa a app mostrar a Subscrição só a ele."""
	prov, payload = _signed_from_site(site, signed)
	return {**compute_account_state(prov), "owner": is_owner(prov, payload["user"])}


@frappe.whitelist(allow_guest=True)
def site_suspended(site: str):
	"""Para a app, quando a instância responde 503. O `suspend` põe o site em
	manutenção, e a instância deixa de responder; mas uma atualização do servidor
	(bench migrate) também o faz. Só diz se o site está suspenso, nada mais."""
	prov = _prov_for_site((site or "").strip().lower())
	return {"suspended": bool(prov and prov.status == "Suspended")}


# ---------------------------------------------------------------------------
# Ligar o número por email (quem já usa o MozEconomia Cloud sem telemóvel no utilizador)
# request_link_code → confirm_link, com a prova do telemóvel; regras em ai_saas.saas.patrao.
# ---------------------------------------------------------------------------


def _email_or_throw(email: str) -> str:
	email = normalize_email(email)
	if not email:
		throw_coded("email_invalid", _("Escreva um email válido."))
	return email


@frappe.whitelist(allow_guest=True, methods=["POST"])
def request_link_code(phone_proof: str, email: str):
	"""Manda um código para o email, se tiver utilizador numa empresa. Pede a prova do
	telemóvel (só quem já confirmou um número chega aqui) e responde sempre o mesmo,
	para não dizer a ninguém que emails têm conta."""
	verify_phone_proof(phone_proof)
	email = _email_or_throw(email)
	if accounts_for_email(email):
		code = create_code(email, LINK_PHONE_PURPOSE)
		frappe.db.commit()
		send_email_code(email, code)
	return {"sent": True}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def confirm_link(phone_proof: str, email: str, code: str):
	"""Confere o código do email e devolve as empresas desse email, cada uma com um
	bilhete que leva o telemóvel já provado (`set_phone`), para a instância o pôr no
	utilizador."""
	phone = verify_phone_proof(phone_proof)
	email = _email_or_throw(email)
	check_code(email, code, LINK_PHONE_PURPOSE)
	companies = _companies(accounts_for_email(email), set_phone=phone)
	frappe.db.commit()
	if not companies:
		throw_coded("code_expired", _("Este código expirou. Peça um novo."))
	return {"phone": phone, "companies": companies}


# ---------------------------------------------------------------------------
# Registo pela app: a API de registo do ai_saas (api/signup.py), com o telemóvel
# já provado pelo código. O plano é o primeiro do auto-serviço (como a página
# /registo), com 30 dias de experiência; o subdomínio é gerado e nunca aparece.
# Quando a empresa fica pronta, o link_tenant põe este telemóvel no utilizador do
# dono, e signup_status devolve o bilhete: a app entra sem pedir outro código.
# ---------------------------------------------------------------------------


def _signup_for(token: str, phone: str):
	doc = signup_api._load(token)
	if normalize_phone(doc.phone) != phone:
		frappe.throw(_("Ligação de registo inválida ou expirada."), frappe.PermissionError)
	return doc


@frappe.whitelist(allow_guest=True, methods=["POST"])
def signup_start(phone_proof: str, full_name: str, email: str):
	signup_api._limit(limit=10, seconds=60)
	phone = verify_phone_proof(phone_proof)
	out = signup_api._start(full_name, email, phone, plan=default_plan())
	frappe.db.set_value("MZ Signup", {"resume_token": out["token"]}, "trial_days", APP_TRIAL_DAYS)
	frappe.db.commit()
	return out


@frappe.whitelist(allow_guest=True, methods=["POST"])
def signup_company(
	phone_proof: str,
	token: str,
	company_name: str,
	tax_id: str,
	tax_regime: str,
	city: str,
	industry: str | None = None,
):
	"""Os passos Empresa e Regime fiscal da app, num só: o passo 2 do registo."""
	signup_api._limit(identity=f"token:{token}", limit=20, seconds=60)
	_signup_for(token, verify_phone_proof(phone_proof))
	if industry and not frappe.db.exists("Segment Intelligence Map", industry):
		industry = None
	data = {"company_name": company_name, "tax_id": tax_id, "tax_regime": tax_regime, "city": city}
	if industry:
		data["industry"] = industry
	return signup_api._update(token, 2, data)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def signup_submit(phone_proof: str, token: str):
	"""Termos aceites: o subdomínio gerado (o cliente nunca o vê), o passo 3 e o envio."""
	signup_api._limit(limit=10, seconds=60)
	doc = _signup_for(token, verify_phone_proof(phone_proof))
	if doc.status in ("Started", "Superseded"):
		# Superseded: outro registo com o mesmo email foi aberto (na web, por exemplo); este
		# telemóvel tem o token, por isso continua aqui e volta a ser o registo vivo.
		subdomain = signup_api._suggest_subdomain(doc.company_name, doc.city)["subdomain"]
		signup_api._update(
			token, 3, {"subdomain": subdomain, "plan": doc.plan or default_plan(), "terms_accepted": 1}
		)
	return signup_api._submit(token)


@frappe.whitelist(allow_guest=True)
def signup_status(phone_proof: str, token: str):
	"""Como o `status` do registo; quando a empresa está pronta, traz as empresas com
	o bilhete do dono, para a app entrar logo."""
	signup_api._limit(identity=f"token:{token}", limit=120, seconds=60)
	phone = verify_phone_proof(phone_proof)
	_signup_for(token, phone)
	out = signup_api._status(token)
	if out.get("state") == "complete":
		out["companies"] = _companies(accounts_for_phone(phone))
		if not out["companies"]:
			# Pronta, mas a ligação à app (link_tenant) ainda não chegou ao diretório.
			out["state"] = "progress"
	return out
