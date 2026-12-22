"""App Patrão no controlo (ai_saas.saas.patrao, ai_saas.api.patrao): códigos de
entrada, bilhetes para as instâncias, diretório de telemóveis e envio do código.

Nenhuma instância é tocada: as contas de cada telemóvel são simuladas onde é preciso.
"""

import time
from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date, now_datetime

from ai_saas.api import patrao as api
from ai_saas.saas import patrao, whatsapp_code

PHONE = "258841230000"
SITE = "_teste-patrao.erp.mozeconomia.co.mz"


def _code_error(fn, *args):
	try:
		fn(*args)
	except frappe.ValidationError as exc:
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


class TestCodes(FrappeTestCase):
	def setUp(self):
		frappe.db.delete("MZ App Code", {"phone": PHONE})
		frappe.local.response = frappe._dict()

	def tearDown(self):
		frappe.db.delete("MZ App Code", {"phone": PHONE})
		frappe.db.commit()

	def test_a_right_code_verifies_once(self):
		code = patrao.create_code(PHONE)
		patrao.verify_code(PHONE, code)
		self.assertEqual(_code_error(patrao.verify_code, PHONE, code), "code_expired")

	def test_a_wrong_code_counts_down_and_then_locks(self):
		code = patrao.create_code(PHONE)
		wrong = "000000" if code != "000000" else "111111"
		for left in range(patrao.MAX_ATTEMPTS - 1, 0, -1):
			self.assertEqual(_code_error(patrao.verify_code, PHONE, wrong), "code_invalid")
			self.assertEqual(frappe.local.response.get("attempts_left"), left)
		self.assertEqual(_code_error(patrao.verify_code, PHONE, wrong), "code_attempts_exceeded")
		# Esgotado, nem o código certo passa.
		self.assertEqual(_code_error(patrao.verify_code, PHONE, code), "code_attempts_exceeded")

	def test_an_expired_code_is_refused(self):
		code = patrao.create_code(PHONE)
		frappe.db.set_value(
			"MZ App Code", {"phone": PHONE}, "expires_at", add_to_date(now_datetime(), minutes=-1)
		)
		self.assertEqual(_code_error(patrao.verify_code, PHONE, code), "code_expired")

	def test_a_new_code_cancels_the_previous_one(self):
		first = patrao.create_code(PHONE, fixed="111111")
		patrao.create_code(PHONE, fixed="222222")
		self.assertEqual(_code_error(patrao.verify_code, PHONE, first), "code_invalid")
		patrao.verify_code(PHONE, "222222")

	def test_asking_again_too_soon_is_refused(self):
		patrao.create_code(PHONE)
		self.assertEqual(_code_error(patrao.create_code, PHONE), "code_cooldown")

	def test_only_the_hash_is_stored(self):
		code = patrao.create_code(PHONE)
		stored = frappe.db.get_value("MZ App Code", {"phone": PHONE}, "code_hash")
		self.assertNotIn(code, stored)


class TestTickets(FrappeTestCase):
	def test_a_ticket_verifies_with_its_own_key_only(self):
		token = patrao.sign({"site": SITE, "user": "a@b.mz", "expires_at": int(time.time()) + 60}, "chave")
		self.assertEqual(patrao.verify_signed(token, "chave")["user"], "a@b.mz")
		self.assertIsNone(patrao.verify_signed(token, "outra"))
		self.assertIsNone(patrao.verify_signed(token[:-1] + ("1" if token[-1] == "0" else "0"), "chave"))
		self.assertIsNone(patrao.verify_signed("lixo", "chave"))

	def test_an_expired_ticket_is_refused(self):
		token = patrao.sign({"site": SITE, "expires_at": int(time.time()) - 1}, "chave")
		self.assertIsNone(patrao.verify_signed(token, "chave"))


class TestDirectory(FrappeTestCase):
	def tearDown(self):
		frappe.db.delete("MZ App Login", {"site": SITE})
		frappe.db.commit()

	def test_the_list_replaces_the_site_rows_and_drops_bad_ones(self):
		patrao.replace_directory(SITE, [{"user": "velho@b.mz", "phone": "258851110000"}])
		count = patrao.replace_directory(
			SITE,
			[
				{"user": "a@b.mz", "phone": "84 123 0000", "full_name": "A"},
				{"user": "a@b.mz", "phone": "841230000"},  # repetido
				{"user": "fixo@b.mz", "phone": "21 123 000"},
				{"user": "", "phone": "258861110000"},
			],
		)
		self.assertEqual(count, 1)
		rows = frappe.get_all("MZ App Login", filters={"site": SITE}, fields=["user", "phone"])
		self.assertEqual([(r.user, r.phone) for r in rows], [("a@b.mz", PHONE)])


class TestApi(FrappeTestCase):
	def setUp(self):
		frappe.db.delete("MZ App Code", {"phone": PHONE})
		frappe.local.response = frappe._dict()

	def tearDown(self):
		frappe.db.delete("MZ App Code", {"phone": PHONE})
		frappe.db.commit()

	def test_a_new_number_also_gets_a_code_with_the_signup_message(self):
		with (
			patch.object(api, "accounts_for_phone", return_value=[]),
			patch.object(api, "send_code", return_value="sms") as send,
		):
			out = api.request_code("84 123 0000")
		self.assertEqual((out["sent"], out["channel"]), (True, "sms"))
		self.assertTrue(send.call_args.kwargs["new"])

	def test_a_new_number_gets_a_phone_proof_and_no_companies(self):
		patrao.create_code(PHONE, fixed="246810")
		with patch.object(api, "accounts_for_phone", return_value=[]):
			out = api.verify_code(PHONE, "246810")
		self.assertEqual(out["companies"], [])
		self.assertEqual(patrao.verify_phone_proof(out["phone_proof"]), PHONE)

	def test_an_invalid_number_is_refused(self):
		self.assertEqual(_code_error(api.request_code, "12345"), "phone_invalid")

	def test_verify_returns_a_ticket_per_company_and_none_when_suspended(self):
		active = frappe._dict(
			name="P1", site_name="a.erp.mozeconomia.co.mz", customer_name="A, Lda", status="Active"
		)
		suspended = frappe._dict(
			name="P2", site_name="b.erp.mozeconomia.co.mz", customer_name="B, Lda", status="Suspended"
		)
		accounts = [{"prov": active, "user": "a@b.mz"}, {"prov": suspended, "user": "a@b.mz"}]
		patrao.create_code(PHONE, fixed="246810")
		with (
			patch.object(api, "accounts_for_phone", return_value=accounts),
			patch.object(patrao, "site_secret", return_value="chave"),
		):
			out = api.verify_code(PHONE, "246810")
		first, second = out["companies"]
		payload = patrao.verify_signed(first["ticket"], "chave")
		self.assertEqual((payload["site"], payload["user"]), ("a.erp.mozeconomia.co.mz", "a@b.mz"))
		self.assertEqual((second["suspended"], second["ticket"]), (True, None))

	def test_sync_needs_the_site_key(self):
		prov = frappe._dict(name="P1", site_name=SITE)
		signed = patrao.sign({"site": SITE, "rows": [], "expires_at": int(time.time()) + 60}, "outra")
		with (
			patch.object(api, "_prov_for_site", return_value=prov),
			patch.object(api, "site_secret", return_value="chave"),
		):
			self.assertRaises(frappe.PermissionError, api.sync_directory, SITE, signed)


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


class TestDeleteAccount(FrappeTestCase):
	"""O dono apaga a conta inteira (suspensão sem email de dívida e um registo na
	fila de revisão); um membro da equipa só o seu acesso."""

	PROV = frappe._dict(name="P1", site_name=SITE, customer_name="A, Lda", status="Active", contract="C1")

	def setUp(self):
		frappe.db.delete("MZ App Code", {"phone": PHONE})
		frappe.local.response = frappe._dict()

	def tearDown(self):
		frappe.db.delete("MZ App Code", {"phone": PHONE})
		frappe.db.commit()

	def _signed(self, **extra):
		return patrao.sign(
			{"site": SITE, "user": "dono@a.mz", "expires_at": int(time.time()) + 60, **extra}, "chave"
		)

	def _patched(self, owner):
		return (
			patch.object(api, "_prov_for_site", return_value=self.PROV),
			patch.object(api, "site_secret", return_value="chave"),
			patch.object(api, "phone_for", return_value=PHONE),
			patch.object(api, "is_owner", return_value=owner),
		)

	def test_the_code_goes_to_the_users_own_phone(self):
		a, b, c, d = self._patched(owner=True)
		with a, b, c, d, patch.object(api, "send_code", return_value="whatsapp") as send:
			out = api.request_delete_code(SITE, self._signed())
		self.assertEqual(send.call_args.args[0], PHONE)
		self.assertEqual(send.call_args.args[2], patrao.DELETE_PURPOSE)
		self.assertTrue(out["owner"])

	def test_the_owner_deletes_the_whole_account(self):
		patrao.create_code(PHONE, patrao.DELETE_PURPOSE, fixed="135790")
		a, b, c, d = self._patched(owner=True)
		with a, b, c, d, patch.object(api, "delete_account_on_request") as delete:
			out = api.confirm_delete(SITE, self._signed(code="135790"))
		self.assertEqual(out["scope"], "account")
		delete.assert_called_once()

	def test_a_team_member_only_loses_their_access(self):
		patrao.create_code(PHONE, patrao.DELETE_PURPOSE, fixed="135790")
		a, b, c, d = self._patched(owner=False)
		with a, b, c, d, patch.object(api, "delete_account_on_request") as delete:
			out = api.confirm_delete(SITE, self._signed(code="135790"))
		self.assertEqual(out["scope"], "user")
		delete.assert_not_called()

	def test_a_wrong_code_deletes_nothing(self):
		patrao.create_code(PHONE, patrao.DELETE_PURPOSE, fixed="135790")
		a, b, c, d = self._patched(owner=True)
		with a, b, c, d, patch.object(api, "delete_account_on_request") as delete:
			self.assertEqual(
				_code_error(api.confirm_delete, SITE, self._signed(code="000000")), "code_invalid"
			)
		delete.assert_not_called()

	def test_a_login_code_does_not_delete(self):
		patrao.create_code(PHONE, "Login", fixed="135790")
		a, b, c, d = self._patched(owner=True)
		with a, b, c, d, patch.object(api, "delete_account_on_request") as delete:
			self.assertEqual(
				_code_error(api.confirm_delete, SITE, self._signed(code="135790")), "code_expired"
			)
		delete.assert_not_called()

	def test_the_request_must_be_signed_by_the_site(self):
		bad = patrao.sign({"site": SITE, "user": "dono@a.mz", "expires_at": int(time.time()) + 60}, "outra")
		a, b, c, d = self._patched(owner=True)
		with a, b, c, d:
			self.assertRaises(frappe.PermissionError, api.confirm_delete, SITE, bad)

	def test_deleting_suspends_quietly_and_leaves_a_review(self):
		contract = frappe.db.get_value(
			"Contract", {"party_type": "Customer"}, ["name", "party_name"], as_dict=True
		)
		if not contract:
			self.skipTest("sem contratos neste site")
		prov = frappe._dict(
			name="P1", site_name=SITE, customer_name="A, Lda", status="Active", contract=contract.name
		)
		with (
			patch("ai_saas.saas.tenant_lifecycle.suspend") as suspend,
			patch("ai_saas.saas.alerts.notify_ops") as notify,
		):
			patrao.delete_account_on_request(prov, "dono@a.mz")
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

	def test_site_suspended_says_only_yes_or_no(self):
		with patch.object(api, "_prov_for_site", return_value=frappe._dict(status="Suspended")):
			self.assertEqual(api.site_suspended("A.erp.mozeconomia.co.mz"), {"suspended": True})
		with patch.object(api, "_prov_for_site", return_value=None):
			self.assertEqual(api.site_suspended("nao-existe"), {"suspended": False})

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


class TestLinkPhoneByEmail(FrappeTestCase):
	"""Quem já usa o MozEconomia Cloud sem telemóvel no utilizador: depois do código do
	telemóvel (a prova), prova o email e recebe bilhetes com `set_phone`."""

	PROV = frappe._dict(
		name="P1", site_name="a.erp.mozeconomia.co.mz", customer_name="A, Lda", status="Active"
	)

	def setUp(self):
		frappe.local.response = frappe._dict()
		self._clean()
		self.proof = patrao.sign_phone_proof(PHONE)
		self.accounts = patch.object(
			api, "accounts_for_email", return_value=[{"prov": self.PROV, "user": "a@b.mz"}]
		)
		self.mail = patch.object(api, "send_email_code")
		self.accounts.start()
		self.sent_mail = self.mail.start()

	def tearDown(self):
		self.mail.stop()
		self.accounts.stop()
		self._clean()

	def _clean(self):
		frappe.db.delete("MZ App Code", {"email": EMAIL})
		frappe.db.delete("MZ App Login", {"site": SITE})
		frappe.db.commit()

	def _email_code(self):
		return self.sent_mail.call_args.args[1]

	def test_an_unknown_email_gets_the_same_answer_and_no_email(self):
		with patch.object(api, "accounts_for_email", return_value=[]):
			self.assertEqual(api.request_link_code(self.proof, "ninguem@teste.mz"), {"sent": True})
		self.sent_mail.assert_not_called()
		self.assertEqual(_code_error(api.request_link_code, self.proof, "sem-arroba"), "email_invalid")

	def test_no_email_is_sent_without_a_proven_phone(self):
		self.assertRaises(frappe.AuthenticationError, api.request_link_code, "falsa", EMAIL)
		self.sent_mail.assert_not_called()

	def test_the_email_code_gives_tickets_that_carry_the_phone(self):
		api.request_link_code(self.proof, EMAIL.upper())
		with patch.object(patrao, "site_secret", return_value="chave"):
			done = api.confirm_link(self.proof, EMAIL, self._email_code())
		payload = patrao.verify_signed(done["companies"][0]["ticket"], "chave")
		self.assertEqual((payload["user"], payload["set_phone"]), ("a@b.mz", PHONE))

	def test_a_wrong_email_code_gives_no_ticket(self):
		api.request_link_code(self.proof, EMAIL)
		wrong = "000000" if self._email_code() != "000000" else "111111"
		self.assertEqual(_code_error(api.confirm_link, self.proof, EMAIL, wrong), "code_invalid")

	def test_an_expired_or_forged_phone_proof_is_refused(self):
		expired = patrao.sign(
			{"phone": PHONE, "purpose": "phone", "expires_at": int(time.time()) - 1}, patrao._link_secret()
		)
		forged = patrao.sign(
			{"phone": PHONE, "purpose": "phone", "expires_at": int(time.time()) + 60}, "outra"
		)
		for proof in (expired, forged):
			self.assertRaises(frappe.AuthenticationError, api.confirm_link, proof, EMAIL, "246810")

	def test_email_codes_have_the_same_daily_limit(self):
		for _ in range(patrao.PHONE_LIMIT_PER_DAY):
			frappe.get_doc(
				{
					"doctype": "MZ App Code",
					"email": EMAIL,
					"purpose": patrao.LINK_PHONE_PURPOSE,
					"code_hash": "x",
					"expires_at": now_datetime(),
				}
			).insert(ignore_permissions=True)
		self.assertEqual(_code_error(api.request_link_code, self.proof, EMAIL), "code_rate_limited")

	def test_the_directory_keeps_users_with_only_an_email(self):
		patrao.replace_directory(SITE, [{"user": "x@b.mz", "email": " X@B.mz ", "phone": None}])
		self.assertEqual(
			frappe.db.get_value("MZ App Login", {"site": SITE}, ["email", "phone"]), ("x@b.mz", None)
		)


class TestAppSignup(FrappeTestCase):
	"""O registo da app sobre a API de registo do ai_saas, com o telemóvel provado."""

	def setUp(self):
		frappe.local.response = frappe._dict()
		self.proof = patrao.sign_phone_proof(PHONE)

	def tearDown(self):
		frappe.db.rollback()

	def test_start_uses_the_proven_phone_the_default_plan_and_30_days(self):
		with (
			patch.object(api.signup_api, "_start", return_value={"token": "T", "state": "continue"}) as start,
			patch.object(api, "default_plan", return_value="Plano"),
			patch.object(frappe.db, "set_value") as set_value,
		):
			api.signup_start(self.proof, "Rosa Machel", "rosa@teste.mz")
		self.assertEqual(start.call_args.args[2], PHONE)
		self.assertEqual(start.call_args.kwargs["plan"], "Plano")
		self.assertEqual(set_value.call_args.args[-2:], ("trial_days", patrao.APP_TRIAL_DAYS))

	def test_a_signup_of_another_phone_is_refused(self):
		other = frappe._dict(phone="258849990000")
		with patch.object(api.signup_api, "_load", return_value=other):
			self.assertRaises(frappe.PermissionError, api.signup_submit, self.proof, "T")

	def test_submit_generates_the_address_accepts_the_terms_and_submits(self):
		doc = frappe._dict(
			phone=PHONE, status="Started", company_name="Rosa, Lda", city="Maputo", plan="Plano"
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

	def test_status_complete_brings_the_owner_ticket(self):
		prov = frappe._dict(
			name="P1", site_name="a.erp.mozeconomia.co.mz", customer_name="A, Lda", status="Active"
		)
		with (
			patch.object(api.signup_api, "_load", return_value=frappe._dict(phone=PHONE)),
			patch.object(api.signup_api, "_status", return_value={"state": "complete"}),
			patch.object(api, "accounts_for_phone", return_value=[{"prov": prov, "user": "rosa@teste.mz"}]),
			patch.object(patrao, "site_secret", return_value="chave"),
		):
			out = api.signup_status(self.proof, "T")
		self.assertEqual(out["state"], "complete")
		self.assertEqual(
			patrao.verify_signed(out["companies"][0]["ticket"], "chave")["user"], "rosa@teste.mz"
		)

	def test_status_waits_until_the_company_reaches_the_directory(self):
		with (
			patch.object(api.signup_api, "_load", return_value=frappe._dict(phone=PHONE)),
			patch.object(api.signup_api, "_status", return_value={"state": "complete"}),
			patch.object(api, "accounts_for_phone", return_value=[]),
		):
			self.assertEqual(api.signup_status(self.proof, "T")["state"], "progress")


class TestTestCompany(FrappeTestCase):
	"""A empresa de teste: o próprio controlo, só pelo site_config, sem provisionamento."""

	CONF: ClassVar[dict] = {
		"mz_app_secret": "chave-teste",
		"mz_app_test_company": {
			"name": "MozEconomia (testes)",
			"logins": [{"phone": "84 000 0001", "code": "135790", "user": "teste@b.mz"}],
		},
	}

	def setUp(self):
		frappe.local.response = frappe._dict()
		self.conf = patch.dict(frappe.local.conf, self.CONF)
		self.conf.start()
		frappe.db.delete("MZ App Code", {"phone": "258840000001"})

	def tearDown(self):
		self.conf.stop()
		frappe.db.delete("MZ App Code", {"phone": "258840000001"})
		frappe.db.commit()

	def test_the_test_login_signs_in_with_its_fixed_code_and_no_message(self):
		with patch.object(api, "send_code") as send:
			self.assertEqual(api.request_code("840000001")["channel"], "review")
		send.assert_not_called()
		out = api.verify_code("840000001", "135790")
		(company,) = out["companies"]
		self.assertEqual((company["site"], company["name"]), (frappe.local.site, "MozEconomia (testes)"))
		payload = patrao.verify_signed(company["ticket"], "chave-teste")
		self.assertEqual((payload["site"], payload["user"]), (frappe.local.site, "teste@b.mz"))

	def test_without_the_site_key_there_is_no_test_company(self):
		with patch.dict(frappe.local.conf, {"mz_app_secret": None}):
			self.assertIsNone(patrao.test_prov())
			self.assertIsNone(patrao.test_login("258840000001"))

	def test_the_test_company_is_always_active(self):
		self.assertEqual(patrao.account_state(patrao.test_prov())["state"], "ativa")

	def test_a_fixed_code_still_counts_for_the_limits(self):
		for _ in range(patrao.PHONE_LIMIT_PER_DAY):
			patrao.create_code("258840000001", fixed="135790")
		self.assertEqual(
			_code_error(patrao.create_code, "258840000001", "Login", "135790"), "code_rate_limited"
		)


class TestSupersededSignup(FrappeTestCase):
	def test_a_superseded_signup_is_finished_from_the_app(self):
		doc = frappe._dict(
			phone=PHONE, status="Superseded", company_name="Rosa, Lda", city="Maputo", plan="Plano"
		)
		with (
			patch.object(api.signup_api, "_load", return_value=doc),
			patch.object(api.signup_api, "_suggest_subdomain", return_value={"subdomain": "rosa"}),
			patch.object(api.signup_api, "_update") as update,
			patch.object(api.signup_api, "_submit", return_value={"state": "progress"}),
		):
			api.signup_submit(patrao.sign_phone_proof(PHONE), "T")
		update.assert_called_once()


class TestLinkKeepsTheSecret(FrappeTestCase):
	"""O provisionamento grava o seu registo depois de ligar a instância: a chave tem de sobreviver."""

	def test_saving_the_provisioning_after_linking_keeps_the_secret(self):
		from ai_saas.saas import provisioning

		name = frappe.db.get_value("MZ Tenant Provisioning", {"status": "Active"}, "name")
		if not name:
			self.skipTest("sem provisionamento ativo neste site")
		prov = frappe.get_doc("MZ Tenant Provisioning", name)
		before = patrao.site_secret(name)

		def fake_link(prov_name):
			frappe.utils.password.set_encrypted_password(
				"MZ Tenant Provisioning", prov_name, "chave-nova", "app_secret"
			)
			return 1

		prov.app_secret = None  # como no provisionamento: o registo em memória não tem a chave
		with patch.object(patrao, "link_tenant", side_effect=fake_link):
			provisioning._step_link_patrao(prov)
		prov.save(ignore_permissions=True)
		self.assertEqual(patrao.site_secret(name), "chave-nova")
		frappe.db.rollback()
		if before:
			self.assertEqual(patrao.site_secret(name), before)


class TestTestCompanyIsSafe(FrappeTestCase):
	"""A empresa de teste é o controlo: nada pela app pode apagar ou desativar quem lá está."""

	def setUp(self):
		self.conf = patch.dict(frappe.local.conf, TestTestCompany.CONF)
		self.conf.start()

	def tearDown(self):
		self.conf.stop()

	def _signed(self, **extra):
		payload = {"site": frappe.local.site, "user": "teste@b.mz", "expires_at": int(time.time()) + 60}
		return patrao.sign({**payload, **extra}, "chave-teste")

	def test_no_delete_code_and_no_deletion_on_the_test_company(self):
		for endpoint in (api.request_delete_code, api.confirm_delete):
			with self.assertRaises(frappe.PermissionError) as refused:
				endpoint(frappe.local.site, self._signed(code="135790"))
			self.assertEqual(refused.exception.error_code, "test_company")

	def test_nobody_is_the_owner_of_the_test_company(self):
		self.assertFalse(patrao.is_owner(patrao.test_prov(), "teste@b.mz"))

	def test_control_users_are_never_linked_by_email(self):
		with patch.object(
			frappe,
			"get_all",
			return_value=[frappe._dict(site=frappe.local.site, user="a@b.mz", full_name="A")],
		):
			self.assertEqual(patrao.accounts_for_email("a@b.mz"), [])


class TestOwnCompany(FrappeTestCase):
	"""A empresa do controlo (MOZ ECONOMIA, SA em produção): a equipa entra pelo diretório,
	com o código enviado, como a de qualquer cliente. O diretório é simulado: as linhas
	reais deste site não são tocadas."""

	STAFF = "258840000002"
	CONF: ClassVar[dict] = {
		"mz_app_secret": "chave-controlo",
		"mz_app_test_company": None,
	}

	def setUp(self):
		frappe.local.response = frappe._dict()
		self.conf = patch.dict(frappe.local.conf, self.CONF)
		self.conf.start()
		self.rows = [frappe._dict(site=frappe.local.site, user="equipa@b.mz", full_name="Equipa")]
		real = frappe.get_all

		def get_all(doctype, *args, **kwargs):
			if doctype == "MZ App Login":
				phone = (kwargs.get("filters") or {}).get("phone")
				return [r for r in self.rows if phone == self.STAFF] if phone else []
			return real(doctype, *args, **kwargs)

		self.directory = patch.object(frappe, "get_all", side_effect=get_all)
		self.directory.start()
		frappe.db.delete("MZ App Code", {"phone": ("in", [self.STAFF, "258840000001"])})

	def tearDown(self):
		self.directory.stop()
		self.conf.stop()
		frappe.db.delete("MZ App Code", {"phone": ("in", [self.STAFF, "258840000001"])})
		frappe.db.commit()

	def _signed(self, **extra):
		payload = {"site": frappe.local.site, "user": "equipa@b.mz", "expires_at": int(time.time()) + 60}
		return patrao.sign({**payload, **extra}, "chave-controlo")

	def test_the_site_key_links_it_and_the_default_company_names_it(self):
		with patch.object(frappe.defaults, "get_global_default", return_value="MOZ ECONOMIA, SA"):
			self.assertEqual(patrao.own_prov().customer_name, "MOZ ECONOMIA, SA")
		with patch.dict(frappe.local.conf, {"mz_app_secret": None}):
			self.assertIsNone(patrao.own_prov())

	def test_staff_sign_in_with_a_sent_code(self):
		with patch.object(api, "send_code", return_value="whatsapp") as send:
			self.assertEqual(api.request_code("840000002")["channel"], "whatsapp")
		send.assert_called_once()
		self.assertFalse(send.call_args.kwargs.get("new"))  # mensagem de entrada, não de criar conta
		code = send.call_args.args[1]
		(company,) = api.verify_code("840000002", code)["companies"]
		self.assertEqual(company["name"], patrao.own_prov().customer_name)
		self.assertEqual(company["url"], f"https://{frappe.local.site}")
		payload = patrao.verify_signed(company["ticket"], "chave-controlo")
		self.assertEqual((payload["site"], payload["user"]), (frappe.local.site, "equipa@b.mz"))

	def test_a_number_outside_the_directory_has_no_company(self):
		with patch.object(api, "send_code", return_value="whatsapp") as send:
			api.request_code("840000003")
		self.assertTrue(send.call_args.kwargs.get("new"))
		self.assertEqual(patrao.accounts_for_phone("258840000003"), [])
		frappe.db.delete("MZ App Code", {"phone": "258840000003"})

	def test_without_the_site_key_staff_do_not_enter(self):
		with patch.dict(frappe.local.conf, {"mz_app_secret": None}):
			self.assertEqual(patrao.accounts_for_phone(self.STAFF), [])

	def test_the_control_sends_its_own_directory(self):
		rows = [{"user": "equipa@b.mz", "phone": self.STAFF, "full_name": "Equipa"}]
		signed = patrao.sign(
			{"site": frappe.local.site, "rows": rows, "expires_at": int(time.time()) + 60}, "chave-controlo"
		)
		with patch.object(api, "replace_directory", return_value=1) as replace:
			api.sync_directory(frappe.local.site, signed)
		replace.assert_called_once_with(frappe.local.site, rows)
		with self.assertRaises(frappe.PermissionError):
			api.sync_directory(frappe.local.site, patrao.sign({"site": frappe.local.site}, "outra"))

	def test_always_active_without_owner_plan_or_limits(self):
		prov = patrao.own_prov()
		self.assertEqual(patrao.account_state(prov)["state"], "ativa")
		self.assertFalse(patrao.is_owner(prov, "equipa@b.mz"))
		self.assertEqual(api.team_limit(frappe.local.site, self._signed())["allowed"], 0)
		state = api.account_state(frappe.local.site, self._signed())
		self.assertEqual((state["state"], state["owner"]), ("ativa", False))

	def test_nothing_in_the_app_deletes_accounts_or_access(self):
		for endpoint in (api.request_delete_code, api.confirm_delete):
			with self.assertRaises(frappe.PermissionError) as refused:
				endpoint(frappe.local.site, self._signed(code="000000"))
			self.assertEqual(refused.exception.error_code, "test_company")

	def test_no_accountant_opportunity_and_no_link_by_email(self):
		self.assertIsNone(patrao.accountant_request(patrao.own_prov(), "equipa@b.mz", "x", "y", "z"))
		self.rows[0].email = "equipa@b.mz"
		with patch.object(frappe, "get_all", return_value=self.rows):
			self.assertEqual(patrao.accounts_for_email("equipa@b.mz"), [])

	def test_the_test_login_still_works_and_is_not_listed_twice(self):
		test = {
			"name": "Testes",
			"logins": [{"phone": "84 000 0001", "code": "135790", "user": "equipa@b.mz"}],
		}
		with patch.dict(frappe.local.conf, {"mz_app_test_company": test}):
			self.assertEqual(len(patrao.accounts_for_phone(self.STAFF)), 1)
			(account,) = patrao.accounts_for_phone("258840000001")
			self.assertTrue(account["prov"].test)
			self.assertEqual(api.request_code("840000001")["channel"], "review")

	def test_the_address_is_https_by_its_name_and_the_lan_address_in_development(self):
		prov = patrao.own_prov()
		for host, url in (
			(frappe.local.site, f"https://{frappe.local.site}"),
			("192.168.1.107:8000", "http://192.168.1.107:8000"),
		):
			request = frappe._dict(host=host, host_url=f"http://{host}/")
			with patch.object(frappe.local, "request", request, create=True):
				self.assertEqual(api._company_url(prov), url)


class TestAccountantRequest(FrappeTestCase):
	"""Contratar contabilista: Oportunidade no CRM do cliente da conta, e a equipa avisada."""

	def setUp(self):
		self.prov = frappe.db.get_value(
			"MZ Tenant Provisioning",
			{"status": "Active", "contract": ["is", "set"]},
			["name", "site_name", "contract"],
			as_dict=True,
		)
		if not self.prov or not patrao._customer_of(self.prov):
			self.skipTest("sem conta ativa com cliente neste site")
		self.prov = patrao._prov_for_site(self.prov.site_name)

	def tearDown(self):
		frappe.db.rollback()

	def test_a_request_becomes_an_opportunity_of_the_customer_and_alerts_the_team(self):
		with patch("ai_saas.saas.alerts.notify_ops") as notify:
			name = patrao.accountant_request(
				self.prov, "Administrator", "Fiscalidade", "Rosa, Lda", "841230000", "Temos 2 funcionários"
			)
		opp = frappe.get_doc("Opportunity", name)
		self.assertEqual((opp.opportunity_from, opp.party_name), ("Customer", patrao._customer_of(self.prov)))
		self.assertFalse((opp.sales_stage or "").startswith("Cloud"))
		comment = frappe.db.get_value(
			"Comment", {"reference_name": name, "comment_type": "Comment"}, "content"
		)
		self.assertIn("Fiscalidade", comment)
		self.assertIn("Temos 2 funcionários", comment)
		notify.assert_called_once()
		self.assertIn("Rosa, Lda", notify.call_args.args[0])

	def test_the_endpoint_refuses_an_unknown_service_or_missing_contact(self):
		with patch.object(
			api,
			"_signed_from_site",
			return_value=(
				self.prov,
				{"user": "Administrator", "service": "Outro", "company": "Rosa", "contact": "841230000"},
			),
		):
			with self.assertRaises(frappe.ValidationError):
				api.accountant_request(self.prov.site_name, "x")
		with patch.object(
			api,
			"_signed_from_site",
			return_value=(
				self.prov,
				{"user": "Administrator", "service": "Gestão", "company": "Rosa", "contact": "1"},
			),
		):
			with self.assertRaises(frappe.ValidationError):
				api.accountant_request(self.prov.site_name, "x")

	def test_the_test_company_does_not_fill_the_crm(self):
		with patch.dict(frappe.local.conf, TestTestCompany.CONF):
			before = frappe.db.count("Opportunity")
			self.assertIsNone(
				patrao.accountant_request(patrao.test_prov(), "teste@b.mz", "Gestão", "Rosa", "841230000")
			)
			self.assertEqual(frappe.db.count("Opportunity"), before)
