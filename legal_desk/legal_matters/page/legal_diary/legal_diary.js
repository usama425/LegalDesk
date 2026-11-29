// Diary: every hearing and deadline of the matters you can see, day by day, with missed deadlines on top.
// Record a hearing's outcome or tick off a deadline without leaving the page.
frappe.pages["legal-diary"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Diary"), single_column: true });
	wrapper.diary = new legal.Diary(page);
};

frappe.pages["legal-diary"].on_page_show = function (wrapper) {
	wrapper.diary && wrapper.diary.load();
};

legal.Diary = class Diary {
	constructor(page) {
		this.page = page;
		this.start = frappe.datetime.get_today();
		this.days = 14;
		this.make();
		frappe.realtime.on("legal_diary_update", () => {
			clearTimeout(this.timer);
			this.timer = setTimeout(() => frappe.get_route()[0] === "legal-diary" && this.load(), 800);
		});
	}

	make() {
		const page = this.page;
		this.lawyer = page.add_field({
			fieldtype: "Link",
			fieldname: "timekeeper",
			options: "Legal Timekeeper",
			label: __("Lawyer (Empty = All My Matters)"),
			change: () => this.load(),
		});
		this.court = page.add_field({ fieldtype: "Link", fieldname: "court", options: "Legal Court", label: __("Court"), change: () => this.load() });
		this.range = page.add_field({
			fieldtype: "Select",
			fieldname: "days",
			label: __("Show"),
			options: [
				{ value: "7", label: __("1 week") },
				{ value: "14", label: __("2 weeks") },
				{ value: "31", label: __("1 month") },
			],
			default: "14",
			change: () => {
				this.days = cint(this.range.get_value()) || 14;
				this.load();
			},
		});
		page.add_inner_button(__("Earlier"), () => this.shift(-this.days));
		page.add_inner_button(__("Today"), () => {
			this.start = frappe.datetime.get_today();
			this.load();
		});
		page.add_inner_button(__("Later"), () => this.shift(this.days));
		page.set_primary_action(__("New Hearing"), () => frappe.new_doc("Legal Hearing"));
		page.add_menu_item(__("Hearing Calendar"), () => frappe.set_route("List", "Legal Hearing", "Calendar"));
		page.add_menu_item(__("Deadline Calendar"), () => frappe.set_route("List", "Legal Deadline", "Calendar"));
		this.$body = $(`<div class="legal-diary"></div>`).appendTo(page.body);
		this.$body.on("click", "[data-outcome]", (e) => legal.record_outcome_dialog($(e.currentTarget).data("outcome"), () => this.load()));
		this.$body.on("click", "[data-done]", (e) =>
			frappe.xcall("legal_desk.api.complete_deadline", { deadline: $(e.currentTarget).data("done") }).then(() => this.load())
		);
	}

	shift(days) {
		this.start = frappe.datetime.add_days(this.start, days);
		this.load();
	}

	load() {
		frappe
			.xcall("legal_desk.api.diary_data", {
				start: this.start,
				days: this.days,
				timekeeper: this.lawyer.get_value() || null,
				court: this.court.get_value() || null,
			})
			.then((data) => this.render(data));
	}

	render(data) {
		const today = frappe.datetime.get_today();
		this.page.set_title(`${__("Diary")} · ${legal.date(data.start)} – ${legal.date(data.end)}`);
		const link = (doctype, name, label) => `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${legal.escape(label || name)}</a>`;
		const overdue = data.overdue.length
			? `<div class="legal-diary__missed"><b>${__("Missed Deadlines")}</b>${data.overdue
					.map((d) => `<div class="legal-diary__item">${legal.pill(d.priority)} ${legal.date(d.due_date)} · ${link("Legal Deadline", d.name, d.title)} · ${link("Legal Matter", d.matter, d.matter_title)}
						<button class="btn btn-xs btn-default" data-done="${d.name}">${__("Done")}</button></div>`)
					.join("")}</div>`
			: "";
		const days = [];
		for (let i = 0; i < this.days; i++) {
			const day = frappe.datetime.add_days(data.start, i);
			const hearings = data.hearings.filter((h) => h.hearing_date === day);
			const deadlines = data.deadlines.filter((d) => d.due_date === day);
			if (!hearings.length && !deadlines.length && day !== today) continue;
			const label = frappe.datetime.str_to_obj(day).toLocaleDateString(frappe.boot.lang || undefined, { weekday: "long", day: "numeric", month: "long" });
			days.push(`<div class="legal-diary__day ${day === today ? "legal-diary__day--today" : ""}">
				<div class="legal-diary__date">${legal.escape(label)}${day === today ? ` · ${__("Today")}` : ""}</div>
				${hearings
					.map(
						(h) => `<div class="legal-diary__item legal-diary__hearing" style="border-left-color:${/^#[0-9a-fA-F]{3,8}$/.test(h.color || "") ? h.color : "#2563eb"}">
							<div class="legal-diary__time">${h.start_time}</div>
							<div class="legal-diary__main">
								<div><b>${legal.escape(__(h.hearing_type))}</b> · ${link("Legal Matter", h.matter, h.matter_title)}</div>
								<div class="text-muted small">${legal.escape(h.court)}${h.courtroom ? " · " + legal.escape(h.courtroom) : ""}${h.judge ? " · " + legal.escape(h.judge) : ""}${h.lawyer ? " · " + legal.escape(h.lawyer) : ""}</div>
							</div>
							<div class="legal-diary__side">${legal.pill(h.status)} ${
								h.status === "Scheduled" && h.hearing_date <= today ? `<button class="btn btn-xs btn-primary" data-outcome="${h.name}">${__("Outcome")}</button>` : ""
							} ${link("Legal Hearing", h.name, __("Open"))}</div>
						</div>`
					)
					.join("")}
				${deadlines
					.map(
						(d) => `<div class="legal-diary__item legal-diary__deadline ${d.status === "Done" ? "legal-diary__item--done" : ""}">
							<div class="legal-diary__time">${d.due_time || __("Due")}</div>
							<div class="legal-diary__main"><div><b>${link("Legal Deadline", d.name, d.title)}</b> · ${link("Legal Matter", d.matter, d.matter_title)}</div>
								<div class="text-muted small">${legal.escape(__(d.deadline_type))}</div></div>
							<div class="legal-diary__side">${legal.pill(d.status === "Open" ? d.priority : d.status)} ${
								d.status === "Open" ? `<button class="btn btn-xs btn-default" data-done="${d.name}">${__("Done")}</button>` : ""
							}</div>
						</div>`
					)
					.join("") || (hearings.length ? "" : `<div class="text-muted small">${__("Nothing today.")}</div>`)}
			</div>`);
		}
		this.$body.html(overdue + (days.join("") || `<div class="text-muted">${__("Nothing in this period.")}</div>`));
	}
};
