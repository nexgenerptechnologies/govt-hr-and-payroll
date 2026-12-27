# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import os
import json
import frappe
from frappe.utils import flt, today

def after_install():
	setup_roles()
	setup_page_workspace_permissions()
	setup_workflow_states()
	setup_workflow_actions()
	setup_workflows()
	setup_cpc_pay_levels()
	setup_payroll_settings()
	setup_default_leave_types()
	setup_workspaces()
	setup_custom_blocks()
	setup_sidebars()
	assign_nitin_roles()
	setup_initial_employees()
	setup_govt_holidays()

def after_migrate():
	setup_roles()
	setup_page_workspace_permissions()
	setup_workflow_states()
	setup_workflow_actions()
	setup_workflows()
	setup_cpc_pay_levels()
	setup_payroll_settings()
	setup_default_leave_types()
	setup_workspaces()
	setup_custom_blocks()
	setup_sidebars()
	assign_nitin_roles()
	setup_initial_employees()
	ensure_reporting_officer_roles()
	ensure_operator_default_landing()
	setup_govt_holidays()


def ensure_operator_default_landing():
	"""Ensure all Dealing Hand and Govt HR Admin users land directly on Govt Masters."""
	operator_roles = (
		"Dealing Hand - Leave Management",
		"Dealing Hand - Payroll",
		"Dealing Hand - Income Tax",
		"Dealing Hand - Claims & Reimbursement",
		"Dealing Hand - Tour TA DA",
		"Govt HR Admin",
	)
	try:
		user_ids = frappe.db.sql_list(
			"""
			SELECT DISTINCT u.name
			FROM `tabUser` u
			INNER JOIN `tabHas Role` hr ON hr.parent = u.name AND hr.parenttype = 'User'
			WHERE u.enabled = 1
			  AND u.name NOT IN ('Administrator', 'Guest')
			  AND hr.role IN %(roles)s
			""",
			{"roles": operator_roles},
		)
		for uid in user_ids:
			updates = {}
			if frappe.db.has_column("User", "default_workspace"):
				if frappe.db.get_value("User", uid, "default_workspace") != "Govt Masters":
					updates["default_workspace"] = "Govt Masters"
			if frappe.db.has_column("User", "default_app"):
				if frappe.db.get_value("User", uid, "default_app") != "govt_hr_payroll":
					updates["default_app"] = "govt_hr_payroll"
			if updates:
				frappe.db.set_value("User", uid, updates, update_modified=False)
		frappe.db.commit()
	except Exception as e:
		frappe.log_error(f"Error setting operator default landing: {e}")

def ensure_reporting_officer_roles():
	"""Ensure every employee designated as reports_to has the Reporting Officer role."""
	try:
		ro_ids = frappe.db.sql_list(
			"SELECT DISTINCT reports_to FROM `tabGovt Employee` WHERE COALESCE(reports_to, '') != ''"
		)
		for emp_id in ro_ids:
			uid = frappe.db.get_value("Govt Employee", emp_id, "user_id")
			if uid and frappe.db.exists("User", uid) and frappe.db.exists("Role", "Reporting Officer"):
				if not frappe.db.exists("Has Role", {"parent": uid, "parenttype": "User", "role": "Reporting Officer"}):
					u = frappe.get_doc("User", uid)
					u.append("roles", {"role": "Reporting Officer"})
					u.flags.ignore_permissions = True
					u.save()
		frappe.db.commit()
	except Exception as e:
		frappe.log_error(f"Error ensuring RO roles: {e}")


def setup_govt_holidays():
	"""Pre-seed 2026 Central Government Gazetted & Restricted Holidays if Govt Holiday DocType exists."""
	if not frappe.db.exists("DocType", "Govt Holiday"):
		return
	holidays_2026 = [
		("2026-01-26", "Republic Day", "Gazetted Holiday"),
		("2026-03-04", "Holi", "Gazetted Holiday"),
		("2026-03-21", "Id-ul-Fitr", "Gazetted Holiday"),
		("2026-03-26", "Ram Navami", "Gazetted Holiday"),
		("2026-03-31", "Mahavir Jayanti", "Gazetted Holiday"),
		("2026-04-03", "Good Friday", "Gazetted Holiday"),
		("2026-05-01", "Buddha Purnima", "Gazetted Holiday"),
		("2026-05-27", "Id-ul-Zuha (Bakrid)", "Gazetted Holiday"),
		("2026-06-26", "Muharram", "Gazetted Holiday"),
		("2026-08-15", "Independence Day", "Gazetted Holiday"),
		("2026-08-26", "Milad-un-Nabi / Id-e-Milad", "Gazetted Holiday"),
		("2026-09-04", "Janmashtami", "Gazetted Holiday"),
		("2026-10-02", "Mahatma Gandhi's Birthday", "Gazetted Holiday"),
		("2026-10-20", "Dussehra (Vijay Dashami)", "Gazetted Holiday"),
		("2026-11-08", "Diwali (Deepavali)", "Gazetted Holiday"),
		("2026-11-24", "Guru Nanak's Birthday", "Gazetted Holiday"),
		("2026-12-25", "Christmas Day", "Gazetted Holiday"),
		("2026-01-01", "New Year's Day", "Restricted Holiday"),
		("2026-01-14", "Makar Sankranti / Pongal", "Restricted Holiday"),
		("2026-01-23", "Basant Panchami / Sri Panchami", "Restricted Holiday"),
		("2026-02-15", "Maha Shivaratri", "Restricted Holiday"),
		("2026-03-03", "Holika Dahan", "Restricted Holiday"),
		("2026-04-14", "Vaisakhi / Vishu", "Restricted Holiday"),
		("2026-08-28", "Raksha Bandhan", "Restricted Holiday"),
		("2026-09-14", "Ganesh Chaturthi", "Restricted Holiday"),
		("2026-11-09", "Govardhan Puja", "Restricted Holiday"),
		("2026-11-11", "Bhai Duj", "Restricted Holiday"),
	]
	for h_date, h_name, h_type in holidays_2026:
		try:
			if not frappe.db.exists("Govt Holiday", {"holiday_date": h_date, "holiday_type": h_type}):
				doc = frappe.new_doc("Govt Holiday")
				doc.holiday_date = h_date
				doc.holiday_name = h_name
				doc.holiday_type = h_type
				doc.year = 2026
				doc.flags.ignore_permissions = True
				doc.insert()
		except Exception as e:
			frappe.log_error(f"Error seeding Govt Holiday {h_date}: {e}")
	frappe.db.commit()

def cleanup_duplicate_roles():
	"""
	Deduplicates any duplicate Role records in tabRole, e.g. multiple entries with label or name 'Employee Master'.
	Merges role references in tabHas Role and tabCustom DocPerm, then removes redundant records.
	"""
	try:
		roles = frappe.get_all("Role", fields=["name", "role_name"])
		seen = {}
		for r in roles:
			clean_name = (r.role_name or r.name or "").strip()
			if not clean_name:
				continue
			if clean_name in seen:
				dup_name = r.name
				canonical_name = seen[clean_name]
				# Re-link existing user assignments to canonical role
				frappe.db.sql("UPDATE `tabHas Role` SET role = %s WHERE role = %s", (canonical_name, dup_name))
				frappe.db.sql("UPDATE `tabCustom DocPerm` SET role = %s WHERE role = %s", (canonical_name, dup_name))
				frappe.db.delete("Role", {"name": dup_name})
			else:
				seen[clean_name] = r.name
		frappe.db.commit()
	except Exception as e:
		frappe.log_error(f"Error deduplicating roles: {e}")

def setup_page_workspace_permissions():
	"""
	Purges any Custom DocPerm overrides for our app's custom doctypes so that
	Frappe uses the rich permissions defined in each DocType's JSON file (with create,
	write, read, submit, amend).
	Only core framework DocTypes ('Page', 'Workspace') maintain Custom DocPerm for desk access.
	"""
	# 1. Purge all Custom DocPerm for app-owned DocTypes to prevent overriding JSON permissions
	custom_doctypes = [
		"CCS Leave Type", "CCS Leave Ledger Entry", "CCS Leave Application",
		"DO Part Two Order", "Govt Holiday", "Govt Employee", "Govt Office Unit", "Tour Movement Order",
		"TADA Final Claim", "CEA Claim", "CGHS Medical Claim",
		"Govt Income Tax Statement", "Due Drawn Arrear", "Govt Pay Bill",
		"Supplementary Pay Bill"
	]
	frappe.db.delete("Custom DocPerm", {"parent": ["in", custom_doctypes]})

	# 2. Grant Read access to standard Frappe 'Page' and 'Workspace' for all Desk roles
	roles = [
		"System Manager", "Desk User", "Govt HR Admin", "Dealing Assistant",
		"Dealing Hand - Leave Management", "Dealing Hand - Payroll",
		"Dealing Hand - Income Tax", "Dealing Hand - Claims & Reimbursement",
		"Dealing Hand - Tour TA DA",
		"Section Officer", "Reporting Officer", "Competent Authority",
		"Controlling Officer", "Drawing and Disbursing Officer", "Govt Employee",
		"Employee Master", "Employee"
	]
	for doctype in ["Page", "Workspace"]:
		for role in roles:
			try:
				if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
					p = frappe.new_doc("Custom DocPerm")
					p.parent = doctype
					p.parenttype = "DocType"
					p.parentfield = "permissions"
					p.role = role
					p.permlevel = 0
					p.read = 1
					p.flags.ignore_permissions = True
					p.insert()
			except Exception as e:
				frappe.log_error(f"Error setting {doctype} permission for {role}: {e}")
	frappe.db.commit()

def assign_nitin_roles():
	"""
	Automatically grants User 'Nitin' full operational access to the 
	Government HR & Payroll system, while stripping unrelated ERP/stock/accounts roles.
	"""
	try:
		users = frappe.get_all(
			"User",
			filters=[["name", "like", "%nitin%"]],
			fields=["name"]
		)
		if not users:
			users = frappe.get_all(
				"User",
				filters=[["first_name", "like", "%nitin%"]],
				fields=["name"]
			)
		if not users:
			users = frappe.get_all(
				"User",
				filters=[["email", "like", "%nitin%"]],
				fields=["name"]
			)

		for u in users:
			user_doc = frappe.get_doc("User", u.name)

			# Strictly assign ONLY Government HR & Payroll roles and System Administration
			allowed_roles = [
				"System Manager",
				"Desk User",
				"Workspace Manager",
				"Govt HR Admin",
				"Govt Employee",
				"Employee Master",
				"Dealing Assistant",
				"Section Officer",
				"Reporting Officer",
				"Competent Authority",
				"Controlling Officer",
				"Drawing and Disbursing Officer",
				"Pay and Accounts Officer"
			]

			# Completely wipe out all unrelated commercial/loan/school/marketing roles
			user_doc.set("roles", [])
			for ar in allowed_roles:
				if frappe.db.exists("Role", ar):
					user_doc.append("roles", {"role": ar})

			# Completely unblock all modules (empty block_modules)
			user_doc.set("block_modules", [])
			user_doc.enabled = 1
			user_doc.flags.ignore_permissions = True
			user_doc.save()
			frappe.db.delete("Block Module", {"parent": user_doc.name})

			# Remove user-customized workspace overrides so standard workspace is loaded
			try:
				frappe.db.delete("Workspace", {"for_user": user_doc.name})
			except Exception:
				pass

		frappe.db.commit()
	except Exception as e:
		frappe.log_error(f"Error auto-assigning Govt HR roles to Nitin: {e}")

def setup_roles():
	cleanup_duplicate_roles()
	roles = [
		{"role_name": "Govt Employee", "desk_access": 1},
		{"role_name": "Employee Master", "desk_access": 1},
		{"role_name": "Dealing Assistant", "desk_access": 1},
		{"role_name": "Dealing Hand - Leave Management", "desk_access": 1},
		{"role_name": "Dealing Hand - Payroll", "desk_access": 1},
		{"role_name": "Dealing Hand - Income Tax", "desk_access": 1},
		{"role_name": "Dealing Hand - Claims & Reimbursement", "desk_access": 1},
		{"role_name": "Dealing Hand - Tour TA DA", "desk_access": 1},
		{"role_name": "Section Officer", "desk_access": 1},
		{"role_name": "Reporting Officer", "desk_access": 1},
		{"role_name": "Competent Authority", "desk_access": 1},
		{"role_name": "Controlling Officer", "desk_access": 1},
		{"role_name": "Drawing and Disbursing Officer", "desk_access": 1},
		{"role_name": "Pay and Accounts Officer", "desk_access": 1},
		{"role_name": "Govt HR Admin", "desk_access": 1}
	]
	for r in roles:
		try:
			if not frappe.db.exists("Role", r["role_name"]):
				doc = frappe.new_doc("Role")
				doc.role_name = r["role_name"]
				doc.desk_access = r.get("desk_access", 1)
				doc.flags.ignore_permissions = True
				doc.insert()
		except Exception as e:
			frappe.log_error(f"Error creating role {r['role_name']}: {e}")
	frappe.db.commit()

def setup_workflow_states():
	states = [
		{"workflow_state_name": "Draft", "style": "Primary"},
		{"workflow_state_name": "Under Verification", "style": "Warning"},
		{"workflow_state_name": "Recommended for Sanction", "style": "Info"},
		{"workflow_state_name": "Sanctioned & Passed", "style": "Success"},
		{"workflow_state_name": "Returned to Maker", "style": "Danger"},
		{"workflow_state_name": "Applied", "style": "Primary"},
		{"workflow_state_name": "Scrutinized", "style": "Warning"},
		{"workflow_state_name": "Recommended", "style": "Info"},
		{"workflow_state_name": "Recommended by RO", "style": "Info"},
		{"workflow_state_name": "Sanctioned", "style": "Success"},
		{"workflow_state_name": "Rejected", "style": "Danger"},
		{"workflow_state_name": "Returned to Employee", "style": "Danger"},
		{"workflow_state_name": "Claim Drafted", "style": "Primary"},
		{"workflow_state_name": "Scrutinized by Office", "style": "Warning"},
		{"workflow_state_name": "Countersigned by Controlling Officer", "style": "Info"},
		{"workflow_state_name": "Recommended by SO", "style": "Info"},
		{"workflow_state_name": "Sanctioned for Payment", "style": "Success"},
		{"workflow_state_name": "Returned for Rectification", "style": "Danger"},
		{"workflow_state_name": "Approved", "style": "Success"},
		{"workflow_state_name": "Verified by Dealing Hand", "style": "Info"}
	]
	for s in states:
		try:
			if not frappe.db.exists("Workflow State", s["workflow_state_name"]):
				doc = frappe.new_doc("Workflow State")
				doc.workflow_state_name = s["workflow_state_name"]
				doc.style = s.get("style", "Primary")
				doc.flags.ignore_permissions = True
				doc.insert()
		except Exception as e:
			frappe.log_error(f"Error creating workflow state {s['workflow_state_name']}: {e}")
	frappe.db.commit()

def setup_workflow_actions():
	actions = [
		"Submit for Verification",
		"Verify & Recommend",
		"Return with Queries",
		"Re-submit for Verification",
		"Sanction & Finalize",
		"Return to SO",
		"Forward for Scrutiny",
		"Forward for Recommendation",
		"Recommend Leave",
		"Verify Leave Balance",
		"Return to Employee",
		"Sanction Leave",
		"Reject Leave",
		"Submit Claim",
		"Verify Claim",
		"Verify & Forward to DDO",
		"Countersign & Sanction",
		"Sanction Claim",
		"Reject Claim",
		"Return to Individual",
		"Submit Tour Bill",
		"Audit Tour Claims",
		"Countersign Claim",
		"Sanction Travel Bill",
		"Return to Claimant",
		"Re-submit Leave",
		"Re-submit Claim",
		"Re-submit Tour Bill",
		"Submit Tour Order",
		"Recommend Tour",
		"Approve Tour",
		"Reject Tour",
		"Re-submit Tour Order",
		"Verify & Forward to Admin"
	]
	for a in actions:
		try:
			if not frappe.db.exists("Workflow Action Master", a):
				doc = frappe.new_doc("Workflow Action Master")
				doc.workflow_action_name = a
				doc.flags.ignore_permissions = True
				doc.insert()
		except Exception as e:
			frappe.log_error(f"Error creating workflow action {a}: {e}")
	frappe.db.commit()

def setup_workflows():
	workflows_def = [
		{
			"workflow_name": "Govt Pay Bill Approval Matrix",
			"document_type": "Govt Pay Bill",
			"workflow_state_field": "workflow_state",
			"is_active": 1,
			"states": [
				{"state": "Draft", "doc_status": "0", "allow_edit": "Dealing Assistant"},
				{"state": "Under Verification", "doc_status": "0", "allow_edit": "Section Officer"},
				{"state": "Recommended for Sanction", "doc_status": "0", "allow_edit": "Drawing and Disbursing Officer"},
				{"state": "Sanctioned & Passed", "doc_status": "1", "allow_edit": "Drawing and Disbursing Officer"},
				{"state": "Returned to Maker", "doc_status": "0", "allow_edit": "Dealing Assistant"}
			],
			"transitions": [
				{"state": "Draft", "action": "Submit for Verification", "next_state": "Under Verification", "allowed": "Dealing Assistant"},
				{"state": "Under Verification", "action": "Verify & Recommend", "next_state": "Recommended for Sanction", "allowed": "Section Officer"},
				{"state": "Under Verification", "action": "Return with Queries", "next_state": "Returned to Maker", "allowed": "Section Officer"},
				{"state": "Returned to Maker", "action": "Re-submit for Verification", "next_state": "Under Verification", "allowed": "Dealing Assistant"},
				{"state": "Recommended for Sanction", "action": "Sanction & Finalize", "next_state": "Sanctioned & Passed", "allowed": "Drawing and Disbursing Officer"},
				{"state": "Recommended for Sanction", "action": "Return to SO", "next_state": "Under Verification", "allowed": "Drawing and Disbursing Officer"}
			]
		},
		{
			"workflow_name": "CCS Leave Sanction Matrix",
			"document_type": "CCS Leave Application",
			"workflow_state_field": "workflow_state",
			"is_active": 1,
			"states": [
				{"state": "Applied", "doc_status": "0", "allow_edit": "Reporting Officer"},
				{"state": "Recommended", "doc_status": "0", "allow_edit": "Dealing Hand - Leave Management"},
				{"state": "Verified by Dealing Hand", "doc_status": "0", "allow_edit": "Govt HR Admin"},
				{"state": "Sanctioned", "doc_status": "1", "allow_edit": "Govt HR Admin"},
				{"state": "Rejected", "doc_status": "0", "allow_edit": "Govt HR Admin"},
				{"state": "Returned to Employee", "doc_status": "0", "allow_edit": "Govt Employee"}
			],
			"transitions": [
				{"state": "Applied", "action": "Recommend Leave", "next_state": "Recommended", "allowed": "Reporting Officer"},
				{"state": "Applied", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Reporting Officer"},
				{"state": "Recommended", "action": "Verify & Forward to Admin", "next_state": "Verified by Dealing Hand", "allowed": "Dealing Hand - Leave Management"},
				{"state": "Recommended", "action": "Verify & Forward to Admin", "next_state": "Verified by Dealing Hand", "allowed": "Dealing Assistant"},
				{"state": "Recommended", "action": "Verify & Forward to Admin", "next_state": "Verified by Dealing Hand", "allowed": "Govt HR Admin"},
				{"state": "Recommended", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Dealing Hand - Leave Management"},
				{"state": "Recommended", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Dealing Assistant"},
				{"state": "Recommended", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Govt HR Admin"},
				{"state": "Verified by Dealing Hand", "action": "Sanction Leave", "next_state": "Sanctioned", "allowed": "Govt HR Admin"},
				{"state": "Verified by Dealing Hand", "action": "Sanction Leave", "next_state": "Sanctioned", "allowed": "System Manager"},
				{"state": "Verified by Dealing Hand", "action": "Reject Leave", "next_state": "Rejected", "allowed": "Govt HR Admin"},
				{"state": "Verified by Dealing Hand", "action": "Reject Leave", "next_state": "Rejected", "allowed": "System Manager"},
				{"state": "Verified by Dealing Hand", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Govt HR Admin"},
				{"state": "Verified by Dealing Hand", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "System Manager"},
				{"state": "Returned to Employee", "action": "Re-submit Leave", "next_state": "Applied", "allowed": "Govt Employee"},
				{"state": "Returned to Employee", "action": "Re-submit Leave", "next_state": "Applied", "allowed": "Employee Master"}
			]
		},
		{
			"workflow_name": "CEA Claim Sanction Matrix",
			"document_type": "CEA Claim",
			"workflow_state_field": "workflow_state",
			"is_active": 1,
			"states": [
				{"state": "Claim Drafted", "doc_status": "0", "allow_edit": "Govt Employee"},
				{"state": "Under Verification", "doc_status": "0", "allow_edit": "Dealing Assistant"},
				{"state": "Scrutinized by Office", "doc_status": "0", "allow_edit": "Drawing and Disbursing Officer"},
				{"state": "Sanctioned for Payment", "doc_status": "1", "allow_edit": "Drawing and Disbursing Officer"},
				{"state": "Returned for Rectification", "doc_status": "0", "allow_edit": "Govt Employee"}
			],
			"transitions": [
				{"state": "Claim Drafted", "action": "Submit Claim", "next_state": "Under Verification", "allowed": "Govt Employee"},
				{"state": "Claim Drafted", "action": "Submit Claim", "next_state": "Under Verification", "allowed": "Employee Master"},
				{"state": "Under Verification", "action": "Verify & Forward to DDO", "next_state": "Scrutinized by Office", "allowed": "Dealing Assistant"},
				{"state": "Under Verification", "action": "Return to Individual", "next_state": "Returned for Rectification", "allowed": "Dealing Assistant"},
				{"state": "Scrutinized by Office", "action": "Sanction Claim", "next_state": "Sanctioned for Payment", "allowed": "Drawing and Disbursing Officer"},
				{"state": "Scrutinized by Office", "action": "Return with Queries", "next_state": "Returned for Rectification", "allowed": "Drawing and Disbursing Officer"},
				{"state": "Returned for Rectification", "action": "Re-submit Claim", "next_state": "Under Verification", "allowed": "Govt Employee"},
				{"state": "Returned for Rectification", "action": "Re-submit Claim", "next_state": "Under Verification", "allowed": "Employee Master"}
			]
		},
		{
			"workflow_name": "CGHS Medical Claim Sanction Matrix",
			"document_type": "CGHS Medical Claim",
			"workflow_state_field": "workflow_state",
			"is_active": 1,
			"states": [
				{"state": "Claim Drafted", "doc_status": "0", "allow_edit": "Govt Employee"},
				{"state": "Under Verification", "doc_status": "0", "allow_edit": "Dealing Assistant"},
				{"state": "Scrutinized by Office", "doc_status": "0", "allow_edit": "Drawing and Disbursing Officer"},
				{"state": "Sanctioned for Payment", "doc_status": "1", "allow_edit": "Drawing and Disbursing Officer"},
				{"state": "Returned for Rectification", "doc_status": "0", "allow_edit": "Govt Employee"},
				{"state": "Rejected", "doc_status": "0", "allow_edit": "Drawing and Disbursing Officer"}
			],
			"transitions": [
				{"state": "Claim Drafted", "action": "Submit Claim", "next_state": "Under Verification", "allowed": "Govt Employee"},
				{"state": "Claim Drafted", "action": "Submit Claim", "next_state": "Under Verification", "allowed": "Employee Master"},
				{"state": "Under Verification", "action": "Verify & Forward to DDO", "next_state": "Scrutinized by Office", "allowed": "Dealing Assistant"},
				{"state": "Under Verification", "action": "Return to Individual", "next_state": "Returned for Rectification", "allowed": "Dealing Assistant"},
				{"state": "Under Verification", "action": "Reject Claim", "next_state": "Rejected", "allowed": "Dealing Assistant"},
				{"state": "Scrutinized by Office", "action": "Sanction Claim", "next_state": "Sanctioned for Payment", "allowed": "Drawing and Disbursing Officer"},
				{"state": "Scrutinized by Office", "action": "Return with Queries", "next_state": "Returned for Rectification", "allowed": "Drawing and Disbursing Officer"},
				{"state": "Scrutinized by Office", "action": "Reject Claim", "next_state": "Rejected", "allowed": "Drawing and Disbursing Officer"},
				{"state": "Returned for Rectification", "action": "Re-submit Claim", "next_state": "Under Verification", "allowed": "Govt Employee"},
				{"state": "Returned for Rectification", "action": "Re-submit Claim", "next_state": "Under Verification", "allowed": "Employee Master"}
			]
		},
		{
			"workflow_name": "Tour Movement Order Matrix",
			"document_type": "Tour Movement Order",
			"workflow_state_field": "workflow_state",
			"is_active": 1,
			"states": [
				{"state": "Draft", "doc_status": "0", "allow_edit": "Govt Employee"},
				{"state": "Applied", "doc_status": "0", "allow_edit": "Reporting Officer"},
				{"state": "Recommended", "doc_status": "0", "allow_edit": "Controlling Officer"},
				{"state": "Approved", "doc_status": "1", "allow_edit": "Controlling Officer"},
				{"state": "Returned to Employee", "doc_status": "0", "allow_edit": "Govt Employee"},
				{"state": "Rejected", "doc_status": "0", "allow_edit": "Controlling Officer"}
			],
			"transitions": [
				{"state": "Draft", "action": "Submit Tour Order", "next_state": "Applied", "allowed": "Govt Employee"},
				{"state": "Draft", "action": "Submit Tour Order", "next_state": "Applied", "allowed": "Employee Master"},
				{"state": "Applied", "action": "Recommend Tour", "next_state": "Recommended", "allowed": "Reporting Officer"},
				{"state": "Applied", "action": "Recommend Tour", "next_state": "Recommended", "allowed": "Section Officer"},
				{"state": "Applied", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Reporting Officer"},
				{"state": "Applied", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Section Officer"},
				{"state": "Applied", "action": "Reject Tour", "next_state": "Rejected", "allowed": "Reporting Officer"},
				{"state": "Recommended", "action": "Approve Tour", "next_state": "Approved", "allowed": "Controlling Officer"},
				{"state": "Recommended", "action": "Approve Tour", "next_state": "Approved", "allowed": "Competent Authority"},
				{"state": "Recommended", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Controlling Officer"},
				{"state": "Recommended", "action": "Return to Employee", "next_state": "Returned to Employee", "allowed": "Competent Authority"},
				{"state": "Recommended", "action": "Reject Tour", "next_state": "Rejected", "allowed": "Controlling Officer"},
				{"state": "Recommended", "action": "Reject Tour", "next_state": "Rejected", "allowed": "Competent Authority"},
				{"state": "Returned to Employee", "action": "Re-submit Tour Order", "next_state": "Applied", "allowed": "Govt Employee"},
				{"state": "Returned to Employee", "action": "Re-submit Tour Order", "next_state": "Applied", "allowed": "Employee Master"}
			]
		},
		{
			"workflow_name": "Tour TADA Sanction Matrix",
			"document_type": "TADA Final Claim",
			"workflow_state_field": "workflow_state",
			"is_active": 1,
			"states": [
				{"state": "Claim Drafted", "doc_status": "0", "allow_edit": "Govt Employee"},
				{"state": "Under Verification", "doc_status": "0", "allow_edit": "Dealing Assistant"},
				{"state": "Scrutinized by Office", "doc_status": "0", "allow_edit": "Controlling Officer"},
				{"state": "Countersigned by Controlling Officer", "doc_status": "0", "allow_edit": "Drawing and Disbursing Officer"},
				{"state": "Sanctioned for Payment", "doc_status": "1", "allow_edit": "Drawing and Disbursing Officer"},
				{"state": "Returned for Rectification", "doc_status": "0", "allow_edit": "Govt Employee"}
			],
			"transitions": [
				{"state": "Claim Drafted", "action": "Submit Tour Bill", "next_state": "Under Verification", "allowed": "Govt Employee"},
				{"state": "Claim Drafted", "action": "Submit Tour Bill", "next_state": "Under Verification", "allowed": "Employee Master"},
				{"state": "Under Verification", "action": "Audit Tour Claims", "next_state": "Scrutinized by Office", "allowed": "Dealing Assistant"},
				{"state": "Under Verification", "action": "Return to Claimant", "next_state": "Returned for Rectification", "allowed": "Dealing Assistant"},
				{"state": "Scrutinized by Office", "action": "Countersign Claim", "next_state": "Countersigned by Controlling Officer", "allowed": "Controlling Officer"},
				{"state": "Scrutinized by Office", "action": "Return with Queries", "next_state": "Returned for Rectification", "allowed": "Controlling Officer"},
				{"state": "Countersigned by Controlling Officer", "action": "Sanction Travel Bill", "next_state": "Sanctioned for Payment", "allowed": "Drawing and Disbursing Officer"},
				{"state": "Countersigned by Controlling Officer", "action": "Return with Queries", "next_state": "Returned for Rectification", "allowed": "Drawing and Disbursing Officer"},
				{"state": "Returned for Rectification", "action": "Re-submit Tour Bill", "next_state": "Under Verification", "allowed": "Govt Employee"},
				{"state": "Returned for Rectification", "action": "Re-submit Tour Bill", "next_state": "Under Verification", "allowed": "Employee Master"}
			]
		}
	]

	for wf in workflows_def:
		try:
			name = wf["workflow_name"]
			if frappe.db.exists("Workflow", name):
				doc = frappe.get_doc("Workflow", name)
			else:
				doc = frappe.new_doc("Workflow")
				doc.workflow_name = name

			doc.document_type = wf["document_type"]
			doc.workflow_state_field = wf.get("workflow_state_field", "workflow_state")
			doc.is_active = 1
			doc.send_email_alert = 0

			doc.set("states", [])
			for s in wf["states"]:
				doc.append("states", s)

			doc.set("transitions", [])
			for t in wf["transitions"]:
				doc.append("transitions", t)

			doc.flags.ignore_permissions = True
			doc.flags.ignore_mandatory = True
			doc.save()
		except Exception as e:
			frappe.log_error(f"Error setting up workflow {wf['workflow_name']}: {e}")

	frappe.db.commit()

def setup_sidebars():
	items_data = [
		{"type": "Link", "link_type": "Workspace", "link_to": "Govt Masters", "label": "Home", "icon": "home"},
		{"type": "Link", "link_type": "Workspace", "link_to": "Govt Payroll", "label": "Payroll", "icon": "payroll"},
		{"type": "Link", "link_type": "Workspace", "link_to": "Govt Income Tax", "label": "Income Tax", "icon": "calculator"},
		{"type": "Link", "link_type": "Workspace", "link_to": "Govt Leave Management", "label": "Leave Management", "icon": "calendar"},
		{"type": "Link", "link_type": "Workspace", "link_to": "Govt Claims", "label": "Claims & Reimbursements", "icon": "heart"},
		{"type": "Link", "link_type": "Workspace", "link_to": "Govt Tour TA DA", "label": "Tour TA & DA", "icon": "navigation"}
	]

	target_names = [
		("Govt Masters", "Masters & Settings"),
		("Govt Payroll", "Payroll"),
		("Govt Income Tax", "Income Tax"),
		("Govt Leave Management", "Leave Management"),
		("Govt Claims", "Claims & Reimbursements"),
		("Govt Tour TA DA", "Tour TA & DA"),
		("Govt HR & Payroll", "HR & Payroll"),
		("Masters & Settings", "Masters & Settings"),
		("HR & Payroll", "HR & Payroll"),
		("Leave Management", "Leave Management"),
		("Claims & Reimbursements", "Claims & Reimbursements"),
		("Tour TA & DA", "Tour TA & DA"),
		("Payroll", "Payroll"),
		("Income Tax", "Income Tax"),
		("masters-and-settings", "Masters & Settings"),
		("leave-management", "Leave Management"),
		("claims-and-reimbursements", "Claims & Reimbursements"),
		("tour-ta-and-da", "Tour TA & DA"),
		("payroll", "Payroll"),
		("income-tax", "Income Tax")
	]

	try:
		# Only modify standard Sidebars in developer mode; in production bench migrate syncs them from JSON
		if frappe.conf.get("developer_mode"):
			# 1. Update Frappe v16 'Sidebar' DocType if present
			if frappe.db.exists("DocType", "Sidebar"):
				for sb_name, sb_title in target_names:
					try:
						existing = frappe.db.exists("Sidebar", sb_name) or frappe.db.exists("Sidebar", sb_title)
						if existing:
							sb_doc = frappe.get_doc("Sidebar", existing)
						else:
							sb_doc = frappe.new_doc("Sidebar")
							sb_doc.name = sb_name

						sb_doc.title = sb_title
						sb_doc.module = sb_name if frappe.db.exists("Module Def", sb_name) else "Govt Masters"
						sb_doc.app = "govt_hr_payroll"
						sb_doc.standard = 1
						sb_doc.is_standard = 1

						sb_doc.set("items", [])
						for idx, itm in enumerate(items_data, 1):
							sb_doc.append("items", {
								"idx": idx,
								"label": itm.get("label"),
								"type": itm.get("type", "DocType"),
								"link_type": itm.get("link_type", "DocType"),
								"link_to": itm.get("link_to", ""),
								"icon": itm.get("icon", "file-text"),
								"hidden": 0
							})

						sb_doc.flags.ignore_permissions = True
						sb_doc.flags.ignore_mandatory = True
						sb_doc.flags.ignore_validate = True
						sb_doc.flags.in_migrate = True
						sb_doc.save()
					except Exception as e:
						frappe.log_error(title=f"Sidebar Sync ({sb_name})"[:140], message=str(e))

			# 2. Update 'Workspace Sidebar' DocType if present
			if frappe.db.exists("DocType", "Workspace Sidebar"):
				for sb_name, sb_title in target_names:
					try:
						existing = frappe.db.exists("Workspace Sidebar", sb_name) or frappe.db.exists("Workspace Sidebar", sb_title)
						if existing:
							sb_doc = frappe.get_doc("Workspace Sidebar", existing)
						else:
							sb_doc = frappe.new_doc("Workspace Sidebar")
							sb_doc.name = sb_name

						sb_doc.sidebar_name = sb_name
						sb_doc.title = sb_title
						sb_doc.module = sb_name if frappe.db.exists("Module Def", sb_name) else "Govt Masters"
						sb_doc.is_standard = 1

						sb_doc.set("items", [])
						for idx, itm in enumerate(items_data, 1):
							sb_doc.append("items", {
								"idx": idx,
								"label": itm.get("label"),
								"type": itm.get("type", "DocType"),
								"link_type": itm.get("link_type", "DocType"),
								"link_to": itm.get("link_to", ""),
								"icon": itm.get("icon", "file-text"),
								"hidden": 0
							})

						sb_doc.flags.ignore_permissions = True
						sb_doc.flags.ignore_mandatory = True
						sb_doc.flags.ignore_validate = True
						sb_doc.flags.in_migrate = True
						sb_doc.save()
					except Exception as e:
						frappe.log_error(title=f"Workspace Sidebar Sync ({sb_name})"[:140], message=str(e))

		# Always remove user-customized override sidebars so standard sidebar takes precedence
		if frappe.db.exists("DocType", "Sidebar"):
			try:
				frappe.db.delete("Sidebar", {"standard": 0})
			except Exception:
				pass
		if frappe.db.exists("DocType", "Workspace Sidebar"):
			try:
				frappe.db.delete("Workspace Sidebar", {"is_standard": 0})
			except Exception:
				pass

		frappe.db.commit()
		frappe.clear_cache()
	except Exception as e:
		frappe.log_error(title="setup_sidebars Error"[:140], message=str(e))

def setup_workspaces():
	workspace_files = [
		"govt_payroll/workspace/govt_hr_and_payroll/govt_hr_and_payroll.json",
		"govt_payroll/workspace/govt_payroll/govt_payroll.json",
		"govt_income_tax/workspace/govt_income_tax/govt_income_tax.json",
		"govt_leave_management/workspace/govt_leave_management/govt_leave_management.json",
		"govt_claims/workspace/govt_claims/govt_claims.json",
		"govt_tour_ta_da/workspace/govt_tour_ta_da/govt_tour_ta_da.json",
		"govt_masters/workspace/govt_masters/govt_masters.json"
	]
	app_path = frappe.get_app_path("govt_hr_payroll")
	for rel_file in workspace_files:
		full_path = os.path.join(app_path, rel_file)
		if not os.path.exists(full_path):
			continue
		try:
			with open(full_path, "r", encoding="utf-8") as f:
				data = json.load(f)
			ws_name = data.get("name")
			if not ws_name:
				continue
			
			if frappe.db.exists("Workspace", ws_name):
				doc = frappe.get_doc("Workspace", ws_name)
			else:
				doc = frappe.new_doc("Workspace")
				doc.name = ws_name
			
			doc.label = data.get("label", ws_name)
			doc.title = data.get("title", ws_name)
			doc.module = data.get("module")
			doc.category = data.get("category", "Modules")
			doc.icon = data.get("icon", "folder")
			doc.indicator_color = data.get("indicator_color", "blue")
			doc.is_standard = 1
			doc.public = 1
			doc.sequence_id = data.get("sequence_id", 1.0)
			doc.content = data.get("content", "[]")
			
			# Reset and reload shortcuts and links cleanly
			doc.set("shortcuts", [])
			for sc in data.get("shortcuts", []):
				doc.append("shortcuts", sc)
			
			doc.set("links", [])
			for lk in data.get("links", []):
				doc.append("links", lk)
			
			# Enforce strict role-based access for Workspaces
			doc.set("roles", [])
			roles_from_json = data.get("roles", [])
			if roles_from_json:
				for r in roles_from_json:
					doc.append("roles", r)
			else:
				if ws_name in ["Govt Payroll", "Govt Income Tax", "Payroll", "Income Tax"]:
					for r in ["System Manager", "Workspace Manager", "Govt HR Admin", "Drawing and Disbursing Officer", "Section Officer", "Dealing Assistant", "Pay and Accounts Officer"]:
						doc.append("roles", {"role": r})
				else:
					for r in ["System Manager", "Workspace Manager", "Govt HR Admin", "Drawing and Disbursing Officer", "Section Officer", "Dealing Assistant", "Reporting Officer", "Competent Authority", "Controlling Officer", "Employee Master", "Govt Employee"]:
						doc.append("roles", {"role": r})

			doc.flags.ignore_permissions = True
			doc.flags.ignore_mandatory = True
			doc.save()

			frappe.db.set_value("Workspace", ws_name, "label", doc.label)
			frappe.db.set_value("Workspace", ws_name, "title", doc.title)
		except Exception as e:
			frappe.log_error(f"Error loading workspace {rel_file}: {e}")
	
	try:
		frappe.db.delete("Workspace", {"for_user": ["!=", ""]})
	except Exception:
		pass

	frappe.db.commit()

def setup_payroll_settings():
	try:
		if not frappe.db.exists("Govt Payroll Settings", "Govt Payroll Settings"):
			settings = frappe.new_doc("Govt Payroll Settings")
			settings.current_financial_year = "2026-2027"
			settings.current_da_rate = 50.0
			settings.nps_emp_rate = 10.0
			settings.nps_govt_rate = 14.0
			settings.ups_emp_rate = 10.0
			settings.ups_govt_rate = 10.0
			settings.standard_edu_cess = 4.0
			settings.hra_x_rate = 30.0
			settings.hra_y_rate = 20.0
			settings.hra_z_rate = 10.0
			settings.flags.ignore_permissions = True
			settings.flags.ignore_mandatory = True
			settings.insert()
			frappe.db.commit()
		else:
			# Update existing settings if UPS rates not set
			settings = frappe.get_doc("Govt Payroll Settings", "Govt Payroll Settings")
			if not hasattr(settings, "ups_emp_rate") or not settings.ups_emp_rate:
				frappe.db.set_value("Govt Payroll Settings", "Govt Payroll Settings", "ups_emp_rate", 10.0)
			if not hasattr(settings, "ups_govt_rate") or not settings.ups_govt_rate:
				frappe.db.set_value("Govt Payroll Settings", "Govt Payroll Settings", "ups_govt_rate", 10.0)
			frappe.db.commit()
	except Exception as e:
		frappe.log_error(f"Error initializing Govt Payroll Settings: {e}")

def setup_cpc_pay_levels():
	levels_data = [
		("Level-1", 1800, 18000, 40),
		("Level-2", 1900, 19900, 40),
		("Level-3", 2000, 21700, 40),
		("Level-4", 2400, 25500, 40),
		("Level-5", 2800, 29200, 40),
		("Level-6", 4200, 35400, 40),
		("Level-7", 4600, 44900, 40),
		("Level-8", 4800, 47600, 40),
		("Level-9", 5400, 53100, 40),
		("Level-10", 5400, 56100, 40),
		("Level-11", 6600, 67700, 39),
		("Level-12", 7600, 78800, 34),
		("Level-13", 8700, 123100, 20),
		("Level-13A", 8900, 131100, 18),
		("Level-14", 10000, 144200, 15),
		("Level-15", 0, 182200, 8),
		("Level-16", 0, 205400, 4),
		("Level-17", 0, 225000, 1),
		("Level-18", 0, 250000, 1)
	]

	for lvl_name, gp, start_pay, num_cells in levels_data:
		try:
			if not frappe.db.exists("CPC Pay Level", lvl_name):
				doc = frappe.new_doc("CPC Pay Level")
				doc.pay_level = lvl_name
				doc.grade_pay = gp
				doc.entry_pay = start_pay
				
				current_pay = start_pay
				for cell_idx in range(1, num_cells + 1):
					doc.append("cells", {
						"cell_no": cell_idx,
						"basic_pay": current_pay
					})
					inc = round(current_pay * 0.03 / 100) * 100
					current_pay += inc

				doc.maximum_pay = doc.cells[-1].basic_pay
				doc.flags.ignore_permissions = True
				doc.flags.ignore_mandatory = True
				doc.insert()
		except Exception as e:
			frappe.log_error(f"Error creating pay level {lvl_name}: {e}")

	frappe.db.commit()

def setup_default_leave_types():
	types = [
		{
			"leave_type_name": "Earned Leave",
			"leave_code": "EL",
			"max_days_at_a_time": 180,
			"max_accumulation": 300,
			"is_commuted": 0,
			"requires_medical_certificate": 0,
			"description": "CCS Rule: 15 days advance credit on 01 Jan and 01 Jul. 300 days ceiling."
		},
		{
			"leave_type_name": "Half Pay Leave",
			"leave_code": "HPL",
			"max_days_at_a_time": 180,
			"max_accumulation": 300,
			"is_commuted": 0,
			"requires_medical_certificate": 0,
			"description": "CCS Rule: 10 days advance credit on 01 Jan and 01 Jul."
		},
		{
			"leave_type_name": "Commuted Leave",
			"leave_code": "COMMUTED",
			"max_days_at_a_time": 90,
			"max_accumulation": 150,
			"is_commuted": 1,
			"requires_medical_certificate": 1,
			"description": "Debits 2x from HPL balance. Mandatory medical certificate."
		},
		{
			"leave_type_name": "Maternity Leave",
			"leave_code": "MAT",
			"max_days_at_a_time": 180,
			"max_accumulation": 180,
			"is_commuted": 0,
			"requires_medical_certificate": 1,
			"description": "Admissible up to 180 days for female employees."
		},
		{
			"leave_type_name": "Paternity Leave",
			"leave_code": "PAT",
			"max_days_at_a_time": 15,
			"max_accumulation": 15,
			"is_commuted": 0,
			"requires_medical_certificate": 0,
			"description": "Admissible for 15 days during confinement of wife."
		},
		{
			"leave_type_name": "Child Care Leave",
			"leave_code": "CCL",
			"max_days_at_a_time": 180,
			"max_accumulation": 730,
			"is_commuted": 0,
			"requires_medical_certificate": 0,
			"description": "Admissible up to 730 days during entire service."
		},
		{
			"leave_type_name": "Casual Leave",
			"leave_code": "CL",
			"max_days_at_a_time": 8,
			"max_accumulation": 8,
			"is_commuted": 0,
			"requires_medical_certificate": 0,
			"description": "Annual quota 8 days. Sundays/holidays not counted."
		},
		{
			"leave_type_name": "Restricted Holiday",
			"leave_code": "RH",
			"max_days_at_a_time": 2,
			"max_accumulation": 2,
			"is_commuted": 0,
			"requires_medical_certificate": 0,
			"description": "Annual quota 2 days from notified list."
		},
		{
			"leave_type_name": "Extraordinary Leave",
			"leave_code": "EOL",
			"max_days_at_a_time": 365,
			"max_accumulation": 0,
			"is_commuted": 0,
			"requires_medical_certificate": 0,
			"description": "Without pay. 1/10th EL deducted for EOL availed."
		}
	]

	for lt in types:
		try:
			if not frappe.db.exists("CCS Leave Type", lt["leave_type_name"]):
				doc = frappe.new_doc("CCS Leave Type")
				doc.update(lt)
				doc.flags.ignore_permissions = True
				doc.flags.ignore_mandatory = True
				doc.insert()
		except Exception as e:
			frappe.log_error(f"Error creating leave type {lt['leave_type_name']}: {e}")

	frappe.db.commit()

@frappe.whitelist()
def credit_half_yearly_el_and_hpl():
	"""
	CCS Leave Rule 1 & 2:
	1. 15 days EL auto credited on 01 Jan and 01 Jul.
	2. Ceiling is 300 days. If balance at credit is between 286-300 days,
	   the advance 15 days is placed into buffer_credit_days to set off during the half year.
	3. 10 days HPL credited on 01 Jan and 01 Jul.
	"""
	active_employees = frappe.get_all("Govt Employee", filters={"status": "Active"}, fields=["employee_id", "employee_name"])
	count = 0

	for emp in active_employees:
		# 1. Earned Leave Credit
		el_entries = frappe.get_all(
			"CCS Leave Ledger Entry",
			filters={"employee": emp.employee_id, "leave_type": "Earned Leave"},
			fields=["credit_days", "debit_days"]
		)
		curr_el = sum([flt(e.credit_days) - flt(e.debit_days) for e in el_entries])

		std_credit = 0.0
		buffer_credit = 0.0

		if curr_el >= 300:
			buffer_credit = 15.0
		elif curr_el >= 285:
			std_credit = 300.0 - curr_el
			buffer_credit = 15.0 - std_credit
		else:
			std_credit = 15.0

		entry_el = frappe.new_doc("CCS Leave Ledger Entry")
		entry_el.employee = emp.employee_id
		entry_el.leave_type = "Earned Leave"
		entry_el.posting_date = today()
		entry_el.transaction_type = "Advance Credit (Jan/Jul)"
		entry_el.credit_days = std_credit
		entry_el.buffer_credit_days = buffer_credit
		entry_el.remarks = "Half-yearly advance credit under CCS Leave Rules"
		entry_el.flags.ignore_permissions = True
		entry_el.insert()

		# 2. Half Pay Leave Credit (10 days)
		entry_hpl = frappe.new_doc("CCS Leave Ledger Entry")
		entry_hpl.employee = emp.employee_id
		entry_hpl.leave_type = "Half Pay Leave"
		entry_hpl.posting_date = today()
		entry_hpl.transaction_type = "Advance Credit (Jan/Jul)"
		entry_hpl.credit_days = 10.0
		entry_hpl.remarks = "Half-yearly advance HPL credit under CCS Leave Rules"
		entry_hpl.flags.ignore_permissions = True
		entry_hpl.insert()

		count += 1

	frappe.db.commit()
	return {"credited_employees": count}

def setup_custom_blocks():
	"""
	Sets up the native Custom HTML Block 'Govt Leave Dashboard' in Frappe v16.
	"""
	try:
		if not frappe.db.exists("DocType", "Custom HTML Block"):
			return

		if not frappe.db.exists("Custom HTML Block", "Govt Leave Dashboard"):
			doc = frappe.new_doc("Custom HTML Block")
			doc.name = "Govt Leave Dashboard"
		else:
			doc = frappe.get_doc("Custom HTML Block", "Govt Leave Dashboard")

		doc.html = """<div class="govt-ehrms-dashboard-wrapper" id="govt-ehrms-dashboard-section">
	<div class="govt-ehrms-top-bar">
		<div class="govt-ehrms-title-group">
			<span class="govt-ehrms-title">🏛️ Central Civil Services (CCS) Leave & Entitlement Portal</span>
			<span class="govt-ehrms-emp-pill" id="govt-ehrms-emp-badge">👤 Loading Official...</span>
		</div>
		<div class="govt-ehrms-controls">
			<label style="font-size:12px;font-weight:600;color:#64748b;margin:0;">Official:</label>
			<select class="govt-ehrms-select" id="govt-ehrms-emp-select"></select>
			<button class="btn btn-xs btn-default" id="govt-ehrms-refresh-btn" style="border-radius:6px;font-weight:600;padding:5px 10px;">🔄 Refresh</button>
			<button class="btn btn-xs btn-primary" id="govt-ehrms-apply-btn" style="border-radius:6px;font-weight:600;padding:5px 12px;background:#2563eb;color:#fff;">➕ Apply Leave</button>
		</div>
	</div>
	<div class="govt-ehrms-cards-container" id="govt-ehrms-cards-grid"></div>
	<div id="govt-ehrms-approvals-box" style="margin-top:16px;"></div>
</div>"""

		doc.style = """/* Copyright (c) 2026, NexGen ERP Technologies and contributors */
/* Government HR & Payroll System - Vibrant Desk & Colorful Sidebar Theme */

/* ==========================================================================
   1. HIDE FRAPPE FLOW (NATIVE AI ASSISTANT IN FRAPPE v16)
   ========================================================================== */
.sidebar-flow,
[data-flow-toggle],
flow-launcher,
[data-sidebar-id="flow"],
.desk-sidebar [data-sidebar-id="flow"],
.layout-side-section [data-sidebar-id="flow"],
.sidebar-item[data-action="flow"],
.sidebar-item[data-flow-toggle],
.desk-sidebar [data-label="Flow"],
.desk-sidebar a[href*="flow"],
.sidebar-item:has(svg.es-icon-flow),
.standard-sidebar-item[data-title="Flow"],
.standard-sidebar-section [data-title="Flow"],
li:has(a[href*="/desk#Flow"]),
a[href*="/desk#Flow"] {
	display: none !important;
	visibility: hidden !important;
	opacity: 0 !important;
	pointer-events: none !important;
	height: 0 !important;
	width: 0 !important;
	margin: 0 !important;
	padding: 0 !important;
	overflow: hidden !important;
}

/* ==========================================================================
   2. MODERN COLORFUL SIDEBAR (EXECUTIVE VIBRANT GOVERNMENT DESIGN)
   ========================================================================== */
/* Sidebar Width 285px - Guarantees full label visibility with ZERO truncation */
.layout-side-section,
.desk-sidebar,
.standard-sidebar,
.body-sidebar,
[data-page-route] .layout-side-section,
.page-container .layout-side-section,
.standard-sidebar-section {
	width: 285px !important;
	min-width: 285px !important;
	max-width: 285px !important;
	flex: 0 0 285px !important;
}

/* Sidebar Item Container */
.standard-sidebar .standard-sidebar-item,
.desk-sidebar .standard-sidebar-item,
.layout-side-section .sidebar-item,
.layout-side-section .sidebar-item-container,
.layout-side-section .item-anchor,
.sidebar-item {
	display: flex !important;
	align-items: center !important;
	padding: 7px 10px !important;
	margin: 3px 6px !important;
	border-radius: 8px !important;
	text-decoration: none !important;
	font-weight: 500 !important;
	color: #334155 !important;
	transition: all 0.18s cubic-bezier(0.4, 0, 0.2, 1) !important;
	border-left: 3px solid transparent !important;
	background: transparent !important;
}

.standard-sidebar .standard-sidebar-item:hover,
.desk-sidebar .standard-sidebar-item:hover,
.layout-side-section .sidebar-item:hover,
.sidebar-item:hover {
	background: #f8fafc !important;
	color: #0f172a !important;
	transform: translateX(3px) !important;
}

/* Active / Selected Item */
.standard-sidebar .standard-sidebar-item.selected,
.standard-sidebar .standard-sidebar-item.active,
.desk-sidebar .standard-sidebar-item.selected,
.layout-side-section .sidebar-item.selected,
.sidebar-item.active {
	background: #f1f5f9 !important;
	color: #0f172a !important;
	font-weight: 700 !important;
	border-left: 3.5px solid #2563eb !important;
}

/* Full Labels Without Truncation */
.standard-sidebar .standard-sidebar-item .sidebar-item-label,
.standard-sidebar-item .sidebar-item-label,
.desk-sidebar .sidebar-item-label,
.layout-side-section .sidebar-item-label,
.desk-sidebar .ellipsis,
.layout-side-section .ellipsis,
.standard-sidebar-section .ellipsis,
.sidebar-item-label {
	min-width: 0 !important;
	overflow: visible !important;
	white-space: normal !important;
	text-overflow: clip !important;
	word-break: keep-all !important;
	font-size: 13px !important;
	font-weight: 500 !important;
	color: #1e293b !important;
	line-height: 1.3 !important;
}

/* Sidebar Section Headers */
.desk-sidebar .sidebar-section-header,
.layout-side-section .sidebar-section-header,
.standard-sidebar-section .sidebar-section-header {
	font-size: 11px !important;
	font-weight: 700 !important;
	text-transform: uppercase !important;
	letter-spacing: 0.05em !important;
	color: #94a3b8 !important;
	padding: 12px 14px 6px 14px !important;
}

/* ==========================================================================
   3. VIBRANT COLORFUL MODULE ICON BADGES
   ========================================================================== */
.standard-sidebar .sidebar-item-icon,
.desk-sidebar .sidebar-item-icon,
.layout-side-section .sidebar-item-icon,
.sidebar-item-icon {
	width: 26px !important;
	height: 26px !important;
	min-width: 26px !important;
	border-radius: 7px !important;
	display: inline-flex !important;
	align-items: center !important;
	justify-content: center !important;
	margin-right: 10px !important;
	flex-shrink: 0 !important;
	transition: transform 0.18s ease, box-shadow 0.18s ease !important;
	box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05) !important;
}

.standard-sidebar .sidebar-item-icon svg,
.desk-sidebar .sidebar-item-icon svg,
.layout-side-section .sidebar-item-icon svg,
.sidebar-item-icon svg {
	width: 15px !important;
	height: 15px !important;
	stroke-width: 2 !important;
}

/* Module Specific Colors */
/* 1. Home / Master Desk */
a[href*="govt-masters" i] .sidebar-item-icon,
[data-sidebar-id*="home" i] .sidebar-item-icon,
a[href$="/desk"] .sidebar-item-icon {
	background: #eff6ff !important;
	color: #2563eb !important;
	border: 1px solid #bfdbfe !important;
}

/* 2. Payroll */
a[href*="payroll" i] .sidebar-item-icon,
[data-sidebar-id*="payroll" i] .sidebar-item-icon {
	background: #ecfdf5 !important;
	color: #059669 !important;
	border: 1px solid #a7f3d0 !important;
}

/* 3. Income Tax */
a[href*="tax" i] .sidebar-item-icon,
[data-sidebar-id*="tax" i] .sidebar-item-icon {
	background: #f5f3ff !important;
	color: #7c3aed !important;
	border: 1px solid #ddd6fe !important;
}

/* 4. Leave Management */
a[href*="leave" i] .sidebar-item-icon,
[data-sidebar-id*="leave" i] .sidebar-item-icon {
	background: #ffe4e6 !important;
	color: #e11d48 !important;
	border: 1px solid #fecdd3 !important;
}

/* 5. Claims & Reimbursements */
a[href*="claim" i] .sidebar-item-icon,
[data-sidebar-id*="claim" i] .sidebar-item-icon {
	background: #e0f2fe !important;
	color: #0284c7 !important;
	border: 1px solid #bae6fd !important;
}

/* 6. Tour TA & DA */
a[href*="tour" i] .sidebar-item-icon,
[data-sidebar-id*="tour" i] .sidebar-item-icon {
	background: #fef3c7 !important;
	color: #d97706 !important;
	border: 1px solid #fde68a !important;
}

/* 7. Pay Bill (Monthly Payroll) */
a[href*="pay-bill" i] .sidebar-item-icon,
a[href*="govt_pay_bill" i] .sidebar-item-icon {
	background: #f0fdf4 !important;
	color: #16a34a !important;
	border: 1px solid #bbf7d0 !important;
}

/* 8. Supplementary Pay Bill */
a[href*="supplementary" i] .sidebar-item-icon {
	background: #ccfbf1 !important;
	color: #0f766e !important;
	border: 1px solid #99f6e4 !important;
}

/* 9. Due-Drawn Arrears */
a[href*="due-drawn" i] .sidebar-item-icon,
a[href*="arrear" i] .sidebar-item-icon {
	background: #eff6ff !important;
	color: #3b82f6 !important;
	border: 1px solid #bfdbfe !important;
}

/* 10. DO Part II Order */
a[href*="do-part" i] .sidebar-item-icon {
	background: #fae8ff !important;
	color: #c026d3 !important;
	border: 1px solid #f5d0fe !important;
}

/* 11. Employee Master */
a[href*="employee" i] .sidebar-item-icon {
	background: #e0e7ff !important;
	color: #4338ca !important;
	border: 1px solid #c7d2fe !important;
}

/* ==========================================================================
   4. COMPACT HALF-SIZE e-HRMS LEAVE CARDS (100% VISIBLE WORDS)
   ========================================================================= */
.govt-ehrms-dashboard-wrapper {
	margin: 0 0 12px 0 !important;
	padding: 10px 12px 10px 12px !important;
	background: #ffffff !important;
	border: 1px solid #e2e8f0 !important;
	border-radius: 10px !important;
	box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04) !important;
	display: block !important;
	clear: both !important;
	width: 100% !important;
	box-sizing: border-box !important;
}

/* Top Bar: Title + Selector */
.govt-ehrms-top-bar {
	display: flex !important;
	align-items: center !important;
	justify-content: space-between !important;
	flex-wrap: wrap !important;
	gap: 6px !important;
	margin-bottom: 8px !important;
	padding-bottom: 6px !important;
	border-bottom: 1px solid #f1f5f9 !important;
}

.govt-ehrms-title-group {
	display: flex !important;
	align-items: center !important;
	gap: 6px !important;
	flex-wrap: wrap !important;
}

.govt-ehrms-title {
	font-size: 12.5px !important;
	font-weight: 700 !important;
	color: #0f172a !important;
	display: flex !important;
	align-items: center !important;
	gap: 5px !important;
	letter-spacing: -0.2px !important;
}

.govt-ehrms-emp-pill {
	display: inline-flex !important;
	align-items: center !important;
	gap: 4px !important;
	padding: 2px 7px !important;
	background: #f8fafc !important;
	border: 1px solid #cbd5e1 !important;
	border-radius: 12px !important;
	font-size: 10.5px !important;
	font-weight: 600 !important;
	color: #1e3a8a !important;
}

.govt-ehrms-controls {
	display: flex !important;
	align-items: center !important;
	gap: 5px !important;
	flex-wrap: wrap !important;
}

.govt-ehrms-select {
	padding: 2px 6px !important;
	border-radius: 6px !important;
	border: 1px solid #cbd5e1 !important;
	background: #ffffff !important;
	font-size: 10.5px !important;
	font-weight: 600 !important;
	color: #334155 !important;
	cursor: pointer !important;
	height: 25px !important;
}

.govt-ehrms-cards-container {
	display: grid !important;
	grid-template-columns: repeat(auto-fit, minmax(100px, 1fr)) !important;
	gap: 6px !important;
	width: 100% !important;
}

/* Individual Card (Half Size / 100% Visible Words) */
.govt-ehrms-card {
	background: #ffffff !important;
	border-radius: 8px !important;
	padding: 6px 3px 6px 3px !important;
	display: flex !important;
	flex-direction: column !important;
	align-items: center !important;
	justify-content: space-between !important;
	text-align: center !important;
	position: relative !important;
	box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04) !important;
	transition: transform 0.14s ease, box-shadow 0.14s ease !important;
	cursor: pointer !important;
	min-height: 90px !important;
	max-height: none !important;
	box-sizing: border-box !important;
}

.govt-ehrms-card:hover {
	transform: translateY(-2px) !important;
	box-shadow: 0 4px 10px rgba(0, 0, 0, 0.08) !important;
}

/* Top Centered Circular Icon Badge */
.govt-ehrms-card-circle,
.govt-ehrms-card-badge {
	width: 22px !important;
	height: 22px !important;
	border-radius: 50% !important;
	display: flex !important;
	align-items: center !important;
	justify-content: center !important;
	color: #ffffff !important;
	margin-bottom: 2px !important;
	box-shadow: 0 1px 2px rgba(0, 0, 0, 0.10) !important;
	flex-shrink: 0 !important;
}

.govt-ehrms-card-circle svg,
.govt-ehrms-card-badge svg {
	width: 12px !important;
	height: 12px !important;
}

/* Centered Card Title (Slightly Smaller Font so 100% Words are Visible) */
.govt-ehrms-card-title {
	font-size: 10px !important;
	font-weight: 600 !important;
	color: #334155 !important;
	margin-bottom: 2px !important;
	line-height: 1.15 !important;
	text-align: center !important;
	min-height: 26px !important;
	height: auto !important;
	display: flex !important;
	align-items: center !important;
	justify-content: center !important;
	overflow: visible !important;
	word-break: normal !important;
}

/* Metric Number */
.govt-ehrms-card-number,
.govt-ehrms-card-val {
	font-size: 15px !important;
	font-weight: 800 !important;
	color: #0f172a !important;
	margin-bottom: 2px !important;
	letter-spacing: -0.3px !important;
	line-height: 1.1 !important;
}

/* Caption / Status Pill (Clear Text Without Dots) */
.govt-ehrms-card-caption,
.govt-ehrms-card-sub {
	font-size: 8.5px !important;
	font-weight: 600 !important;
	color: #475569 !important;
	background: #f1f5f9 !important;
	padding: 1.5px 4px !important;
	border-radius: 6px !important;
	max-width: 98% !important;
	overflow: visible !important;
	text-overflow: clip !important;
	white-space: nowrap !important;
	display: inline-block !important;
}


/* ==========================================================================
   5. VIBRANT MODERN GRADIENT SIDEBAR ICON BADGES
   ========================================================================== */
.standard-sidebar .sidebar-item-icon,
.sidebar-item-container .sidebar-item-icon,
.desk-sidebar .sidebar-item-icon,
.sidebar-item-icon {
	width: 28px !important;
	height: 28px !important;
	min-width: 28px !important;
	border-radius: 8px !important;
	display: inline-flex !important;
	align-items: center !important;
	justify-content: center !important;
	margin-right: 10px !important;
	flex-shrink: 0 !important;
	transition: all 0.2s ease !important;
	box-shadow: 0 1px 3px rgba(0, 0, 0, 0.10) !important;
}

.standard-sidebar .sidebar-item-icon svg,
.sidebar-item-container .sidebar-item-icon svg,
.desk-sidebar .sidebar-item-icon svg,
.sidebar-item-icon svg {
	width: 15px !important;
	height: 15px !important;
	stroke: #ffffff !important;
	color: #ffffff !important;
	fill: none !important;
	stroke-width: 2 !important;
}

/* Home */
[item-name="Home"] .sidebar-item-icon,
[data-id="Home"] .sidebar-item-icon,
.govt-badge-home .sidebar-item-icon,
a[href$="/desk"] .sidebar-item-icon {
	background: linear-gradient(135deg, #3b82f6, #1d4ed8) !important;
}

/* Payroll */
[item-name="Payroll"] .sidebar-item-icon,
[data-id="Payroll"] .sidebar-item-icon,
.govt-badge-payroll .sidebar-item-icon,
a[href*="payroll" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #10b981, #059669) !important;
}

/* Income Tax */
[item-name="Income Tax"] .sidebar-item-icon,
[data-id="Income Tax"] .sidebar-item-icon,
.govt-badge-tax .sidebar-item-icon,
a[href*="tax" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #8b5cf6, #6d28d9) !important;
}

/* Leave Management */
[item-name*="Leave" i] .sidebar-item-icon,
[data-id*="Leave" i] .sidebar-item-icon,
.govt-badge-leave .sidebar-item-icon,
a[href*="leave" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #f43f5e, #be123c) !important;
}

/* Claims & Reimbursements */
[item-name*="Claim" i] .sidebar-item-icon,
[data-id*="Claim" i] .sidebar-item-icon,
.govt-badge-claim .sidebar-item-icon,
a[href*="claim" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #06b6d4, #0e7490) !important;
}

/* Tour TA & DA */
[item-name*="Tour" i] .sidebar-item-icon,
[data-id*="Tour" i] .sidebar-item-icon,
.govt-badge-tour .sidebar-item-icon,
a[href*="tour" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #f59e0b, #b45309) !important;
}

/* Pay Bill (Monthly Payroll) */
[item-name*="Pay Bill" i] .sidebar-item-icon,
[data-id*="Pay Bill" i] .sidebar-item-icon,
.govt-badge-paybill .sidebar-item-icon,
a[href*="pay-bill" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #22c55e, #15803d) !important;
}

/* Supplementary Pay Bill */
[item-name*="Supplementary" i] .sidebar-item-icon,
[data-id*="Supplementary" i] .sidebar-item-icon,
.govt-badge-supp .sidebar-item-icon,
a[href*="supplementary" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #14b8a6, #0f766e) !important;
}

/* Due-Drawn Arrears */
[item-name*="Due-Drawn" i] .sidebar-item-icon,
[data-id*="Due-Drawn" i] .sidebar-item-icon,
.govt-badge-arrear .sidebar-item-icon,
a[href*="due-drawn" i] .sidebar-item-icon,
a[href*="arrear" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #6366f1, #4338ca) !important;
}

/* Income Tax Statement */
[item-name*="Income Tax Stat" i] .sidebar-item-icon,
[data-id*="Income Tax Stat" i] .sidebar-item-icon,
.govt-badge-taxstmt .sidebar-item-icon {
	background: linear-gradient(135deg, #a855f7, #7e22ce) !important;
}

/* DO Part II Order */
[item-name*="DO Part" i] .sidebar-item-icon,
[data-id*="DO Part" i] .sidebar-item-icon,
.govt-badge-dopart .sidebar-item-icon,
a[href*="do-part" i] .sidebar-item-icon {
	background: linear-gradient(135deg, #ec4899, #be185d) !important;
}
"""

		doc.script = """(function(root) {
	if (!root) return;
	const grid = root.querySelector('#govt-ehrms-cards-grid');
	const approvalsBox = root.querySelector('#govt-ehrms-approvals-box');
	const badge = root.querySelector('#govt-ehrms-emp-badge');
	const select = root.querySelector('#govt-ehrms-emp-select');
	const refBtn = root.querySelector('#govt-ehrms-refresh-btn');
	const applyBtn = root.querySelector('#govt-ehrms-apply-btn');

	let selectedEmp = null;

	const svgs = {
		calendar: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>`,
		clock: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>`,
		book: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path></svg>`,
		medical_cross: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>`,
		family: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>`,
		star: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>`,
		academic: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;"><path d="M22 10v6M2 10l10-5 10 5-10 5z"></path><path d="M6 12v5c3 3 9 3 12 0v-5"></path></svg>`,
		hospital: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><line x1="12" y1="8" x2="12" y2="16"></line><line x1="8" y1="12" x2="16" y2="12"></line></svg>`
	};

	function loadData(emp) {
		frappe.call({
			method: 'govt_hr_payroll.govt_leave_management.leave_dashboard.get_employee_leave_dashboard',
			args: { employee: emp || selectedEmp },
			callback: function(r) {
				if (!r || !r.message) return;
				const data = r.message;
				selectedEmp = data.employee ? data.employee.employee_id : null;

				if (applyBtn) {
					applyBtn.style.display = (data.is_employee === false) ? 'none' : '';
				}
				if (badge && data.employee) {
					badge.textContent = '👤 ' + data.employee.employee_name + ' (' + (data.employee.designation || 'Staff') + ')';
				}

				if (select && data.all_employees && select.options.length === 0) {
					data.all_employees.forEach(function(e) {
						const opt = document.createElement('option');
						opt.value = e.employee_id;
						opt.textContent = e.employee_id + ' - ' + e.employee_name + ' (' + (e.designation || 'Staff') + ')';
						if (selectedEmp === e.employee_id) opt.selected = true;
						select.appendChild(opt);
					});
					if (data.is_restricted_employee) {
						select.disabled = true;
						select.style.backgroundColor = '#f1f5f9';
						select.style.cursor = 'not-allowed';
					}
				}

				if (grid && data.leave_cards) {
					let html = '';
					data.leave_cards.forEach(function(c) {
						const color = c.color || '#0ea5e9';
						const svg = svgs[c.icon_type] || svgs.calendar;
						html += `
							<div class="govt-ehrms-card" data-leave="${c.leave_type || ''}" data-doctype="${c.doctype || ''}" style="border: 2px solid ${color};">
								<div class="govt-ehrms-card-circle" style="background-color: ${color};">
									${svg}
								</div>
								<div class="govt-ehrms-card-title">${c.title}</div>
								<div class="govt-ehrms-card-number">${c.value}</div>
								<div class="govt-ehrms-card-caption">${c.sub_text}</div>
							</div>
						`;
					});
					grid.innerHTML = html;

					grid.querySelectorAll('.govt-ehrms-card').forEach(function(card) {
						card.addEventListener('click', function() {
							const leaveType = this.getAttribute('data-leave');
							const docType = this.getAttribute('data-doctype');
							if (docType) {
								frappe.set_route('List', docType);
							} else if (leaveType && data.is_employee !== false) {
								frappe.new_doc('CCS Leave Application', {
									employee: selectedEmp || '',
									leave_type: leaveType
								});
							} else if (selectedEmp) {
								frappe.set_route('List', 'CCS Leave Application', { employee: selectedEmp });
							} else {
								frappe.set_route('List', 'CCS Leave Application');
							}
						});
					});
				}
			}
		});
	}

	function renderPendingApprovals(res) {
		if (!approvalsBox || !res) return;
		const esc = (s) => frappe.utils.escape_html(String(s || ''));
		if (res.is_non_employee || res.is_pure_dealing_hand) {
			if (applyBtn) applyBtn.style.display = 'none';
			const isLeaveDH = (res.dh_roles || []).includes('Dealing Hand - Leave Management');
			if (res.is_pure_dealing_hand && !isLeaveDH) {
				if (grid) grid.style.display = 'none';
				const hdr = root_element.querySelector('.govt-ehrms-controls, .govt-ehrms-header');
				if (hdr) hdr.style.display = 'none';
			}
		}
		if (res.is_pure_dealing_hand) {
			const dhRoles = res.dh_roles || [];
			const allowedWords = [];
			if (dhRoles.includes('Dealing Hand - Leave Management')) allowedWords.push('leave', 'do part ii');
			if (dhRoles.includes('Dealing Hand - Payroll')) allowedWords.push('pay bill', 'arrear', 'supplementary', 'payroll');
			if (dhRoles.includes('Dealing Hand - Income Tax')) allowedWords.push('income tax');
			if (dhRoles.includes('Dealing Hand - Claims & Reimbursement')) allowedWords.push('cea', 'medical');
			if (dhRoles.includes('Dealing Hand - Tour TA DA')) allowedWords.push('tour', 'ta/da', 'tada');
			document.querySelectorAll('.ce-block .widget.shortcut-widget-box, .ce-block .widget.links-widget-box').forEach(function(w) {
				const txt = (w.innerText || '').toLowerCase();
				if (!allowedWords.some(k => txt.includes(k))) {
					const blk = w.closest('.ce-block') || w;
					blk.style.display = 'none';
				}
			});
		}
		let html = '';

		if (res.is_approver) {
			const c = res.counts || {};
			const items = res.pending_approvals || [];
			html += `
				<div style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;margin-bottom:12px;box-shadow:0 1px 3px rgba(0,0,0,0.04);">
					<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
						<div style="font-size:14px;font-weight:700;color:#1e293b;">📋 Pending Approvals & Action Inbox</div>
						<div style="display:flex;gap:6px;flex-wrap:wrap;">
							<span style="background:${c.total > 0 ? '#dc2626' : '#16a34a'};color:#fff;padding:2px 10px;border-radius:12px;font-size:11px;font-weight:700;">Total Pending: ${c.total || 0}</span>
							${c.leave ? `<span style="background:#fef3c7;color:#92400e;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600;">Leave: ${c.leave}</span>` : ''}
							${c.cea ? `<span style="background:#ccfbf1;color:#115e59;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600;">CEA: ${c.cea}</span>` : ''}
							${c.tour ? `<span style="background:#e0e7ff;color:#3730a3;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600;">Tour TA/DA: ${c.tour}</span>` : ''}
							${c.paybill ? `<span style="background:#dbeafe;color:#1e40af;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600;">Pay Bill: ${c.paybill}</span>` : ''}
						</div>
					</div>`;

			if (items.length === 0) {
				html += `<div style="padding:10px 12px;background:#f0fdf4;border:1px solid #bbf7d0;border-radius:6px;color:#166534;font-size:12px;font-weight:500;">✅ No applications pending your approval right now.</div>`;
			} else {
				html += `
					<div>
						<table class="table table-bordered" style="margin:0;font-size:11.5px;width:100%;">
							<thead>
								<tr style="background:#f8fafc;color:#334155;">
									<th style="padding:6px 8px;">Application</th>
									<th style="padding:6px 8px;">Details & Reason</th>
									<th style="padding:6px 8px;">Stage & Timeline</th>
									<th style="padding:6px 8px;text-align:center;width:96px;">Action</th>
								</tr>
							</thead>
							<tbody>`;
				items.forEach(function(item) {
					const detHtml = item.details_title
						? `<b>${esc(item.details_title)}</b><br><span style="color:#475569;font-size:11px;">${esc(item.details_dates || '')}</span>`
						: `<b>${esc(item.summary)}</b>`;
					const tlHtml = (item.timeline && item.timeline.length)
						? `<div style="margin-top:3px;font-size:10px;color:#475569;line-height:1.3;">${item.timeline.map(t => esc(t)).join('<br>')}</div>`
						: '';
					html += `
						<tr>
							<td style="padding:6px 8px;vertical-align:top;">
								<span style="font-weight:700;color:#1d4ed8;">${esc(item.module_label)}</span><br>
								<b>${esc(item.applicant_name)}</b> <span style="color:#64748b;font-size:10.5px;">(${esc(item.designation)})</span><br>
								<span style="color:#64748b;font-size:10.5px;">Applied: ${esc(item.applied_on || '—')}</span>
							</td>
							<td style="padding:6px 8px;vertical-align:top;white-space:normal;">
								${detHtml}
								<div style="margin-top:2px;color:#334155;font-size:11px;">${esc(item.reason)}</div>
							</td>
							<td style="padding:6px 8px;vertical-align:top;">
								<span style="background:#fef3c7;color:#92400e;padding:2px 7px;border-radius:10px;font-size:10.5px;font-weight:600;display:inline-block;">${esc(item.action_needed || item.stage)}</span>
								${tlHtml}
							</td>
							<td style="padding:6px 8px;text-align:center;vertical-align:middle;">
								<button type="button" class="btn btn-xs btn-primary govt-open-doc" data-doctype="${esc(item.doctype)}" data-name="${esc(item.name)}" data-route="${esc(item.route)}" style="background:#2563eb;color:#fff;font-weight:600;border-radius:5px;padding:4px 9px;border:none;cursor:pointer;white-space:nowrap;">Review →</button>
							</td>
						</tr>`;
				});
				html += `</tbody></table></div>`;
			}
			html += `</div>`;
		}

		const myItems = res.my_applications || [];
		if (myItems.length > 0) {
			html += `
				<div style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:12px;box-shadow:0 1px 3px rgba(0,0,0,0.04);">
					<div style="font-size:13.5px;font-weight:700;color:#1e293b;margin-bottom:8px;">📤 My Pending Applications & Live Status (${myItems.length})</div>
					<div>
						<table class="table table-bordered" style="margin:0;font-size:11.5px;width:100%;">
							<thead>
								<tr style="background:#f8fafc;color:#334155;">
									<th style="padding:6px 8px;">Application</th>
									<th style="padding:6px 8px;">Details & Reason</th>
									<th style="padding:6px 8px;">Stage & Pending With</th>
									<th style="padding:6px 8px;text-align:center;width:70px;">View</th>
								</tr>
							</thead>
							<tbody>`;
			myItems.forEach(function(item) {
				const detHtml = item.details_title
					? `<b>${esc(item.details_title)}</b><br><span style="color:#475569;font-size:11px;">${esc(item.details_dates || '')}</span>`
					: `<b>${esc(item.summary)}</b>`;
				const tlHtml = (item.timeline && item.timeline.length)
					? `<div style="margin-top:3px;font-size:10px;color:#475569;line-height:1.3;">${item.timeline.map(t => esc(t)).join('<br>')}</div>`
					: '';
				html += `
					<tr>
						<td style="padding:6px 8px;vertical-align:top;">
							<span style="font-weight:700;color:#0f766e;">${esc(item.module_label)}</span><br>
							<span style="color:#64748b;font-size:10.5px;">Applied: ${esc(item.applied_on || '—')}</span>
						</td>
						<td style="padding:6px 8px;vertical-align:top;white-space:normal;">
							${detHtml}
							<div style="margin-top:2px;color:#334155;font-size:11px;">${esc(item.reason)}</div>
						</td>
						<td style="padding:6px 8px;vertical-align:top;">
							<span style="background:#e0f2fe;color:#0369a1;padding:2px 7px;border-radius:10px;font-size:10.5px;font-weight:600;display:inline-block;">${esc(item.stage)}</span>
							<div style="margin-top:2px;font-size:11px;">Pending: <b>${esc(item.pending_with)}</b></div>
							${tlHtml}
						</td>
						<td style="padding:6px 8px;text-align:center;vertical-align:middle;">
							<button type="button" class="btn btn-xs btn-default govt-open-doc" data-doctype="${esc(item.doctype)}" data-name="${esc(item.name)}" data-route="${esc(item.route)}" style="font-weight:600;border-radius:5px;cursor:pointer;">View</button>
						</td>
					</tr>`;
			});
			html += `</tbody></table></div></div>`;
		}

		const compItems = res.recent_completed || [];
		if (compItems.length > 0) {
			html += `
				<div style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin-top:10px;box-shadow:0 1px 3px rgba(0,0,0,0.04);">
					<div style="display:flex;justify-content:space-between;align-items:center;">
						<div style="font-size:13px;font-weight:700;color:#1e293b;">✅ Recent Completed / Sanctioned Applications (${compItems.length})</div>
						<button type="button" class="btn btn-xs btn-default govt-toggle-completed" style="font-size:11px;font-weight:600;border-radius:5px;">Show</button>
					</div>
					<div class="govt-completed-body" style="display:none;margin-top:8px;">
						<table class="table table-bordered" style="margin:0;font-size:11.5px;width:100%;">
							<thead>
								<tr style="background:#f8fafc;color:#334155;">
									<th style="padding:5px 8px;">Application</th>
									<th style="padding:5px 8px;">Details</th>
									<th style="padding:5px 8px;">Status & Timeline</th>
									<th style="padding:5px 8px;text-align:center;width:70px;">View</th>
								</tr>
							</thead>
							<tbody>`;
			compItems.forEach(function(item) {
				const detHtml = item.details_title
					? `<b>${esc(item.details_title)}</b><br><span style="color:#475569;font-size:11px;">${esc(item.details_dates || '')}</span>`
					: `<b>${esc(item.summary)}</b>`;
				const tlHtml = (item.timeline && item.timeline.length)
					? `<div style="margin-top:3px;font-size:10px;color:#475569;line-height:1.3;">${item.timeline.map(t => esc(t)).join('<br>')}</div>`
					: '';
				const isRej = (item.stage || '').toLowerCase().includes('reject');
				const badgeBg = isRej ? '#fee2e2' : '#dcfce7';
				const badgeFg = isRej ? '#991b1b' : '#166534';
				html += `
					<tr>
						<td style="padding:5px 8px;vertical-align:top;">
							<span style="font-weight:700;color:#0f766e;">${esc(item.module_label)}</span><br>
							<b>${esc(item.applicant_name)}</b> <span style="color:#64748b;font-size:10.5px;">(${esc(item.designation)})</span><br>
							<span style="color:#64748b;font-size:10.5px;">Applied: ${esc(item.applied_on || '—')}</span>
						</td>
						<td style="padding:5px 8px;vertical-align:top;">${detHtml}</td>
						<td style="padding:5px 8px;vertical-align:top;">
							<span style="background:${badgeBg};color:${badgeFg};padding:2px 7px;border-radius:10px;font-size:10.5px;font-weight:600;display:inline-block;">${esc(item.stage)}</span>
							${tlHtml}
						</td>
						<td style="padding:5px 8px;text-align:center;vertical-align:middle;">
							<button type="button" class="btn btn-xs btn-default govt-open-doc" data-doctype="${esc(item.doctype)}" data-name="${esc(item.name)}" data-route="${esc(item.route)}" style="font-weight:600;border-radius:5px;cursor:pointer;">View</button>
						</td>
					</tr>`;
			});
			html += `</tbody></table></div></div>`;
		}

		approvalsBox.innerHTML = html;
		const toggleBtn = approvalsBox.querySelector('.govt-toggle-completed');
		const compBody = approvalsBox.querySelector('.govt-completed-body');
		if (toggleBtn && compBody) {
			toggleBtn.addEventListener('click', function() {
				const hidden = compBody.style.display === 'none';
				compBody.style.display = hidden ? 'block' : 'none';
				toggleBtn.textContent = hidden ? 'Hide' : 'Show';
			});
		}
		approvalsBox.querySelectorAll('.govt-open-doc').forEach(function(btn) {
			btn.addEventListener('click', function(e) {
				e.preventDefault();
				const dt = btn.getAttribute('data-doctype');
				const dn = btn.getAttribute('data-name');
				if (dt && dn && typeof frappe !== 'undefined' && frappe.set_route) {
					frappe.set_route('Form', dt, dn);
				} else {
					const rt = btn.getAttribute('data-route');
					if (rt) window.location.href = rt;
				}
			});
		});
	}

	function loadPendingApprovals() {
		if (!approvalsBox) return;
		const cacheKey = 'govt_pending_cache_' + ((frappe.session && frappe.session.user) || 'user');
		try {
			const cached = sessionStorage.getItem(cacheKey);
			if (cached) {
				renderPendingApprovals(JSON.parse(cached));
			} else {
				approvalsBox.innerHTML = `<div style="padding:10px 14px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;color:#64748b;font-size:12px;">⏳ Checking Pending Approvals...</div>`;
			}
		} catch (e) {}

		frappe.call({
			method: 'govt_hr_payroll.govt_leave_management.leave_dashboard.get_pending_approvals_dashboard',
			callback: function(r) {
				if (!r || !r.message) return;
				try {
					sessionStorage.setItem(cacheKey, JSON.stringify(r.message));
				} catch (e) {}
				renderPendingApprovals(r.message);
			}
		});
	}

	if (select) {
		select.addEventListener('change', function() {
			loadData(this.value);
		});
	}
	if (refBtn) {
		refBtn.addEventListener('click', function() {
			loadData(select ? select.value : null);
			loadPendingApprovals();
		});
	}
	if (applyBtn) {
		applyBtn.addEventListener('click', function() {
			frappe.new_doc('CCS Leave Application', { employee: selectedEmp || '' });
		});
	}

	loadData();
	loadPendingApprovals();
})(root_element);"""

		doc.private = 0
		doc.flags.ignore_permissions = True
		doc.save()
		frappe.db.commit()
	except Exception as e:
		frappe.log_error(f"Error creating Custom HTML Block Govt Leave Dashboard: {e}")


def setup_initial_employees():
	"""
	Seeds the official 12 employees of HQ ATVP with their complete demographic,
	joining, designation, hierarchy (Reporting Officer & Leave Sanctioning Authority),
	User login accounts (default password: Govt@1234), and initial leave ledger credits.
	"""
	try:
		# Ensure Office Unit 'HQ ATVP' exists
		if not frappe.db.exists("Govt Office Unit", "HQ ATVP"):
			ou = frappe.new_doc("Govt Office Unit")
			ou.office_unit_name = "HQ ATVP"
			ou.ministry_dept = "ATVP"
			ou.station_city = "Delhi"
			ou.city_classification = "X"
			ou.ddo_id = "DDO-ATVP-01"
			ou.flags.ignore_permissions = True
			ou.flags.ignore_mandatory = True
			ou.insert()
		else:
			ou = frappe.get_doc("Govt Office Unit", "HQ ATVP")
			ou.ministry_dept = "ATVP"
			ou.city_classification = "X"
			ou.flags.ignore_permissions = True
			ou.save()
		frappe.db.commit()
	except Exception as e:
		frappe.log_error(f"Error ensuring HQ ATVP office unit: {e}")

	employees_data = [
		{
			"employee_id": "B327591",
			"employee_name": "Sachin",
			"first_name": "Sachin",
			"gender": "Male",
			"marital_status": "Married",
			"dob": "1994-02-21",
			"doj": "2021-10-18",
			"doj_in_atvp": "2021-10-13",
			"designation": "DIR",
			"hometown": "Delhi",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-13",
			"basic_pay": 123100,
			"email": "sachin@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Govt HR Admin", "Drawing and Disbursing Officer", "Workspace Manager", "Competent Authority", "Controlling Officer", "Reporting Officer"],
			"reports_to": None,
			"leave_approver": None
		},
		{
			"employee_id": "B289635",
			"employee_name": "Ritik",
			"first_name": "Ritik",
			"gender": "Male",
			"marital_status": "Married",
			"dob": "1990-07-16",
			"doj": "2016-06-08",
			"doj_in_atvp": "2022-03-28",
			"designation": "PM",
			"hometown": "Pune",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-11",
			"basic_pay": 67700,
			"email": "ritik@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Section Officer", "Competent Authority", "Controlling Officer", "Reporting Officer"],
			"reports_to": "B327591", # Sachin (DIR)
			"leave_approver": "B327591" # Sachin (DIR)
		},
		{
			"employee_id": "B253674",
			"employee_name": "Ritu",
			"first_name": "Ritu",
			"gender": "Female",
			"marital_status": "Married",
			"dob": "1975-07-18",
			"doj": "2015-09-19",
			"doj_in_atvp": "2019-12-16",
			"designation": "DPM",
			"hometown": "Howrah",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-11",
			"basic_pay": 56100,
			"email": "ritu@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Section Officer", "Controlling Officer", "Reporting Officer", "Competent Authority"],
			"reports_to": "B289635", # Ritik (Joint Dir / PM)
			"leave_approver": "B327591" # Sachin (Director)
		},
		{
			"employee_id": "B256973",
			"employee_name": "Ravi",
			"first_name": "Ravi",
			"gender": "Male",
			"marital_status": "Married",
			"dob": "1978-02-08",
			"doj": "1999-02-16",
			"doj_in_atvp": "2020-10-05",
			"designation": "APM",
			"hometown": "Delhi",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-8",
			"basic_pay": 47600,
			"email": "ravi@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Section Officer", "Controlling Officer", "Reporting Officer", "Competent Authority"],
			"reports_to": "B253674", # Ritu (DPM / Dy. Director)
			"leave_approver": "B289635" # Ritik (PM / Joint Dir)
		},
		{
			"employee_id": "B256983",
			"employee_name": "Rampratap",
			"first_name": "Rampratap",
			"gender": "Male",
			"marital_status": "Married",
			"dob": "1968-03-08",
			"doj": "1993-12-25",
			"doj_in_atvp": "2021-03-05",
			"designation": "PA",
			"hometown": "Sirsa",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-7",
			"basic_pay": 44900,
			"email": "rampratap@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Dealing Assistant"],
			"reports_to": "B256973", # Ravi (APM / Section Officer)
			"leave_approver": "B253674" # Ritu (DPM / Dy. Director)
		},
		{
			"employee_id": "B583162",
			"employee_name": "Sonu",
			"first_name": "Sonu",
			"gender": "Male",
			"marital_status": "Married",
			"dob": "1985-01-15",
			"doj": "2011-04-22",
			"doj_in_atvp": "2022-04-01",
			"designation": "ASO",
			"hometown": "Jamalpur",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-7",
			"basic_pay": 44900,
			"email": "sonu@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Dealing Assistant"],
			"reports_to": "B256973", # Ravi (APM / Section Officer)
			"leave_approver": "B253674" # Ritu (DPM / Dy. Director)
		},
		{
			"employee_id": "B576983",
			"employee_name": "Priya",
			"first_name": "Priya",
			"gender": "Female",
			"marital_status": "Married",
			"dob": "1994-10-12",
			"doj": "2021-12-26",
			"doj_in_atvp": "2021-12-21",
			"designation": "ASO",
			"hometown": "Delhi",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-7",
			"basic_pay": 44900,
			"email": "priya@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Dealing Assistant"],
			"reports_to": "B256973", # Ravi (APM / Section Officer)
			"leave_approver": "B253674" # Ritu (DPM / Dy. Director)
		},
		{
			"employee_id": "B487962",
			"employee_name": "Harsh",
			"first_name": "Harsh",
			"gender": "Male",
			"marital_status": "Unmarried",
			"dob": "1997-02-09",
			"doj": "2023-04-16",
			"doj_in_atvp": "2023-04-13",
			"designation": "ASO",
			"hometown": "Delhi",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-7",
			"basic_pay": 44900,
			"email": "harsh@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Dealing Assistant"],
			"reports_to": "B256973", # Ravi (APM / Section Officer)
			"leave_approver": "B253674" # Ritu (DPM / Dy. Director)
		},
		{
			"employee_id": "B238769",
			"employee_name": "Shivam",
			"first_name": "Shivam",
			"gender": "Male",
			"marital_status": "Unmarried",
			"dob": "1994-12-13",
			"doj": "2020-11-12",
			"doj_in_atvp": "2020-11-19",
			"designation": "ASO",
			"hometown": "Kerala",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-7",
			"basic_pay": 44900,
			"email": "shivam@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Dealing Assistant"],
			"reports_to": "B256973", # Ravi (APM / Section Officer)
			"leave_approver": "B253674" # Ritu (DPM / Dy. Director)
		},
		{
			"employee_id": "B672984",
			"employee_name": "Aniket",
			"first_name": "Aniket",
			"gender": "Male",
			"marital_status": "Married",
			"dob": "1988-08-12",
			"doj": "2011-03-18",
			"doj_in_atvp": "2022-01-08",
			"designation": "SSA",
			"hometown": "Patna",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-4",
			"basic_pay": 25500,
			"email": "aniket@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User", "Dealing Assistant"],
			"reports_to": "B256973", # Ravi (APM / Section Officer)
			"leave_approver": "B253674" # Ritu (DPM / Dy. Director)
		},
		{
			"employee_id": "B458632",
			"employee_name": "Soniya",
			"first_name": "Soniya",
			"gender": "Female",
			"marital_status": "Married",
			"dob": "1984-12-20",
			"doj": "2011-01-14",
			"doj_in_atvp": "2021-10-14",
			"designation": "JSA",
			"hometown": "Rajsthan",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-2",
			"basic_pay": 19900,
			"email": "soniya@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User"],
			"reports_to": "B256973", # Ravi (APM / Section Officer)
			"leave_approver": "B253674" # Ritu (DPM / Dy. Director)
		},
		{
			"employee_id": "B238795",
			"employee_name": "Shivani",
			"first_name": "Shivani",
			"gender": "Female",
			"marital_status": "Unmarried",
			"dob": "1994-08-15",
			"doj": "2021-02-26",
			"doj_in_atvp": "2021-02-22",
			"designation": "MTS",
			"hometown": "Jaipur",
			"office_unit": "HQ ATVP",
			"pay_matrix_level": "Level-1",
			"basic_pay": 18000,
			"email": "shivani@atvp.gov.in",
			"roles": ["Govt Employee", "Employee Master", "Desk User"],
			"reports_to": "B256973", # Ravi (APM / Section Officer)
			"leave_approver": "B253674" # Ritu (DPM / Dy. Director)
		}
	]

	# Non-Government ERPNext modules to hide from regular employee accounts
	non_govt_modules = [
		"Accounts", "Assets", "Buying", "Selling", "Stock", "Manufacturing",
		"CRM", "Projects", "Support", "Quality Management", "Subcontracting",
		"Maintenance", "Setup", "Users", "Email", "Integrations", "Printing",
		"Automation", "Workflow", "Website", "Portal", "Utilities", "Data",
		"Custom", "Build", "EDI", "GST India", "ERPNext Integrations", "Regional"
	]

	# 1. First Pass: Create Users and Employee Profiles
	for ed in employees_data:
		try:
			email = ed["email"]
			is_hr_admin = "Govt HR Admin" in ed["roles"] or "System Manager" in ed["roles"]

			# Create User Account if not exists, or update roles if already exists
			if not frappe.db.exists("User", email):
				u = frappe.new_doc("User")
				u.email = email
				u.first_name = ed["first_name"]
				u.enabled = 1
				u.send_welcome_email = 0
				u.user_type = "System User"
				if hasattr(u, "default_workspace"):
					u.default_workspace = "Govt Masters"
				if hasattr(u, "default_app"):
					u.default_app = "govt_hr_payroll"
				for role in ed["roles"]:
					if frappe.db.exists("Role", role):
						u.append("roles", {"role": role})
				u.set("block_modules", [])
				if not is_hr_admin:
					for mod in non_govt_modules:
						if frappe.db.exists("Module Def", mod):
							u.append("block_modules", {"module": mod})
				u.flags.ignore_permissions = True
				u.insert()
				# Set Default Password: Govt@1234
				try:
					from frappe.utils.password import update_password
					update_password(email, "Govt@1234")
				except Exception:
					pass
			else:
				u = frappe.get_doc("User", email)
				u.set("roles", [])
				for role in ed["roles"]:
					if frappe.db.exists("Role", role):
						u.append("roles", {"role": role})
				if hasattr(u, "default_workspace"):
					u.default_workspace = "Govt Masters"
				if hasattr(u, "default_app"):
					u.default_app = "govt_hr_payroll"
				u.set("block_modules", [])
				if not is_hr_admin:
					for mod in non_govt_modules:
						if frappe.db.exists("Module Def", mod):
							u.append("block_modules", {"module": mod})
				u.enabled = 1
				u.flags.ignore_permissions = True
				u.save()

			# Delete user-specific workspace overrides so standard workspace is loaded
			try:
				frappe.db.delete("Workspace", {"for_user": email})
			except Exception:
				pass

			# Create or Update Govt Employee Record
			emp_id = ed["employee_id"]
			is_new = False
			if not frappe.db.exists("Govt Employee", emp_id):
				emp = frappe.new_doc("Govt Employee")
				emp.employee_id = emp_id
				is_new = True
			else:
				emp = frappe.get_doc("Govt Employee", emp_id)

			emp.employee_name = ed["employee_name"]
			emp.first_name = ed["first_name"]
			emp.user_id = email
			emp.gender = ed["gender"]
			emp.marital_status = ed["marital_status"]
			emp.dob = ed["dob"]
			emp.doj = ed["doj"]
			emp.doj_in_atvp = ed["doj_in_atvp"]
			emp.designation = ed["designation"]
			emp.office_unit = "HQ ATVP"
			emp.pay_matrix_level = ed["pay_matrix_level"]
			emp.basic_pay = ed["basic_pay"]
			emp.hometown = ed["hometown"]
			emp.status = "Active"
			emp.hra_city_class = "X"
			emp.tpt_city_type = "Higher TPT City"
			emp.pension_scheme = "NPS"
			emp.flags.ignore_permissions = True
			emp.flags.ignore_mandatory = True
			if is_new:
				emp.insert()
			else:
				emp.save()
			frappe.db.commit()
		except Exception as e:
			frappe.log_error(title=f"Employee Sync ({ed['employee_id']})"[:140], message=str(e))

	# 2. Second Pass: Link Hierarchy (reports_to & leave_approver) and seed initial leave ledger
	for ed in employees_data:
		try:
			emp_id = ed["employee_id"]
			if frappe.db.exists("Govt Employee", emp_id):
				ro_val = ed["reports_to"] if ed.get("reports_to") and frappe.db.exists("Govt Employee", ed["reports_to"]) else None
				sa_val = ed["leave_approver"] if ed.get("leave_approver") and frappe.db.exists("Govt Employee", ed["leave_approver"]) else None
				frappe.db.sql(
					"""
					UPDATE `tabGovt Employee`
					SET reports_to = %s,
					    leave_approver = %s,
					    hra_city_class = 'X',
					    tpt_city_type = 'Higher TPT City',
					    pension_scheme = 'NPS'
					WHERE employee_id = %s
					""",
					(ro_val, sa_val, emp_id)
				)
				emp = frappe.get_doc("Govt Employee", emp_id)
				emp.reports_to = ro_val
				emp.leave_approver = sa_val
				emp.hra_city_class = "X"
				emp.tpt_city_type = "Higher TPT City"
				emp.pension_scheme = "NPS"
				emp.flags.ignore_permissions = True
				emp.save()

				# Setup initial leave balances if not already present
				initial_leaves = [
					("Earned Leave", 30.0),
					("Casual Leave", 8.0),
					("Half Pay Leave", 20.0),
					("Restricted Holiday", 2.0)
				]
				for lt, days in initial_leaves:
					if not frappe.db.exists("CCS Leave Ledger Entry", {"employee": emp_id, "leave_type": lt, "transaction_type": "Advance Credit (Jan/Jul)"}):
						entry = frappe.new_doc("CCS Leave Ledger Entry")
						entry.employee = emp_id
						entry.leave_type = lt
						entry.posting_date = ed["doj_in_atvp"]
						entry.transaction_type = "Advance Credit (Jan/Jul)"
						entry.credit_days = days
						entry.debit_days = 0.0
						entry.remarks = "Initial Opening Credit Balance for ATVP Service"
						entry.flags.ignore_permissions = True
						entry.insert()
			frappe.db.commit()
		except Exception as e:
			frappe.log_error(title=f"Hierarchy Sync ({ed['employee_id']})"[:140], message=str(e))

@frappe.whitelist()
def sync_initial_employees():
	"""
	Whitelisted endpoint to allow Administrator / HR Admin to trigger
	the creation / synchronization of the 12 HQ ATVP employees directly from Frappe Desk.
	"""
	setup_initial_employees()
	emps = frappe.get_all("Govt Employee", fields=["employee_id", "employee_name", "designation", "office_unit"])
	return {
		"status": "success",
		"message": f"Successfully synced {len(emps)} employees in Employee Master!",
		"employees": emps
	}

@frappe.whitelist()
def sync_workflows():
	"""
	Whitelisted endpoint to re-apply the official government workflows
	(CCS Leave, CEA Claim, Tour TA/DA, Govt Pay Bill) matching user-provided flowcharts.
	"""
	setup_roles()
	setup_page_workspace_permissions()
	setup_workflow_states()
	setup_workflow_actions()
	setup_workflows()
	assign_nitin_roles()
	return {
		"status": "success",
		"message": "Official Government Workflows synchronized successfully as per provided documents!"
	}

@frappe.whitelist()
def sync_all_sidebars_and_roles():
	"""
	Comprehensive whitelisted endpoint to repair and synchronize:
	1. All Desk sidebars (Home, Payroll, Income Tax, Leave Management, Claims & Reimbursements, Tour TA & DA).
	2. Nitin's full administrative roles and clear blocked modules.
	3. All 12 ATVP employees' exact workflow roles, clear blocked modules, and ensure permissions.
	4. Reset custom override sidebars/workspaces and clear system cache.
	"""
	setup_roles()
	setup_page_workspace_permissions()
	setup_workflow_states()
	setup_workflow_actions()
	setup_workflows()
	setup_workspaces()
	setup_sidebars()
	assign_nitin_roles()
	setup_initial_employees()
	frappe.clear_cache()
	frappe.db.commit()

	return {
		"status": "success",
		"message": "All Sidebars, Workspaces, and 12 Employees' Roles & Permissions have been successfully synchronized and cleared of all module blocks!"
	}

@frappe.whitelist()
def run_workflow_ai_agent():
	"""
	Whitelisted API trigger for the Automated Approval Workflow Validator.
	Runs comprehensive audit across all 12 employees, 4 workflows, and permissions.
	"""
	from govt_hr_payroll.test_approval_workflows import run_workflow_ai_agent as test_runner
	return test_runner()



