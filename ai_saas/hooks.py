app_name = "ai_saas"
app_title = "AI SaaS"
app_publisher = "MozEconomia, SA"
app_description = "Gestão de marketing, contratos e clientes SaaS para MozEconomia Cloud"
app_email = "contacto@mozeconomia.co.mz"
app_license = "mit"
app_version = "1.0.0"

required_apps = ["erpnext", "erpnext_mz", "mz_connect"]

after_install = "ai_saas.install.after_install"
before_migrate = "ai_saas.install.before_migrate"
after_migrate = "ai_saas.install.after_migrate"
before_tests = "ai_saas.tests.helpers.before_tests"

override_doctype_class = {
	# An empty rendered body means "do not send" — see overrides/notification.py.
	"Notification": "ai_saas.overrides.notification.SilentWhenEmptyNotification",
	# 258-format numbers and the template values (first name, amount, dates) — see the module.
	"WhatsApp Notification": "ai_saas.overrides.whatsapp_notification.MZWhatsAppNotification",
}

doc_events = {
	"Contract": {
		"validate": "ai_saas.saas.contract_lifecycle.validate_contract_users",
		"on_submit": "ai_saas.saas.contract_lifecycle.on_contract_submitted",
		"on_update_after_submit": "ai_saas.saas.contract_lifecycle.on_contract_signed",
		"on_cancel": "ai_saas.saas.contract_lifecycle.on_contract_cancel",
	},
	"MZ Customer Feedback": {
		"after_insert": "ai_saas.saas.feedback.on_feedback_submit",
	},
	"Payment Entry": {
		"before_submit": "ai_saas.payment_entry.set_contact_email",
	},
	"Sales Invoice": {
		"before_submit": "ai_saas.sales_invoice.set_contact_mobile",
	},
	# Incoming WhatsApp (frappe_whatsapp webhook): link to the lead, activation requests,
	# opt-out, lost reasons, ToDos — saas/whatsapp.py.
	"WhatsApp Message": {
		"after_insert": "ai_saas.saas.whatsapp.on_incoming",
	},
}


scheduler_events = {
	"daily": [
		"ai_saas.saas.billing_monitor.flag_overdue_customers",
		"ai_saas.saas.tenant_lifecycle.process_lifecycle",
		"ai_saas.saas.usage_signals.collect_usage_snapshots",
		"ai_saas.multipay.tasks.expire_pending_payments",
		# Content layer 1 — the fiscal-deadline alert (window-based, skip-tolerant).
		"ai_saas.saas.fiscal_alerts.send_due_alerts",
		# WhatsApp moments on an Opportunity stage or a Subscription date (expired D+1/D+7, renewal).
		"ai_saas.saas.whatsapp.send_daily",
	],
	# App Patrão: relê os utilizadores de cada site. Um comando por site, por isso na fila longa.
	"daily_long": ["ai_saas.saas.patrao.reconcile_directories"],
	"hourly": [
		"ai_saas.saas.provisioning.retry_stuck_provisioning",
	],
	"cron": {
		# Multipay webhook fallback: a missed notification used to wait for the
		# daily run, i.e. a paying customer waited up to a day for confirmation.
		"*/10 * * * *": ["ai_saas.multipay.tasks.sync_pending_payments"],
	},
}

# Helpers available to Email Templates and Notifications (get_activation_url).
jinja = {"methods": "ai_saas.utils.jinja"}

# The guide-open beacon (content layer 2): inert unless the URL carries ?o=&t=.
web_include_js = ["/assets/ai_saas/js/guide_open.js"]

fixtures = [
	{"dt": "Custom Field", "filters": [["dt", "in", ["Contract", "Lead", "Opportunity", "Subscription Plan", "Web Page"]], ["module", "=", "AI SaaS"]]},
	{"dt": "Property Setter", "filters": [["name", "in", ["Contract-start_date-reqd", "WhatsApp Account-token-length"]]]},
	{"dt": "Notification", "filters": [["name", "like", "AI SaaS%"]]},
	{"dt": "Web Form", "filters": [["name", "in", ["cloud-feedback"]]]},
	{"dt": "Segment Intelligence Map"},
	{"dt": "AI N8N Configuration"},
]
