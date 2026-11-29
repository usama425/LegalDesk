// Timesheet: one week of a timekeeper's time, matter by matter and day by day. Click a cell to add time for
// that matter and day, or to see and remove what is there. The running timer (top right of any page) feeds
// the same entries.
frappe.pages["legal-timesheet"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Timesheet"), single_column: true });
	wrapper.sheet = new legal.Timesheet(page);
};

frappe.pages["legal-timesheet"].on_page_show = function (wrapper) {
	if (!wrapper.sheet) return;
	if (frappe.route_options && frappe.route_options.timekeeper) {
		wrapper.sheet.keeper.set_value(frappe.route_options.timekeeper);
		frappe.route_options = null;
	}
	wrapper.sheet.load();
};

legal.Timesheet = class Timesheet {
	constructor(page) {
		this.page = page;
		this.start = null;
		this.extra = [];
		this.make();
		frappe.realtime.on("legal_time_update", () => frappe.get_route()[0] === "legal-timesheet" && this.load());
	}

	make() {
		const page = this.page;
		this.keeper = page.add_field({
			fieldtype: "Link",
			fieldname: "timekeeper",
			options: "Legal Timekeeper",
			label: __("Timekeeper (Empty = Me)"),
			change: () => this.load(),
		});
		page.add_inner_button(__("Previous Week"), () => this.shift(-7));
		page.add_inner_button(__("This Week"), () => {
			this.start = null;
			this.load();
		});
		page.add_inner_button(__("Next Week"), () => this.shift(7));
		page.set_primary_action(__("Record Time"), () => legal.time_dialog({ timekeeper: this.data && this.data.timekeeper, after: () => this.load() }));
		this.$body = $(`<div class="legal-sheet"></div>`).appendTo(page.body);
		this.$body.on("click", "[data-cell]", (e) => {
			const $cell = $(e.currentTarget);
			this.open_cell($cell.data("matter"), $cell.data("day"));
		});
		this.$body.on("click", "[data-add-matter]", () => {
			frappe.prompt(
				{ fieldname: "matter", fieldtype: "Link", options: "Legal Matter", label: __("Matter"), reqd: 1, get_query: () => ({ filters: { status: "Open" } }) },
				(v) => {
					this.extra.push(v.matter);
					this.render();
				},
				__("Add a Matter Row")
			);
		});
	}

	shift(days) {
		this.start = frappe.datetime.add_days(this.data ? this.data.start : frappe.datetime.get_today(), days);
		this.load();
	}

	load() {
		frappe.xcall("legal_desk.api.timesheet", { timekeeper: this.keeper.get_value() || null, start: this.start }).then((data) => {
			this.data = data;
			this.render();
		});
	}

	render() {
		const data = this.data;
		if (!data || !data.timekeeper) {
			this.$body.html(`<div class="text-muted">${__("Your login has no Legal Timekeeper record. Choose a timekeeper above.")}</div>`);
			return;
		}
		this.page.set_title(`${__("Timesheet")} · ${legal.escape(data.timekeeper_name)} · ${legal.date(data.start)} – ${legal.date(data.end)}`);
		const days = [...Array(7).keys()].map((i) => frappe.datetime.add_days(data.start, i));
		const titles = {};
		data.recent_matters.forEach((m) => (titles[m.name] = m.matter_title));
		data.entries.forEach((e) => (titles[e.matter] = e.matter_title));
		const rows = [...new Set([...data.entries.map((e) => e.matter), ...this.extra])];
		const cell = (matter, day) => {
			const entries = data.entries.filter((e) => e.matter === matter && e.entry_date === day);
			const hours = entries.reduce((sum, e) => sum + flt(e.hours), 0);
			const billed = entries.some((e) => e.status !== "Unbilled");
			return `<td class="legal-sheet__cell ${hours ? "legal-sheet__cell--filled" : ""} ${billed ? "legal-sheet__cell--billed" : ""}" data-cell="1" data-matter="${legal.escape(matter)}" data-day="${day}">${hours ? flt(hours, 2) : ""}</td>`;
		};
		const today = frappe.datetime.get_today();
		const head = days
			.map((d) => {
				const label = frappe.datetime.str_to_obj(d).toLocaleDateString(frappe.boot.lang || undefined, { weekday: "short", day: "numeric" });
				return `<th class="${d === today ? "legal-sheet__today" : ""}">${legal.escape(label)}</th>`;
			})
			.join("");
		const body = rows
			.map((m) => {
				const total = data.entries.filter((e) => e.matter === m).reduce((s, e) => s + flt(e.hours), 0);
				return `<tr><td class="legal-sheet__matter"><a href="/desk/legal-matter/${encodeURIComponent(m)}">${legal.escape(titles[m] || m)}</a></td>${days.map((d) => cell(m, d)).join("")}<td class="legal-sheet__total">${flt(total, 2)}</td></tr>`;
			})
			.join("");
		const totals = days.map((d) => `<td class="legal-sheet__total">${flt(data.entries.filter((e) => e.entry_date === d).reduce((s, e) => s + flt(e.hours), 0), 2) || ""}</td>`).join("");
		const pct = data.target ? Math.round((100 * data.billable) / data.target) : 0;
		const suggestions = data.recent_matters
			.filter((m) => !rows.includes(m.name))
			.slice(0, 8)
			.map((m) => `<button class="btn btn-xs btn-default legal-sheet__suggest" data-suggest="${legal.escape(m.name)}">${legal.escape(m.matter_title)}</button>`)
			.join(" ");
		this.$body.html(`
			<div class="legal-kpis">
				<div class="legal-kpi"><div class="legal-kpi__value">${flt(data.total, 1)}</div><div class="legal-kpi__label">${__("Hours this week")}</div></div>
				<div class="legal-kpi"><div class="legal-kpi__value">${flt(data.billable, 1)}</div><div class="legal-kpi__label">${__("Billable")}</div></div>
				<div class="legal-kpi"><div class="legal-kpi__value">${pct}%</div><div class="legal-kpi__label">${__("Of the weekly target ({0} h)", [flt(data.target, 1)])}</div>
					<div class="legal-bar"><div class="legal-bar__fill" style="width:${Math.min(pct, 100)}%"></div></div></div>
			</div>
			<table class="table table-bordered legal-sheet__grid">
				<thead><tr><th>${__("Matter")}</th>${head}<th>${__("Total")}</th></tr></thead>
				<tbody>${body || `<tr><td colspan="9" class="text-muted">${__("No time this week yet.")}</td></tr>`}</tbody>
				<tfoot><tr><td><b>${__("Day Total")}</b></td>${totals}<td class="legal-sheet__total"><b>${flt(data.total, 2)}</b></td></tr></tfoot>
			</table>
			<div class="legal-sheet__add"><button class="btn btn-sm btn-default" data-add-matter="1">${__("Add a Matter Row")}</button> ${suggestions}</div>`);
		this.$body.find("[data-suggest]").on("click", (e) => {
			this.extra.push($(e.currentTarget).data("suggest"));
			this.render();
		});
	}

	open_cell(matter, day) {
		const entries = this.data.entries.filter((e) => e.matter === matter && e.entry_date === day);
		if (!entries.length) {
			legal.time_dialog({ matter, entry_date: day, timekeeper: this.data.timekeeper, after: () => this.load() });
			return;
		}
		const d = new frappe.ui.Dialog({
			title: `${legal.date(day)} · ${entries[0].matter_title}`,
			fields: [{ fieldname: "list", fieldtype: "HTML" }],
			primary_action_label: __("Add More Time"),
			primary_action: () => {
				d.hide();
				legal.time_dialog({ matter, entry_date: day, timekeeper: this.data.timekeeper, after: () => this.load() });
			},
		});
		d.fields_dict.list.$wrapper.html(
			`<table class="table table-sm">${entries
				.map(
					(e) => `<tr><td>${flt(e.hours, 2)} h</td><td>${legal.escape(e.description)}<div class="text-muted small">${legal.escape(e.activity || "")} ${
						e.billable ? "" : "· " + __("non-billable")
					}</div></td><td>${legal.pill(e.status)}</td><td class="text-right">${
						e.status === "Unbilled"
							? `<a class="btn btn-xs btn-default" href="/desk/legal-time-entry/${encodeURIComponent(e.name)}">${__("Edit")}</a> <button class="btn btn-xs btn-danger" data-delete="${e.name}">${__("Delete")}</button>`
							: ""
					}</td></tr>`
				)
				.join("")}</table>`
		);
		d.fields_dict.list.$wrapper.find("[data-delete]").on("click", (ev) => {
			const name = $(ev.currentTarget).data("delete");
			frappe.confirm(__("Delete this time entry?"), () =>
				frappe.xcall("legal_desk.api.delete_time", { name }).then(() => {
					d.hide();
					this.load();
				})
			);
		});
		d.show();
	}
};
