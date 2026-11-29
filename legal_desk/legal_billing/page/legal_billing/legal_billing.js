// Billing: matters with unbilled work, largest first. Open a matter to review its time and expenses
// line by line, leave out or write off what should not be charged, and create the draft invoice.
frappe.pages["legal-billing"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Billing"), single_column: true });
	wrapper.billing = new legal.Billing(page);
};

frappe.pages["legal-billing"].on_page_show = function (wrapper) {
	wrapper.billing && wrapper.billing.load();
};

legal.Billing = class Billing {
	constructor(page) {
		this.page = page;
		this.make();
	}

	make() {
		this.page.set_primary_action(__("Refresh"), () => this.load());
		this.page.add_inner_button(__("Invoices"), () => frappe.set_route("List", "Legal Invoice"));
		this.page.add_inner_button(__("Unbilled Work Report"), () => frappe.set_route("query-report", "Legal Unbilled Work"));
		this.$body = $(`<div class="legal-billing"></div>`).appendTo(this.page.body);
		this.$body.on("click", "[data-review]", (e) => this.review($(e.currentTarget).data("review")));
	}

	load() {
		frappe.xcall("legal_desk.api.unbilled_matters").then((rows) => this.render(rows));
	}

	render(rows) {
		const total = rows.reduce((s, r) => s + flt(r.total), 0);
		const body = rows
			.map(
				(r) => `<tr>
					<td><a href="/desk/legal-matter/${encodeURIComponent(r.name)}">${legal.escape(r.matter_title)}</a><div class="text-muted small">${legal.escape(r.client_name)} · ${legal.escape(r.lawyer || "")}</div></td>
					<td>${legal.escape(__(r.billing_type))}</td>
					<td class="text-right">${flt(r.hours, 1)}</td>
					<td class="text-right">${legal.money(r.time_amount)}</td>
					<td class="text-right">${legal.money(r.expense_amount)}</td>
					<td class="text-right"><b>${legal.money(r.total)}</b></td>
					<td class="text-right ${r.age_days > 60 ? "text-danger" : r.age_days > 30 ? "text-warning" : ""}">${__("{0} days", [r.age_days])}</td>
					<td class="text-right">${r.trust_balance ? legal.money(r.trust_balance) : ""}</td>
					<td class="text-right"><button class="btn btn-xs btn-primary" data-review="${legal.escape(r.name)}">${__("Review")}</button></td>
				</tr>`
			)
			.join("");
		this.$body.html(`
			<div class="legal-kpis">
				<div class="legal-kpi"><div class="legal-kpi__value">${legal.money(total)}</div><div class="legal-kpi__label">${__("Unbilled work")}</div></div>
				<div class="legal-kpi"><div class="legal-kpi__value">${rows.length}</div><div class="legal-kpi__label">${__("Matters to bill")}</div></div>
				<div class="legal-kpi"><div class="legal-kpi__value">${rows.filter((r) => r.age_days > 60).length}</div><div class="legal-kpi__label">${__("With work older than 60 days")}</div></div>
			</div>
			<table class="table table-bordered legal-billing__table">
				<thead><tr><th>${__("Matter")}</th><th>${__("Billing")}</th><th class="text-right">${__("Hours")}</th><th class="text-right">${__("Time")}</th>
					<th class="text-right">${__("Expenses")}</th><th class="text-right">${__("Total")}</th><th class="text-right">${__("Oldest")}</th><th class="text-right">${__("In Trust")}</th><th></th></tr></thead>
				<tbody>${body || `<tr><td colspan="9" class="text-muted">${__("Everything is billed.")}</td></tr>`}</tbody>
			</table>`);
	}

	review(matter) {
		frappe.xcall("legal_desk.api.unbilled_work", { matter }).then((work) => {
			const line = (kind, r) => {
				const date = kind === "time" ? r.entry_date : r.expense_date;
				const who = kind === "time" ? `${legal.escape(r.timekeeper_name || "")} · ${flt(r.billable_hours, 2)} h @ ${legal.money(r.rate)}` : legal.escape(r.expense_type);
				return `<tr data-kind="${kind}" data-name="${legal.escape(r.name)}">
					<td><input type="checkbox" class="legal-bill-pick" checked></td>
					<td>${legal.date(date)}</td>
					<td>${legal.escape(r.description)}<div class="text-muted small">${who}</div></td>
					<td class="text-right">${legal.money(r.amount)}</td>
				</tr>`;
			};
			const d = new frappe.ui.Dialog({
				title: __("Unbilled Work: {0}", [matter]),
				size: "extra-large",
				fields: [
					{ fieldname: "up_to", fieldtype: "Date", label: __("Work Up To"), default: frappe.datetime.get_today() },
					{ fieldname: "list", fieldtype: "HTML" },
				],
				primary_action_label: __("Create Draft Invoice"),
				primary_action: () => {
					const picked = (kind) => d.$wrapper.find(`tr[data-kind="${kind}"]`).filter((i, el) => $(el).find(".legal-bill-pick").is(":checked")).map((i, el) => $(el).data("name")).get();
					frappe
						.xcall("legal_desk.api.make_invoice", { matter, up_to: d.get_value("up_to"), time_entries: picked("time"), expenses: picked("expense") })
						.then((name) => {
							d.hide();
							frappe.set_route("Form", "Legal Invoice", name);
						});
				},
				secondary_action_label: legal.can("Legal Accounts") ? __("Write Off Unticked") : null,
				secondary_action: legal.can("Legal Accounts")
					? () => {
							const unpicked = (kind) => d.$wrapper.find(`tr[data-kind="${kind}"]`).filter((i, el) => !$(el).find(".legal-bill-pick").is(":checked")).map((i, el) => $(el).data("name")).get();
							const time = unpicked("time");
							const expenses = unpicked("expense");
							if (!time.length && !expenses.length) {
								frappe.msgprint(__("Untick the lines to write off first."));
								return;
							}
							frappe.prompt({ fieldname: "reason", fieldtype: "Data", label: __("Why"), reqd: 1 }, (v) => {
								const calls = [];
								if (time.length) calls.push(frappe.xcall("legal_desk.api.write_off_work", { doctype: "Legal Time Entry", names: time, reason: v.reason }));
								if (expenses.length) calls.push(frappe.xcall("legal_desk.api.write_off_work", { doctype: "Legal Expense", names: expenses, reason: v.reason }));
								Promise.all(calls).then(() => {
									d.hide();
									this.load();
								});
							}, __("Write Off"));
						}
					: null,
			});
			d.fields_dict.list.$wrapper.html(`
				<table class="table table-sm legal-bill-review">
					<thead><tr><th></th><th>${__("Date")}</th><th>${__("Work")}</th><th class="text-right">${__("Amount")}</th></tr></thead>
					<tbody>${work.time.map((r) => line("time", r)).join("")}${work.expenses.map((r) => line("expense", r)).join("")}</tbody>
				</table>`);
			d.show();
		});
	}
};
