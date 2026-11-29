// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Document Template", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Preview"), () =>
			frappe.prompt({ fieldname: "matter", fieldtype: "Link", options: "Legal Matter", label: __("Matter"), reqd: 1 }, (v) =>
				frm.call("preview", { matter: v.matter }).then((r) => {
					const d = new frappe.ui.Dialog({ title: __("Preview"), size: "large", fields: [{ fieldname: "html", fieldtype: "HTML" }] });
					d.fields_dict.html.$wrapper.html(`<div class="legal-template-preview">${r.message}</div>`);
					d.show();
				}),
			__("Preview With a Matter"))
		);
	},
});
