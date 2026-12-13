// Copyright (c) 2026, NexGen ERP Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on('CGHS Medical Claim', {
	refresh(frm) {
		if (frm.is_new() && !frm.doc.employee) {
			frappe.db.get_value('Govt Employee', { user_id: frappe.session.user }, 'name', (r) => {
				if (r && r.name) {
					frm.set_value('employee', r.name);
				}
			});
		}

		// Lock Employee field for general staff so they can only apply for themselves
		const is_privileged = frappe.user.has_role('System Manager')
			|| frappe.user.has_role('Administrator')
			|| frappe.user.has_role('Establishment Officer')
			|| frappe.user.has_role('Dealing Assistant');
		if (!is_privileged) {
			frm.set_df_property('employee', 'read_only', 1);
		}

		// DDO / Office Scrutiny fields must be read-only for the applicant
		const is_ddo_or_admin = frappe.user.has_role('System Manager')
			|| frappe.user.has_role('Administrator')
			|| frappe.user.has_role('Drawing and Disbursing Officer');
		const is_da_or_admin = is_ddo_or_admin || frappe.user.has_role('Dealing Assistant');

		if (!is_ddo_or_admin) {
			frm.set_df_property('sanctioned_amount', 'read_only', 1);
		}
		if (!is_da_or_admin) {
			frm.set_df_property('cghs_package_rate_verified', 'read_only', 1);
			frm.set_df_property('remarks', 'read_only', 1);
		}
	},

	opd_amount(frm) { recalculate_cghs_totals(frm); },
	test_investigations_amount(frm) { recalculate_cghs_totals(frm); },
	indoor_treatment_amount(frm) { recalculate_cghs_totals(frm); },
	medicines_amount(frm) { recalculate_cghs_totals(frm); },
	medical_advance_taken(frm) { recalculate_cghs_totals(frm); }
});

function recalculate_cghs_totals(frm) {
	const total = flt(frm.doc.opd_amount)
		+ flt(frm.doc.test_investigations_amount)
		+ flt(frm.doc.indoor_treatment_amount)
		+ flt(frm.doc.medicines_amount);
	const adv = flt(frm.doc.medical_advance_taken);
	const net = Math.max(0, total - adv);

	frm.set_value('total_amount_claimed', total);
	frm.set_value('net_amount_claimed', net);
}
