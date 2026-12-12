// Copyright (c) 2026, NexGen ERP Technologies and contributors
// For license information, please see license.txt

function recalculate_cea_totals(frm) {
	let tot_claimed = 0;
	let tot_admissible = 0;
	const ANNUAL_CEA_CEILING = 27000;
	const ANNUAL_HOSTEL_CEILING = 81000;

	(frm.doc.children || []).forEach(row => {
		const child_exp = flt(row.tuition_fee) + flt(row.books_notebooks_fee) + flt(row.uniform_fee);
		const hostel_exp = flt(row.hostel_subsidy_claimed);
		row.total_claimed_child = child_exp + hostel_exp;
		tot_claimed += row.total_claimed_child;
		tot_admissible += Math.min(child_exp, ANNUAL_CEA_CEILING) + Math.min(hostel_exp, ANNUAL_HOSTEL_CEILING);
	});

	frm.refresh_field("children");
	frm.set_value("total_amount_claimed", tot_claimed);
	frm.set_value("total_amount_admissible", tot_admissible);
	frm.set_value("total_amount_sanctioned", tot_admissible);
}

frappe.ui.form.on("CEA Claim", {
	refresh(frm) {
		const is_hr_or_admin = frappe.user.has_role(["System Manager", "Govt HR Admin", "Dealing Assistant", "Drawing and Disbursing Officer", "Section Officer"]);
		if (frm.is_new() && !frm.doc.employee) {
			frappe.db.get_value("Govt Employee", { "user_id": frappe.session.user }, "name", function(r) {
				if (r && r.name) {
					frm.set_value("employee", r.name);
					if (!is_hr_or_admin) {
						frm.set_df_property("employee", "read_only", 1);
					}
				}
			});
		} else if (!is_hr_or_admin && frm.doc.employee) {
			frm.set_df_property("employee", "read_only", 1);
		}
	},
	no_of_children(frm) {
		if (frm.doc.no_of_children > 2) {
			frappe.msgprint(__("Under DoPT CEA Rules, Children Education Allowance is admissible for up to 2 surviving children only."));
			frm.set_value("no_of_children", 2);
		}
	},
	validate(frm) {
		if (frm.doc.no_of_children > 2) {
			frappe.throw(__("Number of Surviving Children Claimed cannot exceed 2 under DoPT CEA Rules."));
		}
		if (frm.doc.children && frm.doc.children.length > 2) {
			frappe.throw(__("Cannot claim CEA for more than 2 surviving children. Found {0} children.").replace("{0}", frm.doc.children.length));
		}
	}
});

frappe.ui.form.on("CEA Claim Child Item", {
	children_add(frm) {
		if (frm.doc.children && frm.doc.children.length > 2) {
			frappe.msgprint(__("Maximum 2 surviving children are allowed under DoPT CEA Rules."));
			frm.doc.children.pop();
			frm.refresh_field("children");
		}
	},
	tuition_fee(frm, cdt, cdn) { recalculate_cea_totals(frm); },
	books_notebooks_fee(frm, cdt, cdn) { recalculate_cea_totals(frm); },
	uniform_fee(frm, cdt, cdn) { recalculate_cea_totals(frm); },
	hostel_subsidy_claimed(frm, cdt, cdn) { recalculate_cea_totals(frm); }
});
