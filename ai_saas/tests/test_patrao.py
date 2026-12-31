"""App Patrão no controlo (ai_saas.saas.patrao, ai_saas.api.patrao): a porta de
entrada, provas para as instâncias, diretório de telemóveis e entrega dos códigos.

Nenhum site é tocado: a chave e a subscrição de cada um são simuladas onde é preciso.
"""

import json
import os
import tempfile
import time
from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date, now_datetime

from ai_saas.api import connect
from ai_saas.api import patrao as api
from ai_saas.saas import notices, patrao, whatsapp_code
from mz_connect import codes
from mz_connect.gateway import challenge_of, open_entry
from mz_connect.line import SigningError, sign, verify

PHONE = "258841230000"
SITE = "_teste-patrao.erp.mozeconomia.co.mz"


KEY = "chave"
APP_SECRET = "segredo-da-app"
CHALLENGE = challenge_of(APP_SECRET)


def _fresh_codes():
	"""Chaves da cache só deste teste: não mexe nos limites reais, nem um teste nos do outro."""
	run, real = frappe.generate_hash(length=12), codes._key
	return patch.object(codes, "_key", side_effect=lambda *parts: real("teste", run, *parts))


class CodesCase(FrappeTestCase):
	def setUp(self):
		frappe.local.response = frappe._dict()
		keys = _fresh_codes()
		keys.start()
		self.addCleanup(keys.stop)


def _site(name=SITE):
	return frappe._dict(name=name, secret=KEY, url=f"https://{name}")


def _account(name, suspended=False):
	return {"site": _site(name), "company": "A, Lda", "suspended": suspended}


def _sub(**extra):
	return frappe._dict(
		{
			"name": "P1",
			"site_name": SITE,
			"customer_name": "A, Lda",
			"status": "Active",
			"contract": "C1",
			"contact_email": "dono@a.mz",
			**extra,
		}
	)


def _linked(sub=None, site=SITE):
	"""Só este site está ligado, com esta subscrição (ou sem nenhuma)."""
	return (
		patch.object(patrao, "linked_site", side_effect=lambda name: _site(name) if name == site else None),
		patch.object(patrao, "subscription_for", return_value=sub),
	)


_count = iter(range(10**6))


def _signed(endpoint, site=SITE, key=KEY, **payload):
	"""Um pedido do site a este endereço, como o mz_connect o assina."""
	body = {
		"for": endpoint.__name__,
		"site": site,
		"expires_at": int(time.time()) + 60,
		"id": f"{time.time_ns()}-{next(_count)}",
	}
	return sign({**body, **payload}, key)


def _code_error(fn, *args):
	try:
		fn(*args)
	except (frappe.ValidationError, frappe.AuthenticationError) as exc:
		return getattr(exc, "error_code", None)
	return None


class TestPhone(FrappeTestCase):
	def test_every_way_of_writing_a_number_gives_the_same_value(self):
		for raw in (
			"84 123 0000",
			"841230000",
			"+258 84 123 0000",
			"00258841230000",
			"084 123 0000",
			"258-84-123-0000",
		):
			self.assertEqual(patrao.normalize_phone(raw), PHONE, raw)

	def test_only_mozambican_mobiles_are_accepted(self):
		self.assertTrue(patrao.is_mz_mobile(PHONE))
		self.assertFalse(patrao.is_mz_mobile("258211230000"))  # fixo
		self.assertFalse(patrao.is_mz_mobile("25884123"))
		self.assertFalse(patrao.is_mz_mobile(""))


class TestMessages(CodesCase):
	"""Cada código custa uma mensagem: os limites que só o controlo vê."""

	def test_a_number_and_a_site_have_a_daily_limit(self):
		for _ in range(patrao.PHONE_LIMIT_PER_DAY):
			patrao.allow_message(PHONE, "a.mz")
		self.assertEqual(_code_error(patrao.allow_message, PHONE, "b.mz"), "code_rate_limited")
		with patch.object(patrao, "SITE_LIMIT_PER_DAY", 1):
			patrao.allow_message("258849990000", "c.mz")
			self.assertEqual(_code_error(patrao.allow_message, "258849990001", "c.mz"), "code_rate_limited")
			self.assertIsNone(_code_error(patrao.allow_message, "258849990002", "d.mz"))

	def test_the_daily_total_stops_every_number_and_alerts_the_team_once(self):
		cache = frappe.cache()
		alert = cache.make_key("mz_app_codes_total_alert")
		cache.delete(alert)
		self.addCleanup(cache.delete, alert)
		with (
			patch.dict(frappe.local.conf, {"mz_app_codes_per_day": 1}),
			patch("ai_saas.saas.alerts.notify_ops") as notify,
		):
			patrao.allow_message(PHONE)
			for phone in ("258849990000", "258849990009"):
				self.assertEqual(_code_error(patrao.allow_message, phone), "code_rate_limited")
		notify.assert_called_once()


class TestDirectory(FrappeTestCase):
	def tearDown(self):
		frappe.db.delete("MZ App Login", {"site": SITE})
		frappe.db.commit()

	def test_the_list_replaces_the_site_rows_and_drops_bad_ones(self):
		patrao.replace_directory(SITE, [{"email": "velho@b.mz", "phone": "258851110000"}])
		count = patrao.replace_directory(
			SITE,
			[
				{"email": "a@b.mz", "phone": "84 123 0000", "user": "nome-interno"},
				{"email": "A@b.mz", "phone": "841230000"},  # repetido
				{"email": "", "phone": "21 123 000"},  # fixo
				{},
			],
		)
		self.assertEqual(count, 1)
		rows = frappe.get_all("MZ App Login", filters={"site": SITE}, fields=["email", "phone"])
		self.assertEqual([(r.email, r.phone) for r in rows], [("a@b.mz", PHONE)])

	def test_the_control_does_not_keep_who_the_people_are(self):
		fields = {f.fieldname for f in frappe.get_meta("MZ App Login").fields}
		self.assertFalse(fields & {"user", "full_name"})


class TestApi(CodesCase):
	def test_a_new_number_also_gets_a_code_with_the_signup_message(self):
		with (
			patch.object(api, "accounts_for_phone", return_value=[]),
			patch.object(api, "send_code", return_value="sms") as send,
		):
			out = api.request_code("84 123 0000")
		self.assertEqual((out["sent"], out["channel"]), (True, "sms"))
		self.assertTrue(send.call_args.kwargs["new"])

	def test_the_number_alone_shows_no_company(self):
		for accounts in ([], [_account(SITE)]):
			codes.create(PHONE, codes.GATEWAY, "246810")
			with patch.object(api, "accounts_for_phone", return_value=accounts):
				out = api.verify_code(PHONE, "246810", CHALLENGE)
			codes.forget(PHONE, codes.GATEWAY)
			self.assertEqual(set(out), {"phone", "phone_proof"})
			proof = patrao.verify_phone_proof(out["phone_proof"])
			self.assertEqual((proof.phone, proof.challenge, proof.email), (PHONE, CHALLENGE, None))

	def test_without_the_print_of_the_secret_the_code_is_not_even_checked(self):
		for bad in ("", "x" * 64, CHALLENGE.upper(), CHALLENGE + "\n"):
			with patch.object(codes, "verify") as check:
				self.assertRaises(frappe.ValidationError, api.verify_code, PHONE, "246810", bad)
			check.assert_not_called()

	def test_a_message_that_did_not_leave_can_be_asked_again(self):
		failed = frappe.ValidationError("sem envio")
		with patch.object(api, "accounts_for_phone", return_value=[]):
			with patch.object(api, "send_code", side_effect=failed):
				self.assertRaises(frappe.ValidationError, api.request_code, PHONE)
			with patch.object(api, "send_code", return_value="sms"):
				self.assertTrue(api.request_code(PHONE)["sent"])

	def test_no_code_reaches_the_logs(self):
		"""Nem nos argumentos da tarefa (worker.log), nem no Error Log quando o envio falha."""
		with patch.object(frappe, "enqueue") as enqueue:
			patrao.send_email_code("rosa@teste.mz", "246810")
		self.assertNotIn("246810", str(enqueue.call_args))
		broken = Exception("falhou: https://gateway/?text=246810")
		with (
			patch.object(frappe, "sendmail", side_effect=broken) as mail,
			patch.object(frappe, "log_error") as log,
			patch.dict(frappe.local.conf, {"developer_mode": 0}),
		):
			patrao._send_email_code("rosa@teste.mz", enqueue.call_args.kwargs["sealed"])
			self.assertIn("246810", mail.call_args.kwargs["message"])
			with (
				patch.object(whatsapp_code, "send_whatsapp_code", return_value=False),
				patch.object(frappe.db, "get_single_value", side_effect=broken),
			):
				with self.assertRaises(frappe.ValidationError) as failed:
					patrao.send_code(PHONE, "246810")
		self.assertEqual(failed.exception.error_code, "code_send_failed")
		self.assertLess(failed.exception.http_status_code, 500)
		self.assertEqual(log.call_count, 2)
		self.assertNotIn("246810", str(log.call_args_list))

	def test_the_app_can_only_find_or_create_a_company_here(self):
		"""O único sítio do controlo que a app chama. Um endereço novo aqui é uma decisão, não um acaso."""
		public = {n for n, fn in vars(api).items() if callable(fn) and fn in frappe.guest_methods}
		self.assertEqual(
			public,
			{
				"request_code",
				"verify_code",
				"request_email_code",
				"confirm_email",
				"signup_start",
				"signup_company",
				"signup_submit",
				"signup_status",
			},
		)

	def test_an_invalid_number_is_refused(self):
		self.assertEqual(_code_error(api.request_code, "12345"), "phone_invalid")


class TestWhatsAppCode(FrappeTestCase):
	"""O modelo de autenticação da Meta leva o código no corpo e no botão "copiar
	código"; sem conta WhatsApp, ou se a Meta recusar, o código segue por SMS."""

	ACCOUNT: ClassVar[dict] = {
		"url": "https://graph.facebook.com",
		"version": "v21.0",
		"phone_id": "1",
		"token": "t",
	}

	def test_the_code_goes_in_the_body_and_in_the_copy_button(self):
		body, button = whatsapp_code.payload(PHONE, "246810")["template"]["components"]
		self.assertEqual(body["parameters"][0]["text"], "246810")
		self.assertEqual((button["type"], button["sub_type"], button["index"]), ("button", "url", "0"))
		self.assertEqual(button["parameters"][0]["text"], "246810")

	def test_whatsapp_is_tried_first(self):
		with patch.object(whatsapp_code, "send_whatsapp_code", return_value=True):
			self.assertEqual(patrao.send_code(PHONE, "246810"), "whatsapp")

	def test_sms_is_used_when_whatsapp_fails(self):
		with (
			patch.object(whatsapp_code, "send_whatsapp_code", return_value=False),
			patch.object(frappe.db, "get_single_value", return_value="https://sms.example"),
			patch("frappe.core.doctype.sms_settings.sms_settings.send_sms") as sms,
		):
			self.assertEqual(patrao.send_code(PHONE, "246810"), "sms")
		self.assertIn("246810", sms.call_args.args[1])

	def test_no_whatsapp_account_means_no_request(self):
		with (
			patch.object(whatsapp_code, "_account", return_value=None),
			patch.object(whatsapp_code.requests, "post") as post,
		):
			self.assertFalse(whatsapp_code.send_whatsapp_code(PHONE, "246810"))
		post.assert_not_called()

	def test_a_meta_refusal_returns_false(self):
		refused = type("R", (), {"ok": False, "status_code": 400, "text": "erro", "json": lambda self: {}})()
		with (
			patch.object(whatsapp_code, "_account", return_value=self.ACCOUNT),
			patch.object(whatsapp_code.requests, "post", return_value=refused),
		):
			self.assertFalse(whatsapp_code.send_whatsapp_code(PHONE, "246810"))

	def test_a_meta_acceptance_returns_true(self):
		accepted = type(
			"R",
			(),
			{"ok": True, "status_code": 200, "text": "", "json": lambda self: {"messages": [{"id": "x"}]}},
		)()
		with (
			patch.object(whatsapp_code, "_account", return_value=self.ACCOUNT),
			patch.object(whatsapp_code.requests, "post", return_value=accepted) as post,
		):
			self.assertTrue(whatsapp_code.send_whatsapp_code(PHONE, "246810"))
		self.assertEqual(post.call_args.args[0], "https://graph.facebook.com/v21.0/1/messages")


class TestSendCode(CodesCase):
	"""O controlo entrega o código que o site criou, e mais nada."""

	def _send(self, known=True, **extra):
		signed = _signed(connect.send_code, **{"phone": PHONE, "code": "135790", "purpose": "Login", **extra})
		a, b = _linked()
		with (
			a,
			b,
			patch.object(patrao, "number_of_site", return_value=known),
			patch.object(patrao, "send_code", return_value="whatsapp") as send,
			patch.object(frappe.db, "commit"),
		):
			self.error = _code_error(connect.send_code, SITE, signed)
		return send

	def test_a_code_goes_to_a_number_of_the_site(self):
		send = self._send(sms=True)
		send.assert_called_once_with(PHONE, "135790", "Login", sms_only=True)

	def test_a_number_outside_the_list_gets_nothing(self):
		self._send(known=False).assert_not_called()
		self.assertEqual(self.error, "phone_unknown")

	def test_a_site_cannot_send_its_own_text_or_purpose(self):
		for bad in ({"code": "Pague já 84"}, {"code": "12345"}, {"code": "135790\n"}, {"purpose": "Outro"}):
			self._send(**bad).assert_not_called()

	def test_a_site_has_a_limit(self):
		with patch.object(patrao, "PHONE_LIMIT_PER_DAY", 1):
			self._send().assert_called_once()
			self._send().assert_not_called()
		self.assertEqual(self.error, "code_rate_limited")

	def test_the_list_says_which_numbers_belong_to_a_site(self):
		patrao.replace_directory(SITE, [{"phone": PHONE, "email": "a@b.mz"}])
		self.addCleanup(frappe.db.rollback)
		self.assertTrue(patrao.number_of_site(SITE, PHONE))
		self.assertFalse(patrao.number_of_site("outro.mz", PHONE))
		self.assertFalse(patrao.number_of_site(SITE, ""))


class TestNotices(CodesCase):
	"""Avisos por WhatsApp de um site (hoje, o Hub da Cúrati): só modelos aprovados, só sites autorizados."""

	ACCOUNT: ClassVar[dict] = {**TestWhatsAppCode.ACCOUNT, "name": None}
	VALUES: ClassVar[list] = ["Sem motorista", "Pedido\n  X"]

	def _ask(self, endpoint, sites=(SITE,), message_id="wamid.teste", **payload):
		signed = _signed(endpoint, **payload)
		a, b = _linked()
		self.answer = None
		with (
			a,
			b,
			patch.dict(frappe.local.conf, {"mz_notice_sites": list(sites)}),
			patch.object(notices, "_account", return_value=self.ACCOUNT),
			patch.object(notices, "post_to_meta", return_value=message_id) as post,
			patch.object(frappe.db, "commit"),
		):
			try:
				self.answer = endpoint(SITE, signed)
				self.error = None
			except (frappe.ValidationError, frappe.PermissionError, frappe.RateLimitExceededError) as exc:
				self.error = getattr(exc, "error_code", None) or str(exc)
		return post

	def _send(self, **extra):
		payload = {"notice": "curati_alerta", "phone": PHONE, "values": self.VALUES, **extra}
		return self._ask(connect.send_notice, **payload)

	def test_a_notice_is_sent_and_recorded_once(self):
		post = self._send()
		self.assertEqual(self.answer, {"id": "wamid.teste"})
		body = post.call_args.args[1]
		self.assertEqual((body["to"], body["template"]["name"]), (PHONE, "curati_alerta"))
		values = [p["text"] for p in body["template"]["components"][0]["parameters"]]
		self.assertEqual(values, ["Sem motorista", "Pedido X"])
		self.assertEqual(frappe.db.count("WhatsApp Message", {"message_id": "wamid.teste"}), 1)

	def test_a_site_not_listed_is_refused(self):
		self._send(sites=()).assert_not_called()
		self.assertEqual(self.error, "notices_not_allowed")

	def test_only_the_approved_templates_with_their_values(self):
		for bad in ({"notice": "outro"}, {"values": ["um"]}, {"values": "ab"}, {"phone": "258211230000"}):
			self._send(**bad).assert_not_called()
			self.assertTrue(self.error, bad)

	def test_a_refusal_by_meta_leaves_no_record(self):
		self._send(message_id=None)
		self.assertEqual(self.answer, {"id": None})
		self.assertFalse(
			frappe.db.exists("WhatsApp Message", {"label": SITE, "message_id": ["is", "not set"]})
		)

	def test_the_limit_is_not_the_one_of_the_codes(self):
		with (
			patch.object(notices, "SITE_LIMIT_PER_DAY", 1),
			patch.object(patrao, "allow_message") as codes_limit,
		):
			self._send().assert_called_once()
			self._send().assert_not_called()
		self.assertEqual(self.error, "code_rate_limited")
		codes_limit.assert_not_called()

	def test_a_site_reads_only_its_own_statuses(self):
		self._send()
		frappe.db.set_value("WhatsApp Message", {"message_id": "wamid.teste"}, "status", "delivered")
		self._ask(connect.notice_status, ids=["wamid.teste", "outro"])
		self.assertEqual(self.answer, {"statuses": {"wamid.teste": "delivered"}})
		self.assertEqual(notices.statuses("outro.mz", ["wamid.teste"]), {})


class TestDeleteAccount(FrappeTestCase):
	"""O dono apaga a conta inteira (suspensão sem email de dívida e um registo na
	fila de revisão); um membro da equipa só o seu acesso."""

	def setUp(self):
		frappe.local.response = frappe._dict()

	def _delete(self, contact):
		a, b = _linked(_sub(contact_email=contact))
		signed = _signed(connect.delete_account, user="dono@a.mz")
		with (
			a,
			b,
			patch.object(patrao, "delete_account_on_request") as delete,
			patch.object(frappe.db, "commit"),
		):
			return connect.delete_account(SITE, signed)["scope"], delete

	def test_the_owner_deletes_the_whole_account(self):
		scope, delete = self._delete("Dono@a.mz")
		self.assertEqual(scope, "account")
		delete.assert_called_once()

	def test_a_team_member_only_loses_their_access(self):
		scope, delete = self._delete("outra@a.mz")
		self.assertEqual(scope, "user")
		delete.assert_not_called()

	def test_deleting_suspends_quietly_and_leaves_a_review(self):
		contract = frappe.db.get_value(
			"Contract", {"party_type": "Customer"}, ["name", "party_name"], as_dict=True
		)
		if not contract:
			self.skipTest("sem contratos neste site")
		sub = _sub(contract=contract.name)
		with (
			patch("ai_saas.saas.tenant_lifecycle.suspend") as suspend,
			patch("ai_saas.saas.alerts.notify_ops") as notify,
		):
			patrao.delete_account_on_request(sub, "dono@a.mz")
		self.assertEqual(
			suspend.call_args.kwargs,
			{"reason": suspend.call_args.kwargs["reason"], "cause": "manual", "notify": False},
		)
		review = frappe.get_last_doc("MZ Overdue Review", filters={"contract": contract.name})
		self.assertEqual((review.origin, review.review_status), ("Pedido do Cliente", "Pending Review"))
		notify.assert_called_once()
		frappe.db.rollback()


class TestAccountState(FrappeTestCase):
	"""Os estados da conta das regras de negócio, a partir dos factos que já existem."""

	def _state(self, **facts):
		base = {
			"site_status": "Active",
			"signed": True,
			"direct": False,
			"trial_ends_on": None,
			"oldest_overdue_due": None,
			"suspended_on": None,
			"today": "2026-12-19",
			"pause_days": 7,
			"suspend_days": 33,
		}
		return patrao.derive_state(**{**base, **facts})

	def test_an_unsigned_contract_is_a_trial_with_the_days_left(self):
		out = self._state(signed=False, trial_ends_on="2027-01-10")
		self.assertEqual(
			(out["state"], out["days_left"], str(out["trial_ends_on"])), ("experiencia", 22, "2027-01-10")
		)

	def test_a_trial_past_its_end_shows_zero_days(self):
		self.assertEqual(self._state(signed=False, trial_ends_on="2026-12-01")["days_left"], 0)

	def test_a_direct_sale_waiting_for_signature_is_not_a_trial(self):
		self.assertEqual(self._state(signed=False, direct=True)["state"], "ativa")

	def test_signed_and_paid_is_active(self):
		self.assertEqual(self._state()["state"], "ativa")

	def test_an_invoice_due_today_is_not_late(self):
		self.assertEqual(self._state(oldest_overdue_due="2026-12-19")["state"], "ativa")

	def test_less_than_7_days_late_is_overdue_and_7_or_more_is_paused(self):
		late = self._state(oldest_overdue_due="2026-12-13")
		self.assertEqual((late["state"], str(late["paused_on"])), ("em-atraso", "2026-12-20"))
		paused = self._state(oldest_overdue_due="2026-12-12")
		self.assertEqual((paused["state"], str(paused["suspends_on"])), ("em-pausa", "2027-01-14"))

	def test_a_suspended_site_wins_over_everything(self):
		out = self._state(site_status="Suspended", suspended_on="2026-12-15 10:00:00", signed=False)
		self.assertEqual((out["state"], str(out["since"])), ("suspensa", "2026-12-15"))

	def test_the_live_account_state_reads_without_errors(self):
		prov_name = frappe.db.get_value(
			"MZ Tenant Provisioning", {"status": ("in", ["Active", "Suspended"])}, "name"
		)
		if not prov_name:
			self.skipTest("sem instâncias ativas neste site")
		prov = frappe.db.get_value(
			"MZ Tenant Provisioning", prov_name, ["name", "site_name", "status", "contract"], as_dict=True
		)
		out = patrao.account_state(prov)
		self.assertIn(out["state"], ("experiencia", "ativa", "em-atraso", "em-pausa", "suspensa"))
		for invoice in out["invoices"]:
			self.assertEqual(set(invoice), {"name", "date", "due_date", "paid"})  # sem valores


class TestSmsOnRequest(FrappeTestCase):
	def test_asking_for_sms_skips_whatsapp(self):
		with (
			patch.object(whatsapp_code, "send_whatsapp_code", return_value=True) as wa,
			patch.object(frappe.db, "get_single_value", return_value="https://sms.example"),
			patch("frappe.core.doctype.sms_settings.sms_settings.send_sms"),
		):
			self.assertEqual(patrao.send_code(PHONE, "246810", sms_only=True), "sms")
		wa.assert_not_called()


EMAIL = "_ligar@teste.mz"


class TestConfirmEmail(CodesCase):
	"""O segundo passo, sempre. Com empresas em que os dois são da mesma pessoa, entra; sem nenhuma,
	segue para o registo; com os dois de pessoas diferentes, nem uma coisa nem outra."""

	def setUp(self):
		super().setUp()
		self._clean()
		self.proof = patrao.sign_phone_proof(PHONE, CHALLENGE)
		self.accounts = patch.object(
			api, "accounts_for_person", return_value=[_account("a.erp.mozeconomia.co.mz")]
		)
		self.mail = patch.object(api, "send_email_code")
		self.limit = patch.object(api.signup_api, "_limit")
		self.found = self.accounts.start()
		self.sent_mail = self.mail.start()
		self.limit.start()

	def tearDown(self):
		self.limit.stop()
		self.mail.stop()
		self.accounts.stop()
		self._clean()

	def _clean(self):
		frappe.db.delete("MZ App Login", {"site": SITE})
		frappe.db.commit()

	def _email_code(self):
		return self.sent_mail.call_args.args[1]

	def test_every_email_gets_a_code_and_nothing_is_said_about_it(self):
		self.assertEqual(api.request_email_code(self.proof, EMAIL), {"sent": True})
		self.sent_mail.assert_called_once()
		self.found.assert_not_called()
		self.assertEqual(_code_error(api.request_email_code, self.proof, "sem-arroba"), "email_invalid")

	def test_no_email_is_sent_without_a_proven_phone(self):
		self.assertRaises(frappe.AuthenticationError, api.request_email_code, "falsa", EMAIL)
		self.sent_mail.assert_not_called()

	def test_the_email_code_gives_a_proof_with_both(self):
		api.request_email_code(self.proof, EMAIL.upper())
		(company,) = api.confirm_email(self.proof, EMAIL, self._email_code())["companies"]
		confirmed = open_entry(company["proof"], APP_SECRET, company["site"], KEY)
		self.assertEqual((confirmed["phone"], confirmed["email"]), (PHONE, EMAIL))

	def test_each_company_has_its_proof_and_a_suspended_one_has_none(self):
		self.found.return_value = [
			_account("a.erp.mozeconomia.co.mz"),
			_account("b.erp.mozeconomia.co.mz", suspended=True),
		]
		api.request_email_code(self.proof, EMAIL)
		first, second = api.confirm_email(self.proof, EMAIL, self._email_code())["companies"]
		self.assertRaises(SigningError, open_entry, first["proof"], APP_SECRET, second["site"], KEY)
		self.assertNotIn("user", open_entry(first["proof"], APP_SECRET, first["site"], KEY))
		self.assertEqual((second["suspended"], second["proof"]), (True, None))

	def test_a_number_and_an_email_of_different_people_neither_enter_nor_sign_up(self):
		self.found.return_value = []
		for phone_has, email_has in (([_account(SITE)], []), ([], [_account(SITE)])):
			codes.forget(EMAIL, codes.EMAIL)
			api.request_email_code(self.proof, EMAIL)
			with (
				patch.object(api, "accounts_for_phone", return_value=phone_has),
				patch.object(api, "accounts_for_email", return_value=email_has),
			):
				self.assertEqual(
					_code_error(api.confirm_email, self.proof, EMAIL, self._email_code()),
					"identity_mismatch",
				)

	def test_a_new_email_goes_on_to_the_signup_with_both_confirmed(self):
		self.found.return_value = []
		api.request_email_code(self.proof, EMAIL)
		with (
			patch.object(api, "accounts_for_phone", return_value=[]),
			patch.object(api, "accounts_for_email", return_value=[]),
		):
			out = api.confirm_email(self.proof, EMAIL, self._email_code())
		self.assertEqual(out["companies"], [])
		proof = patrao.verify_phone_proof(out["phone_proof"], with_email=True)
		self.assertEqual((proof.phone, proof.email, proof.challenge), (PHONE, EMAIL, CHALLENGE))

	def test_a_wrong_email_code_gives_nothing(self):
		api.request_email_code(self.proof, EMAIL)
		wrong = "000000" if self._email_code() != "000000" else "111111"
		self.assertEqual(_code_error(api.confirm_email, self.proof, EMAIL, wrong), "code_invalid")
		self.found.assert_not_called()

	def test_an_expired_or_forged_phone_proof_is_refused(self):
		body = {"phone": PHONE, "challenge": CHALLENGE, "for": "phone"}
		key = patrao._link_secret()
		for proof in (
			sign({**body, "expires_at": int(time.time()) - 1}, key),
			sign({**body, "expires_at": int(time.time()) + 60}, "outra"),
			sign({**body, "for": "outro", "expires_at": int(time.time()) + 60}, key),
		):
			self.assertEqual(_code_error(api.confirm_email, proof, EMAIL, "246810"), "phone_proof_expired")

	def test_email_codes_have_the_same_daily_limit(self):
		for _ in range(codes.DEST_LIMIT_PER_DAY):
			codes.create(EMAIL, codes.EMAIL, "135790")
		codes.forget(EMAIL, codes.EMAIL)
		self.assertEqual(_code_error(api.request_email_code, self.proof, EMAIL), "code_rate_limited")

	def test_the_directory_keeps_users_with_only_an_email(self):
		patrao.replace_directory(SITE, [{"email": " X@B.mz ", "phone": None}])
		self.assertEqual(
			frappe.db.get_value("MZ App Login", {"site": SITE}, ["email", "phone"]), ("x@b.mz", None)
		)


class TestAppSignup(FrappeTestCase):
	"""O registo da app sobre a API de registo do ai_saas, com o número e o email confirmados."""

	def setUp(self):
		frappe.local.response = frappe._dict()
		self.proof = patrao.sign_phone_proof(PHONE, CHALLENGE, EMAIL)

	def tearDown(self):
		frappe.db.rollback()

	def test_start_uses_what_was_proven_the_default_plan_and_30_days(self):
		with (
			patch.object(api.signup_api, "_start", return_value={"token": "T", "state": "continue"}) as start,
			patch.object(api, "default_plan", return_value="Plano"),
			patch.object(api, "accounts_for_email", return_value=[]),
			patch.object(api, "accounts_for_phone", return_value=[]),
			patch.object(frappe.db, "set_value") as set_value,
		):
			api.signup_start(self.proof, "Rosa Machel")
		self.assertEqual(start.call_args.args, ("Rosa Machel", EMAIL, PHONE))
		self.assertEqual(start.call_args.kwargs["plan"], "Plano")
		self.assertEqual(set_value.call_args.args[-2:], ("trial_days", patrao.APP_TRIAL_DAYS))

	def test_a_number_or_an_email_with_a_company_does_not_create_another(self):
		for phone_has, email_has in (([_account(SITE)], []), ([], [_account(SITE)])):
			with (
				patch.object(api, "accounts_for_phone", return_value=phone_has),
				patch.object(api, "accounts_for_email", return_value=email_has),
				patch.object(api.signup_api, "_start") as start,
			):
				self.assertEqual(
					_code_error(api.signup_start, self.proof, "Rosa Machel"), "email_has_company"
				)
			start.assert_not_called()

	def test_every_step_needs_the_email_confirmed(self):
		only_phone = patrao.sign_phone_proof(PHONE, CHALLENGE)
		with patch.object(api.signup_api, "_load") as load:
			for step, args in (
				(api.signup_start, ("Rosa Machel",)),
				(api.signup_company, ("T", "Rosa, Lda", "400000001", "normal", "Maputo")),
				(api.signup_submit, ("T",)),
				(api.signup_status, ("T",)),
			):
				self.assertEqual(_code_error(step, only_phone, *args), "phone_proof_expired", step.__name__)
		load.assert_not_called()

	def test_a_signup_of_another_phone_or_email_is_refused(self):
		for phone, email in (("258849990000", EMAIL), (PHONE, "outro@teste.mz")):
			other = frappe._dict(phone=phone, email=email)
			with patch.object(api.signup_api, "_load", return_value=other):
				self.assertRaises(frappe.PermissionError, api.signup_submit, self.proof, "T")

	def test_submit_generates_the_address_accepts_the_terms_and_submits(self):
		doc = frappe._dict(
			phone=PHONE, email=EMAIL, status="Started", company_name="Rosa, Lda", city="Maputo", plan="Plano"
		)
		with (
			patch.object(api.signup_api, "_load", return_value=doc),
			patch.object(api.signup_api, "_suggest_subdomain", return_value={"subdomain": "rosa"}),
			patch.object(api.signup_api, "_update") as update,
			patch.object(api.signup_api, "_submit", return_value={"state": "progress"}) as submit,
		):
			self.assertEqual(api.signup_submit(self.proof, "T"), {"state": "progress"})
		self.assertEqual(
			update.call_args.args, ("T", 3, {"subdomain": "rosa", "plan": "Plano", "terms_accepted": 1})
		)
		submit.assert_called_once_with("T")

	def test_status_complete_brings_the_proof_to_enter(self):
		account = _account("a.erp.mozeconomia.co.mz")
		with (
			patch.object(api.signup_api, "_load", return_value=frappe._dict(phone=PHONE, email=EMAIL)),
			patch.object(api.signup_api, "_status", return_value={"state": "complete"}),
			patch.object(api, "accounts_for_person", return_value=[account]),
		):
			out = api.signup_status(self.proof, "T")
		self.assertEqual(out["state"], "complete")
		(company,) = out["companies"]
		confirmed = open_entry(company["proof"], APP_SECRET, company["site"], KEY)
		self.assertEqual((confirmed["phone"], confirmed["email"]), (PHONE, EMAIL))

	def test_status_waits_until_the_company_reaches_the_directory(self):
		with (
			patch.object(api.signup_api, "_load", return_value=frappe._dict(phone=PHONE, email=EMAIL)),
			patch.object(api.signup_api, "_status", return_value={"state": "complete"}),
			patch.object(api, "accounts_for_person", return_value=[]),
		):
			self.assertEqual(api.signup_status(self.proof, "T")["state"], "progress")


class TestSupersededSignup(FrappeTestCase):
	def test_a_superseded_signup_is_finished_from_the_app(self):
		doc = frappe._dict(
			phone=PHONE,
			email=EMAIL,
			status="Superseded",
			company_name="Rosa, Lda",
			city="Maputo",
			plan="Plano",
		)
		with (
			patch.object(api.signup_api, "_load", return_value=doc),
			patch.object(api.signup_api, "_suggest_subdomain", return_value={"subdomain": "rosa"}),
			patch.object(api.signup_api, "_update") as update,
			patch.object(api.signup_api, "_submit", return_value={"state": "progress"}),
		):
			api.signup_submit(patrao.sign_phone_proof(PHONE, CHALLENGE, EMAIL), "T")
		update.assert_called_once()


class TestAccountantRequest(FrappeTestCase):
	"""Contratar contabilista: Oportunidade no CRM do cliente da conta, e a equipa avisada."""

	def setUp(self):
		frappe.local.response = frappe._dict()
		site = frappe.db.get_value(
			"MZ Tenant Provisioning", {"status": "Active", "contract": ["is", "set"]}, "site_name"
		)
		self.sub = site and patrao.subscription_for(site)
		if not self.sub or not patrao._customer_of(self.sub):
			self.skipTest("sem conta ativa com cliente neste site")

	def tearDown(self):
		frappe.db.rollback()

	def test_a_request_becomes_an_opportunity_of_the_customer_and_alerts_the_team(self):
		with patch("ai_saas.saas.alerts.notify_ops") as notify:
			name = patrao.accountant_request(
				self.sub.site_name,
				self.sub,
				"dono@a.mz",
				"Fiscalidade",
				"Rosa, Lda",
				"841230000",
				"Temos 2 funcionários",
			)
		opp = frappe.get_doc("Opportunity", name)
		self.assertEqual((opp.opportunity_from, opp.party_name), ("Customer", patrao._customer_of(self.sub)))
		self.assertFalse((opp.sales_stage or "").startswith("Cloud"))
		comment = frappe.db.get_value(
			"Comment", {"reference_name": name, "comment_type": "Comment"}, "content"
		)
		self.assertIn("Fiscalidade", comment)
		self.assertIn("Temos 2 funcionários", comment)
		notify.assert_called_once()
		self.assertIn("Rosa, Lda", notify.call_args.args[0])

	def test_the_endpoint_refuses_an_unknown_service_or_missing_contact(self):
		a, b = _linked(self.sub)
		for service, contact in (("Outro", "841230000"), ("Gestão", "1")):
			with a, b, self.assertRaises(frappe.ValidationError):
				connect.accountant_request(
					SITE,
					_signed(
						connect.accountant_request,
						user="dono@a.mz",
						service=service,
						company="Rosa",
						contact=contact,
					),
				)

	def test_the_endpoint_takes_the_new_services_and_those_of_older_apps(self):
		a, b = _linked(self.sub)
		for service in ("Contabilidade e Fiscalidade", "BPO Financeiro", "Folha salarial"):
			with (
				a,
				b,
				patch.object(connect, "_limit"),
				patch.object(frappe.db, "commit"),
				patch.object(patrao, "accountant_request", return_value="OPP") as request,
			):
				connect.accountant_request(
					SITE,
					_signed(
						connect.accountant_request,
						user="dono@a.mz",
						service=service,
						company="Rosa",
						contact="841230000",
					),
				)
			self.assertEqual(request.call_args.args[3], service)

	def test_the_team_is_told_on_whatsapp_after_the_request_is_saved(self):
		with patch("ai_saas.saas.alerts.notify_ops"), patch.object(frappe, "enqueue") as enqueue:
			patrao.accountant_request(SITE, None, "a@b.mz", "BPO Financeiro", "Rosa", "841230000")
		self.assertEqual(enqueue.call_args.args[0], "ai_saas.saas.notices.tell_team")
		self.assertTrue(enqueue.call_args.kwargs["enqueue_after_commit"])

	def test_the_team_notice_has_its_own_number_and_template(self):
		with (
			patch.object(notices, "_account", return_value={"name": "Suporte"}),
			patch.object(notices, "post_to_meta", return_value=None) as post,
		):
			# A Meta recusou (por exemplo, o modelo por aprovar): não levanta erro nem fica registo.
			self.assertIsNone(notices.tell_team("BPO Financeiro", "Rosa, Lda", "841230000"))
		body = post.call_args.args[1]
		self.assertEqual((body["to"], body["template"]["name"]), ("258874444645", "patrao_pedido_servico"))
		values = [p["text"] for p in body["template"]["components"][0]["parameters"]]
		self.assertEqual(values, ["BPO Financeiro", "Rosa, Lda", "841230000"])

	def test_no_site_can_ask_for_the_team_notice(self):
		with self.assertRaises(frappe.ValidationError):
			notices.send(SITE, notices.TEAM_REQUEST, "258841230000", ["a", "b", "c"])

	def test_a_site_without_a_subscription_alerts_the_team_and_leaves_the_crm_alone(self):
		before = frappe.db.count("Opportunity")
		with patch("ai_saas.saas.alerts.notify_ops") as notify:
			name = patrao.accountant_request(SITE, None, "equipa@b.mz", "Gestão", "Rosa", "841230000")
		self.assertIsNone(name)
		notify.assert_called_once()
		self.assertIn(SITE, notify.call_args.args[1])
		self.assertEqual(frappe.db.count("Opportunity"), before)


class TestReviewLogin(CodesCase):
	"""O código fixo (revisão das lojas e testes locais) também serve na porta de entrada."""

	def setUp(self):
		super().setUp()
		conf = patch.dict(
			frappe.local.conf,
			{"mz_app_review_login": {"phone": "84 123 0000", "code": "135790", "email": EMAIL}},
		)
		conf.start()
		self.addCleanup(conf.stop)

	def test_the_fixed_code_enters_like_any_other_and_no_message_goes_out(self):
		account = _account(SITE)
		with (
			patch.object(api, "accounts_for_person", return_value=[account]),
			patch.object(api, "send_code") as send,
			patch.object(api, "send_email_code") as mail,
			patch.object(api.signup_api, "_limit"),
		):
			self.assertEqual(api.request_code(PHONE)["channel"], "review")
			proof = api.verify_code(PHONE, "135790", CHALLENGE)["phone_proof"]
			api.request_email_code(proof, EMAIL)
			(company,) = api.confirm_email(proof, EMAIL, "135790")["companies"]
			mail.assert_not_called()
			api.request_email_code(proof, "outro@teste.mz")  # outro email: código a sério
			mail.assert_called_once()
		send.assert_not_called()
		self.assertEqual(company["site"], SITE)


class TestLinkedSite(FrappeTestCase):
	"""Um site tem Patrão se está no bench e tem a sua chave no seu site_config. Nada mais conta."""

	def setUp(self):
		self.bench = tempfile.TemporaryDirectory()
		self._write("com.chave", mz_app_secret=KEY, host_name="https://com.chave.mz/")
		self._write("sem.endereco", mz_app_secret=KEY)
		self._write("sem.chave", host_name="https://sem.chave.mz")
		with open(os.path.join(self.bench.name, "common_site_config.json"), "w") as f:
			json.dump({"mz_app_secret": "comum"}, f)
		self.path = patch.object(frappe.local, "sites_path", self.bench.name)
		self.path.start()

	def tearDown(self):
		self.path.stop()
		self.bench.cleanup()

	def _write(self, site, **conf):
		os.mkdir(os.path.join(self.bench.name, site))
		with open(os.path.join(self.bench.name, site, "site_config.json"), "w") as f:
			json.dump(conf, f)

	def test_the_key_and_the_address_come_from_the_site(self):
		site = patrao.linked_site("com.chave")
		self.assertEqual((site.secret, site.url), (KEY, "https://com.chave.mz"))
		self.assertEqual(patrao.linked_site("sem.endereco").url, "https://sem.endereco")

	def test_without_its_own_key_a_site_is_not_linked(self):
		self.assertIsNone(patrao.linked_site("sem.chave"))  # nem com uma no common_site_config

	def test_a_name_outside_the_bench_never_reaches_the_disk(self):
		with patch.object(patrao, "_own_config") as read:
			for name in ("outro.mz", "../com.chave", "./com.chave", "com.chave/", "", None):
				self.assertIsNone(patrao.linked_site(name), name)
		read.assert_not_called()


class TestAccounts(FrappeTestCase):
	"""As empresas de um telemóvel: a lista diz onde está, a chave diz se tem Patrão, a
	subscrição (quando há) diz se está suspensa."""

	def setUp(self):
		patrao.replace_directory(SITE, [{"email": "a@b.mz", "phone": PHONE, "company": "Rosa, Lda"}])

	def tearDown(self):
		frappe.db.rollback()

	def _accounts(self, sub, site=SITE):
		a, b = _linked(sub, site)
		with a, b:
			return [x for x in patrao.accounts_for_phone(PHONE) if x["site"].name == SITE]

	def test_a_site_without_a_subscription_opens_like_any_other(self):
		(account,) = self._accounts(None)
		self.assertEqual((account["company"], account["suspended"]), ("Rosa, Lda", False))

	def test_the_number_and_the_email_must_be_the_same_persons(self):
		people = [
			{"email": "a@b.mz", "phone": PHONE, "company": "Rosa, Lda"},
			{"email": "c@b.mz", "phone": "258841239999", "company": "Rosa, Lda"},
			{"email": "d@b.mz", "phone": None, "company": "Rosa, Lda"},
		]
		patrao.replace_directory(SITE, people)
		a, b = _linked(None, SITE)
		with a, b:
			found = {
				e: len(patrao.accounts_for_person(PHONE, e)) for e in ("a@b.mz", "c@b.mz", "d@b.mz", "x@b.mz")
			}
		self.assertEqual(found, {"a@b.mz": 1, "c@b.mz": 0, "d@b.mz": 1, "x@b.mz": 0})

	def test_two_people_with_the_number_are_one_company(self):
		people = [{"email": u, "phone": PHONE, "company": "Rosa, Lda"} for u in ("a@b.mz", "c@b.mz")]
		patrao.replace_directory(SITE, people)
		self.assertEqual(len(self._accounts(None)), 1)

	def test_only_active_and_suspended_subscriptions_show(self):
		self.assertFalse(self._accounts(_sub())[0]["suspended"])
		self.assertTrue(self._accounts(_sub(status="Suspended"))[0]["suspended"])
		for status in ("Queued", "Creating Site", "Archived", "Failed"):
			self.assertEqual(self._accounts(_sub(status=status)), [], status)

	def test_a_site_without_the_key_does_not_show(self):
		self.assertEqual(self._accounts(_sub(), site="outro.mz"), [])


class TestConnect(FrappeTestCase):
	"""Os pedidos dos sites (ai_saas.api.connect): só assinados, uma vez, e cada um por si."""

	ENDPOINTS = (
		connect.sync_directory,
		connect.account_state,
		connect.team_limit,
		connect.accountant_request,
		connect.send_code,
		connect.delete_account,
	)

	def setUp(self):
		frappe.local.response = frappe._dict()

	def tearDown(self):
		frappe.db.rollback()

	def _refused(self, endpoint, site, signed):
		with self.assertRaises(frappe.PermissionError) as refused:
			endpoint(site, signed)
		self.assertEqual(refused.exception.error_code, "signature_invalid")

	def test_every_endpoint_refuses_what_the_site_did_not_sign(self):
		a, b = _linked(_sub())
		with a, b:
			for endpoint in self.ENDPOINTS:
				self._refused(endpoint, SITE, _signed(endpoint, user="a@b.mz", key="outra"))
				self._refused(
					endpoint, SITE, _signed(endpoint, user="a@b.mz", expires_at=int(time.time()) - 1)
				)
				self._refused(endpoint, SITE, _signed(endpoint, user="a@b.mz", site="outro.mz"))
				self._refused(endpoint, "desligado.mz", _signed(endpoint, user="a@b.mz", site="desligado.mz"))
				self._refused(endpoint, SITE, "lixo")

	def test_a_request_only_serves_where_it_was_meant(self):
		a, b = _linked(_sub())
		with a, b:
			for asked in self.ENDPOINTS:
				for endpoint in self.ENDPOINTS:
					if endpoint is not asked:
						self._refused(endpoint, SITE, _signed(asked, user="a@b.mz", code="135790"))

	def test_a_request_serves_once(self):
		a, b = _linked()
		signed = _signed(connect.team_limit, user="a@b.mz")
		with a, b:
			connect.team_limit(SITE, signed)
			self._refused(connect.team_limit, SITE, signed)

	def test_a_request_about_a_person_says_who(self):
		a, b = _linked()
		with a, b:
			self._refused(connect.account_state, SITE, _signed(connect.account_state))

	def test_a_site_sends_its_own_list(self):
		rows = [{"email": "a@b.mz", "phone": PHONE, "company": "Rosa, Lda"}]
		a, b = _linked()
		with a, b, patch.object(patrao, "replace_directory", return_value=1) as replace:
			with patch.object(frappe.db, "commit"):
				self.assertEqual(
					connect.sync_directory(SITE, _signed(connect.sync_directory, rows=rows))["count"], 1
				)
		replace.assert_called_once_with(SITE, rows)

	def test_without_a_subscription_the_account_is_active_with_no_owner_or_limit(self):
		a, b = _linked()
		with a, b:
			state = connect.account_state(SITE, _signed(connect.account_state, user="a@b.mz"))
			self.assertEqual(
				connect.team_limit(SITE, _signed(connect.team_limit, user="a@b.mz")), {"allowed": 0}
			)
		self.assertEqual((state["state"], state["owner"], state["invoices"]), ("ativa", False, []))

	def test_the_plan_gives_the_team_limit(self):
		a, b = _linked(_sub())
		with a, b, patch("ai_saas.saas.activation.plan_users", return_value=4):
			self.assertEqual(
				connect.team_limit(SITE, _signed(connect.team_limit, user="a@b.mz")), {"allowed": 4}
			)


class TestReconcile(FrappeTestCase):
	"""Todos os dias o controlo relê a lista de cada site. O bench e a tabela real são simulados."""

	def _run(self, rows):
		def read(site):
			if isinstance(rows[site], Exception):
				raise rows[site]
			return rows[site]

		with (
			patch.object(patrao, "get_sites", return_value=[*rows, "sem.chave"]),
			patch.object(patrao, "linked_site", side_effect=lambda s: _site(s) if s in rows else None),
			patch.object(patrao, "_site_rows", side_effect=read),
			patch.object(patrao, "replace_directory") as replace,
			patch.object(frappe.db, "delete") as delete,
			patch.object(frappe.db, "commit"),
			patch.object(frappe.db, "rollback"),
			patch.object(frappe, "log_error") as log,
		):
			out = patrao.reconcile_directories()
		return out, replace, delete, log

	def test_every_linked_site_is_read_and_the_others_leave(self):
		out, replace, delete, log = self._run({"a.mz": [{"user": "x"}], "b.mz": []})
		self.assertEqual(out, {"done": 2, "failed": []})
		self.assertEqual([c.args for c in replace.call_args_list], [("a.mz", [{"user": "x"}]), ("b.mz", [])])
		delete.assert_called_once_with("MZ App Login", {"site": ("not in", ["a.mz", "b.mz"])})
		log.assert_not_called()

	def test_a_site_that_does_not_answer_keeps_its_list(self):
		out, replace, delete, log = self._run({"a.mz": ValueError("parado"), "b.mz": []})
		self.assertEqual((out["done"], len(out["failed"])), (1, 1))
		replace.assert_called_once_with("b.mz", [])
		self.assertIn("a.mz", delete.call_args.args[1]["site"][1])
		log.assert_called_once()

	def test_the_list_is_the_last_line_the_site_prints(self):
		out = 'aviso qualquer\n[{"user": "a@b.mz"}]\n'
		with patch.object(patrao, "run_cmd_capture", return_value=out) as run:
			self.assertEqual(patrao._site_rows(SITE), [{"user": "a@b.mz"}])
		self.assertEqual(run.call_args.args[0][-1], "mz_connect.directory.rows")
		with patch.object(patrao, "run_cmd_capture", return_value=""):
			self.assertEqual(patrao._site_rows(SITE), [])  # o bench não escreve uma lista vazia


class TestSiteKeysPatch(FrappeTestCase):
	"""A cópia da chave sai do controlo só onde o site tem a sua."""

	def tearDown(self):
		frappe.db.rollback()

	def test_only_the_copies_of_linked_sites_go(self):
		from frappe.utils.password import get_decrypted_password, set_encrypted_password

		from ai_saas.patches.v1 import site_keys_live_on_the_site as keys

		def stored(name):
			return get_decrypted_password(keys.DOCTYPE, name, keys.FIELD, raise_exception=False)

		for name in ("_T-ligado", "_T-desligado"):
			set_encrypted_password(keys.DOCTYPE, name, "copia", keys.FIELD)
		real = frappe.db.get_value

		def site_name(doctype, name=None, field=None, *args, **kwargs):
			if doctype == keys.DOCTYPE and field == "site_name":
				return name
			return real(doctype, name, field, *args, **kwargs)

		with (
			patch.object(frappe.db, "get_value", side_effect=site_name),
			patch.object(keys, "linked_site", side_effect=lambda s: s == "_T-ligado"),
			patch.object(frappe, "log_error") as log,
		):
			keys.execute()
		self.assertIsNone(stored("_T-ligado"))
		self.assertEqual(stored("_T-desligado"), "copia")
		self.assertIn("_T-desligado", log.call_args.kwargs["message"])
