# Copyright (c) 2026, MozEconomia, SA
"""Códigos da app Patrão por WhatsApp, com o modelo de autenticação da Meta.

A conta WhatsApp (número, token) é a do suporte (+258 84 216 7117), configurada
na frappe_whatsapp neste site, que também serve os avisos à equipa. A frappe_whatsapp envia parâmetros no corpo, mas não
tem o botão "copiar código" e nunca envia o parâmetro desse botão, que a Meta
exige nos modelos de autenticação: por isso o pedido à Graph API é feito aqui.

O modelo aprovado na Meta chama-se, por defeito, `patrao_codigo` (pt_PT), e pode
ser trocado no site_config: `mz_whatsapp_code_template`: {"name", "language"}.
"""

import frappe
import requests

DEFAULT_TEMPLATE = {"name": "patrao_codigo", "language": "pt_PT"}
GRAPH_URL = "https://graph.facebook.com"
GRAPH_VERSION = "v21.0"
TIMEOUT = (3, 10)


def _template() -> dict:
	return {**DEFAULT_TEMPLATE, **(frappe.local.conf.get("mz_whatsapp_code_template") or {})}


def _account() -> dict | None:
	"""Credenciais da conta WhatsApp (frappe_whatsapp, "WhatsApp Account") que
	envia os códigos: a do suporte, +258 84 216 7117. Há uma conta por número, por
	isso o nome vem do site_config (`mz_whatsapp_code_account`); sem ele, a conta
	ativa marcada para envio. None se a frappe_whatsapp não estiver configurada."""
	if not frappe.db.exists("DocType", "WhatsApp Account"):
		return None
	name = frappe.local.conf.get("mz_whatsapp_code_account") or frappe.db.get_value(
		"WhatsApp Account", {"is_default_outgoing": 1, "status": "Active"}, "name"
	)
	if not name or not frappe.db.exists("WhatsApp Account", name):
		return None
	doc = frappe.get_doc("WhatsApp Account", name)
	token = doc.get_password("token", raise_exception=False)
	if doc.status != "Active" or not (token and doc.phone_id):
		return None
	return {
		"name": doc.name,
		"url": (doc.url or GRAPH_URL).rstrip("/"),
		"version": doc.version or GRAPH_VERSION,
		"phone_id": doc.phone_id,
		"token": token,
	}


def template_payload(phone: str, name: str, language: str, components: list) -> dict:
	return {
		"messaging_product": "whatsapp",
		"recipient_type": "individual",
		"to": phone,
		"type": "template",
		"template": {"name": name, "language": {"code": language}, "components": components},
	}


def payload(phone: str, code: str) -> dict:
	"""O código vai no corpo e no botão "copiar código" (sub_type url, índice 0),
	como a Meta pede para os modelos de autenticação."""
	template = _template()
	return template_payload(
		phone,
		template["name"],
		template["language"],
		[
			{"type": "body", "parameters": [{"type": "text", "text": code}]},
			{
				"type": "button",
				"sub_type": "url",
				"index": "0",
				"parameters": [{"type": "text", "text": code}],
			},
		],
	)


def post_to_meta(account: dict, body: dict) -> str | None:
	"""O id da mensagem, se a Meta a aceitou; aceitar ainda não é entregar. Nunca levanta erro."""
	phone, name = body["to"], body["template"]["name"]
	try:
		response = requests.post(
			f"{account['url']}/{account['version']}/{account['phone_id']}/messages",
			json=body,
			headers={"Authorization": f"Bearer {account['token']}"},
			timeout=TIMEOUT,
		)
		messages = response.json().get("messages") if response.ok else None
		if messages:
			return messages[0].get("id")
		frappe.logger("ai_saas.patrao").error(
			f"WhatsApp recusou {name} para {phone[:6]}…: {response.status_code} {response.text[:300]}"
		)
	except (requests.exceptions.RequestException, ValueError) as exc:
		frappe.logger("ai_saas.patrao").error(f"WhatsApp falhou ({name}) para {phone[:6]}…: {exc}")
	return None


def send_whatsapp_code(phone: str, code: str) -> bool:
	"""True se a Meta aceitou a mensagem. Nunca levanta erro: quem chama passa ao SMS."""
	account = _account()
	return bool(account and post_to_meta(account, payload(phone, code)))
