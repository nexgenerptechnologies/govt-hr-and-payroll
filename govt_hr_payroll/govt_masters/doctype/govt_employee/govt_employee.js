// Copyright (c) 2026, NexGen ERP Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on("Govt Employee", {
	refresh(frm) {
		frm.trigger("show_officer_names");
		frm.trigger("setup_hierarchy_queries");
		if (!frm.is_new()) {
			frm.add_custom_button(__("Create / View Monthly Pay Bill"), function() {
				frappe.set_route("List", "Govt Pay Bill");
			}, __("Payroll"));
		}
		if (frappe.session.user === "Administrator" || frappe.user.has_role("System Manager") || frappe.user.has_role("Govt HR Admin")) {
			frm.add_custom_button(__("Create Dealing Hand / Admin Login"), function() {
				frappe.prompt([
					{ fieldname: "full_name", fieldtype: "Data", label: __("Full Name"), reqd: 1 },
					{ fieldname: "email", fieldtype: "Data", label: __("Login Email"), options: "Email", reqd: 1 },
					{
						fieldname: "portal_role",
						fieldtype: "Select",
						label: __("Role"),
						options: "Dealing Hand - Leave Management\nDealing Hand - Payroll\nDealing Hand - Income Tax\nDealing Hand - Claims & Reimbursement\nDealing Hand - Tour TA DA\nAdmin\nDDO",
						reqd: 1
					},
					{ fieldname: "password", fieldtype: "Password", label: __("Set Password"), reqd: 1 }
				], function(vals) {
					frappe.call({
						method: "govt_hr_payroll.govt_masters.doctype.govt_employee.govt_employee.create_operator_user",
						args: vals,
						freeze: true,
						callback: function(r) {
							if (r && r.message) {
								frappe.msgprint({
									title: __("Login Created"),
									indicator: "green",
									message: __("User <b>{0}</b> ({1}) created with role <b>{2}</b>. You can now select them in Employee Master.", [r.message.full_name, r.message.user, r.message.role])
								});
							}
						}
					});
				}, __("Create Dealing Hand / Admin Login (Non-Employee)"), __("Create Login"));
			}, __("Actions"));
		}
	},

	reports_to(frm) {
		frm.trigger("show_officer_names");
	},

	leave_approver(frm) {
		frm.trigger("show_officer_names");
	},

	setup_hierarchy_queries(frm) {
		const emp_role_filters = {
			reports_to: ["Reporting Officer", "Section Officer", "Controlling Officer", "Competent Authority", "Govt HR Admin", "System Manager"],
			tour_controlling_officer: ["Controlling Officer", "Competent Authority", "Govt HR Admin"]
		};
		Object.keys(emp_role_filters).forEach((fieldname) => {
			if (frm.fields_dict[fieldname]) {
				frm.set_query(fieldname, () => ({
					query: "govt_hr_payroll.govt_masters.doctype.govt_employee.govt_employee.get_employees_by_role",
					filters: {
						roles: emp_role_filters[fieldname],
						exclude_employee: frm.doc.name || ""
					}
				}));
			}
		});

		const user_role_filters = {
			leave_dealing_hand: ["Dealing Hand - Leave Management", "Dealing Assistant", "Govt HR Admin"],
			leave_admin: ["Govt HR Admin", "System Manager"],
			claims_dealing_hand: ["Dealing Hand - Claims & Reimbursement", "Dealing Assistant", "Govt HR Admin"],
			claims_approver: ["Drawing and Disbursing Officer", "Govt HR Admin", "System Manager"],
			tour_dealing_hand: ["Dealing Hand - Tour TA DA", "Dealing Assistant", "Govt HR Admin"],
			tour_sanctioning_authority: ["Drawing and Disbursing Officer", "Govt HR Admin", "System Manager"]
		};
		Object.keys(user_role_filters).forEach((fieldname) => {
			if (frm.fields_dict[fieldname]) {
				frm.set_query(fieldname, () => ({
					query: "govt_hr_payroll.govt_masters.doctype.govt_employee.govt_employee.get_users_by_role",
					filters: {
						roles: user_role_filters[fieldname],
						exclude_user: frm.doc.user_id || ""
					}
				}));
			}
		});
	},

	show_officer_names(frm) {
		if (frm.doc.reports_to) {
			frappe.db.get_value("Govt Employee", frm.doc.reports_to, ["employee_name", "designation"], function(r) {
				if (r && r.employee_name) {
					frm.set_df_property("reports_to", "description", `<b>Officer:</b> ${r.employee_name} (${r.designation || 'Staff'})`);
				}
			});
		} else {
			frm.set_df_property("reports_to", "description", __("Immediate superior who scrutinizes & recommends leave applications"));
		}

		if (frm.doc.leave_approver) {
			frappe.db.get_value("Govt Employee", frm.doc.leave_approver, ["employee_name", "designation"], function(r) {
				if (r && r.employee_name) {
					frm.set_df_property("leave_approver", "description", `<b>Authority:</b> ${r.employee_name} (${r.designation || 'Staff'})`);
				}
			});
		} else {
			frm.set_df_property("leave_approver", "description", __("Competent Authority who sanctions / approves leave"));
		}
	},

	first_name(frm) {
		frm.trigger("set_full_name");
	},
	last_name(frm) {
		frm.trigger("set_full_name");
	},
	set_full_name(frm) {
		let name = [frm.doc.first_name, frm.doc.last_name].filter(Boolean).join(" ");
		frm.set_value("employee_name", name);
	},

	pay_matrix_level(frm) {
		if (frm.doc.pay_matrix_level) {
			frappe.db.get_value("CPC Pay Level", frm.doc.pay_matrix_level, ["entry_pay", "grade_pay"], function(r) {
				if (r && r.entry_pay) {
					frm.set_value("basic_pay", r.entry_pay);
					frm.trigger("calc_annual_gross");
				}
			});
		}
	},

	cell_no(frm) {
		if (frm.doc.pay_matrix_level && frm.doc.cell_no) {
			frappe.db.get_value("CPC Pay Cell", {
				parent: frm.doc.pay_matrix_level,
				cell_no: frm.doc.cell_no
			}, "basic_pay", function(r) {
				if (r && r.basic_pay) {
					frm.set_value("basic_pay", r.basic_pay);
					frm.trigger("calc_annual_gross");
				}
			});
		}
	},

	cgegis_group(frm) {
		const cgegis_map = {
			"Group A": 120,
			"Group B": 60,
			"Group C": 30,
			"Group D": 15
		};
		if (frm.doc.cgegis_group && cgegis_map[frm.doc.cgegis_group]) {
			frm.set_value("cgegis_monthly_deduction", cgegis_map[frm.doc.cgegis_group]);
		}
	},

	basic_pay(frm) {
		frm.trigger("calc_annual_gross");
	},
	annual_regular_gross(frm) {
		frm.trigger("calc_total_tax_gross");
	},
	leave_encashment_taxable(frm) {
		frm.trigger("calc_total_tax_gross");
	},
	arrears_taxable(frm) {
		frm.trigger("calc_total_tax_gross");
	},
	bonus_taxable(frm) {
		frm.trigger("calc_total_tax_gross");
	},
	cea_received_taxable(frm) {
		frm.trigger("calc_total_tax_gross");
	},
	other_taxable_earnings(frm) {
		frm.trigger("calc_total_tax_gross");
	},

	calc_annual_gross(frm) {
		let bp = flt(frm.doc.basic_pay);
		if (bp > 0 && (!frm.doc.annual_regular_gross || frm.doc.annual_regular_gross === 0)) {
			let da = Math.round(bp * 0.53);
			let tpt = flt(frm.doc.tpt_allowance || 7200);
			let da_tpt = Math.round(tpt * 0.53);
			frm.set_value("annual_regular_gross", (bp + da + tpt + da_tpt) * 12);
		}
		frm.trigger("calc_total_tax_gross");
	},

	calc_total_tax_gross(frm) {
		let total = flt(frm.doc.annual_regular_gross)
			+ flt(frm.doc.leave_encashment_taxable)
			+ flt(frm.doc.arrears_taxable)
			+ flt(frm.doc.bonus_taxable)
			+ flt(frm.doc.cea_received_taxable)
			+ flt(frm.doc.other_taxable_earnings);
		frm.set_value("total_annual_gross_salary", total);
	},

	govt_quarters_availed(frm) {
		if (frm.doc.govt_quarters_availed) {
			frappe.msgprint(__("Government Quarters selected: HRA will be ₹0 on Pay Bill."));
		}
	}
});

frappe.ui.form.on("Govt Employee Hostel Item", {
	child_type(frm, cdt, cdn) {
		let row = locals[cdt][cdn];
		if (row.child_type === "Disabled / Divyang Child") {
			frappe.model.set_value(cdt, cdn, "amount", 202500);
		} else {
			frappe.model.set_value(cdt, cdn, "amount", 101250);
		}
	}
});
