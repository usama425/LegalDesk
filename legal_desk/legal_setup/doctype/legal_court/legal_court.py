# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from legal_desk.utils.calculations import WEEKDAYS


class LegalCourt(Document):
	def validate(self):
		days = [d.strip().title() for d in (self.weekend_days or "").splitlines() if d.strip()]
		wrong = [d for d in days if d not in WEEKDAYS]
		if wrong:
			frappe.throw(_("Unknown days: {0}. Write one weekday per line.").format(", ".join(wrong)))
		if len(days) >= 7:
			frappe.throw(_("A court must sit on at least one day of the week."))
		self.weekend_days = "\n".join(days)
		seen = set()
		for row in self.holidays:
			if row.holiday_date in seen:
				frappe.throw(_("Holiday row {0}: the date is listed twice.").format(row.idx))
			seen.add(row.holiday_date)
		self.holidays = sorted(self.holidays, key=lambda r: str(r.holiday_date))
		for index, row in enumerate(self.holidays, start=1):
			row.idx = index
