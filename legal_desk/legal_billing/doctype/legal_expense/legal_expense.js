// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Expense", {
	setup(frm) {
		frm.set_query("matter", () => ({ filters: { status: ["in", ["Open", "On Hold"]] } }));
		frm.set_query("expense_type", () => ({ filters: { is_active: 1 } }));
	},
	expense_type(frm) {
		if (!frm.doc.expense_type) return;
		frappe.db.get_value("Legal Expense Type", frm.doc.expense_type, ["default_unit_cost", "markup_percent", "billable_by_default"]).then(({ message }) => {
			if (!frm.doc.unit_cost) frm.set_value("unit_cost", message.default_unit_cost);
			frm.set_value("markup_percent", message.markup_percent);
			frm.set_value("billable", message.billable_by_default ? 1 : 0);
		});
	},
});
