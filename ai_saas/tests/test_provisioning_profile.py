"""The signup's data reach the company at provisioning, without the web wizard."""

import unittest
from unittest.mock import patch

import frappe

from ai_saas.saas import provisioning as P


class TestApplyCompanyProfile(unittest.TestCase):
	def _run(self, **result):
		prov = frappe._dict(name="PROV-1", site_name="x.erp.mozeconomia.co.mz", log="")
		with patch.object(P, "run_cmd_capture", **result), patch.object(P, "notify_ops") as ops:
			P._step_apply_company_profile(prov)
		return prov, ops

	def test_the_result_is_the_last_line(self):
		prov, ops = self._run(return_value='Terms setup: created=10\n{"ok": true, "failed": []}\n')
		ops.assert_not_called()
		self.assertIn("Perfil aplicado", prov.log)

	def test_a_failed_step_is_reported_and_provisioning_goes_on(self):
		prov, ops = self._run(return_value='{"ok": false, "failed": ["Papel timbrado"]}')
		ops.assert_called_once()
		self.assertIn("Papel timbrado", prov.log)

	def test_a_command_that_fails_or_says_nothing_does_not_stop_the_account(self):
		for result in ({"side_effect": P.ProvisioningError("expirou")}, {"return_value": ""}, {"return_value": "null"}):
			_prov, ops = self._run(**result)
			ops.assert_called_once()

	def test_it_runs_after_the_profile_is_seeded(self):
		steps = P.PROVISIONING_STEPS
		self.assertEqual(
			steps.index(P._step_apply_company_profile), steps.index(P._step_seed_company_profile) + 1
		)
