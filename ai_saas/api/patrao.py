# Copyright (c) 2026, MozEconomia, SA
"""A porta de entrada da app Patrão no controlo: descobrir a empresa e criar conta. É o
único sítio do controlo que a app chama. O que cada site pede está em ai_saas.api.connect,
e as regras em ai_saas.saas.patrao.

Como no Curati (curati_hub api/auth.py e o PhoneOtpForm do curati-c): um só ecrã de
telemóvel e código, para criar conta e para entrar.

1. request_code manda sempre o código; verify_code confere-o e devolve a prova do telemóvel, e
   mais nada: o número sozinho não mostra empresas.
2. A pessoa confirma também o email (request_email_code → confirm_email). Se os dois são do
   mesmo utilizador, recebe as empresas, cada uma com o endereço e uma prova de entrada
   (mz_connect.gateway), que a app mostra ao site com o seu segredo. Se nenhum está em
   nenhuma empresa, segue para o registo (signup_start … signup_status, sobre a API de
   registo do ai_saas). Se só um está, ou são de pessoas diferentes, fica por aqui.

Nada se diz sobre um número ou um email antes de a pessoa provar que é seu.
"""

import re

import frappe
from frappe import _

from ai_saas.api import signup as signup_api
from ai_saas.saas.patrao import (
	APP_TRIAL_DAYS,
	accounts_for_email,
	accounts_for_person,
	accounts_for_phone,
	allow_message,
	companies_for_app,
	default_plan,
	normalize_email,
	send_code,
	send_email_code,
	sign_phone_proof,
	verify_phone_proof,
)
from mz_connect import codes
from mz_connect.errors import throw_coded
from mz_connect.phone import is_mz_mobile, normalize_phone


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
	fixed = codes.fixed_code(phone)
	code = codes.create(phone, codes.GATEWAY, fixed)
	if fixed:
		return {"phone": phone, "sent": True, "channel": "review"}
	try:
		allow_message(phone)
		sent_by = send_code(phone, code, sms_only=channel == "sms", new=new)
	except Exception:
		codes.forget(phone, codes.GATEWAY)
		raise
	frappe.db.commit()
	return {"phone": phone, "sent": True, "channel": sent_by}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def verify_code(phone: str, code: str, challenge: str):
	"""Confere o código. Devolve a prova do telemóvel, para o passo do email.
	`challenge`: a impressão (SHA-256) do segredo que a app gerou e guardou."""
	phone = _phone_or_throw(phone)
	if not re.fullmatch(r"[0-9a-f]{64}", challenge or ""):
		frappe.throw(_("Atualize a app para entrar."))
	codes.verify(phone, code, codes.GATEWAY)
	return {"phone": phone, "phone_proof": sign_phone_proof(phone, challenge)}


# ---------------------------------------------------------------------------
# O segundo passo: confirmar o email
# ---------------------------------------------------------------------------


def _email_or_throw(email: str) -> str:
	email = normalize_email(email)
	if not email:
		throw_coded("email_invalid", _("Escreva um email válido."))
	return email


@frappe.whitelist(allow_guest=True, methods=["POST"])
def request_email_code(phone_proof: str, email: str):
	"""Manda um código para o email, tenha ou não empresa: um email novo segue para o registo.
	Só chega aqui quem já confirmou um número, e cada número tem um limite."""
	proof = verify_phone_proof(phone_proof)
	signup_api._limit(identity=f"email:{proof.phone}", limit=10, seconds=3600)
	email = _email_or_throw(email)
	fixed = codes.fixed_email_code(proof.phone, email)
	code = codes.create(email, codes.EMAIL, fixed)
	if not fixed:
		send_email_code(email, code)
	return {"sent": True}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def confirm_email(phone_proof: str, email: str, code: str):
	"""Confere o código do email. Devolve as empresas em que os dois são da mesma pessoa, e a prova já
	com o email: sem empresas, é com ela que se cria a conta."""
	proof = verify_phone_proof(phone_proof)
	email = _email_or_throw(email)
	codes.verify(email, code, codes.EMAIL)
	phone_proof = sign_phone_proof(proof.phone, proof.challenge, email)
	accounts = accounts_for_person(proof.phone, email)
	if not accounts and (accounts_for_phone(proof.phone) or accounts_for_email(email)):
		# Os dois estão confirmados: já se pode dizer. Criar conta aqui dava uma empresa repetida.
		throw_coded("identity_mismatch", _("Este número e este email não são do mesmo utilizador."))
	companies = companies_for_app(accounts, verify_phone_proof(phone_proof))
	return {"companies": companies, "phone_proof": phone_proof}


# ---------------------------------------------------------------------------
# Registo pela app: a API de registo do ai_saas (api/signup.py), com o telemóvel
# e o email já confirmados. O plano é o primeiro do auto-serviço (como a página
# /registo), com 30 dias de experiência; o subdomínio é gerado e nunca aparece.
# Quando a empresa fica pronta, signup_status devolve a prova de entrada: o site encontra o
# dono pelo email e põe o número no seu utilizador, sem outro código.
# ---------------------------------------------------------------------------


def _signup_for(token: str, proof):
	"""O registo, se for de quem confirmou este número e este email."""
	doc = signup_api._load(token)
	if normalize_phone(doc.phone) != proof.phone or normalize_email(doc.email) != proof.email:
		frappe.throw(_("Ligação de registo inválida ou expirada."), frappe.PermissionError)
	return doc


@frappe.whitelist(allow_guest=True, methods=["POST"])
def signup_start(phone_proof: str, full_name: str):
	signup_api._limit(limit=10, seconds=60)
	proof = verify_phone_proof(phone_proof, with_email=True)
	if accounts_for_email(proof.email) or accounts_for_phone(proof.phone):
		throw_coded("email_has_company", _("Este número ou este email já tem uma empresa. Entre com ele."))
	out = signup_api._start(full_name, proof.email, proof.phone, plan=default_plan())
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
	_signup_for(token, verify_phone_proof(phone_proof, with_email=True))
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
	doc = _signup_for(token, verify_phone_proof(phone_proof, with_email=True))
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
	"""Como o `status` do registo; quando a empresa está pronta, traz a prova de entrada do
	dono, para a app entrar logo."""
	signup_api._limit(identity=f"token:{token}", limit=120, seconds=60)
	proof = verify_phone_proof(phone_proof, with_email=True)
	_signup_for(token, proof)
	out = signup_api._status(token)
	if out.get("state") == "complete":
		out["companies"] = companies_for_app(accounts_for_person(proof.phone, proof.email), proof)
		if not out["companies"]:
			# Pronta, mas a lista do site ainda não chegou.
			out["state"] = "progress"
	return out
