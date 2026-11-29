"""Conflict of interest checks.

A check compares every name involved in a new instruction (the client, its related people and companies,
the other side and their lawyers) with the whole firm: every client with its other names and related
parties, and every party on every matter with theirs. The search runs over all matters regardless of who
asks (a conflict hidden behind an ethical wall is still a conflict), but matters the person asking may not
see are reported without their details.
"""

import frappe
from frappe import _
from frappe.utils import cint, get_link_to_form, now_datetime

from legal_desk.utils import calculations as calc
from legal_desk.utils.notify import notify
from legal_desk.utils.permissions import can_access_matter, has_any, is_managing_partner, timekeeper_for_user
from legal_desk.utils.settings import setting

DECIDED = ("Cleared", "Waived", "Declined")
SEARCHED = ("Possible Conflict", "No Conflict Found")


def _lines(text) -> list[str]:
	return [line.strip() for line in (text or "").splitlines() if line.strip()]


def build_index() -> list[dict]:
	index = []
	clients = {}
	for row in frappe.get_all("Legal Client", fields=["name", "client_name", "aliases", "status"]):
		clients[row.name] = row
		base = {"reference_doctype": "Legal Client", "reference_name": row.name, "client_status": row.status}
		index.append(
			{
				**base,
				"name": row.client_name,
				"source": "Client",
				"matched_role": _("Client ({0})").format(_(row.status)),
			}
		)
		for alias in _lines(row.aliases):
			index.append(
				{
					**base,
					"name": alias,
					"source": "Client Alias",
					"matched_role": _("Other name of client {0}").format(row.client_name),
				}
			)
	for row in frappe.get_all(
		"Legal Client Related Party",
		filters={"parenttype": "Legal Client"},
		fields=["parent", "party_name", "relationship"],
	):
		client = clients.get(row.parent)
		index.append(
			{
				"name": row.party_name,
				"source": "Client Related Party",
				"reference_doctype": "Legal Client",
				"reference_name": row.parent,
				"matched_role": _("{0} of client {1}").format(
					_(row.relationship), client.client_name if client else row.parent
				),
			}
		)
	for row in frappe.db.sql(
		"""select mp.parent as matter, mp.party, mp.role, mp.adverse, p.party_name, p.aliases,
			m.status as matter_status, m.client_name
		from `tabLegal Matter Party` mp
		join `tabLegal Party` p on p.name = mp.party
		join `tabLegal Matter` m on m.name = mp.parent
		where mp.parenttype = 'Legal Matter'""",
		as_dict=True,
	):
		role = _(row.role) + (" (" + _("adverse") + ")" if row.adverse else "")
		base = {
			"reference_doctype": "Legal Party",
			"reference_name": row.party,
			"matter": row.matter,
			"matter_status": row.matter_status,
			"adverse": cint(row.adverse),
			"matched_role": _("{0} against client {1}").format(role, row.client_name)
			if row.adverse
			else role,
		}
		index.append({**base, "name": row.party_name, "source": "Matter Party"})
		for alias in _lines(row.aliases):
			index.append({**base, "name": alias, "source": "Party Alias"})
	return index


def search_terms(doc) -> list[tuple]:
	terms, seen = [], set()
	for name, role in [(doc.prospective_client, "Client")] + [
		(t.party_name, t.role) for t in doc.search_terms
	]:
		key = (calc.normalize_name(name), role)
		if name and key[0] and key not in seen:
			seen.add(key)
			terms.append((name.strip(), role))
	return terms


def run_check(doc):
	if doc.status in DECIDED:
		frappe.throw(_("This check has been decided. Reopen it to search again."))
	hits = calc.find_hits(search_terms(doc), build_index(), cint(setting("conflict_threshold", 80)))
	doc.set("results", [])
	for hit in hits[:300]:
		if hit.get("matter") and not can_access_matter(hit["matter"], billing=True):
			hit = {
				**hit,
				"matter": None,
				"matched_role": _("{0} on a matter you cannot see: ask a managing partner").format(
					hit["matched_role"].split(" against ")[0]
				),
			}
		doc.append("results", hit)
	doc.hit_count = len([h for h in hits if calc.SEVERITY[h["conflict_type"]] > 0])
	doc.status = calc.check_outcome(hits)
	doc.checked_on = now_datetime()
	doc.flags.searching = True
	doc.save()
	return doc


def can_decide(doc, user=None) -> bool:
	user = user or frappe.session.user
	if is_managing_partner(user):
		return True
	return (
		bool(cint(setting("lawyers_can_clear")))
		and has_any("Legal Lawyer", user=user)
		and doc.requested_by != user
	)


def decide(doc, decision: str, notes: str | None = None):
	if decision not in DECIDED:
		frappe.throw(_("Choose Cleared, Waived or Declined."))
	if doc.status not in SEARCHED:
		frappe.throw(_("Run the check before deciding it."))
	if not can_decide(doc):
		frappe.throw(_("Only a managing partner can decide conflict checks."), frappe.PermissionError)
	notes = (notes or doc.decision_notes or "").strip()
	if decision == "Waived":
		if not doc.hit_count:
			frappe.throw(_("There is nothing to waive: clear the check instead."))
		if not doc.consent_document or not notes:
			frappe.throw(_("Attach the signed consent and explain the waiver first."), title=_("Waiver"))
	if decision == "Cleared" and doc.hit_count and not notes:
		frappe.throw(_("Explain why the possible matches are not conflicts."), title=_("Reasons Needed"))
	doc.status = decision
	doc.decision_notes = notes
	doc.decided_by = frappe.session.user
	doc.decided_on = now_datetime()
	doc.flags.deciding = True
	doc.save()
	if doc.requested_by and doc.requested_by != frappe.session.user:
		notify(
			[doc.requested_by],
			_("Conflict check {0} for {1}: {2}").format(doc.name, doc.prospective_client, _(decision)),
			notes,
			doc.doctype,
			doc.name,
		)
	return doc


def reopen(doc):
	if not is_managing_partner():
		frappe.throw(_("Only a managing partner can reopen a decided check."), frappe.PermissionError)
	if doc.matter and frappe.db.get_value("Legal Matter", doc.matter, "status") != "Intake":
		frappe.throw(
			_("Matter {0} is already open on this check.").format(
				get_link_to_form("Legal Matter", doc.matter)
			)
		)
	doc.status = "Draft"
	doc.decided_by = doc.decided_on = None
	doc.flags.deciding = True
	doc.save()
	return doc


def validate(doc):
	before = doc.get_doc_before_save()
	if not doc.requested_by:
		doc.requested_by = frappe.session.user
	if before and before.status in DECIDED and not doc.flags.deciding:
		changed = [t.party_name for t in doc.search_terms] != [t.party_name for t in before.search_terms] or (
			doc.prospective_client != before.prospective_client
		)
		if changed:
			frappe.throw(_("This check has been decided; its names cannot change. Start a new check."))
	if before and doc.status != before.status and not (doc.flags.searching or doc.flags.deciding):
		frappe.throw(_("Use the buttons to run or decide the check."))
	if not before and doc.status != "Draft" and not frappe.flags.in_legal_demo:
		doc.status = "Draft"
	if before and not doc.flags.searching and doc.status in SEARCHED:
		terms_changed = [(t.party_name, t.role) for t in doc.search_terms] != [
			(t.party_name, t.role) for t in before.search_terms
		]
		if terms_changed or doc.prospective_client != before.prospective_client:
			doc.status = "Draft"
			doc.set("results", [])
			doc.hit_count = 0


def matter_from_check(
	doc, responsible_lawyer: str, practice_area: str | None = None, matter_title: str | None = None
):
	"""A new matter (Intake) prepared from a cleared or waived check: the client and the other side come
	across, parties are created when they do not exist yet."""
	if doc.status not in ("Cleared", "Waived"):
		frappe.throw(_("The conflict check must be cleared or waived first."))
	if doc.matter and frappe.db.exists("Legal Matter", doc.matter):
		frappe.throw(
			_("Matter {0} was already created from this check.").format(
				get_link_to_form("Legal Matter", doc.matter)
			)
		)
	client = doc.client
	if not client:
		client = frappe.db.get_value("Legal Client", {"client_name": doc.prospective_client}, "name")
	if not client:
		new_client = frappe.get_doc(
			{"doctype": "Legal Client", "client_name": doc.prospective_client, "client_type": "Company"}
		)
		new_client.insert()
		client = new_client.name
	parties = []
	for term in doc.search_terms:
		if term.role not in ("Adverse Party", "Related to Adverse Party", "Opposing Counsel"):
			continue
		party = frappe.db.get_value("Legal Party", {"party_name": term.party_name}, "name")
		if not party:
			party_doc = frappe.get_doc(
				{
					"doctype": "Legal Party",
					"party_name": term.party_name,
					"party_type": "Law Firm" if term.role == "Opposing Counsel" else "Company",
				}
			)
			party_doc.insert()
			party = party_doc.name
		parties.append(
			{
				"party": party,
				"role": "Opposing Counsel" if term.role == "Opposing Counsel" else "Opposing Party",
				"adverse": 1,
			}
		)
	practice_area = practice_area or doc.practice_area
	matter = frappe.get_doc(
		{
			"doctype": "Legal Matter",
			"matter_title": matter_title
			or "{0}: {1}".format(doc.prospective_client, practice_area or _("New Matter")),
			"client": client,
			"practice_area": practice_area,
			"responsible_lawyer": responsible_lawyer or timekeeper_for_user(),
			"conflict_check": doc.name,
			"description": doc.matter_description,
			"billing_type": frappe.db.get_value("Legal Practice Area", practice_area, "default_billing_type")
			or "Hourly",
			"parties": parties,
		}
	)
	matter.insert()
	frappe.db.set_value(
		doc.doctype, doc.name, {"matter": matter.name, "client": client}, update_modified=False
	)
	doc.matter, doc.client = matter.name, client
	return matter
