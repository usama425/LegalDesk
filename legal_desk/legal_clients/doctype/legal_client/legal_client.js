// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Client", {
	refresh(frm) {
		if (frm.is_new()) return;
		const doc = frm.doc;
		frm.add_custom_button(__("Conflict Check"), () =>
			frappe.new_doc("Legal Conflict Check", { client: doc.name, prospective_client: doc.client_name }), __("Create"));
		frm.add_custom_button(__("Give Portal Access"), () =>
			frappe.prompt(
				[
					{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("Email"), reqd: 1, default: doc.contact_email || doc.email },
					{ fieldname: "full_name", fieldtype: "Data", label: __("Name"), default: doc.contact_person },
				],
				(v) => frm.call("give_portal_access", v).then((r) => {
					frappe.show_alert({ message: __("{0} can now see the client's matters at /my-cases", [r.message]), indicator: "green" });
					frm.reload_doc();
				}),
				__("Give Portal Access"),
				__("Give Access")
			), __("Portal"));
		const parts = [];
		if (doc.open_matters) parts.push(__("{0} open matters", [doc.open_matters]));
		if (doc.unbilled_amount) parts.push(__("{0} unbilled", [legal.money(doc.unbilled_amount)]));
		if (doc.outstanding_amount) parts.push(__("{0} owed", [legal.money(doc.outstanding_amount)]));
		if (doc.trust_balance) parts.push(__("{0} held in trust", [legal.money(doc.trust_balance)]));
		if (parts.length) frm.dashboard.add_comment(parts.join(" · "), "blue", true);
	},
});
