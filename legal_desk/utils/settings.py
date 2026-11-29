import frappe
from frappe import _
from frappe.utils import cint, flt

from legal_desk.utils.calculations import WEEKDAYS

SETTINGS = "LegalDesk Settings"


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def setting(fieldname, default=None):
	value = get_settings().get(fieldname)
	return default if value in (None, "") else value


def settings_link() -> str:
	return '<a href="/desk/legaldesk-settings">' + _("LegalDesk Settings") + "</a>"


def erpnext_installed() -> bool:
	return "erpnext" in frappe.get_installed_apps()


def firm_name() -> str:
	return setting("firm_name") or "LegalDesk"


def billing_rules() -> tuple[float, str]:
	"""(billing increment in hours, rounding method)."""
	return flt(setting("billing_increment", 0.1)) or 0.1, setting("rounding", "Up")


def tax_rules() -> tuple[float, bool]:
	settings = get_settings()
	return flt(settings.tax_rate), bool(cint(settings.tax_on_expenses))


def _days(text) -> tuple:
	days = tuple(
		line.strip().title() for line in (text or "").splitlines() if line.strip().title() in WEEKDAYS
	)
	return days


def court_calendar(court: str | None) -> tuple[tuple, list]:
	"""(closed weekdays, holiday dates) of a court; the firm's default weekend when it has none."""
	weekend = _days(setting("court_weekend_days", "Saturday\nSunday")) or ("Saturday", "Sunday")
	holidays = []
	if court and frappe.db.exists("Legal Court", court):
		doc = frappe.get_cached_doc("Legal Court", court)
		weekend = _days(doc.weekend_days) or weekend
		holidays = [row.holiday_date for row in doc.holidays]
	return weekend, holidays
