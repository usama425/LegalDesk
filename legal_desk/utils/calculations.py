"""LegalDesk business rules as pure functions.

Nothing here touches the database or Frappe, so each rule can be unit-tested on its own (see
tests/test_calculations.py). Rules that can refuse something return ``(code, message, args)`` tuples: the
code is stable for tests and callers, the message is an English template the Frappe layer translates with
``_(message).format(*args)``.
"""

import math
import re
import unicodedata
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from difflib import SequenceMatcher

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
OPEN_MATTER_STATUSES = ("Intake", "Open", "On Hold")
WITHDRAWALS = ("Transfer to Invoice", "Refund to Client", "Payment to Third Party")
FEE_LINES = ("Fee", "Fixed Fee", "Adjustment")


# ---------------------------------------------------------------------------------------------- basics
def money(value) -> float:
	"""Round half up to 2 decimals (what an accountant expects, unlike Python's banker's rounding)."""
	return float(Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def pct(part, whole, digits: int = 1) -> float:
	return round(100.0 * float(part or 0) / float(whole), digits) if whole else 0.0


def to_date(value) -> date | None:
	if value in (None, ""):
		return None
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	return date.fromisoformat(str(value)[:10])


def to_datetime(value) -> datetime | None:
	if value in (None, ""):
		return None
	if isinstance(value, datetime):
		return value
	if isinstance(value, date):
		return datetime(value.year, value.month, value.day)
	return datetime.fromisoformat(str(value).replace("T", " ").split(".")[0])


def to_time(value) -> time | None:
	"""Time fields come back as ``timedelta`` from the database, as ``str`` from forms."""
	if value in (None, ""):
		return None
	if isinstance(value, time):
		return value
	if isinstance(value, datetime):
		return value.time()
	if isinstance(value, timedelta):
		seconds = int(value.total_seconds()) % 86400
		return time(seconds // 3600, (seconds % 3600) // 60, seconds % 60)
	parts = [int(float(p)) for p in str(value).split(":")]
	parts += [0] * (3 - len(parts))
	return time(parts[0] % 24, parts[1], parts[2])


def short_time(value) -> str:
	value = to_time(value)
	return value.strftime("%H:%M") if value else ""


def combine(day, at) -> datetime:
	return datetime.combine(to_date(day), to_time(at) or time(0, 0))


def add_minutes(at, minutes: int) -> time:
	return (combine(date(2000, 1, 1), at) + timedelta(minutes=int(minutes or 0))).time()


def parse_day_list(text) -> list[int]:
	"""'7, 1,7' -> [7, 1]: unique positive whole numbers, largest first."""
	values = {int(p) for p in re.findall(r"\d+", str(text or "")) if int(p) > 0}
	return sorted(values, reverse=True)


# ---------------------------------------------------------------------------------------------- conflicts
STOPWORDS = {
	"the", "and", "of", "for", "a", "an",
	"ltd", "limited", "llc", "inc", "incorporated", "corp", "corporation", "co", "company", "plc", "pvt",
	"private", "pte", "sa", "ag", "gmbh", "bv", "nv", "llp", "lp", "pllc", "pc", "group", "holdings",
	"mr", "mrs", "ms", "miss", "dr", "sir",
}  # fmt: skip
CLIENT_SIDE = ("Client", "Related to Client")
SEVERITY = {
	"Direct Conflict": 4,
	"Former Client": 3,
	"Related Party": 2,
	"Possible Match": 1,
	"Existing Client": 0,
}


def name_tokens(name) -> list[str]:
	"""Lowercase words of a name without accents, punctuation, company suffixes or titles."""
	text = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
	text = text.replace("&", " and ")
	text = re.sub(r"\b([a-z])\.", r"\1", text)  # S.A. -> sa, L.L.C. -> llc
	words = re.findall(r"[a-z0-9]+", text)
	return [w for w in words if w not in STOPWORDS]


def normalize_name(name) -> str:
	return " ".join(name_tokens(name))


def similarity(a, b) -> int:
	"""0-100. Exact names after normalising score 100; otherwise the best of word-order-free fuzzy
	matching, shared words, one name contained in the other, and initials (IBM / International Business
	Machines). Conflict checks prefer a false alarm to a miss."""
	ta, tb = name_tokens(a), name_tokens(b)
	if not ta or not tb:
		return 0
	if ta == tb or sorted(ta) == sorted(tb):
		return 100
	sa, sb = set(ta), set(tb)
	fuzzy = SequenceMatcher(None, " ".join(sorted(sa)), " ".join(sorted(sb))).ratio() * 100
	shared = 100.0 * len(sa & sb) / len(sa | sb)
	small, big = (ta, tb) if len(sa) <= len(sb) else (tb, ta)
	contained = 0
	if set(small) <= set(big) and any(len(w) >= 3 for w in small):
		contained = 90 if len(set(small)) >= 2 else 85
	initials = 0
	if len(small) == 1 and len(small[0]) >= 2 and len(big) >= 2 and small[0] == "".join(w[0] for w in big):
		initials = 85
	return round(max(fuzzy, shared, contained, initials))


def classify_hit(term_role, source, client_status=None, adverse=False, matter_open=False) -> str:
	"""What a match means for the new matter.

	- The other side matches a current client: acting against your own client (direct conflict).
	- The new client matches someone adverse to a client on a live matter: also a direct conflict.
	- The other side matches a former client, or a company or person related to a client: review it.
	- Matches with our own side are informational (an existing client coming back)."""
	ours = term_role in CLIENT_SIDE
	if source in ("Client", "Client Alias"):
		if ours:
			return "Existing Client"
		if term_role == "Opposing Counsel":
			return "Possible Match"
		if client_status == "Active":
			return "Direct Conflict"
		if client_status == "Former Client":
			return "Former Client"
		return "Possible Match"
	if source == "Client Related Party":
		return "Possible Match" if ours else "Related Party"
	if source in ("Matter Party", "Party Alias") and adverse and ours:
		return "Direct Conflict" if matter_open else "Possible Match"
	return "Possible Match"


def find_hits(terms, index, threshold: int = 80) -> list[dict]:
	"""Compare each ``(name, role)`` in ``terms`` with each entry of ``index``.

	An index entry is a dict with name, source, reference_doctype, reference_name and optionally matter,
	matter_status, matched_role, client_status, adverse. Returns the best match per term and record, most
	serious first."""
	best = {}
	for term_name, term_role in terms:
		if not normalize_name(term_name):
			continue
		for entry in index:
			score = similarity(term_name, entry["name"])
			if score < threshold:
				continue
			kind = classify_hit(
				term_role,
				entry["source"],
				entry.get("client_status"),
				entry.get("adverse"),
				entry.get("matter_status") in OPEN_MATTER_STATUSES,
			)
			key = (
				term_name,
				entry.get("reference_doctype"),
				entry.get("reference_name"),
				entry.get("matter"),
			)
			hit = {
				"search_term": term_name,
				"term_role": term_role,
				"matched_name": entry["name"],
				"source": entry["source"],
				"reference_doctype": entry.get("reference_doctype"),
				"reference_name": entry.get("reference_name"),
				"matter": entry.get("matter"),
				"matter_status": entry.get("matter_status"),
				"matched_role": entry.get("matched_role"),
				"similarity": score,
				"conflict_type": kind,
			}
			current = best.get(key)
			if not current or (SEVERITY[kind], score) > (
				SEVERITY[current["conflict_type"]],
				current["similarity"],
			):
				best[key] = hit
	return sorted(
		best.values(), key=lambda h: (-SEVERITY[h["conflict_type"]], -h["similarity"], h["matched_name"])
	)


def check_outcome(hits) -> str:
	return "Possible Conflict" if any(SEVERITY[h["conflict_type"]] > 0 for h in hits) else "No Conflict Found"


# ---------------------------------------------------------------------------------------------- court days and deadlines
def is_court_day(day, weekend=("Saturday", "Sunday"), holidays=()) -> bool:
	day = to_date(day)
	return WEEKDAYS[day.weekday()] not in weekend and day not in {to_date(h) for h in holidays}


def roll_to_court_day(day, weekend=("Saturday", "Sunday"), holidays=(), step: int = 1) -> date:
	"""The day itself when the court sits, else the next (step 1) or previous (step -1) court day."""
	day = to_date(day)
	holidays = {to_date(h) for h in holidays}
	for _attempt in range(370):
		if WEEKDAYS[day.weekday()] not in weekend and day not in holidays:
			return day
		day += timedelta(days=step)
	raise ValueError("No court day within a year: check the court's closed days.")


def add_court_days(start, days: int, weekend=("Saturday", "Sunday"), holidays=()) -> date:
	"""Count ``days`` court days from ``start`` (negative counts backwards); the start day is day 0."""
	day = to_date(start)
	holidays = {to_date(h) for h in holidays}
	step = 1 if days >= 0 else -1
	left = abs(int(days))
	guard = 0
	while left:
		day += timedelta(days=step)
		guard += 1
		if guard > 3700:
			raise ValueError("No court day within ten years: check the court's closed days.")
		if WEEKDAYS[day.weekday()] not in weekend and day not in holidays:
			left -= 1
	return day


def deadline_due(
	trigger_date,
	days: int,
	count="Calendar Days",
	direction="After",
	weekend=("Saturday", "Sunday"),
	holidays=(),
	roll=True,
) -> date:
	"""Due date of a deadline rule: calendar days (moved off closed days when ``roll``) or court days."""
	sign = -1 if direction == "Before" else 1
	if count == "Court Days":
		return add_court_days(trigger_date, sign * int(days), weekend, holidays)
	due = to_date(trigger_date) + timedelta(days=sign * int(days))
	return roll_to_court_day(due, weekend, holidays, step=sign) if roll else due


def reminder_due(days_left: int, configured, sent) -> int | None:
	"""Which reminder (in days before) to send now, if any. Each is sent once; a late run still sends the
	nearest missed one, and nothing goes out after a closer reminder has been sent."""
	days = parse_day_list(configured) if isinstance(configured, str) else sorted(configured, reverse=True)
	sent = set(parse_day_list(sent) if isinstance(sent, str) else sent)
	if days_left < 0 or not days:
		return None
	pending = [d for d in days if d >= days_left and d not in sent]
	if not pending:
		return None
	pick = min(pending)
	if any(s <= pick for s in sent):
		return None
	return pick


def add_sent(sent, value) -> str:
	values = set(parse_day_list(sent)) | {int(value)}
	return ",".join(str(v) for v in sorted(values, reverse=True))


# ---------------------------------------------------------------------------------------------- time and rates
def round_hours(hours, increment=0.1, method="Up") -> float:
	"""Hours to bill in billing increments (0.1 = six minutes). Up: any part of an increment counts."""
	hours, increment = float(hours or 0), float(increment or 0)
	if hours <= 0:
		return 0.0
	if increment <= 0:
		return round(hours, 2)
	units = hours / increment
	units = (
		math.ceil(units - 1e-9)
		if method == "Up"
		else int(Decimal(str(units)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
	)
	return round(max(units, 1) * increment, 2)


def resolve_rate(
	timekeeper, standard_rate, matter_rate=None, overrides=None, default_rate=0
) -> tuple[float, str]:
	"""(rate, where it came from): the matter's rate for this timekeeper, then the matter's own hourly rate,
	then the timekeeper's standard rate, then the firm's default."""
	overrides = overrides or {}
	if overrides.get(timekeeper):
		return money(overrides[timekeeper]), "Matter rate for timekeeper"
	if matter_rate:
		return money(matter_rate), "Matter rate"
	if standard_rate:
		return money(standard_rate), "Standard rate"
	return money(default_rate), "Firm default"


def entry_value(hours, billable, rate, increment=0.1, method="Up") -> tuple[float, float]:
	"""(hours to bill, amount) of a time entry."""
	if not billable:
		return 0.0, 0.0
	billed = round_hours(hours, increment, method)
	return billed, money(billed * float(rate or 0))


def expense_amount(quantity, unit_cost, markup_percent=0) -> tuple[float, float]:
	"""(cost, amount to bill) of an expense."""
	cost = money(float(quantity or 0) * float(unit_cost or 0))
	return cost, money(cost * (1 + float(markup_percent or 0) / 100))


# ---------------------------------------------------------------------------------------------- invoices
def invoice_totals(lines, discount_percent=0, tax_rate=0, tax_on_expenses=False) -> dict:
	"""Fees (fee, fixed fee and adjustment lines) less the discount, plus expenses, plus tax."""
	fees = money(sum(float(l.get("amount") or 0) for l in lines if l.get("line_type") in FEE_LINES))
	expenses = money(sum(float(l.get("amount") or 0) for l in lines if l.get("line_type") == "Expense"))
	hours = round(sum(float(l.get("hours") or 0) for l in lines if l.get("line_type") == "Fee"), 2)
	discount = money(fees * min(max(float(discount_percent or 0), 0), 100) / 100)
	taxable = (fees - discount) + (expenses if tax_on_expenses else 0)
	tax = money(max(taxable, 0) * float(tax_rate or 0) / 100)
	return {
		"total_hours": hours,
		"fees_total": fees,
		"discount_amount": discount,
		"expenses_total": expenses,
		"tax_amount": tax,
		"grand_total": money(fees - discount + expenses + tax),
	}


def cap_adjustment(fee_cap, billed_before, fees_now) -> float:
	"""Negative adjustment that keeps a capped-fee matter within its cap (0 when under it)."""
	room = max(money(fee_cap) - money(billed_before), 0)
	return money(-(money(fees_now) - room)) if money(fees_now) > room else 0.0


def fixed_fee_remaining(fixed_fee, billed_before) -> float:
	return max(money(money(fixed_fee) - money(billed_before)), 0.0)


def invoice_status(docstatus, grand_total, settled, written_off, due_date, today) -> str:
	"""``settled`` = payments plus money applied from trust."""
	if docstatus == 0:
		return "Draft"
	if docstatus == 2:
		return "Cancelled"
	outstanding = money(money(grand_total) - money(settled) - money(written_off))
	if outstanding <= 0:
		return "Written Off" if money(written_off) > 0 else "Paid"
	if due_date and to_date(today) > to_date(due_date):
		return "Overdue"
	return "Partly Paid" if money(settled) > 0 else "Unpaid"


def aging_bucket(days_overdue: int) -> str:
	if days_overdue <= 0:
		return "Not Due"
	if days_overdue <= 30:
		return "1-30 Days"
	if days_overdue <= 60:
		return "31-60 Days"
	if days_overdue <= 90:
		return "61-90 Days"
	return "Over 90 Days"


# ---------------------------------------------------------------------------------------------- trust
def trust_effect(entry_type, amount) -> float:
	"""Change to a matter's trust balance: deposits add, everything else takes money out."""
	return money(amount) if entry_type == "Deposit" else -money(amount)


def trust_problem(balance, entry_type, amount, invoice_outstanding=None) -> tuple | None:
	"""Client money can never go below zero, and an invoice cannot be paid from trust beyond what it owes."""
	amount = money(amount)
	if amount <= 0:
		return ("AMOUNT", "The amount must be more than zero.", ())
	if entry_type in WITHDRAWALS and amount > money(balance):
		return ("OVERDRAWN", "Only {0} is held in trust for this matter.", (money(balance),))
	if (
		entry_type == "Transfer to Invoice"
		and invoice_outstanding is not None
		and amount > money(invoice_outstanding)
	):
		return ("TOO_MUCH", "The invoice only owes {0}.", (money(invoice_outstanding),))
	return None


# ---------------------------------------------------------------------------------------------- productivity
def target_hours(annual_target, start, end) -> float:
	"""The share of a yearly billable-hours target that falls in a period."""
	days = (to_date(end) - to_date(start)).days + 1
	return round(float(annual_target or 0) * max(days, 0) / 365.0, 1)


def utilization(billable_hours, target) -> float:
	return pct(billable_hours, target)


def realization(billed, standard_value) -> float:
	"""How much of the work's value at standard rates was actually billed."""
	return pct(billed, standard_value)


def collection_rate(collected, billed) -> float:
	return pct(collected, billed)


def budget_used(spent, budget) -> float:
	return pct(spent, budget)


# ---------------------------------------------------------------------------------------------- LEDES 1998B
LEDES_FIELDS = (
	"INVOICE_DATE", "INVOICE_NUMBER", "CLIENT_ID", "LAW_FIRM_MATTER_ID", "INVOICE_TOTAL", "BILLING_START_DATE",
	"BILLING_END_DATE", "INVOICE_DESCRIPTION", "LINE_ITEM_NUMBER", "EXP/FEE/INV_ADJ_TYPE",
	"LINE_ITEM_NUMBER_OF_UNITS", "LINE_ITEM_ADJUSTMENT_AMOUNT", "LINE_ITEM_TOTAL", "LINE_ITEM_DATE",
	"LINE_ITEM_TASK_CODE", "LINE_ITEM_EXPENSE_CODE", "LINE_ITEM_ACTIVITY_CODE", "TIMEKEEPER_ID",
	"LINE_ITEM_DESCRIPTION", "LAW_FIRM_ID", "LINE_ITEM_UNIT_COST", "TIMEKEEPER_NAME", "TIMEKEEPER_CLASSIFICATION",
	"CLIENT_MATTER_ID",
)  # fmt: skip
LEDES_CLASSIFICATION = {"Partner": "PT", "Associate": "AS", "Of Counsel": "OC", "Paralegal": "LA"}


def _ledes_text(value) -> str:
	"""No pipes, brackets or line breaks inside a LEDES field."""
	return re.sub(r"\s+", " ", re.sub(r"[\r\n|\[\]]+", " ", str(value or ""))).strip()


def _ledes_date(value) -> str:
	value = to_date(value)
	return value.strftime("%Y%m%d") if value else ""


def _ledes_amount(value) -> str:
	return f"{money(value):.2f}"


def ledes_1998b(invoice: dict, lines: list[dict]) -> str:
	"""An invoice as a LEDES 1998B file (the pipe-delimited e-billing format corporate clients ask for).

	1998B has no tax columns, so the file carries the pre-tax total; an invoice discount becomes an
	invoice-level fee adjustment line ("IF"), so the line totals always add up to INVOICE_TOTAL."""
	rows = []
	for line in lines:
		kind = {"Expense": "E", "Adjustment": "IF"}.get(line.get("line_type"), "F")
		if kind == "E":
			units, unit_cost = 1, money(line.get("amount"))
		elif kind == "IF":
			units, unit_cost = 0, 0
		else:
			units = float(line.get("hours") or 0) or 1
			unit_cost = money(line.get("rate")) if line.get("hours") else money(line.get("amount"))
		total = money(line.get("amount"))
		adjustment = money(total - units * unit_cost) if kind != "IF" else total
		rows.append(
			{
				"type": kind,
				"units": units,
				"adjustment": adjustment,
				"total": total,
				"date": line.get("entry_date") or invoice.get("invoice_date"),
				"task": line.get("task_code"),
				"expense": line.get("expense_code"),
				"activity": line.get("activity_code"),
				"timekeeper_id": line.get("timekeeper_id"),
				"description": line.get("description"),
				"unit_cost": unit_cost,
				"timekeeper_name": line.get("timekeeper_name"),
				"classification": LEDES_CLASSIFICATION.get(
					line.get("classification"), "OT" if line.get("timekeeper_id") else ""
				),
			}
		)
	discount = money(invoice.get("discount_amount"))
	if discount:
		rows.append(
			{"type": "IF", "units": 0, "adjustment": -discount, "total": -discount, "date": invoice.get("invoice_date"),
			 "description": f"Discount {invoice.get('discount_percent') or ''}%".replace(" %", "%"), "unit_cost": 0}
		)  # fmt: skip
	invoice_total = money(sum(r["total"] for r in rows))
	out = ["LEDES1998B[]", "|".join(LEDES_FIELDS) + "[]"]
	for number, row in enumerate(rows, start=1):
		units = row["units"]
		units_text = f"{units:.2f}".rstrip("0").rstrip(".") if isinstance(units, float) else str(units)
		values = [
			_ledes_date(invoice.get("invoice_date")),
			_ledes_text(invoice.get("invoice_number")),
			_ledes_text(invoice.get("client_id")),
			_ledes_text(invoice.get("matter_id")),
			_ledes_amount(invoice_total),
			_ledes_date(invoice.get("period_from")),
			_ledes_date(invoice.get("period_to")),
			_ledes_text(invoice.get("description")),
			str(number),
			row["type"],
			units_text,
			_ledes_amount(row["adjustment"]),
			_ledes_amount(row["total"]),
			_ledes_date(row["date"]),
			_ledes_text(row.get("task")),
			_ledes_text(row.get("expense")),
			_ledes_text(row.get("activity")),
			_ledes_text(row.get("timekeeper_id")),
			_ledes_text(row.get("description")),
			_ledes_text(invoice.get("law_firm_id")),
			_ledes_amount(row["unit_cost"]),
			_ledes_text(row.get("timekeeper_name")),
			_ledes_text(row.get("classification")),
			_ledes_text(invoice.get("client_matter_id")),
		]
		out.append("|".join(values) + "[]")
	return "\n".join(out) + "\n"
