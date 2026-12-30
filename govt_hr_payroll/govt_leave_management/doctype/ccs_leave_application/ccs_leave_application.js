// Copyright (c) 2026, NexGen ERP Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on("CCS Leave Application", {
	refresh(frm) {
		frm.trigger("auto_set_employee_for_self");
		frm.trigger("toggle_half_day_fields");
		frm.trigger("toggle_mandatory_leave_fields");
		frm.trigger("show_approver_details");
		frm.trigger("show_employee_leave_summary");
		frm.trigger("enforce_applicant_restrictions");
		frm.trigger("disable_readonly_link_clicks");
	},

	before_workflow_action(frm) {
		if (frm.selected_workflow_action === "Return to Employee" || frm.selected_workflow_action === "Reject Leave") {
			const remarks = (frm.doc.sanctioning_authority_remarks || "").trim();
			if (!remarks) {
				frm.scroll_to_field("sanctioning_authority_remarks");
				frappe.validated = false;
				const verb = frm.selected_workflow_action === "Reject Leave" ? "rejecting" : "returning";
				frappe.throw(__("Please enter your reason in 'Approver / Return Comments' before " + verb + " this leave application."));
			}
		}
	},

	disable_readonly_link_clicks(frm) {
		if (!document.getElementById("ccs-leave-ro-link-style")) {
			const st = document.createElement("style");
			st.id = "ccs-leave-ro-link-style";
			st.textContent = `
				[data-fieldname="employee"] .control-value a,
				[data-fieldname="office_unit"] .control-value a,
				[data-fieldname="reports_to"] .control-value a,
				[data-fieldname="dealing_hand"] .control-value a,
				[data-fieldname="leave_admin"] .control-value a {
					pointer-events: none !important;
					color: inherit !important;
					text-decoration: none !important;
					cursor: default !important;
				}
			`;
			document.head.appendChild(st);
		}
		const link_fields = ["employee", "office_unit", "reports_to", "dealing_hand", "leave_admin", "leave_type"];
		const applyLock = () => {
			link_fields.forEach((fn) => {
				const ctrl = frm.fields_dict && frm.fields_dict[fn];
				if (ctrl && ctrl.$wrapper && (ctrl.df.read_only || frm.doc.docstatus === 1)) {
					ctrl.$wrapper.find(".control-value a, .link-btn").css({
						"pointer-events": "none",
						"color": "inherit",
						"text-decoration": "none",
						"cursor": "default"
					});
				}
			});
		};
		applyLock();
		setTimeout(applyLock, 150);
	},

	auto_set_employee_for_self(frm) {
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

	enforce_applicant_restrictions(frm) {
		const has_remarks = Boolean((frm.doc.sanctioning_authority_remarks || "").trim());
		if (frm.is_new()) {
			frm.set_df_property("sanctioning_authority_remarks", "hidden", 1);
			return;
		}
		if (frappe.session.user !== "Administrator") {
			const cur_state = frm.doc.workflow_state || frm.doc.status || "";
			if (cur_state !== "Returned to Employee" || frm.doc.owner !== frappe.session.user) {
				const leave_detail_fields = [
					"employee", "office_unit", "leave_type", "from_date", "to_date",
					"half_day", "half_day_date", "half_day_session",
					"prefix_holidays", "prefix_from_date", "prefix_to_date",
					"suffix_holidays", "suffix_from_date", "suffix_to_date",
					"reason_for_leave", "permission_to_leave_station", "station_leave_address",
					"is_ltc_availed", "ltc_block_year", "is_leave_encashment_sought", "encashment_days",
					"medical_certificate_attached", "medical_certificate_file",
					"address_during_leave", "contact_number"
				];
				leave_detail_fields.forEach(f => frm.set_df_property(f, "read_only", 1));
				frm.trigger("disable_readonly_link_clicks");
			}
		}

		frappe.db.get_value("Govt Employee", { "user_id": frappe.session.user }, "name", function(r) {
			const user_emp = r ? r.name : null;
			const is_applicant = (frm.doc.owner === frappe.session.user) || (user_emp && user_emp === frm.doc.employee);

			if (is_applicant && frappe.session.user !== "Administrator") {
				frm.set_df_property("sanctioning_authority_remarks", "hidden", has_remarks ? 0 : 1);
				frm.set_df_property("sanctioning_authority_remarks", "read_only", 1);
				// 1. Hide Approval Action buttons to prevent Self-Approval
				setTimeout(() => {
					$(".btn-workflow-action").each(function() {
						const action_text = $(this).text().trim();
						if (["Recommend Leave", "Verify & Forward to Admin", "Sanction Leave", "Scrutinize Leave", "Verify Leave Balance", "Reject Leave", "Recommend", "Sanction"].includes(action_text)) {
							$(this).remove();
						}
					});
				}, 150);

				// 2. Lock form fields if application is already submitted and not returned
				const current_state = frm.doc.workflow_state || frm.doc.status;
				const locked_states = ["Applied", "Scrutinized", "Recommended", "Verified by Dealing Hand", "Sanctioned", "Sanctioned by Competent Authority", "Recommended by RO", "Verified by Dealing Clerk", "Rejected"];
				if (locked_states.includes(current_state) || frm.doc.docstatus === 1) {
					frm.disable_save();
					if (frm.fields_dict) {
						Object.keys(frm.fields_dict).forEach(f => {
							frm.set_df_property(f, "read_only", 1);
						});
					}

					const fetchName = (empCode, fallback) => {
						if (!empCode) return Promise.resolve(fallback);
						return frappe.db.get_value("Govt Employee", empCode, "employee_name")
							.then(res => (res && res.message && res.message.employee_name) ? res.message.employee_name : empCode)
							.catch(() => empCode);
					};

					Promise.all([
						fetchName(frm.doc.reports_to, "Reporting Officer"),
						fetchName(frm.doc.leave_approver, "Sanctioning Authority")
					]).then(([ro_name, sa_name]) => {
						frm.dashboard.clear_headline();
						if (frm.doc.docstatus === 1 || current_state === "Sanctioned" || current_state === "Sanctioned by Competent Authority") {
							frm.dashboard.set_headline_alert(
								__(`<b>Leave Sanctioned</b>: Your leave application has been approved by Admin.`),
								"green"
							);
						} else if (current_state === "Rejected") {
							frm.dashboard.set_headline_alert(
								__(`<b>Leave Rejected</b>: This leave application was rejected.`),
								"red"
							);
						} else {
							frm.dashboard.set_headline_alert(
								__(`<b>Application Submitted & Locked</b>: This leave application is under review (Reporting Officer: ${ro_name} → Dealing Hand → Admin). You cannot amend or modify dates/details while under official scrutiny.`),
								"blue"
							);
						}
					});
				}
			} else if (frappe.session.user !== "Administrator") {
				const is_admin_role = frappe.user.has_role("System Manager") || frappe.user.has_role("Govt HR Admin");
				frm.set_df_property("sanctioning_authority_remarks", "hidden", 0);
				frm.set_df_property("sanctioning_authority_remarks", "read_only", frm.doc.docstatus === 1 ? 1 : 0);
				// Neither RO, Dealing Hand, nor Admin may amend employee's leave details; only Approver / Return Comments is editable
				if (!frm.is_new()) {
					const leave_detail_fields = [
						"employee", "office_unit", "leave_type", "from_date", "to_date",
						"half_day", "half_day_date", "half_day_session",
						"prefix_holidays", "prefix_from_date", "prefix_to_date",
						"suffix_holidays", "suffix_from_date", "suffix_to_date",
						"reason_for_leave", "permission_to_leave_station", "station_leave_address",
						"is_ltc_availed", "ltc_block_year", "is_leave_encashment_sought", "encashment_days",
						"medical_certificate_attached", "medical_certificate_file",
						"address_during_leave", "contact_number"
					];
					leave_detail_fields.forEach(f => frm.set_df_property(f, "read_only", 1));
					frm.trigger("disable_readonly_link_clicks");
				}

				// Enforce strict stage-based workflow buttons
				const wf_state = frm.doc.workflow_state || frm.doc.status;
				const is_ro = user_emp && frm.doc.reports_to && user_emp === frm.doc.reports_to;
				const is_dh = frappe.user.has_role("Dealing Hand - Leave Management") || frappe.user.has_role("Dealing Assistant");

				if (wf_state === "Recommended" && is_ro && !is_dh && !is_admin_role) {
					setTimeout(() => {
						$(".btn-workflow-action, .actions-btn-group .dropdown-menu li").each(function() {
							const txt = $(this).text().trim();
							if (["Verify & Forward to Admin", "Sanction Leave", "Reject Leave", "Return to Employee"].includes(txt)) {
								$(this).remove();
							}
						});
					}, 150);
					frm.disable_save();
				} else if (wf_state === "Verified by Dealing Hand" && !is_admin_role) {
					setTimeout(() => {
						$(".btn-workflow-action, .actions-btn-group .dropdown-menu li").each(function() {
							const txt = $(this).text().trim();
							if (["Sanction Leave", "Reject Leave", "Return to Employee"].includes(txt)) {
								$(this).remove();
							}
						});
					}, 150);
					frm.disable_save();
				} else if (wf_state === "Returned to Employee" && !is_admin_role) {
					// Only the applicant (or Admin) can edit & re-submit a returned leave application
					setTimeout(() => {
						$(".btn-workflow-action, .actions-btn-group .dropdown-menu li").each(function() {
							const txt = $(this).text().trim();
							if (["Re-submit Leave"].includes(txt)) {
								$(this).remove();
							}
						});
					}, 150);
					frm.disable_save();
				}
			}
		});
	},

	reports_to(frm) {
		frm.trigger("show_approver_details");
	},

	dealing_hand(frm) {
		frm.trigger("show_approver_details");
	},

	leave_admin(frm) {
		frm.trigger("show_approver_details");
	},

	show_approver_details(frm) {
		if (frm.doc.reports_to) {
			frappe.db.get_value("Govt Employee", frm.doc.reports_to, ["employee_name", "designation"], function(r) {
				if (r && r.employee_name) {
					frm.set_df_property("reports_to", "description", `<b>Reporting Officer:</b> ${r.employee_name} (${r.designation || 'Staff'})`);
				}
			});
		} else {
			frm.set_df_property("reports_to", "description", __("Immediate superior recommending leave"));
		}

		if (frm.doc.dealing_hand) {
			frappe.db.get_value("User", frm.doc.dealing_hand, "full_name", function(r) {
				if (r && r.full_name) {
					frm.set_df_property("dealing_hand", "description", `<b>Dealing Hand:</b> ${r.full_name}`);
				}
			});
		} else {
			frm.set_df_property("dealing_hand", "description", __("Leave Management Dealing Hand"));
		}

		if (frm.doc.leave_admin) {
			frappe.db.get_value("User", frm.doc.leave_admin, "full_name", function(r) {
				if (r && r.full_name) {
					frm.set_df_property("leave_admin", "description", `<b>Leave Admin:</b> ${r.full_name}`);
				}
			});
		} else {
			frm.set_df_property("leave_admin", "description", __("Common Office Admin (Approving Authority)"));
		}
	},

	employee(frm) {
		if (frm.doc.employee) {
			frappe.db.get_value("Govt Employee", frm.doc.employee, ["gender", "employee_name", "designation", "office_unit", "reports_to", "leave_dealing_hand", "leave_admin", "leave_approver"], function (r) {
				if (r) {
					frm.doc.__emp_gender = r.gender;
					const empIds = [frm.doc.employee, r.reports_to].filter(Boolean);
					const userIds = [r.leave_dealing_hand, r.leave_admin].filter(Boolean);
					const applyValues = () => {
						if (r.employee_name) frm.set_value("employee_name", r.employee_name);
						if (r.designation) frm.set_value("designation", r.designation);
						if (r.office_unit) frm.set_value("office_unit", r.office_unit);
						if (r.reports_to) frm.set_value("reports_to", r.reports_to);
						if (r.leave_dealing_hand) frm.set_value("dealing_hand", r.leave_dealing_hand);
						if (r.leave_admin) frm.set_value("leave_admin", r.leave_admin);
						if (r.leave_approver) frm.set_value("leave_approver", r.leave_approver);
						frm.trigger("show_approver_details");
						frm.trigger("disable_readonly_link_clicks");
						if (frm.doc.leave_type) {
							frm.trigger("leave_type");
						}
					};

					const p1 = empIds.length ? frappe.db.get_list("Govt Employee", {
						filters: { name: ["in", empIds] },
						fields: ["name", "employee_name"],
						limit: 10
					}).then((rows) => {
						(rows || []).forEach((row) => {
							if (frappe.utils && frappe.utils.add_link_title) {
								frappe.utils.add_link_title("Govt Employee", row.name, row.employee_name);
							}
						});
					}) : Promise.resolve();

					const p2 = userIds.length ? frappe.db.get_list("User", {
						filters: { name: ["in", userIds] },
						fields: ["name", "full_name"],
						limit: 10
					}).then((rows) => {
						(rows || []).forEach((row) => {
							if (frappe.utils && frappe.utils.add_link_title) {
								frappe.utils.add_link_title("User", row.name, row.full_name);
							}
						});
					}) : Promise.resolve();

					Promise.all([p1, p2]).then(applyValues).catch(applyValues);
				}
			});
		}
	},

	half_day(frm) {
		frm.trigger("toggle_half_day_fields");
		if (frm.doc.half_day) {
			const date = frm.doc.half_day_date || frm.doc.from_date || frappe.datetime.get_today();
			frm.set_value("half_day_date", date);
			frm.set_value("from_date", date);
			frm.set_value("to_date", date);
			frm.set_value("total_days", 0.5);
		} else {
			frm.trigger("calculate_days");
		}
	},

	half_day_date(frm) {
		if (frm.doc.half_day && frm.doc.half_day_date) {
			frm.set_value("from_date", frm.doc.half_day_date);
			frm.set_value("to_date", frm.doc.half_day_date);
			frm.set_value("total_days", 0.5);
		}
	},

	toggle_half_day_fields(frm) {
		const is_hd = frm.doc.half_day ? true : false;
		if (frm.fields_dict.half_day_date) {
			frm.toggle_display(["half_day_date", "half_day_session"], is_hd);
			frm.toggle_reqd("half_day_date", is_hd);
		}
	},

	leave_type(frm) {
		frm.trigger("toggle_mandatory_leave_fields");
		if (!frm.doc.leave_type) return;

		// Clarification on Half Pay Leave (HPL) vs Half Day Leave
		if (frm.doc.leave_type === "Half Pay Leave") {
			frappe.show_alert({
				message: __("ℹ️ Note: 'Half Pay Leave' (HPL) is statutory leave with half salary for a FULL day (1 full day absence = 1 day count). If you want half-day absence (0.5 day), click 'Actions' -> 'Apply Half Day (0.5d)'."),
				indicator: "blue"
			}, 7);
		}

		// Friendly Rule Guidance on Gender
		if (frm.doc.employee) {
			frappe.db.get_value("Govt Employee", frm.doc.employee, "gender", function (r) {
				const gender = r ? r.gender : frm.doc.__emp_gender;
				const lt = frm.doc.leave_type;

				if (lt === "Maternity Leave" && gender === "Male") {
					frappe.msgprint({
						title: __("Statutory Rule Notice (CCS Rule 43)"),
						indicator: "orange",
						message: __("<b>Maternity Leave</b> is admissible strictly to <b>Female Government servants</b>.<br><br>The selected employee (<b>{0}</b>) is registered as <b>Male</b>. To apply for Maternity Leave, please select a female employee.").format(frm.doc.employee_name || frm.doc.employee)
					});
				} else if (lt === "Paternity Leave" && gender === "Female") {
					frappe.msgprint({
						title: __("Statutory Rule Notice (CCS Rule 43-A)"),
						indicator: "orange",
						message: __("<b>Paternity Leave</b> is admissible strictly to <b>Male Government servants</b>.<br><br>The selected employee (<b>{0}</b>) is registered as <b>Female</b>.").format(frm.doc.employee_name || frm.doc.employee)
					});
				}
			});
		}

		// Auto-fetch balance
		if (frm.doc.employee && frm.doc.leave_type) {
			frappe.call({
				method: "govt_hr_payroll.govt_leave_management.doctype.ccs_leave_application.ccs_leave_application.get_leave_balance",
				args: {
					employee: frm.doc.employee,
					leave_type: frm.doc.leave_type
				},
				callback: function (r) {
					if (r.message !== undefined) {
						frm.set_value("current_balance", r.message);
					}
				}
			});
		}
	},

	from_date(frm) {
		if (frm.doc.half_day) {
			frm.set_value("half_day_date", frm.doc.from_date);
			frm.set_value("to_date", frm.doc.from_date);
			frm.set_value("total_days", 0.5);
		} else {
			frm.trigger("calculate_days");
		}
	},

	to_date(frm) {
		if (!frm.doc.half_day) {
			frm.trigger("calculate_days");
		}
	},

	calculate_days(frm) {
		if (frm.doc.half_day || frm.doc.total_days === 0.5) {
			frm.set_value("total_days", 0.5);
			return;
		}
		if (frm.doc.from_date && frm.doc.to_date) {
			let days = frappe.datetime.get_diff(frm.doc.to_date, frm.doc.from_date) + 1;
			frm.set_value("total_days", days > 0 ? days : 0);
		}
	},

	toggle_mandatory_leave_fields(frm) {
		const is_commuted = frm.doc.leave_type === "Commuted Leave";
		if (is_commuted && frm.doc.docstatus === 0 && !frm.doc.medical_certificate_attached) {
			frm.set_value("medical_certificate_attached", 1);
		}
		const has_prefix = !!(frm.doc.prefix_holidays && frm.doc.prefix_holidays !== "Nil / None");
		const has_suffix = !!(frm.doc.suffix_holidays && frm.doc.suffix_holidays !== "Nil / None");
		frm.toggle_reqd("prefix_from_date", has_prefix);
		frm.toggle_reqd("prefix_to_date", has_prefix);
		frm.toggle_reqd("suffix_from_date", has_suffix);
		frm.toggle_reqd("suffix_to_date", has_suffix);
		frm.toggle_reqd("station_leave_address", !!frm.doc.permission_to_leave_station);
		frm.toggle_reqd("ltc_block_year", !!frm.doc.is_ltc_availed);
		frm.toggle_reqd("encashment_days", !!frm.doc.is_leave_encashment_sought);
		frm.toggle_reqd("medical_certificate_file", is_commuted || !!frm.doc.medical_certificate_attached);
	},

	permission_to_leave_station(frm) {
		frm.trigger("toggle_mandatory_leave_fields");
	},

	is_ltc_availed(frm) {
		frm.trigger("toggle_mandatory_leave_fields");
	},

	is_leave_encashment_sought(frm) {
		frm.trigger("toggle_mandatory_leave_fields");
	},

	medical_certificate_attached(frm) {
		frm.trigger("toggle_mandatory_leave_fields");
	},

	prefix_holidays(frm) {
		if (!frm.doc.prefix_holidays || frm.doc.prefix_holidays === "Nil / None") {
			frm.set_value("prefix_from_date", null);
			frm.set_value("prefix_to_date", null);
		}
		frm.trigger("toggle_mandatory_leave_fields");
	},

	suffix_holidays(frm) {
		if (!frm.doc.suffix_holidays || frm.doc.suffix_holidays === "Nil / None") {
			frm.set_value("suffix_from_date", null);
			frm.set_value("suffix_to_date", null);
		}
		frm.trigger("toggle_mandatory_leave_fields");
	},

	show_employee_leave_summary(frm) {
		if (!frm.doc.employee || frm.is_new()) return;
		const is_reviewer = frappe.user.has_role([
			"Reporting Officer",
			"Dealing Hand - Leave Management",
			"Dealing Assistant",
			"Govt HR Admin",
			"System Manager"
		]);
		if (!is_reviewer) return;

		frappe.call({
			method: "govt_hr_payroll.govt_leave_management.leave_dashboard.get_employee_leave_dashboard",
			args: { employee: frm.doc.employee },
			callback(r) {
				if (!r || !r.message || !r.message.leave_cards) return;
				const cards = r.message.leave_cards.filter((c) => !c.is_claim);
				if (!cards.length) return;

				const esc = (s) => frappe.utils.escape_html(String(s || ""));
				const chips = cards.map((c) => {
					const isCurrent = frm.doc.leave_type && c.leave_type === frm.doc.leave_type;
					const border = isCurrent ? `2px solid ${c.color || "#2563eb"}` : "1px solid #cbd5e1";
					const bg = isCurrent ? "#eff6ff" : "#ffffff";
					return `<div style="padding:6px 10px;border-radius:8px;border:${border};background:${bg};min-width:120px;">
						<div style="font-size:11px;font-weight:700;color:#334155;">${esc(c.title)}</div>
						<div style="font-size:13px;font-weight:800;color:${esc(c.color || "#0f172a")};margin-top:2px;">${esc(c.value)} <span style="font-size:10px;font-weight:600;color:#64748b;">${esc(c.sub_text)}</span></div>
					</div>`;
				}).join("");

				const html = `
					<div id="ccs-emp-leave-summary-banner" style="margin:6px 0 10px 0;padding:10px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;">
						<div style="font-size:12px;font-weight:700;color:#1e293b;margin-bottom:8px;">
							📊 Applicant Leave Balance &amp; Taken Summary — ${esc(frm.doc.employee_name || frm.doc.employee)}
						</div>
						<div style="display:flex;flex-wrap:wrap;gap:8px;">${chips}</div>
					</div>
				`;

				const existing = frm.$wrapper.find("#ccs-emp-leave-summary-banner");
				if (existing.length) {
					existing.replaceWith(html);
				} else if (frm.dashboard && frm.dashboard.wrapper) {
					frm.dashboard.wrapper.append(html);
				}
			}
		});
	}
});
