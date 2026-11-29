// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Matter", {
	setup(frm) {
		frm.set_query("responsible_lawyer", () => ({ filters: { is_active: 1 } }));
		frm.set_query("originating_lawyer", () => ({ filters: { is_active: 1 } }));
		frm.set_query("timekeeper", "team", () => ({ filters: { is_active: 1 } }));
		frm.set_query("timekeeper", "rate_overrides", () => ({ filters: { is_active: 1 } }));
		frm.set_query("conflict_check", () => ({ filters: { status: ["in", ["Cleared", "Waived"]] } }));
	},
	practice_area(frm) {
		if (!frm.doc.practice_area || !frm.is_new()) return;
		frappe.db.get_value("Legal Practice Area", frm.doc.practice_area, "default_billing_type").then(({ message }) => {
			if (message && message.default_billing_type) frm.set_value("billing_type", message.default_billing_type);
		});
	},
	refresh(frm) {
		if (frm.is_new()) {
			frm.set_intro(__("New matters start in intake. Open the matter once its conflict check is cleared."));
			return;
		}
		const doc = frm.doc;
		if (doc.confidential) frm.dashboard.set_headline_alert(`<div class="text-warning">${__("Confidential: only the team can see this matter.")}</div>`);
		if (doc.status === "Intake") {
			frm.add_custom_button(__("Open Matter"), () => frappe.xcall("legal_desk.api.open_matter", { matter: doc.name }).then(() => frm.reload_doc())).addClass("btn-primary");
			if (!doc.conflict_check) {
				frm.add_custom_button(__("Conflict Check"), () => {
					frappe.new_doc("Legal Conflict Check", { client: doc.client, prospective_client: doc.client_name, practice_area: doc.practice_area, matter_description: doc.matter_title });
				}, __("Create"));
			}
		}
		if (doc.status === "Open") {
			frm.add_custom_button(__("Put On Hold"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Why") }, (v) =>
					frappe.xcall("legal_desk.api.hold_matter", { matter: doc.name, reason: v.reason || null }).then(() => frm.reload_doc()),
				__("Put On Hold")), __("Status"));
			frm.add_custom_button(__("Close Matter"), () => legal.close_matter_dialog(frm), __("Status"));
		}
		if (doc.status === "On Hold") {
			frm.add_custom_button(__("Resume"), () => frappe.xcall("legal_desk.api.open_matter", { matter: doc.name }).then(() => frm.reload_doc()), __("Status"));
			frm.add_custom_button(__("Close Matter"), () => legal.close_matter_dialog(frm), __("Status"));
		}
		if (doc.status === "Closed" && legal.can()) {
			frm.add_custom_button(__("Reopen"), () => frappe.xcall("legal_desk.api.reopen_matter", { matter: doc.name }).then(() => frm.reload_doc()), __("Status"));
		}
		if (["Open", "On Hold"].includes(doc.status)) {
			frm.add_custom_button(__("Hearing"), () => frappe.new_doc("Legal Hearing", { matter: doc.name, court: doc.court }), __("Create"));
			frm.add_custom_button(__("Deadline"), () => frappe.new_doc("Legal Deadline", { matter: doc.name }), __("Create"));
			frm.add_custom_button(__("Update"), () => frappe.new_doc("Legal Matter Update", { matter: doc.name }), __("Create"));
			frm.add_custom_button(__("Expense"), () => frappe.new_doc("Legal Expense", { matter: doc.name }), __("Create"));
			frm.add_custom_button(__("Document From Template"), () => legal.generate_document_dialog(doc.name), __("Create"));
		}
		if (doc.status === "Open") {
			frm.add_custom_button(__("Record Time"), () => legal.time_dialog({ matter: doc.name, after: () => frm.trigger("render_dashboard") }), __("Time"));
			frm.add_custom_button(__("Start Timer"), () => legal.timer.start(doc.name, doc.matter_title), __("Time"));
		}
		if (doc.status !== "Intake" && frappe.model.can_create("Legal Invoice")) {
			frm.add_custom_button(__("Invoice Unbilled Work"), () =>
				frappe.xcall("legal_desk.api.make_invoice", { matter: doc.name }).then((name) => frappe.set_route("Form", "Legal Invoice", name)),
			__("Billing"));
		}
		if (doc.status !== "Closed" && frappe.model.can_create("Legal Trust Entry")) {
			frm.add_custom_button(__("Deposit to Trust"), () => legal.trust_deposit_dialog(doc.name, () => frm.reload_doc()), __("Billing"));
		}
		frm.add_custom_button(__("Download All Documents"), () => legal.download("legal_desk.api.download_matter_documents", { matter: doc.name }), __("Documents"));
		frm.trigger("render_dashboard");
	},
	render_dashboard(frm) {
		frappe.xcall("legal_desk.api.matter_dashboard", { matter: frm.doc.name }).then((d) => {
			const kpi = (label, value, extra = "") => `<div class="legal-kpi"><div class="legal-kpi__value">${value}</div><div class="legal-kpi__label">${label}</div>${extra}</div>`;
			const budget = d.budget
				? `<div class="legal-bar"><div class="legal-bar__fill ${d.budget_used >= 100 ? "legal-bar__fill--over" : d.budget_used >= 80 ? "legal-bar__fill--warn" : ""}" style="width:${Math.min(d.budget_used, 100)}%"></div></div>`
				: "";
			const upcoming = [
				...d.hearings.map((h) => `<li>${legal.pill(h.hearing_type, "blue")} <a href="/desk/legal-hearing/${encodeURIComponent(h.name)}">${legal.date(h.hearing_date)} ${h.start_time}</a> · ${legal.escape(h.court)}</li>`),
				...d.deadlines.map((x) => `<li>${legal.pill(x.priority)} <a href="/desk/legal-deadline/${encodeURIComponent(x.name)}">${legal.date(x.due_date)}</a> · ${legal.escape(x.title)}</li>`),
			].join("");
			const $section = $(`<div class="legal-matter-dash">
				<div class="legal-kpis">
					${kpi(__("Hours"), flt(d.total_hours, 1))}
					${kpi(__("Unbilled"), legal.money(d.unbilled))}
					${kpi(__("Billed"), legal.money(d.billed))}
					${kpi(__("Owed"), legal.money(d.outstanding))}
					${kpi(__("In Trust"), legal.money(d.trust))}
					${d.budget ? kpi(__("Budget Used"), `${flt(d.budget_used, 0)}%`, budget) : d.fee_cap ? kpi(__("Fee Cap"), legal.money(d.fee_cap)) : ""}
				</div>
				<div class="legal-matter-dash__row">
					<div class="legal-matter-dash__chart"></div>
					<div class="legal-matter-dash__next"><b>${__("Coming Up")}</b><ul>${upcoming || `<li class="text-muted">${__("Nothing scheduled")}</li>`}</ul></div>
				</div>
			</div>`);
			frm.dashboard.add_section($section, __("Overview"));
			frm.dashboard.show();
			if (d.hours_by_person.length) {
				new frappe.Chart($section.find(".legal-matter-dash__chart")[0], {
					type: "bar",
					height: 180,
					data: { labels: d.hours_by_person.map((p) => p.full_name), datasets: [{ name: __("Hours"), values: d.hours_by_person.map((p) => flt(p.hours, 1)) }] },
					colors: ["#1e3a8a"],
				});
			}
		});
	},
});
