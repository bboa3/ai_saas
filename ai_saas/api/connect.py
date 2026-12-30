# Copyright (c) 2026, MozEconomia, SA
"""O que cada site pede ao controlo, pelo mz_connect (mz_connect.line). As regras estão em
ai_saas.saas.patrao.

Cada pedido vem assinado com a chave do site, com prazo, a servir uma só vez e só no seu endereço. O site é o da
assinatura: nenhum pede nada em nome de outro. A app Patrão nunca chama estes endereços.
"""

import re

import frappe
from frappe import _

from ai_saas.api.signup import _limit
from ai_saas.saas import notices, patrao
from mz_connect import codes
from mz_connect.errors import throw_coded
from mz_connect.line import SigningError, consume_once, verify
from mz_connect.phone import normalize_phone


def _signed(site: str, signed: str, method: str) -> dict:
	"""Confere quem pede, e que o pediu para este endereço. Devolve o pedido."""
	linked = patrao.linked_site(site)
	try:
		if not linked:
			raise SigningError
		payload = verify(signed, linked.secret)
		if payload.get("site") != linked.name or payload.get("for") != method:
			raise SigningError
		consume_once(signed)
	except SigningError:
		throw_coded("signature_invalid", _("Assinatura inválida."), exc=frappe.PermissionError)
	return payload


def _signed_for_user(site: str, signed: str, method: str) -> dict:
	"""Um pedido feito por alguém com sessão no site."""
	payload = _signed(site, signed, method)
	if not payload.get("user"):
		throw_coded("signature_invalid", _("Assinatura inválida."), exc=frappe.PermissionError)
	return payload


@frappe.whitelist(allow_guest=True, methods=["POST"])
def sync_directory(site: str, signed: str):
	"""A lista dos utilizadores do site que podem entrar na app (mz_connect.directory.push)."""
	payload = _signed(site, signed, "sync_directory")
	count = patrao.replace_directory(site, payload.get("rows") or [])
	frappe.db.commit()
	return {"ok": True, "count": count}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def account_state(site: str, signed: str):
	"""O estado da conta (mz_connect.account.state), sempre que a app abre ou volta ao
	primeiro plano. Dizer se quem pergunta é o dono deixa a app mostrar a Subscrição só a ele."""
	payload = _signed_for_user(site, signed, "account_state")
	sub = patrao.subscription_for(site)
	return {**patrao.account_state(sub), "owner": patrao.is_owner(sub, payload["user"])}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def team_limit(site: str, signed: str):
	"""Quantos utilizadores o plano desta conta dá (Conta › Equipa, ao convidar). 0: sem limite
	conhecido (sem subscrição, ou sem plano no contrato)."""
	from ai_saas.saas.activation import plan_users

	_signed_for_user(site, signed, "team_limit")
	sub = patrao.subscription_for(site)
	return {"allowed": plan_users(sub.contract) if sub and sub.contract else 0}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def accountant_request(site: str, signed: str):
	"""Contratar contabilista (mz_connect.account.request_accountant)."""
	payload = _signed_for_user(site, signed, "accountant_request")
	_limit(identity=f"contabilista:{site}:{payload['user']}", limit=5, seconds=3600)
	service = payload.get("service")
	company = (payload.get("company") or "").strip()[:140]
	contact = (payload.get("contact") or "").strip()[:40]
	if service not in patrao.ACCOUNTANT_SERVICES or len(company) < 2 or len(contact) < 6:
		frappe.throw(_("Preencha o serviço, a empresa e o contacto."))
	name = patrao.accountant_request(
		site,
		patrao.subscription_for(site),
		payload["user"],
		service,
		company,
		contact,
		(payload.get("message") or "").strip()[:2000],
	)
	frappe.db.commit()
	return {"ok": True, "opportunity": name}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def send_code(site: str, signed: str):
	"""Entrega um código que o site criou, e que só ele confere, a um número da sua lista."""
	payload = _signed(site, signed, "send_code")
	phone = normalize_phone(payload.get("phone"))
	code = str(payload.get("code") or "")
	purpose = payload.get("purpose")
	# Só um código segue daqui: um site não manda texto seu em nome da MozEconomia.
	if not re.fullmatch(r"[0-9]{6}", code) or purpose not in (codes.LOGIN, codes.DELETE):
		frappe.throw(_("Código inválido."))
	if not patrao.number_of_site(site, phone):
		throw_coded("phone_unknown", _("Este número não está na lista deste site."))
	patrao.allow_message(phone, site)
	channel = patrao.send_code(phone, code, purpose, sms_only=bool(payload.get("sms")))
	frappe.db.commit()
	return {"sent": True, "channel": channel}


def _signed_for_notices(site: str, signed: str, method: str) -> dict:
	payload = _signed(site, signed, method)
	if not notices.allowed(site):
		throw_coded("notices_not_allowed", _("Este site não envia avisos."), exc=frappe.PermissionError)
	return payload


@frappe.whitelist(allow_guest=True, methods=["POST"])
def send_notice(site: str, signed: str):
	"""Um aviso por WhatsApp, de um modelo aprovado (ai_saas.saas.notices). O site trata do SMS."""
	payload = _signed_for_notices(site, signed, "send_notice")
	message_id = notices.send(
		site, payload.get("notice"), normalize_phone(payload.get("phone")), payload.get("values")
	)
	frappe.db.commit()
	return {"id": message_id}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def notice_status(site: str, signed: str):
	"""O que a Meta já disse de cada aviso deste site."""
	payload = _signed_for_notices(site, signed, "notice_status")
	return {"statuses": notices.statuses(site, payload.get("ids") or [])}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def delete_account(site: str, signed: str):
	"""Apagar a conta, já confirmado no site com um código (mz_connect.account). Dono: a conta
	inteira (scope "account"). Membro da equipa: só o seu acesso (scope "user"), que o site desativa."""
	user = _signed_for_user(site, signed, "delete_account")["user"]
	sub = patrao.subscription_for(site)
	if not patrao.is_owner(sub, user):
		return {"ok": True, "scope": "user"}
	patrao.delete_account_on_request(sub, user)
	frappe.db.commit()
	return {"ok": True, "scope": "account"}
