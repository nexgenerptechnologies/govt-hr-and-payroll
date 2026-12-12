// Copyright (c) 2026, NexGen ERP Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on('Tour Movement Order', {
	refresh(frm) {
		if (frm.is_new() && !frm.doc.employee) {
			frappe.db.get_value('Govt Employee', { user_id: frappe.session.user }, 'name', (r) => {
				if (r && r.name) {
					frm.set_value('employee', r.name);
				}
			});
		}

		const is_privileged = frappe.user.has_role('System Manager')
			|| frappe.user.has_role('Administrator')
			|| frappe.user.has_role('Establishment Officer');
		if (!is_privileged) {
			frm.set_df_property('employee', 'read_only', 1);
		}
	}
});
