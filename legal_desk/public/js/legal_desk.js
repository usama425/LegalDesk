// Shared desk helpers for LegalDesk (loaded on every desk page through app_include_js): status colours, the
// dialogs used by the forms and the Diary / Timesheet / Billing pages (record a hearing outcome, record time,
// take a payment, deposit trust money, close a matter, generate a document) and a running timer that stays on
// screen while you work.
frappe.provide("legal");

legal.STATUS_COLORS = {
	Intake: "orange",
	Open: "green",
	"On Hold": "yellow",
	Closed: "gray",
	Prospect: "gray",
	Active: "green",
	Draft: "orange",
	"Possible Conflict": "red",
	"No Conflict Found": "blue",
	Cleared: "green",
	Waived: "purple",
	Declined: "gray",
	Scheduled: "blue",
	Held: "green",
	Adjourned: "orange",
	Cancelled: "red",
	Done: "green",
	Missed: "red",
	Unbilled: "orange",
	Billed: "green",
	"Written Off": "gray",
	Unpaid: "orange",
	"Partly Paid": "yellow",
	Overdue: "red",
	Paid: "green",
	Critical: "red",
	High: "orange",
	Medium: "blue",
	Low: "gray",
	"Direct Conflict": "red",
	"Former Client": "orange",
	"Related Party": "yellow",
	"Possible Match": "blue",
	"Existing Client": "green",
	Internal: "gray",
	Client: "blue",
	"From Client": "purple",
	Normal: "gray",
	Confidential: "orange",
	Privileged: "red",
};

legal.indicator = (status, field = "status") => [__(status), legal.STATUS_COLORS[status] || "gray", `${field},=,${status}`];
legal.pill = (text, color) =>
	`<span class="indicator-pill ${color || legal.STATUS_COLORS[text] || "gray"}">${legal.escape(__(text || ""))}</span>`;
legal.escape = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
legal.money = (value) => format_currency(value || 0);
legal.date = (value) => (value ? frappe.datetime.str_to_user(value) : "");
legal.hours = (value) => `${flt(value, 2)} h`;
legal.can = (...roles) => frappe.user.has_role(["System Manager", "Legal Managing Partner", ...roles]);
legal.download = (method, args) => {
	const query = new URLSearchParams(args).toString();
	window.open(`/api/method/${method}?${query}`);
};

// ---------------------------------------------------------------- hearings
legal.record_outcome_dialog = function (hearing, after) {
	const d = new frappe.ui.Dialog({
		title: __("Record the Outcome"),
		fields: [
			{
				fieldname: "outcome_type",
				fieldtype: "Select",
				label: __("Result"),
				reqd: 1,
				options: ["", "Adjourned", "Order Reserved", "Order Made", "Judgment Delivered", "Settled", "Dismissed", "Withdrawn", "Other"],
			},
			{ fieldname: "outcome", fieldtype: "Text Editor", label: __("What Happened") },
			{ fieldname: "next_section", fieldtype: "Section Break", label: __("Next Hearing") },
			{ fieldname: "next_date", fieldtype: "Date", label: __("Date"), description: __("Required when the hearing was adjourned.") },
			{ fieldname: "next_time", fieldtype: "Time", label: __("Time"), default: "10:00:00" },
			{ fieldname: "next_col", fieldtype: "Column Break" },
			{
				fieldname: "next_type",
				fieldtype: "Select",
				label: __("Type"),
				options: ["", "First Appearance", "Mention", "Motion", "Evidence", "Arguments", "Trial", "Judgment", "Mediation", "Arbitration Session", "Other"],
			},
			{ fieldname: "client_section", fieldtype: "Section Break", label: __("Client") },
			{ fieldname: "share", fieldtype: "Check", label: __("Show the outcome on the client portal"), default: 1 },
			{ fieldname: "notify_client", fieldtype: "Check", label: __("Email the client"), depends_on: "share" },
		],
		primary_action_label: __("Save Outcome"),
		primary_action(values) {
			frappe
				.xcall("legal_desk.api.record_outcome", {
					hearing,
					outcome_type: values.outcome_type,
					outcome: values.outcome || null,
					next_date: values.next_date || null,
					next_time: values.next_time || null,
					next_type: values.next_type || null,
					share: values.share ? 1 : 0,
					notify_client: values.notify_client ? 1 : 0,
				})
				.then((r) => {
					d.hide();
					frappe.show_alert({ message: r.next_hearing ? __("Outcome saved; next hearing {0} scheduled", [r.next_hearing]) : __("Outcome saved"), indicator: "green" });
					after && after(r);
				});
		},
	});
	d.show();
};

legal.cancel_hearing_dialog = function (hearing, after) {
	frappe.prompt(
		{ fieldname: "reason", fieldtype: "Small Text", label: __("Why"), reqd: 1 },
		(values) => frappe.xcall("legal_desk.api.cancel_hearing", { hearing, reason: values.reason }).then(() => after && after()),
		__("Cancel Hearing"),
		__("Cancel Hearing")
	);
};

// ---------------------------------------------------------------- time
legal.time_dialog = function ({ matter, entry_date, hours, timekeeper, after }) {
	const d = new frappe.ui.Dialog({
		title: __("Record Time"),
		fields: [
			{
				fieldname: "matter",
				fieldtype: "Link",
				options: "Legal Matter",
				label: __("Matter"),
				reqd: 1,
				default: matter,
				get_query: () => ({ filters: { status: "Open" } }),
			},
			{ fieldname: "entry_date", fieldtype: "Date", label: __("Date"), reqd: 1, default: entry_date || frappe.datetime.get_today() },
			{ fieldname: "hours", fieldtype: "Float", label: __("Hours"), reqd: 1, default: hours || null, precision: 2 },
			{ fieldname: "col", fieldtype: "Column Break" },
			{
				fieldname: "activity",
				fieldtype: "Link",
				options: "Legal Activity",
				label: __("Activity"),
				get_query: () => ({ filters: { is_active: 1 } }),
				onchange() {
					const activity = d.get_value("activity");
					if (activity) frappe.db.get_value("Legal Activity", activity, "billable_by_default").then(({ message }) => d.set_value("billable", message.billable_by_default ? 1 : 0));
				},
			},
			{ fieldname: "billable", fieldtype: "Check", label: __("Billable"), default: 1 },
			{ fieldname: "sec", fieldtype: "Section Break" },
			{ fieldname: "description", fieldtype: "Small Text", label: __("Narrative (as the client will read it)"), reqd: 1 },
		],
		primary_action_label: __("Save"),
		primary_action(values) {
			frappe
				.xcall("legal_desk.api.add_time", {
					matter: values.matter,
					entry_date: values.entry_date,
					hours: flt(values.hours),
					description: values.description,
					activity: values.activity || null,
					billable: values.billable ? 1 : 0,
					timekeeper: timekeeper || null,
				})
				.then((r) => {
					d.hide();
					frappe.show_alert({ message: __("{0} h recorded ({1} billed)", [values.hours, r.billable_hours]), indicator: "green" });
					after && after(r);
				});
		},
	});
	d.show();
	return d;
};

// a timer that survives page changes (kept in the browser)
legal.timer = {
	key: "legal_desk_timer",
	get() {
		try {
			return JSON.parse(localStorage.getItem(this.key) || "null");
		} catch (e) {
			return null;
		}
	},
	start(matter, title) {
		const running = this.get();
		if (running) {
			frappe.msgprint(__("A timer is already running for {0}. Stop it first.", [legal.escape(running.title)]));
			return;
		}
		localStorage.setItem(this.key, JSON.stringify({ matter, title, started: Date.now() }));
		this.render();
		frappe.show_alert({ message: __("Timer started for {0}", [legal.escape(title)]), indicator: "blue" });
	},
	stop() {
		const running = this.get();
		if (!running) return;
		const hours = Math.max((Date.now() - running.started) / 3600000, 0.01);
		localStorage.removeItem(this.key);
		this.render();
		legal.time_dialog({ matter: running.matter, hours: flt(hours, 2) });
	},
	discard() {
		localStorage.removeItem(this.key);
		this.render();
	},
	render() {
		const running = this.get();
		$(".legal-timer").remove();
		clearInterval(this.interval);
		if (!running) return;
		const $timer = $(`<div class="legal-timer">
			<span class="legal-timer__dot"></span>
			<span class="legal-timer__title">${legal.escape(running.title)}</span>
			<span class="legal-timer__clock"></span>
			<button class="btn btn-xs btn-primary legal-timer__stop">${__("Stop")}</button>
			<button class="btn btn-xs btn-default legal-timer__discard" title="${__("Discard")}">✕</button>
		</div>`).appendTo("body");
		const tick = () => {
			const seconds = Math.floor((Date.now() - running.started) / 1000);
			const h = String(Math.floor(seconds / 3600)).padStart(2, "0");
			const m = String(Math.floor((seconds % 3600) / 60)).padStart(2, "0");
			const s = String(seconds % 60).padStart(2, "0");
			$timer.find(".legal-timer__clock").text(`${h}:${m}:${s}`);
		};
		tick();
		this.interval = setInterval(tick, 1000);
		$timer.find(".legal-timer__stop").on("click", () => this.stop());
		$timer.find(".legal-timer__discard").on("click", () => frappe.confirm(__("Discard the running timer?"), () => this.discard()));
	},
};

// ---------------------------------------------------------------- billing
legal.payment_dialog = function (invoice, outstanding, after) {
	frappe.db.get_list("Legal Payment Mode", { filters: { is_active: 1 }, fields: ["name", "requires_reference"], order_by: "sort_order asc" }).then((modes) => {
		const needs_ref = Object.fromEntries(modes.map((m) => [m.name, m.requires_reference]));
		const d = new frappe.ui.Dialog({
			title: __("Record a Payment for {0}", [invoice]),
			fields: [
				{ fieldname: "amount", fieldtype: "Currency", label: __("Amount"), reqd: 1, default: outstanding },
				{ fieldname: "payment_mode", fieldtype: "Select", label: __("Paid By"), options: modes.map((m) => m.name), default: modes.length ? modes[0].name : null, reqd: 1 },
				{ fieldname: "reference_no", fieldtype: "Data", label: __("Reference No.") },
			],
			primary_action_label: __("Record Payment"),
			primary_action(values) {
				if (needs_ref[values.payment_mode] && !values.reference_no) {
					frappe.msgprint(__("Enter the reference number for {0} payments.", [values.payment_mode]));
					return;
				}
				frappe
					.xcall("legal_desk.api.record_payment", { invoice, amount: flt(values.amount), payment_mode: values.payment_mode, reference_no: values.reference_no || null })
					.then((name) => {
						d.hide();
						frappe.show_alert({ message: __("Payment {0} recorded", [name]), indicator: "green" });
						after && after(name);
					});
			},
		});
		d.show();
	});
};

legal.trust_deposit_dialog = function (matter, after) {
	frappe.db.get_list("Legal Payment Mode", { filters: { is_active: 1 }, fields: ["name"], order_by: "sort_order asc" }).then((modes) => {
		frappe.prompt(
			[
				{ fieldname: "amount", fieldtype: "Currency", label: __("Amount Received"), reqd: 1 },
				{ fieldname: "payment_mode", fieldtype: "Select", label: __("Received By"), options: modes.map((m) => m.name), default: modes.length ? modes[0].name : null },
				{ fieldname: "reference_no", fieldtype: "Data", label: __("Reference No.") },
			],
			(values) =>
				frappe
					.xcall("legal_desk.api.deposit_trust", { matter, amount: flt(values.amount), payment_mode: values.payment_mode || null, reference_no: values.reference_no || null })
					.then((name) => {
						frappe.show_alert({ message: __("Deposit {0} recorded in trust", [name]), indicator: "green" });
						after && after(name);
					}),
			__("Deposit Client Money into Trust"),
			__("Deposit")
		);
	});
};

// ---------------------------------------------------------------- matters
legal.close_matter_dialog = function (frm) {
	frappe.prompt(
		[
			{ fieldname: "outcome", fieldtype: "Select", label: __("Outcome"), options: ["Completed", "Won", "Lost", "Settled", "Withdrawn", "Referred Out", "Other"], reqd: 1, default: "Completed" },
			{ fieldname: "force", fieldtype: "Check", label: __("Cancel any open deadlines and scheduled hearings") },
		],
		(values) =>
			frappe
				.xcall("legal_desk.api.close_matter", { matter: frm.doc.name, outcome: values.outcome, force: values.force ? 1 : 0 })
				.then(() => frm.reload_doc()),
		__("Close Matter"),
		__("Close")
	);
};

legal.generate_document_dialog = function (matter) {
	frappe.prompt(
		{
			fieldname: "template",
			fieldtype: "Link",
			options: "Legal Document Template",
			label: __("Template"),
			reqd: 1,
			get_query: () => ({ filters: { is_active: 1 } }),
		},
		(values) =>
			frappe.xcall("legal_desk.api.generate_document", { matter, template: values.template }).then((name) => {
				frappe.show_alert({ message: __("Document {0} created", [name]), indicator: "green" });
				frappe.set_route("Form", "Legal Document", name);
			}),
		__("Generate a Document"),
		__("Generate")
	);
};

// ---------------------------------------------------------------- live alerts and the timer
$(document).on("app_ready", () => {
	frappe.realtime.on("legal_alert", (data) => frappe.show_alert({ message: legal.escape(data.subject), indicator: "blue" }, 8));
	legal.timer.render();
});
