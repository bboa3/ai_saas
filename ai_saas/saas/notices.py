# Copyright (c) 2026, MozEconomia, SA
"""Avisos por WhatsApp: os que um site pede à MozEconomia (hoje, o Hub da Cúrati) e os da própria equipa.

O número e o token são os do suporte (ai_saas.saas.whatsapp_code) e não saem deste site. Um site não
manda texto livre em nome da MozEconomia: só estes modelos, aprovados na Meta, e só se estiver em
`mz_notice_sites`, no site_config.

Cada aviso fica num WhatsApp Message (frappe_whatsapp) com o id da Meta: o webhook dessa app escreve
lá o estado, e o site pergunta por ele para saber se tem de avisar por outro meio.
"""

import re

import frappe
from frappe import _

from ai_saas.saas.lifecycle_mail import HELP_WHATSAPP
from ai_saas.saas.whatsapp_code import _account, post_to_meta, template_payload
from mz_connect import codes
from mz_connect.phone import is_mz_mobile, normalize_phone

LANGUAGE = "pt_PT"
# Modelo na Meta: quantos valores leva.
NOTICES = {"curati_novo_pedido": 3, "curati_alerta": 2}
# Um pedido de serviços na app Patrão: serviço, empresa e contacto. Fora de NOTICES, para nenhum site o pedir.
TEAM_REQUEST = "patrao_pedido_servico"
TEAM_LABEL = "equipa"
VALUE_LENGTH = 300
# À parte dos códigos de entrada: um site com muitos avisos não os pode travar.
SITE_LIMIT_PER_DAY = 500


def allowed(site: str) -> bool:
	return site in (frappe.local.conf.get("mz_notice_sites") or [])


def _value(value) -> str:
	"""A Meta recusa valores vazios, com mudanças de linha ou com vários espaços seguidos."""
	return re.sub(r"\s+", " ", str(value or "")).strip()[:VALUE_LENGTH] or "-"


def send(site: str, notice: str, phone: str, values: list) -> str | None:
	"""O id da mensagem, ou None se a Meta não a aceitou."""
	if notice not in NOTICES or not isinstance(values, list) or len(values) != NOTICES[notice]:
		frappe.throw(_("Aviso inválido."))
	if not is_mz_mobile(phone):
		frappe.throw(_("Número inválido."))
	codes.limit(f"avisos:{site}", SITE_LIMIT_PER_DAY, codes.DAY)
	return _deliver(site, notice, phone, values)


def tell_team(service: str, company: str, contact: str) -> str | None:
	"""Avisa a equipa de um pedido de serviços, no WhatsApp da MozEconomia. Corre em segundo plano."""
	return _deliver(TEAM_LABEL, TEAM_REQUEST, normalize_phone(HELP_WHATSAPP), [service, company, contact])


def _deliver(label: str, notice: str, phone: str, values: list) -> str | None:
	account = _account()
	if not account:
		return None
	values = [_value(value) for value in values]
	parameters = [{"type": "text", "text": value} for value in values]
	body = template_payload(phone, notice, LANGUAGE, [{"type": "body", "parameters": parameters}])
	message_id = post_to_meta(account, body)
	if message_id:
		_record(label, account["name"], notice, phone, values, message_id)
	return message_id


def _record(label: str, account: str, notice: str, phone: str, values: list, message_id: str) -> None:
	"""Com `message_id`, a frappe_whatsapp guarda a mensagem sem a enviar outra vez."""
	try:
		frappe.get_doc(
			{
				"doctype": "WhatsApp Message",
				"label": label,
				"type": "Outgoing",
				"message_type": "Template",
				"content_type": "text",
				"to": phone,
				"message": f"{notice}: {' | '.join(values)}",
				"message_id": message_id,
				"whatsapp_account": account,
			}
		).insert(ignore_permissions=True)
	except Exception:
		# Já seguiu: sem registo, o site só não sabe se chegou.
		frappe.log_error(title="Aviso por WhatsApp sem registo", message=frappe.get_traceback())


def statuses(site: str, ids: list) -> dict:
	"""{id: estado da Meta (sent, delivered, read, failed) ou ""}, só das mensagens deste site."""
	rows = frappe.get_all(
		"WhatsApp Message",
		filters={"label": site, "message_id": ["in", [str(i) for i in ids][:200] or [""]]},
		fields=["message_id", "status"],
	)
	return {row.message_id: row.status or "" for row in rows}
