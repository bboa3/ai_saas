"""WhatsApp Notification for our numbers and our templates (docs/communication-copy-2027.md).

Two small gaps in frappe_whatsapp, closed here instead of copying its code:
- format_number only strips "+": numbers written "84 123 4567" would go out without the
  country code. mz_connect.phone.normalize_phone makes every one 258XXXXXXXXX.
- Template parameters can only be document fields. The copy needs a first name, an amount
  with currency, a suspension date… so before sending we set `mz_wa_*` attributes on the
  document; frappe_whatsapp reads parameters through doc.get_formatted(), which returns them.
  A WhatsApp Notification row with field_name "mz_wa_first_name" therefore just works.
"""

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, fmt_money, formatdate, getdate
from frappe_whatsapp.frappe_whatsapp.doctype.whatsapp_notification.whatsapp_notification import (
	WhatsAppNotification,
)
from mz_connect.phone import normalize_phone


class MZWhatsAppNotification(WhatsAppNotification):
	def format_number(self, number):
		return normalize_phone(number) if number else number

	def send_template_message(self, doc, phone_no=None, default_template=None, ignore_condition=False):
		if isinstance(doc, Document):
			if self.template and _opted_out(doc) and (
				frappe.db.get_value("WhatsApp Templates", self.template, "category") == "MARKETING"
			):
				return None  # "Parar mensagens": marketing stops, billing and account messages continue
			try:
				set_template_values(doc)
			except Exception:
				frappe.log_error(title=f"AI SaaS: WhatsApp values for {doc.doctype} {doc.name}")
		return super().send_template_message(
			doc, phone_no=phone_no, default_template=default_template, ignore_condition=ignore_condition
		)


def _opted_out(doc) -> bool:
	"""The lead answered "Parar mensagens" (Opportunity at Cloud - Unsubscribed)."""
	from ai_saas.saas.crm import STAGE_UNSUBSCRIBED, find_opportunity

	contract = None
	if doc.doctype == "Contract":
		contract = doc.name
	elif doc.doctype == "Sales Invoice":
		contract = frappe.db.get_value("Contract", {"party_name": doc.customer, "docstatus": 1}, "name")
	elif doc.doctype == "Subscription":
		contract = frappe.db.get_value("Contract", {"mz_linked_subscription": doc.name}, "name")
	opportunity = find_opportunity(contract) if contract else None
	return bool(opportunity) and frappe.db.get_value("Opportunity", opportunity, "sales_stage") == STAGE_UNSUBSCRIBED


def set_template_values(doc):
	"""The `mz_wa_*` values the templates use, per document type."""
	from ai_saas.utils.jinja import mz_first_name as first_name_of

	if doc.doctype == "Contract":
		doc.mz_wa_first_name = first_name_of(doc.get("mz_contact_name")) or doc.get("party_name")
		doc.mz_wa_company = doc.get("party_name") or ""
		doc.mz_wa_instance = doc.get("mz_tenant") or ""
		from ai_saas.saas.fixed_lines import annual_offer

		offer = annual_offer(doc.name) if doc.get("is_signed") else None
		doc.mz_wa_saving = offer.saving if offer else ""
	elif doc.doctype == "Sales Invoice":
		from ai_saas.saas.settings import get_settings

		doc.mz_wa_first_name = doc.get("customer_name") or doc.get("customer")
		doc.mz_wa_company = doc.get("customer_name") or doc.get("customer")
		doc.mz_wa_amount = fmt_money(doc.get("outstanding_amount") or doc.get("grand_total"), currency=doc.currency)
		doc.mz_wa_due = formatdate(doc.due_date) if doc.get("due_date") else ""
		if doc.get("due_date"):
			days = get_settings().overdue_days_to_suspend
			doc.mz_wa_suspend_on = formatdate(add_days(getdate(doc.due_date), days))
	elif doc.doctype == "Opportunity":
		from ai_saas.saas.crm import find_contract

		contract = find_contract(doc)
		c = frappe.db.get_value("Contract", contract, ["mz_contact_name", "party_name"], as_dict=True) if contract else None
		doc.mz_wa_first_name = first_name_of((c or {}).get("mz_contact_name") or doc.get("contact_display"))
		doc.mz_wa_company = (c or {}).get("party_name") or doc.get("customer_name") or doc.get("party_name")
	elif doc.doctype == "Subscription":
		cost = sum((p.get("qty") or 1) * (frappe.db.get_value("Subscription Plan", p.plan, "cost") or 0) for p in doc.plans)
		doc.mz_wa_company = frappe.db.get_value("Customer", doc.party, "customer_name") or doc.party
		doc.mz_wa_first_name = doc.mz_wa_company
		# After an invoice is issued the Subscription already points at the next period.
		doc.mz_wa_renews_on = formatdate(doc.current_invoice_start) if doc.get("current_invoice_start") else ""
		doc.mz_wa_amount = fmt_money(cost, currency="MZN")
