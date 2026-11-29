"""Shared base class: a fresh sample firm per test, rolled back afterwards."""

import frappe

try:
	from frappe.tests import IntegrationTestCase
except ImportError:  # Frappe 15 before the test classes were split out
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase

from legal_desk.tests.factories import reset_caches, sample_firm


class LegalDeskTestCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.firm = sample_firm()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		reset_caches()
