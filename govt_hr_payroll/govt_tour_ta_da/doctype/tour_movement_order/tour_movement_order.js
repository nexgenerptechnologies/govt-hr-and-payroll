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

		if (frm.is_new() || frappe.session.user === 'Administrator') {
			return;
		}

		frappe.db.get_value('Govt Employee', { user_id: frappe.session.user }, 'name', (r) => {
			const user_emp = r ? r.name : null;
			const is_applicant = (frm.doc.owner === frappe.session.user) || (user_emp && user_emp === frm.doc.employee);
			const wf_state = frm.doc.workflow_state || frm.doc.status || '';

			if (is_applicant) {
				setTimeout(() => {
					$('.btn-workflow-action, .actions-btn-group .dropdown-menu li').each(function () {
						const txt = $(this).text().trim();
						if (['Recommend Tour', 'Approve Tour', 'Return to Employee', 'Reject Tour'].includes(txt)) {
							$(this).remove();
						}
					});
				}, 150);

				if (['Applied', 'Recommended', 'Approved', 'Rejected'].includes(wf_state) || frm.doc.docstatus === 1) {
					frm.disable_save();
					if (frm.fields_dict) {
						Object.keys(frm.fields_dict).forEach((f) => frm.set_df_property(f, 'read_only', 1));
					}
				}
			} else {
				const tour_fields = [
					'order_date', 'employee', 'station_from', 'station_to',
					'places_to_visit', 'purpose_of_duty', 'departure_date',
					'return_date', 'sanctioned_travel_mode', 'ta_advance_sanctioned'
				];
				tour_fields.forEach((f) => frm.set_df_property(f, 'read_only', 1));

				const is_ro = user_emp && frm.doc.reports_to && user_emp === frm.doc.reports_to;
				const is_sa = user_emp && frm.doc.leave_approver && user_emp === frm.doc.leave_approver;

				if (wf_state === 'Recommended' && is_ro && !is_sa) {
					setTimeout(() => {
						$('.btn-workflow-action, .actions-btn-group .dropdown-menu li').each(function () {
							const txt = $(this).text().trim();
							if (['Approve Tour', 'Return to Employee', 'Reject Tour'].includes(txt)) {
								$(this).remove();
							}
						});
					}, 150);
					frm.disable_save();
				} else if (wf_state === 'Returned to Employee') {
					setTimeout(() => {
						$('.btn-workflow-action, .actions-btn-group .dropdown-menu li').each(function () {
							const txt = $(this).text().trim();
							if (['Re-submit Tour Order'].includes(txt)) {
								$(this).remove();
							}
						});
					}, 150);
					frm.disable_save();
				}
			}
		});
	}
});
