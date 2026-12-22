# Copyright (c) 2026, MozEconomia, SA
"""App Patrão, do lado do controlo: códigos de entrada, diretório de telemóveis e
ligação de cada instância.

O modelo é o do Curati, com o controlo no papel do Hub e cada instância no papel
de uma farmácia:

- o código pede-se e verifica-se aqui (como request_otp / verify_otp no curati_hub);
- depois, o controlo assina um bilhete de 60 segundos com a chave de cada instância
  onde o telemóvel tem utilizador (como issue_pharmacy_token), e a app troca-o por
  uma sessão própria na instância (erpnext_mz.patrao.auth.redeem, como redeem_token
  no curati_connect);
- o diretório (MZ App Login) é a cópia dos telemóveis dos utilizadores de cada
  instância, que cada uma envia sempre que muda (como sync_practitioner).

A chave de cada instância fica em MZ Tenant Provisioning.app_secret e no
site_config da instância (`mz_app_secret`), escrita com `bench --site set-config`,
como o host_name no provisionamento.
"""

import base64
import hashlib
import hmac
import json
import math
import re
import secrets
import time

import frappe
from frappe import _
from frappe.utils import add_to_date, get_url, now_datetime

from ai_saas.saas.provisioning import ProvisioningError, get_bench_cmd, run_cmd, run_cmd_capture

COUNTRY_CODE = "258"

CODE_LENGTH = 6
CODE_TTL_MINUTES = 5
MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
# Cada pedido custa uma mensagem e o pedido é público: o intervalo por número não
# trava quem percorre milhares de números. Por IP, numa janela curta, e por número,
# um limite diário que ninguém atinge de boa-fé (como no curati_hub).
IP_WINDOW_SECONDS = 600
IP_LIMIT_PER_WINDOW = 5
PHONE_LIMIT_PER_DAY = 10

# O bilhete tem de chegar à instância depois de a pessoa escolher a empresa ("Escolha a
# empresa"), por isso 2 minutos e não 60 segundos; a instância recusa-o depois de usado.
TICKET_TTL_SECONDS = 120
# Ligar o número por email: o código do email usa este propósito.
LINK_PHONE_PURPOSE = "Link Phone"
# Depois do código certo, a prova do telemóvel (como o Hub do Curati, que cria a conta
# no verify_otp): serve para o registo e para ligar o número por email. 30 minutos dão
# para preencher os passos do registo.
PHONE_PROOF_TTL_SECONDS = 1800
# Dias de experiência para os registos da app (no web continuam os do MZ SaaS Settings).
APP_TRIAL_DAYS = 30
SECRET_BYTES = 32
LINK_TIMEOUT = 60

# Instâncias que a app pode abrir. Suspensa aparece, para a app mostrar "Conta suspensa".
OPEN_STATUSES = ("Active", "Suspended")


# ---------------------------------------------------------------------------
# Erros com código, para a app (como curati_hub utils/errors.py)
# ---------------------------------------------------------------------------


class ServiceUnavailableError(frappe.ValidationError):
	"""O envio da mensagem falhou: nada do que a pessoa escreveu estava errado."""

	http_status_code = 503


def throw_coded(code: str, message: str, exc=frappe.ValidationError, **extra) -> None:
	frappe.local.response["error_code"] = code
	for key, value in extra.items():
		if value is not None:
			frappe.local.response[key] = value
	instance = exc(message)
	instance.error_code = code
	for key, value in extra.items():
		setattr(instance, key, value)
	frappe.throw(message, instance)


# ---------------------------------------------------------------------------
# Telemóvel
# ---------------------------------------------------------------------------


def normalize_phone(phone: str | None) -> str:
	"""Sempre 258XXXXXXXXX. Igual a erpnext_mz.patrao.phone.normalize_phone."""
	digits = re.sub(r"\D", "", phone or "")
	if not digits:
		return ""
	if digits.startswith("00" + COUNTRY_CODE):
		digits = digits[2:]
	elif digits.startswith("0"):
		digits = COUNTRY_CODE + digits.lstrip("0")
	elif not digits.startswith(COUNTRY_CODE) or len(digits) == 9:
		digits = COUNTRY_CODE + digits
	return digits


def is_mz_mobile(phone: str) -> bool:
	return bool(re.fullmatch(r"2588[2-7]\d{7}", phone or ""))


# ---------------------------------------------------------------------------
# Códigos
# ---------------------------------------------------------------------------


def _hash_code(phone: str, code: str) -> str:
	pepper = frappe.local.conf.encryption_key or ""
	return hashlib.sha256(f"{phone}:{code}:{pepper}".encode()).hexdigest()


def _dest(target: str) -> dict:
	"""Onde vai o código: um telemóvel (258…) ou um email (ligar o número, por email)."""
	return {"email": target} if "@" in (target or "") else {"phone": target}


def _enforce_limits(phone: str) -> None:
	ip = getattr(frappe.local, "request_ip", None)
	if ip:
		key = f"mz_app_code_ip:{frappe.local.site}:{ip}"
		cache = frappe.cache()
		count = cache.get(key)
		if count is None:
			cache.setex(key, IP_WINDOW_SECONDS, 1)
		elif int(count) >= IP_LIMIT_PER_WINDOW:
			throw_coded(
				"code_rate_limited",
				_("Demasiados pedidos de código. Tente mais tarde."),
				exc=frappe.RateLimitExceededError,
				retry_after=max(1, cache.ttl(key) or IP_WINDOW_SECONDS),
			)
		else:
			cache.incr(key)

	sent_today = frappe.db.count(
		"MZ App Code", {**_dest(phone), "creation": [">", add_to_date(now_datetime(), days=-1)]}
	)
	if sent_today >= PHONE_LIMIT_PER_DAY:
		throw_coded(
			"code_rate_limited",
			_("Demasiados pedidos de código hoje. Tente amanhã."),
			exc=frappe.RateLimitExceededError,
			retry_after=3600,
		)


def review_code(phone: str) -> str | None:
	"""Código fixo, sem mensagem: a conta de revisão das lojas (Apple e Google não
	recebem SMS; `mz_app_review_login`: {"phone", "code"}) e as entradas da empresa de
	teste (`mz_app_test_company`, ver test_login). Só existe onde alguém o pôs no
	site_config, nunca no git."""
	conf = frappe.local.conf.get("mz_app_review_login") or {}
	if conf.get("phone") and conf.get("code") and normalize_phone(str(conf["phone"])) == phone:
		return str(conf["code"])
	login = test_login(phone)
	return login["code"] if login else None


# ---------------------------------------------------------------------------
# Empresa de teste: o próprio site do controlo (erp.local), para testar a app sem
# criar uma instância. Não tem MZ Tenant Provisioning de propósito: um registo
# precisa de contrato, e o ciclo de vida suspende contratos de experiência vencidos,
# o que poria o controlo em manutenção. Vem só do site_config deste site:
#   mz_app_test_company: {"name": "…", "logins": [{"phone", "code", "user"}]}
# e a ligação da instância, a mesma de qualquer empresa: mz_app_secret e
# mz_control_url. Em produção ninguém o põe.
# ---------------------------------------------------------------------------

TEST_COMPANY_KEY = "mz_app_test_company"


def _test_conf() -> dict:
	conf = frappe.local.conf.get(TEST_COMPANY_KEY) or {}
	return conf if conf.get("logins") and frappe.local.conf.get("mz_app_secret") else {}


def test_login(phone: str) -> dict | None:
	"""A entrada de teste deste telemóvel: {"user", "code"}."""
	for login in _test_conf().get("logins") or []:
		if login.get("user") and login.get("code") and normalize_phone(str(login.get("phone"))) == phone:
			return {"user": login["user"], "code": str(login["code"])}
	return None


def test_prov():
	"""O "provisionamento" da empresa de teste: o próprio site, ativo, sem contrato."""
	conf = _test_conf()
	if not conf:
		return None
	return frappe._dict(
		name=None,
		site_name=frappe.local.site,
		customer_name=conf.get("name") or frappe.local.site,
		status="Active",
		contract=None,
		test=True,
	)


# ---------------------------------------------------------------------------
# A empresa do próprio controlo (em produção, a MOZ ECONOMIA, SA em erp.mozeconomia.co.mz):
# o site de gestão é uma instância como as outras, só que não foi provisionado por si
# mesmo, por isso não está em MZ Tenant Provisioning. Liga-se à app como qualquer
# instância, com mz_app_secret e mz_control_url no site_config, e o diretório chega pelo
# mesmo caminho (erpnext_mz.patrao.directory.push, para o próprio controlo). A sua equipa
# entra pelo telemóvel do seu utilizador, com o código enviado. Sem conta nem contrato:
# está sempre ativa, ninguém é o dono, e nada pela app apaga contas ou acessos.
# ---------------------------------------------------------------------------


def own_prov():
	"""A empresa do controlo, quando o controlo está ligado à app (mz_app_secret); senão None.
	O nome é o da empresa predefinida do site."""
	if not frappe.local.conf.get("mz_app_secret"):
		return None
	return frappe._dict(
		name=None,
		site_name=frappe.local.site,
		customer_name=frappe.defaults.get_global_default("company") or frappe.local.site,
		status="Active",
		contract=None,
		own=True,
	)


def is_control(prov) -> bool:
	"""A empresa do controlo ou a de teste: o próprio site, sem provisionamento."""
	return bool(prov and (prov.get("own") or prov.get("test")))


def create_code(phone: str, purpose: str = "Login", fixed: str | None = None) -> str:
	"""Novo código; anula os anteriores ainda por usar, para só o mais recente valer.
	`phone` é o destino: um telemóvel ou, para ligar o número, um email."""
	# Um código fixo também conta para os limites: sem eles, pedir de novo dava mais 5
	# tentativas, e um código que nunca muda adivinhava-se.
	_enforce_limits(phone)
	if not fixed:
		last = frappe.db.get_value(
			"MZ App Code", {**_dest(phone), "purpose": purpose}, "creation", order_by="creation desc"
		)
		if last:
			resend_at = add_to_date(last, seconds=RESEND_COOLDOWN_SECONDS)
			if now_datetime() < resend_at:
				throw_coded(
					"code_cooldown",
					_("Espere um pouco antes de pedir outro código."),
					exc=frappe.RateLimitExceededError,
					retry_after=max(1, math.ceil((resend_at - now_datetime()).total_seconds())),
				)

	frappe.db.set_value(
		"MZ App Code", {**_dest(phone), "purpose": purpose, "verified": 0}, "expires_at", now_datetime()
	)
	code = fixed or "".join(secrets.choice("0123456789") for _ in range(CODE_LENGTH))
	frappe.get_doc(
		{
			"doctype": "MZ App Code",
			**_dest(phone),
			"purpose": purpose,
			"code_hash": _hash_code(phone, code),
			"expires_at": add_to_date(now_datetime(), minutes=CODE_TTL_MINUTES),
		}
	).insert(ignore_permissions=True)
	return code


def verify_code(phone: str, code: str, purpose: str = "Login") -> None:
	"""Confere e gasta o código. Erra com `code_invalid` (com as tentativas que
	sobram), `code_attempts_exceeded` ou `code_expired`."""
	row = frappe.db.get_value(
		"MZ App Code",
		{**_dest(phone), "purpose": purpose, "verified": 0},
		["name", "code_hash", "expires_at", "attempts"],
		as_dict=True,
		order_by="creation desc",
	)
	if not row:
		throw_coded("code_expired", _("Este código expirou. Peça um novo."))
	if (row.attempts or 0) >= MAX_ATTEMPTS:
		throw_coded("code_attempts_exceeded", _("Demasiadas tentativas erradas. Peça um novo código."))
	if now_datetime() > row.expires_at:
		throw_coded("code_expired", _("Este código expirou. Peça um novo."))
	if not hmac.compare_digest(row.code_hash, _hash_code(phone, (code or "").strip())):
		attempts = (row.attempts or 0) + 1
		frappe.db.set_value("MZ App Code", row.name, "attempts", attempts)
		# O pedido falhado faz rollback; o contador tem de sobreviver, senão adivinhar é grátis.
		frappe.db.commit()
		if attempts >= MAX_ATTEMPTS:
			throw_coded("code_attempts_exceeded", _("Demasiadas tentativas erradas. Peça um novo código."))
		throw_coded("code_invalid", _("Código errado."), attempts_left=MAX_ATTEMPTS - attempts)
	frappe.db.set_value("MZ App Code", row.name, "verified", 1)


def code_message(code: str, purpose: str = "Login", new: bool = False) -> str:
	if purpose == LINK_PHONE_PURPOSE:
		return f"Patrão: o código para ligar este número à sua conta é {code}. Não o partilhe com ninguém."
	if purpose == "Delete Account":
		return f"Patrão: o código para eliminar a sua conta é {code}. Se não pediu, ignore esta mensagem."
	if new:
		return f"Patrão: o seu código para criar a conta é {code}. Não o partilhe com ninguém."
	return f"Patrão: o seu código de entrada é {code}. Não o partilhe com ninguém."


def send_code(
	phone: str, code: str, purpose: str = "Login", sms_only: bool = False, new: bool = False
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
		frappe.log_error(title="Patrão: envio do código falhou", message=f"{phone[:6]}…: {exc}")
		throw_coded(
			"code_send_failed",
			_("Não foi possível enviar o código. Tente outra vez daqui a pouco."),
			exc=ServiceUnavailableError,
		)


# ---------------------------------------------------------------------------
# Instâncias e bilhetes
# ---------------------------------------------------------------------------


def sign(payload: dict, secret: str) -> str:
	body = base64.urlsafe_b64encode(
		json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
	).decode()
	signature = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
	return f"{body}.{signature}"


def verify_signed(token: str, secret: str) -> dict | None:
	try:
		body, signature = (token or "").split(".", 1)
		expected = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
		if not hmac.compare_digest(expected, signature):
			return None
		payload = json.loads(base64.urlsafe_b64decode(body.encode()))
	except (ValueError, TypeError):
		return None
	if int(payload.get("expires_at") or 0) < int(time.time()):
		return None
	return payload


def _prov_for_site(site: str):
	if site and site == frappe.local.site:
		return own_prov() or test_prov()
	return frappe.db.get_value(
		"MZ Tenant Provisioning",
		{"site_name": site},
		["name", "site_name", "customer_name", "status", "contract"],
		as_dict=True,
	)


def site_secret(prov_name: str | None) -> str | None:
	"""A chave da instância. A empresa do controlo e a de teste (sem provisionamento)
	usam a do seu site_config, que é a mesma do lado da instância."""
	if not prov_name:
		return frappe.local.conf.get("mz_app_secret") if own_prov() or test_prov() else None
	return frappe.utils.password.get_decrypted_password(
		"MZ Tenant Provisioning", prov_name, "app_secret", raise_exception=False
	)


def ensure_site_secret(prov_name: str) -> str:
	"""A chave da instância, gerada uma só vez e guardada cifrada (__Auth), como
	qualquer campo Password. db_set gravaria a chave às claras na coluna."""
	secret = site_secret(prov_name)
	if not secret:
		from frappe.utils.password import set_encrypted_password

		secret = secrets.token_hex(SECRET_BYTES)
		set_encrypted_password("MZ Tenant Provisioning", prov_name, secret, "app_secret")
		frappe.db.set_value(
			"MZ Tenant Provisioning", prov_name, "app_secret", "*" * 10, update_modified=False
		)
		frappe.db.commit()
	return secret


def accounts_for_phone(phone: str) -> list[dict]:
	"""As instâncias onde este telemóvel tem utilizador e que a app pode abrir."""
	out = []
	for row in frappe.get_all(
		"MZ App Login",
		filters={"phone": phone},
		fields=["site", "user", "full_name"],
		order_by="creation asc",
	):
		prov = _prov_for_site(row.site)
		# A empresa de teste entra só pelo seu código fixo (test_login), nunca pelo diretório.
		if prov and prov.status in OPEN_STATUSES and not prov.get("test"):
			out.append({"prov": prov, "user": row.user, "full_name": row.full_name})
	login = test_login(phone)
	if login and not any(
		a["prov"].site_name == frappe.local.site and a["user"] == login["user"] for a in out
	):
		out.append({"prov": test_prov(), "user": login["user"], "full_name": login["user"]})
	return out


def ticket_for(prov, user: str, set_phone: str | None = None) -> str | None:
	"""Bilhete de 60 segundos para a instância. `set_phone`: o telemóvel que a pessoa
	provou ter (ligar o número por email); a instância põe-no no utilizador."""
	secret = site_secret(prov.name)
	if not secret:
		return None
	payload = {"site": prov.site_name, "user": user, "expires_at": int(time.time()) + TICKET_TTL_SECONDS}
	if set_phone:
		payload["set_phone"] = set_phone
	return sign(payload, secret)


# ---------------------------------------------------------------------------
# Diretório
# ---------------------------------------------------------------------------


def normalize_email(email: str | None) -> str:
	email = (email or "").strip().lower()
	return email if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) else ""


def replace_directory(site: str, rows: list) -> int:
	"""Substitui as linhas desta instância pela lista que ela mandou. Um utilizador
	sem telemóvel fica com o email, para poder ligar o número (ligar por email)."""
	clean = {}
	for row in rows or []:
		row = row or {}
		phone = normalize_phone(row.get("phone"))
		phone = phone if is_mz_mobile(phone) else None
		user = (row.get("user") or "").strip()
		email = normalize_email(row.get("email"))
		if user and (phone or email):
			clean[user] = (phone, email or None, (row.get("full_name") or user)[:140])
	frappe.db.delete("MZ App Login", {"site": site})
	now = now_datetime()
	for user, (phone, email, full_name) in clean.items():
		frappe.get_doc(
			{
				"doctype": "MZ App Login",
				"phone": phone,
				"email": email,
				"site": site,
				"user": user,
				"full_name": full_name,
				"synced_on": now,
			}
		).insert(ignore_permissions=True)
	return len(clean)


def _owner_phone(contract: str) -> str | None:
	"""O telemóvel do registo, ou do contacto do cliente se não houver registo."""
	phone = frappe.db.get_value("MZ Signup", {"contract": contract}, "phone")
	if not phone:
		party = frappe.db.get_value("Contract", contract, "party_name")
		phone = party and frappe.db.get_value("Customer", party, "mobile_no")
	return phone or None


def link_tenant(prov_name: str) -> int:
	"""Liga uma instância à app: gera a chave (uma vez), escreve-a no site_config
	da instância com o endereço do controlo, põe o telemóvel do dono no seu
	utilizador e copia o diretório. Idempotente: pode correr outra vez para
	reparar uma instância."""
	prov = frappe.get_doc("MZ Tenant Provisioning", prov_name)
	secret = ensure_site_secret(prov.name)

	bench = get_bench_cmd()
	for key, value in (("mz_app_secret", secret), ("mz_control_url", get_url())):
		run_cmd(
			[bench, "--site", prov.site_name, "set-config", key, value],
			step=f"set-config {key}",
			prov=prov,
			timeout=15,
		)

	raw = run_cmd_capture(
		[
			bench,
			"--site",
			prov.site_name,
			"execute",
			"erpnext_mz.patrao.directory.link",
			"--kwargs",
			json.dumps({"owner_email": prov.contact_email, "owner_phone": _owner_phone(prov.contract)}),
		],
		step="patrao-link",
		prov=prov,
		timeout=LINK_TIMEOUT,
	)
	rows = json.loads(raw.strip().splitlines()[-1]) if raw.strip() else []
	if isinstance(rows, str):
		rows = json.loads(rows)
	count = replace_directory(prov.site_name, rows)
	frappe.db.commit()
	return count


def link_all_tenants() -> dict:
	"""Para as instâncias que já existem (corre uma vez, à mão ou por patch)."""
	done, failed = 0, []
	for name in frappe.get_all("MZ Tenant Provisioning", filters={"status": "Active"}, pluck="name"):
		try:
			link_tenant(name)
			done += 1
		except (ProvisioningError, ValueError, frappe.ValidationError) as exc:
			frappe.db.rollback()
			failed.append(f"{name}: {exc}"[:300])
	return {"linked": done, "failed": failed}


# ---------------------------------------------------------------------------
# Apagar conta
# ---------------------------------------------------------------------------
# A Apple exige que quem cria a conta na app a possa apagar na app. Reaproveita o
# ciclo de vida que já existe: o dono apaga a conta inteira (suspensão agora, sem
# o email de dívida; arquivo pela regra diária depois do prazo de carência, com o
# backup completo, que guarda os documentos fiscais pelo prazo legal). Um membro
# da equipa só deixa de ter acesso: a instância desativa o seu utilizador.

DELETE_PURPOSE = "Delete Account"


def phone_for(site: str, user: str) -> str | None:
	"""O telemóvel do utilizador nesta instância, segundo o diretório."""
	return frappe.db.get_value("MZ App Login", {"site": site, "user": user}, "phone")


def is_owner(prov, user: str) -> bool:
	"""O dono é o utilizador do contacto do contrato, o que o registo criou."""
	if not prov.name:  # a empresa do controlo e a de teste não têm dono
		return False
	owner = frappe.db.get_value("MZ Tenant Provisioning", prov.name, "contact_email")
	return bool(owner) and owner.strip().lower() == (user or "").strip().lower()


def delete_account_on_request(prov, user: str) -> None:
	"""O dono pediu, na app e com código, para apagar a conta."""
	from ai_saas.saas.alerts import notify_ops
	from ai_saas.saas.tenant_lifecycle import suspend

	reason = f"Eliminação da conta pedida na app Patrão por {user}"
	if prov.status == "Active":
		suspend(prov.contract, reason=reason, cause="manual", notify=False)
	customer = frappe.db.get_value("Contract", prov.contract, "party_name")
	review = frappe.get_doc(
		{
			"doctype": "MZ Overdue Review",
			"customer": customer,
			"contract": prov.contract,
			"origin": "Pedido do Cliente",
			"review_status": "Pending Review",
			"notes": f"{reason}, confirmada com código. Conta suspensa; é arquivada pela regra diária "
			"depois do prazo de carência. Para desfazer, reative por este registo.",
		}
	).insert(ignore_permissions=True)
	notify_ops(
		f"Patrão: {prov.customer_name} pediu para apagar a conta",
		f"<p>{frappe.utils.escape_html(reason)} ({prov.site_name}). A conta foi suspensa e é arquivada "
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


def account_state(prov) -> dict:
	"""O estado da conta desta instância, mais o plano e as faturas e recibos da
	subscrição (datas e estado, sem valores nem referências de pagamento)."""
	from frappe.utils import nowdate

	if is_control(prov):
		return {"state": "ativa", "plan": None, "invoices": [], "receipts": []}

	from ai_saas.saas.settings import get_settings

	settings = get_settings()
	contract = (
		frappe.db.get_value(
			"Contract",
			prov.contract,
			["is_signed", "start_date", "mz_direct", "mz_subscription_plan", "mz_linked_subscription"],
			as_dict=True,
		)
		or frappe._dict()
	)
	sub = contract.mz_linked_subscription
	invoices = (
		frappe.get_all(
			"Sales Invoice",
			filters={"subscription": sub, "docstatus": 1},
			fields=["name", "posting_date", "due_date", "outstanding_amount", "status"],
			order_by="posting_date desc",
			limit=24,
		)
		if sub
		else []
	)
	open_dues = [inv.due_date for inv in invoices if inv.outstanding_amount > 0 and inv.due_date]
	state = derive_state(
		site_status=prov.status,
		signed=bool(contract.is_signed),
		direct=bool(contract.mz_direct),
		trial_ends_on=contract.start_date,
		oldest_overdue_due=min(open_dues) if open_dues else None,
		suspended_on=frappe.db.get_value("MZ Tenant Provisioning", prov.name, "suspended_on"),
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
# Ligar o número por email
# ---------------------------------------------------------------------------
# Para quem já usa o MozEconomia Cloud mas não tem telemóvel no seu utilizador.
# A pessoa prova o email (código por email) e depois o telemóvel (código por
# WhatsApp ou SMS); só então o controlo assina bilhetes com `set_phone`, e a
# instância põe o número no utilizador. Ler o email já basta hoje para repor a
# senha da web, por isso isto não abre uma porta nova; provar o telemóvel impede
# ligar um número que não é da pessoa.


def accounts_for_email(email: str) -> list[dict]:
	"""As instâncias onde este email tem utilizador e que a app pode abrir."""
	out = []
	for row in frappe.get_all(
		"MZ App Login",
		filters={"email": email},
		fields=["site", "user", "full_name"],
		order_by="creation asc",
	):
		prov = _prov_for_site(row.site)
		# Nunca se liga um número a um utilizador do controlo: lá, o telemóvel põe-se no Desk.
		if prov and prov.status in OPEN_STATUSES and not is_control(prov):
			out.append({"prov": prov, "user": row.user, "full_name": row.full_name})
	return out


def send_email_code(email: str, code: str) -> None:
	"""O código vai por email, numa tarefa de fundo: enviado no pedido, um email com
	conta responderia mais devagar do que um sem conta, e isso diria quem tem conta."""
	frappe.enqueue(_send_email_code, queue="short", email=email, code=code, enqueue_after_commit=True)


def _send_email_code(email: str, code: str) -> None:
	frappe.sendmail(
		recipients=[email],
		subject=_("Patrão: código para ligar o seu número"),
		message=(
			f"<p>O seu código é <strong style='font-size:20px;letter-spacing:2px'>{code}</strong>.</p>"
			"<p>Serve para ligar o seu número de telemóvel à sua conta do MozEconomia Cloud na app Patrão. "
			f"Vale {CODE_TTL_MINUTES} minutos. Não o partilhe com ninguém.</p>"
			"<p>Se não pediu este código, ignore este email: sem ele ninguém liga um número à sua conta.</p>"
		),
		now=True,
	)


def _link_secret() -> str:
	"""Chave só do controlo, para o token entre os dois códigos."""
	from frappe.utils.password import get_encryption_key

	return hashlib.sha256(f"mz-link:{get_encryption_key()}".encode()).hexdigest()


def sign_phone_proof(phone: str) -> str:
	"""Prova de que quem tem a app recebeu o código neste telemóvel."""
	return sign(
		{"phone": phone, "purpose": "phone", "expires_at": int(time.time()) + PHONE_PROOF_TTL_SECONDS},
		_link_secret(),
	)


def verify_phone_proof(proof: str) -> str:
	payload = verify_signed(proof, _link_secret())
	if not payload or payload.get("purpose") != "phone" or not is_mz_mobile(payload.get("phone") or ""):
		throw_coded(
			"phone_proof_expired", _("Confirme outra vez o seu número."), exc=frappe.AuthenticationError
		)
	return payload["phone"]


def default_plan() -> str | None:
	"""O plano dos registos da app: o primeiro do auto-serviço, como na página /registo.
	A app não mostra planos; o plano escolhe-se na ativação, com a equipa."""
	from ai_saas.saas.activation import cloud_plans

	plans = cloud_plans()
	return plans[0].name if plans else None


# ---------------------------------------------------------------------------
# Contratar contabilista (regras de negócio › "Contratar contabilista", tarefa 9): o pedido
# da app torna-se uma Oportunidade no CRM da MOZ ECONOMIA, do cliente da conta, e a equipa
# é avisada por email. Fora das fases "Cloud - …", para nenhum email automático disparar.
# ---------------------------------------------------------------------------

ACCOUNTANT_SERVICES = ("Contabilidade", "Fiscalidade", "Folha salarial", "Gestão")


def _customer_of(prov) -> str | None:
	"""O cliente (Customer) do contrato desta instância."""
	party_type, party = frappe.db.get_value("Contract", prov.contract, ["party_type", "party_name"]) or (
		None,
		None,
	)
	return party if party_type == "Customer" and party else None


def accountant_request(
	prov, user: str, service: str, company: str, contact: str, message: str = ""
) -> str | None:
	"""Cria a Oportunidade e avisa a equipa. Devolve o nome da Oportunidade (None no controlo)."""
	from frappe.utils import escape_html, get_url_to_form, nowdate

	from ai_saas.saas.alerts import notify_ops
	from ai_saas.saas.contract_lifecycle import _get_company

	if is_control(prov):
		return None  # a equipa da MozEconomia não pede contabilista a si mesma
	customer = _customer_of(prov)
	if not customer:
		frappe.throw(_("Não foi possível registar o pedido. Fale connosco pelo WhatsApp."))
	email = frappe.db.get_value("User", user, "email") or user
	opp = frappe.get_doc(
		{
			"doctype": "Opportunity",
			"opportunity_from": "Customer",
			"party_name": customer,
			"company": _get_company(),
			"transaction_date": nowdate(),
			"opportunity_type": "Vendas" if frappe.db.exists("Opportunity Type", "Vendas") else None,
			"source": "Existing Customer" if frappe.db.exists("Lead Source", "Existing Customer") else None,
			"contact_email": email,
			"contact_mobile": contact,
			"customer_name": company,
		}
	)
	opp.insert(ignore_permissions=True)
	lines = [
		f"Serviço: {service}",
		f"Empresa: {company}",
		f"Contacto: {contact}",
		f"Pedido por: {email} ({prov.site_name})",
	]
	if message:
		lines.append(f"Mensagem: {message}")
	opp.add_comment("Comment", "<br>".join(escape_html(line) for line in ["Pedido da app Patrão", *lines]))
	notify_ops(
		f"Contratar contabilista: {company} ({service})",
		"<p>Um cliente pediu serviços de contabilidade na app Patrão. Responda com uma cotação.</p><p>"
		+ "<br>".join(escape_html(line) for line in lines)
		+ f'</p><p><a href="{get_url_to_form("Opportunity", opp.name)}">Abrir a Oportunidade {opp.name}</a></p>',
		reference_doctype="Opportunity",
		reference_name=opp.name,
	)
	return opp.name
