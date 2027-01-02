# Copyright (c) 2027, MozEconomia, SA
"""The annual offer quotes the annual plan of the contract's own tier, never the cheapest one."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from ai_saas.saas import fixed_lines

PLANS = {
	"Básico Mensal - MozEconomia Cloud": (1299, "Month", 1, 0),
	"Profissional Mensal - MozEconomia Cloud": (2999, "Month", 1, 0),
	"Premium Mensal - MozEconomia Cloud": (4499, "Month", 1, 0),
	"Premium Semestral - MozEconomia Cloud": (25000, "Month", 6, 0),
	"Corporativo Mensal - MozEconomia Cloud": (2999, "Month", 1, 1),
	"Premium Anual - MozEconomia Cloud": (44990, "Year", 1, 0),
	"Básico Anual - MozEconomia Cloud": (12990, "Year", 1, 0),
}
ANNUAL = [
	frappe._dict(name=n, cost=v[0], currency="MZN")
	for n, v in sorted(PLANS.items(), key=lambda kv: kv[1][0])
	if v[1] == "Year"
]


def _offer(plan):
	def get_value(doctype, name, fields=None, as_dict=False):
		if doctype == "Contract":
			return plan
		cost, interval, count, per_user = PLANS[name]
		return frappe._dict(cost=cost, currency="MZN", billing_interval=interval,
		                    billing_interval_count=count, mz_per_user=per_user)

	with patch.object(frappe.db, "get_value", side_effect=get_value), \
		patch.object(frappe, "get_all", return_value=ANNUAL), \
		patch.object(fixed_lines, "fmt_money", side_effect=lambda v, currency=None: f"{v:.0f}"):
		return fixed_lines.annual_offer("CT-1")


class TestAnnualOffer(FrappeTestCase):
	def test_premium_monthly_gets_premium_annual(self):
		o = _offer("Premium Mensal - MozEconomia Cloud")
		self.assertEqual((o.plan, o.annual, o.saving, o.current),
		                 ("Premium Anual - MozEconomia Cloud", "44990", "8998", "mensal"))

	def test_basico_monthly_gets_basico_annual(self):
		o = _offer("Básico Mensal - MozEconomia Cloud")
		self.assertEqual((o.plan, o.saving), ("Básico Anual - MozEconomia Cloud", "2598"))

	def test_semiannual_saving_uses_two_periods(self):
		o = _offer("Premium Semestral - MozEconomia Cloud")
		self.assertEqual((o.saving, o.current), ("5010", "semestral"))

	def test_tier_without_annual_plan_gets_nothing(self):
		# Before the fix this quoted Básico Anual (the cheapest) to a Profissional customer.
		self.assertIsNone(_offer("Profissional Mensal - MozEconomia Cloud"))

	def test_per_user_and_annual_plans_get_nothing(self):
		self.assertIsNone(_offer("Corporativo Mensal - MozEconomia Cloud"))
		self.assertIsNone(_offer("Premium Anual - MozEconomia Cloud"))
