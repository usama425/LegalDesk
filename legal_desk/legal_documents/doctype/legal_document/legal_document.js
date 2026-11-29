// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Document", {
	refresh(frm) {
		if (frm.is_new()) return;
		const doc = frm.doc;
		if (doc.file) frm.add_custom_button(__("Open File"), () => window.open(doc.file));
		const mine = doc.checked_out_by === frappe.session.user;
		if (!doc.checked_out_by) {
			frm.add_custom_button(__("Check Out"), () => frm.call("check_out").then(() => frm.reload_doc()), __("Revise"));
		} else {
			frm.dashboard.set_headline_alert(`<div class="text-warning">${__("Checked out by {0} since {1}", [legal.escape(doc.checked_out_by), frappe.datetime.str_to_user(doc.checked_out_on)])}</div>`);
		}
		if (mine || legal.can()) {
			if (doc.checked_out_by) frm.add_custom_button(__("Check In"), () => frm.call("check_in").then(() => frm.reload_doc()), __("Revise"));
		}
		if (!doc.checked_out_by || mine) {
			frm.add_custom_button(__("Upload New Version"), () => {
				new frappe.ui.FileUploader({
					doctype: doc.doctype,
					docname: doc.name,
					folder: "Home/Attachments",
					make_attachments_public: false,
					allow_multiple: false,
					on_success(file) {
						frappe.prompt({ fieldname: "note", fieldtype: "Data", label: __("What Changed") }, (v) =>
							frm.call("upload_new_version", { file_url: file.file_url, note: v.note || null }).then((r) => {
								frappe.show_alert({ message: __("Version {0} saved", [r.message]), indicator: "green" });
								frm.reload_doc();
							}),
						__("New Version"));
					},
				});
			}, __("Revise"));
		}
		if (doc.sha256) frm.dashboard.add_comment(`${__("SHA-256")}: <code>${legal.escape(doc.sha256)}</code>`, "blue", true);
	},
	confidentiality(frm) {
		if (frm.doc.confidentiality === "Privileged" && frm.doc.shared_with_client) frm.set_value("shared_with_client", 0);
	},
});
