# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, nowdate, getdate, format_datetime, formatdate
from govt_hr_payroll.permissions import _get_user_context

@frappe.whitelist()
def get_employee_leave_dashboard(employee=None):
	"""
	Returns real-time leave dashboard metrics for an employee formatted
	exactly as per the e-HRMS colored card specification.
	Enforces strict role-based isolation on the employee list:
	- General employees only see their own Employee ID.
	- Approving officers see themselves and their direct subordinates.
	- HR Admin / DDO / Dealing Assistant / Section Officer see all active staff.
	"""
	user, roles, emp_id, has_full_access, is_approver = _get_user_context()
	is_leave_dh = "Dealing Hand - Leave Management" in roles
	can_view_all_employees = has_full_access or is_leave_dh
	is_restricted_employee = (not can_view_all_employees and not is_approver)
	is_employee = bool(emp_id)

	# 1. Determine Target Employee
	if is_restricted_employee and emp_id:
		employee = emp_id
	elif not employee:
		employee = emp_id
		if not employee:
			try:
				emp_by_email = frappe.db.get_value("Govt Employee", {"email_id": user, "status": "Active"}, "employee_id")
				if emp_by_email:
					employee = emp_by_email
			except Exception:
				pass
		if not employee and can_view_all_employees:
			try:
				first_emp = frappe.get_all("Govt Employee", filters={"status": "Active"}, fields=["employee_id"], order_by="employee_id asc", limit=1, ignore_permissions=True)
				if first_emp:
					employee = first_emp[0].employee_id
			except Exception:
				pass

	# 2. Fetch Allowed Employee List for Dropdown
	try:
		if is_restricted_employee:
			all_employees = frappe.get_all(
				"Govt Employee",
				filters={"status": "Active", "employee_id": emp_id} if emp_id else {"user_id": user},
				fields=["employee_id", "employee_name", "designation", "office_unit"],
				ignore_permissions=True
			)
		elif is_approver and not can_view_all_employees and emp_id:
			all_employees = frappe.db.sql(
				"""
				SELECT employee_id, employee_name, designation, office_unit
				FROM `tabGovt Employee`
				WHERE status = 'Active'
				  AND (employee_id = %s OR reports_to = %s OR leave_approver = %s)
				ORDER BY employee_id ASC
				""",
				(emp_id, emp_id, emp_id),
				as_dict=True
			)
		else:
			all_employees = frappe.get_all(
				"Govt Employee",
				filters={"status": "Active"},
				fields=["employee_id", "employee_name", "designation", "office_unit"],
				order_by="employee_id asc",
				ignore_permissions=True
			)
	except Exception:
		all_employees = []

	if not employee or not frappe.db.exists("Govt Employee", employee):
		return {
			"employee": {"employee_id": "EMP-001", "employee_name": "Government Official", "designation": "Staff", "office_unit": "Central Unit", "gender": "Male"},
			"all_employees": all_employees,
			"is_restricted_employee": is_restricted_employee,
			"is_employee": is_employee,
			"leave_cards": get_default_cards()
		}

	try:
		emp_doc = frappe.get_doc("Govt Employee", employee)
		current_year = getdate(nowdate()).year

		# Fetch all leave ledger entries with ignore_permissions=True
		ledger_entries = frappe.get_all(
			"CCS Leave Ledger Entry",
			filters={"employee": employee},
			fields=["leave_type", "credit_days", "debit_days", "buffer_credit_days", "buffer_debit_days", "posting_date"],
			ignore_permissions=True
		)

		# Earned Leave (EL)
		el_credits = sum([flt(e.credit_days) for e in ledger_entries if e.leave_type == "Earned Leave"])
		el_debits = sum([flt(e.debit_days) for e in ledger_entries if e.leave_type == "Earned Leave"])
		el_buffer_credits = sum([flt(e.buffer_credit_days) for e in ledger_entries if e.leave_type == "Earned Leave"])
		el_buffer_debits = sum([flt(e.buffer_debit_days) for e in ledger_entries if e.leave_type == "Earned Leave"])
		el_available = max(0.0, el_credits - el_debits)
		el_buffer_available = max(0.0, el_buffer_credits - el_buffer_debits)
		el_taken = el_debits + el_buffer_debits

		# Half Pay Leave (HPL)
		hpl_credits = sum([flt(e.credit_days) for e in ledger_entries if e.leave_type == "Half Pay Leave"])
		hpl_debits = sum([flt(e.debit_days) for e in ledger_entries if e.leave_type == "Half Pay Leave"])
		hpl_available = max(0.0, hpl_credits - hpl_debits)
		hpl_taken = hpl_debits

		# Commuted Leave
		commuted_available = int(hpl_available // 2)
		commuted_apps = frappe.get_all(
			"CCS Leave Application",
			filters={"employee": employee, "leave_type": "Commuted Leave", "status": "Sanctioned by Competent Authority"},
			fields=["total_days"],
			ignore_permissions=True
		)
		commuted_taken = sum([flt(a.total_days) for a in commuted_apps])

		# Casual Leave (CL) - 8 days annual
		cl_apps = frappe.get_all(
			"CCS Leave Application",
			filters={"employee": employee, "leave_type": "Casual Leave", "status": "Sanctioned by Competent Authority"},
			fields=["total_days", "from_date"],
			ignore_permissions=True
		)
		cl_taken = sum([flt(a.total_days) for a in cl_apps if a.from_date and getdate(a.from_date).year == current_year])
		cl_available = max(0.0, 8.0 - cl_taken)

		# Restricted Holiday (RH) - 2 days annual
		rh_apps = frappe.get_all(
			"CCS Leave Application",
			filters={"employee": employee, "leave_type": "Restricted Holiday", "status": "Sanctioned by Competent Authority"},
			fields=["total_days", "from_date"],
			ignore_permissions=True
		)
		rh_taken = sum([flt(a.total_days) for a in rh_apps if a.from_date and getdate(a.from_date).year == current_year])
		rh_available = max(0.0, 2.0 - rh_taken)

		# Child Care Leave (CCL) - 730 days lifetime
		ccl_apps = frappe.get_all(
			"CCS Leave Application",
			filters={"employee": employee, "leave_type": "Child Care Leave", "status": "Sanctioned by Competent Authority"},
			fields=["total_days"],
			ignore_permissions=True
		)
		ccl_taken = sum([flt(a.total_days) for a in ccl_apps])
		ccl_available = max(0.0, 730.0 - ccl_taken)

		# Maternity / Paternity Leave
		mat_apps = frappe.get_all(
			"CCS Leave Application",
			filters={"employee": employee, "leave_type": "Maternity Leave", "status": "Sanctioned by Competent Authority"},
			fields=["total_days"],
			ignore_permissions=True
		)
		mat_taken = sum([flt(a.total_days) for a in mat_apps])
		mat_available = max(0.0, 180.0 - mat_taken)

		pat_apps = frappe.get_all(
			"CCS Leave Application",
			filters={"employee": employee, "leave_type": "Paternity Leave", "status": "Sanctioned by Competent Authority"},
			fields=["total_days"],
			ignore_permissions=True
		)
		pat_taken = sum([flt(a.total_days) for a in pat_apps])
		pat_available = max(0.0, 15.0 - pat_taken)

		# Claims (CEA & CGHS MRC-S)
		try:
			cea_records = frappe.get_all("CEA Claim", filters=[["employee", "=", employee], ["docstatus", "!=", 2]], fields=["total_amount_sanctioned", "total_amount_claimed"], ignore_permissions=True)
			total_cea = sum([flt(c.total_amount_sanctioned or c.total_amount_claimed) for c in cea_records])
		except Exception:
			total_cea = 0.0

		try:
			med_records = frappe.get_all("CGHS Medical Claim", filters=[["employee", "=", employee], ["docstatus", "!=", 2]], fields=["amount_sanctioned", "total_claimed"], ignore_permissions=True)
			total_med = sum([flt(m.amount_sanctioned or m.total_claimed) for m in med_records])
		except Exception:
			total_med = 0.0

		def fmt(val):
			if val is None:
				return "0"
			return str(int(val)) if val == int(val) else f"{val:.1f}"

		cards = [
			{
				"id": "el",
				"title": "Earned Leave (EL)",
				"leave_type": "Earned Leave",
				"value": fmt(el_available),
				"unit": "Days",
				"sub_text": f"Avail: {fmt(el_available)} | Taken: {fmt(el_taken)}d",
				"color": "#e11d48",           # Pink (Image 3 Card 1)
				"icon_type": "calendar",
				"can_apply": True
			},
			{
				"id": "cl",
				"title": "Casual Leave (CL)",
				"leave_type": "Casual Leave",
				"value": fmt(cl_available),
				"unit": "Days",
				"sub_text": f"Avail: {fmt(cl_available)} | Taken: {fmt(cl_taken)}d",
				"color": "#0284c7",           # Sky Blue (Image 3 Card 2)
				"icon_type": "clock",
				"can_apply": True
			},
			{
				"id": "hpl",
				"title": "Half Pay Leave (HPL)",
				"leave_type": "Half Pay Leave",
				"value": fmt(hpl_available),
				"unit": "Days",
				"sub_text": f"Avail: {fmt(hpl_available)} | Taken: {fmt(hpl_taken)}d",
				"color": "#ea580c",           # Sunset Orange (Image 3 Card 3)
				"icon_type": "book",
				"can_apply": True
			},
			{
				"id": "commuted",
				"title": "Commuted Leave",
				"leave_type": "Commuted Leave",
				"value": fmt(commuted_available),
				"unit": "Days",
				"sub_text": f"Avail: {fmt(commuted_available)} | Taken: {fmt(commuted_taken)}d",
				"color": "#16a34a",           # Emerald Green (Image 3 Card 4)
				"icon_type": "medical_cross",
				"can_apply": True
			},
			{
				"id": "ccl",
				"title": "Child Care Leave (CCL)",
				"leave_type": "Child Care Leave",
				"value": fmt(ccl_available),
				"unit": "Days",
				"sub_text": f"Avail: {fmt(ccl_available)} | Taken: {fmt(ccl_taken)}d",
				"color": "#dc2626",           # Red/Crimson (Image 3 Card 5)
				"icon_type": "family",
				"can_apply": True
			},
			{
				"id": "rh",
				"title": "Restricted Holiday (RH)",
				"leave_type": "Restricted Holiday",
				"value": fmt(rh_available),
				"unit": "Days",
				"sub_text": f"Avail: {fmt(rh_available)} | Taken: {fmt(rh_taken)}d",
				"color": "#9333ea",           # Purple
				"icon_type": "star",
				"can_apply": True
			}
		]

		if emp_doc.gender in ["Female", "Other"]:
			cards.append({
				"id": "mat",
				"title": "Maternity Leave",
				"leave_type": "Maternity Leave",
				"value": fmt(mat_available),
				"unit": "Days",
				"sub_text": f"Quota: 180d | Taken: {fmt(mat_taken)}d",
				"color": "#7c3aed",
				"icon_type": "family",
				"can_apply": True
			})
		else:
			cards.append({
				"id": "pat",
				"title": "Paternity Leave",
				"leave_type": "Paternity Leave",
				"value": fmt(pat_available),
				"unit": "Days",
				"sub_text": f"Quota: 15d | Taken: {fmt(pat_taken)}d",
				"color": "#4f46e5",
				"icon_type": "family",
				"can_apply": True
			})

		if not (is_leave_dh and not is_employee and not has_full_access):
			cards.append({
				"id": "cea",
				"title": "Child Education (CEA)",
				"leave_type": None,
				"value": f"₹{int(total_cea):,}" if total_cea > 0 else "₹0",
				"unit": "",
				"sub_text": "Sanctioned / Claimed",
				"color": "#0d9488",              # Teal
				"icon_type": "academic",
				"is_claim": True,
				"doctype": "CEA Claim"
			})

			cards.append({
				"id": "cghs",
				"title": "Medical Claim (MRC-S)",
				"leave_type": None,
				"value": f"₹{int(total_med):,}" if total_med > 0 else "₹0",
				"unit": "",
				"sub_text": "Sanctioned / Claimed",
				"color": "#0284c7",              # Sky Blue
				"icon_type": "hospital",
				"is_claim": True,
				"doctype": "CGHS Medical Claim"
			})

		return {
			"employee": {
				"employee_id": emp_doc.employee_id,
				"employee_name": emp_doc.employee_name,
				"designation": emp_doc.designation,
				"office_unit": emp_doc.office_unit,
				"gender": emp_doc.gender
			},
			"all_employees": all_employees,
			"is_restricted_employee": is_restricted_employee,
			"is_employee": is_employee,
			"leave_cards": cards
		}

	except Exception as e:
		frappe.log_error(f"Error in get_employee_leave_dashboard: {e}")
		return {
			"employee": {"employee_id": employee, "employee_name": "Official", "designation": "Staff", "office_unit": "Central Unit", "gender": "Male"},
			"all_employees": all_employees,
			"is_restricted_employee": is_restricted_employee,
			"leave_cards": get_default_cards()
		}


def _fmt_dt(val):
	return format_datetime(val, "dd-MM-yyyy, hh:mm a") if val else ""


def _fmt_d(val):
	return formatdate(val, "dd-MM-yyyy") if val else ""


def _fmt_days(d):
	val = flt(d or 1)
	if val == 0.5:
		return "0.5 Day (Half Day)"
	if val == 1:
		return "1 Day"
	return f"{int(val) if val.is_integer() else val} Days"


def _build_leave_timeline(row):
	parts = []
	if getattr(row, "recommended_on", None):
		parts.append(f"RO Rec ({getattr(row, 'recommended_by', '') or 'RO'}): {_fmt_dt(row.recommended_on)}")
	if getattr(row, "verified_on", None):
		parts.append(f"DH Ver ({getattr(row, 'verified_by', '') or 'DH'}): {_fmt_dt(row.verified_on)}")
	if getattr(row, "approved_on", None):
		parts.append(f"Admin ({getattr(row, 'approved_by', '') or 'Admin'}): {_fmt_dt(row.approved_on)}")
	return parts


@frappe.whitelist()
def get_pending_approvals_dashboard():
	"""
	Returns all pending approval applications for the logged-in Approving Authority / Officer
	along with applicant details and exact Reason / Purpose, plus the user's own submitted
	applications and who they are pending with.
	"""
	user, roles, emp_id, has_full_access, is_approver = _get_user_context()
	is_admin = (user == "Administrator") or ("System Manager" in roles)
	is_govt_admin = "Govt HR Admin" in roles
	is_ddo = "Drawing and Disbursing Officer" in roles
	is_so = "Section Officer" in roles
	is_da = "Dealing Assistant" in roles
	is_leave_dh = ("Dealing Hand - Leave Management" in roles) or is_da
	is_claims_dh = ("Dealing Hand - Claims & Reimbursement" in roles) or is_da
	is_tour_dh = ("Dealing Hand - Tour TA DA" in roles) or is_da
	is_payroll_dh = ("Dealing Hand - Payroll" in roles) or is_da
	is_ro = "Reporting Officer" in roles
	is_ca = "Competent Authority" in roles
	is_co = "Controlling Officer" in roles
	dh_roles = {
		"Dealing Hand - Leave Management",
		"Dealing Hand - Payroll",
		"Dealing Hand - Income Tax",
		"Dealing Hand - Claims & Reimbursement",
		"Dealing Hand - Tour TA DA",
	}
	is_pure_dh = bool(roles & dh_roles) and not bool(
		roles & {"Administrator", "System Manager", "Govt HR Admin", "Drawing and Disbursing Officer", "Govt Employee", "Employee Master"}
	)
	is_non_employee = is_pure_dh or (
		(not emp_id) and bool(roles & (dh_roles | {"Govt HR Admin", "Drawing and Disbursing Officer", "Dealing Assistant", "Pay and Accounts Officer"}))
	)
	can_approve_anything = bool(has_full_access or is_approver or is_leave_dh or is_claims_dh or is_tour_dh or is_payroll_dh)
	if not can_approve_anything and emp_id:
		if frappe.db.exists("Govt Employee", {"reports_to": emp_id}) or frappe.db.exists("Govt Employee", {"tour_controlling_officer": emp_id}):
			can_approve_anything = True

	pending_approvals = []
	my_applications = []
	recent_completed = []
	counts = {"total": 0, "leave": 0, "cea": 0, "tour": 0, "paybill": 0}

	# -------------------------------------------------------------
	# 1. CCS Leave Applications Pending Approval & Recent Completed
	# -------------------------------------------------------------
	try:
		leave_rows = frappe.get_all(
			"CCS Leave Application",
			fields=[
				"name", "employee", "employee_name", "designation", "leave_type",
				"from_date", "to_date", "total_days", "reason_for_leave",
				"workflow_state", "status", "reports_to", "dealing_hand", "leave_admin",
				"leave_approver", "owner", "creation", "modified",
				"recommended_by", "recommended_on", "verified_by", "verified_on",
				"approved_by", "approved_on"
			],
			order_by="modified desc",
			limit_page_length=60,
			ignore_permissions=True
		)
		for row in leave_rows:
			state = row.workflow_state or row.status or "Applied"
			is_own = (row.owner == user) or (emp_id and row.employee == emp_id)
			applied_on = _fmt_dt(row.creation)
			details_title = f"{row.leave_type} • {_fmt_days(row.total_days or 1)}"
			details_dates = f"{_fmt_d(row.from_date)} → {_fmt_d(row.to_date)}"
			timeline = _build_leave_timeline(row)

			if state in ("Sanctioned", "Sanctioned by Competent Authority", "Rejected", "Cancelled"):
				in_chain = (
					is_own
					or is_admin
					or (emp_id and row.reports_to == emp_id)
					or (getattr(row, "dealing_hand", None) == user)
					or (not getattr(row, "dealing_hand", None) and is_leave_dh)
					or (getattr(row, "leave_admin", None) == user)
					or (not getattr(row, "leave_admin", None) and is_govt_admin)
				)
				if in_chain:
					recent_completed.append({
						"doctype": "CCS Leave Application",
						"route": f"/desk/ccs-leave-application/{row.name}",
						"name": row.name,
						"module_label": "CCS Leave",
						"applicant_name": row.employee_name or row.employee,
						"applicant_id": row.employee,
						"designation": row.designation or "",
						"applied_on": applied_on,
						"details_title": details_title,
						"details_dates": details_dates,
						"summary": f"{details_title} ({details_dates})",
						"reason": row.reason_for_leave or "—",
						"stage": "Sanctioned" if "Sanction" in state else state,
						"timeline": timeline,
						"_sort": str(row.modified or row.creation or ""),
					})
				continue

			# Track user's own pending applications
			if is_own:
				if state in ("Applied", "Scrutinized"):
					pending_with_name = frappe.db.get_value("Govt Employee", row.reports_to, "employee_name") if row.reports_to else "Reporting Officer"
				elif state in ("Recommended", "Recommended by RO"):
					pending_with_name = (
						frappe.db.get_value("User", row.dealing_hand, "full_name")
						if getattr(row, "dealing_hand", None)
						else "Dealing Hand (Leave Management)"
					)
				elif state == "Verified by Dealing Hand":
					pending_with_name = (
						frappe.db.get_value("User", row.leave_admin, "full_name")
						if getattr(row, "leave_admin", None)
						else "Admin"
					)
				elif state == "Returned to Employee":
					pending_with_name = "Returned to You (Edit & Re-submit)"
				else:
					pending_with_name = "Approving Authority"
				my_applications.append({
					"doctype": "CCS Leave Application",
					"route": f"/desk/ccs-leave-application/{row.name}",
					"name": row.name,
					"module_label": "CCS Leave",
					"applied_on": applied_on,
					"details_title": details_title,
					"details_dates": details_dates,
					"summary": f"{details_title} ({details_dates})",
					"reason": row.reason_for_leave or "—",
					"stage": state,
					"timeline": timeline,
					"pending_with": pending_with_name
				})
				continue  # Zero self-approval: never show own application in pending_approvals

			needs_my_action = False
			action_needed = ""

			if state in ("Applied", "Scrutinized"):
				if is_admin or (emp_id and row.reports_to == emp_id):
					needs_my_action = True
					action_needed = "Pending RO Recommendation"
			elif state in ("Recommended", "Recommended by RO"):
				dh_assigned = getattr(row, "dealing_hand", None)
				if is_admin or (dh_assigned and dh_assigned == user) or (not dh_assigned and is_leave_dh):
					needs_my_action = True
					action_needed = "Pending Dealing Hand Verification"
			elif state == "Verified by Dealing Hand":
				adm_assigned = getattr(row, "leave_admin", None)
				if is_admin or (adm_assigned and adm_assigned == user) or (not adm_assigned and is_govt_admin):
					needs_my_action = True
					action_needed = "Pending Admin Approval"

			if needs_my_action:
				pending_approvals.append({
					"doctype": "CCS Leave Application",
					"route": f"/desk/ccs-leave-application/{row.name}",
					"name": row.name,
					"module_label": "CCS Leave",
					"applicant_id": row.employee,
					"applicant_name": row.employee_name or row.employee,
					"designation": row.designation or "",
					"applied_on": applied_on,
					"details_title": details_title,
					"details_dates": details_dates,
					"summary": f"{details_title} ({details_dates})",
					"reason": row.reason_for_leave or "No reason specified",
					"stage": state,
					"timeline": timeline,
					"action_needed": action_needed
				})
				counts["leave"] += 1
	except Exception as e:
		frappe.log_error(f"Pending Leave Dashboard Error: {e}")

	# -------------------------------------------------------------
	# 2. CEA Claims Pending Approval
	# -------------------------------------------------------------
	try:
		if frappe.db.exists("DocType", "CEA Claim"):
			cea_rows = frappe.get_all(
				"CEA Claim",
				filters={"docstatus": 0},
				fields=[
					"name", "employee", "employee_name", "designation", "academic_year",
					"no_of_children", "total_amount_claimed", "verification_remarks",
					"workflow_state", "status", "owner"
				],
				order_by="modified desc",
				ignore_permissions=True
			)
			for row in cea_rows:
				state = row.workflow_state or row.status or "Claim Drafted"
				if state in ("Sanctioned for Payment", "Sanctioned & Passed", "Rejected"):
					continue
				is_own = (row.owner == user) or (emp_id and row.employee == emp_id)
				if is_own:
					my_applications.append({
						"doctype": "CEA Claim",
						"route": f"/desk/cea-claim/{row.name}",
						"name": row.name,
						"module_label": "CEA Claim",
						"summary": f"AY {row.academic_year or ''} | ₹{int(flt(row.total_amount_claimed)):,}",
						"reason": row.verification_remarks or f"Children Education Allowance ({row.no_of_children or 1} child)",
						"stage": state,
						"pending_with": "Draft (Not Submitted)" if state in ("Claim Drafted", "Returned for Rectification") else ("Dealing Assistant" if state == "Under Verification" else "DDO")
					})
					continue

				# Never show unsubmitted drafts to Dealing Assistant or DDO
				if state in ("Claim Drafted", "Returned for Rectification", "Draft"):
					continue

				needs_my_action = False
				action_needed = ""
				if state == "Under Verification" and (is_admin or is_claims_dh):
					needs_my_action = True
					action_needed = "Pending Office Scrutiny"
				elif state == "Scrutinized by Office" and (is_admin or is_ddo):
					needs_my_action = True
					action_needed = "Pending DDO Sanction"

				if needs_my_action:
					pending_approvals.append({
						"doctype": "CEA Claim",
						"route": f"/desk/cea-claim/{row.name}",
						"name": row.name,
						"module_label": "CEA Claim",
						"applicant_id": row.employee,
						"applicant_name": row.employee_name or row.employee,
						"designation": row.designation or "",
						"summary": f"AY {row.academic_year or ''} | ₹{int(flt(row.total_amount_claimed)):,}",
						"reason": row.verification_remarks or f"Children Education Allowance ({row.no_of_children or 1} child)",
						"stage": state,
						"action_needed": action_needed
					})
					counts["cea"] += 1
	except Exception as e:
		frappe.log_error(f"Pending CEA Dashboard Error: {e}")

	# -------------------------------------------------------------
	# 3. Tour Movement Orders & TA/DA Claims Pending Approval
	# -------------------------------------------------------------
	try:
		if frappe.db.exists("DocType", "Tour Movement Order"):
			tmo_rows = frappe.get_all(
				"Tour Movement Order",
				filters={"docstatus": 0},
				fields=[
					"name", "employee", "employee_name", "designation", "station_from",
					"station_to", "departure_date", "return_date", "purpose_of_duty",
					"reports_to", "leave_approver", "workflow_state", "status", "owner"
				],
				order_by="modified desc",
				ignore_permissions=True
			)
			for row in tmo_rows:
				state = row.workflow_state or row.status or "Draft"
				if state in ("Sanctioned", "Approved", "Rejected"):
					continue
				is_own = (row.owner == user) or (emp_id and row.employee == emp_id)
				if is_own:
					pending_with = (
						"Draft (Not Submitted)"
						if state in ("Draft", "Returned to Employee")
						else ("Reporting Officer" if state == "Applied" else "Controlling Officer")
					)
					my_applications.append({
						"doctype": "Tour Movement Order",
						"route": f"/desk/tour-movement-order/{row.name}",
						"name": row.name,
						"module_label": "Tour Order",
						"summary": f"{row.station_from or ''} → {row.station_to or ''} ({row.departure_date or ''})",
						"reason": row.purpose_of_duty or "Official Tour",
						"stage": state,
						"pending_with": pending_with
					})
					continue

				if state in ("Draft", "Returned to Employee"):
					continue

				ro_id = row.reports_to
				sa_id = row.leave_approver
				if not ro_id or not sa_id:
					emp_meta = frappe.db.get_value("Govt Employee", row.employee, ["reports_to", "leave_approver"], as_dict=True)
					if emp_meta:
						ro_id = ro_id or emp_meta.reports_to
						sa_id = sa_id or emp_meta.leave_approver

				needs_my_action = False
				action_needed = ""
				if state == "Applied" and (is_admin or (emp_id and ro_id == emp_id)):
					needs_my_action = True
					action_needed = "Pending RO Recommendation"
				elif state == "Recommended" and (is_admin or (emp_id and sa_id == emp_id)):
					needs_my_action = True
					action_needed = "Pending Controlling Officer Approval"

				if needs_my_action:
					pending_approvals.append({
						"doctype": "Tour Movement Order",
						"route": f"/desk/tour-movement-order/{row.name}",
						"name": row.name,
						"module_label": "Tour Order",
						"applicant_id": row.employee,
						"applicant_name": row.employee_name or row.employee,
						"designation": row.designation or "",
						"summary": f"{row.station_from or ''} → {row.station_to or ''} ({row.departure_date or ''})",
						"reason": row.purpose_of_duty or "Official Duty Tour",
						"stage": state,
						"action_needed": action_needed
					})
					counts["tour"] += 1

		if frappe.db.exists("DocType", "TADA Final Claim"):
			tada_rows = frappe.get_all(
				"TADA Final Claim",
				filters={"docstatus": 0},
				fields=[
					"name", "employee", "employee_name", "designation", "station_from",
					"station_to", "dep_date", "return_date", "total_amount_claimed",
					"workflow_state", "status", "owner"
				],
				order_by="modified desc",
				ignore_permissions=True
			)
			for row in tada_rows:
				state = row.workflow_state or row.status or "Claim Drafted"
				if state in ("Sanctioned for Payment", "Sanctioned & Passed", "Rejected"):
					continue
				is_own = (row.owner == user) or (emp_id and row.employee == emp_id)
				if is_own:
					pending_with = (
						"Draft (Not Submitted)"
						if state in ("Claim Drafted", "Returned for Rectification")
						else ("Dealing Assistant" if state == "Under Verification" else ("Controlling Officer" if state == "Scrutinized by Office" else "DDO"))
					)
					my_applications.append({
						"doctype": "TADA Final Claim",
						"route": f"/desk/tada-final-claim/{row.name}",
						"name": row.name,
						"module_label": "TA/DA Claim",
						"summary": f"{row.station_from or ''} → {row.station_to or ''} | ₹{int(flt(row.total_amount_claimed)):,}",
						"reason": f"Official Tour Reimbursement ({row.dep_date or ''} to {row.return_date or ''})",
						"stage": state,
						"pending_with": pending_with
					})
					continue

				if state in ("Claim Drafted", "Returned for Rectification", "Draft"):
					continue

				needs_my_action = False
				action_needed = ""
				if state == "Under Verification" and (is_admin or is_tour_dh):
					needs_my_action = True
					action_needed = "Pending DA Audit"
				elif state == "Scrutinized by Office" and (is_admin or is_co):
					needs_my_action = True
					action_needed = "Pending CO Countersign"
				elif state == "Countersigned by Controlling Officer" and (is_admin or is_ddo):
					needs_my_action = True
					action_needed = "Pending DDO Sanction"

				if needs_my_action:
					pending_approvals.append({
						"doctype": "TADA Final Claim",
						"route": f"/desk/tada-final-claim/{row.name}",
						"name": row.name,
						"module_label": "TA/DA Claim",
						"applicant_id": row.employee,
						"applicant_name": row.employee_name or row.employee,
						"designation": row.designation or "",
						"summary": f"{row.station_from or ''} → {row.station_to or ''} | ₹{int(flt(row.total_amount_claimed)):,}",
						"reason": f"Official Tour TA/DA ({row.dep_date or ''} to {row.return_date or ''})",
						"stage": state,
						"action_needed": action_needed
					})
					counts["tour"] += 1
	except Exception as e:
		frappe.log_error(f"Pending Tour Dashboard Error: {e}")

	# -------------------------------------------------------------
	# 3B. CGHS Medical Claims (Form MRC-S) Pending Approval
	# -------------------------------------------------------------
	try:
		if frappe.db.exists("DocType", "CGHS Medical Claim"):
			cghs_rows = frappe.get_all(
				"CGHS Medical Claim",
				filters={"docstatus": 0},
				fields=[
					"name", "employee", "employee_name", "designation", "patient_name",
					"hospital_name", "total_amount_claimed", "workflow_state", "status", "owner"
				],
				order_by="modified desc",
				ignore_permissions=True
			)
			for row in cghs_rows:
				state = row.workflow_state or row.status or "Claim Drafted"
				if state in ("Sanctioned for Payment", "Sanctioned & Passed", "Rejected"):
					continue
				is_own = (row.owner == user) or (emp_id and row.employee == emp_id)
				if is_own:
					my_applications.append({
						"doctype": "CGHS Medical Claim",
						"route": f"/desk/cghs-medical-claim/{row.name}",
						"name": row.name,
						"module_label": "CGHS Medical Claim",
						"summary": f"{row.hospital_name or 'CGHS Treatment'} | ₹{int(flt(row.total_amount_claimed)):,}",
						"reason": f"Medical Reimbursement ({row.patient_name or row.employee_name or ''})",
						"stage": state,
						"pending_with": "Draft (Not Submitted)" if state in ("Claim Drafted", "Returned for Rectification", "Draft") else ("Dealing Assistant" if state == "Under Verification" else "DDO")
					})
					continue

				if state in ("Claim Drafted", "Returned for Rectification", "Draft"):
					continue

				needs_my_action = False
				action_needed = ""
				if state == "Under Verification" and (is_admin or is_claims_dh):
					needs_my_action = True
					action_needed = "Pending CGHS Scrutiny"
				elif state == "Scrutinized by Office" and (is_admin or is_ddo):
					needs_my_action = True
					action_needed = "Pending DDO Sanction"

				if needs_my_action:
					pending_approvals.append({
						"doctype": "CGHS Medical Claim",
						"route": f"/desk/cghs-medical-claim/{row.name}",
						"name": row.name,
						"module_label": "CGHS Medical Claim",
						"applicant_id": row.employee,
						"applicant_name": row.employee_name or row.employee,
						"designation": row.designation or "",
						"summary": f"{row.hospital_name or 'CGHS Treatment'} | ₹{int(flt(row.total_amount_claimed)):,}",
						"reason": f"Form MRC-S ({row.patient_name or row.employee_name or ''})",
						"stage": state,
						"action_needed": action_needed
					})
					counts["cea"] = counts.get("cea", 0) + 1
	except Exception as e:
		frappe.log_error(f"Pending CGHS Dashboard Error: {e}")

	# -------------------------------------------------------------
	# 4. Govt Pay Bills Pending Verification / Sanction
	# -------------------------------------------------------------
	try:
		if (is_admin or is_so or is_ddo or is_payroll_dh) and frappe.db.exists("DocType", "Govt Pay Bill"):
			pb_rows = frappe.get_all(
				"Govt Pay Bill",
				filters={"docstatus": 0},
				fields=["name", "bill_type", "office_unit", "month", "year", "workflow_state"],
				order_by="modified desc",
				ignore_permissions=True
			)
			for row in pb_rows:
				state = row.workflow_state or "Draft"
				if state == "Sanctioned & Passed":
					continue
				needs_my_action = False
				action_needed = ""
				if state in ("Draft", "Returned to Maker") and (is_admin or is_payroll_dh):
					needs_my_action = True
					action_needed = "Pending Submission"
				elif state == "Under Verification" and (is_admin or is_so):
					needs_my_action = True
					action_needed = "Pending SO Verification"
				elif state == "Recommended for Sanction" and (is_admin or is_ddo):
					needs_my_action = True
					action_needed = "Pending DDO Sanction"

				if needs_my_action:
					pending_approvals.append({
						"doctype": "Govt Pay Bill",
						"route": f"/desk/govt-pay-bill/{row.name}",
						"name": row.name,
						"module_label": "Pay Bill",
						"applicant_id": row.office_unit or "HQ ATVP",
						"applicant_name": row.office_unit or "HQ ATVP",
						"designation": row.bill_type or "Monthly Pay Bill",
						"summary": f"{row.month or ''} {row.year or ''}",
						"reason": f"{row.bill_type or 'Monthly Pay Bill'} for {row.month or ''} {row.year or ''}",
						"stage": state,
						"action_needed": action_needed
					})
					counts["paybill"] += 1
	except Exception as e:
		frappe.log_error(f"Pending PayBill Dashboard Error: {e}")

	recent_completed.sort(key=lambda x: x.get("_sort", ""), reverse=True)
	recent_completed = recent_completed[:10]
	if is_non_employee:
		my_applications = []
	counts["total"] = len(pending_approvals)
	return {
		"is_approver": can_approve_anything,
		"is_pure_dealing_hand": is_pure_dh,
		"is_non_employee": is_non_employee,
		"dh_roles": sorted(roles & dh_roles),
		"user_emp": emp_id,
		"counts": counts,
		"pending_approvals": pending_approvals,
		"my_applications": my_applications,
		"recent_completed": recent_completed,
	}

def get_default_cards():
	return [
		{"id": "el", "title": "Earned Leave (EL)", "value": "300", "sub_text": "Available | Max 300d", "color": "#e11d48", "icon_type": "calendar", "leave_type": "Earned Leave"},
		{"id": "cl", "title": "Casual Leave (CL)", "value": "8", "sub_text": "Available | Quota 8d", "color": "#0284c7", "icon_type": "clock", "leave_type": "Casual Leave"},
		{"id": "hpl", "title": "Half Pay Leave (HPL)", "value": "300", "sub_text": "Available | Advance 10d", "color": "#ea580c", "icon_type": "book", "leave_type": "Half Pay Leave"},
		{"id": "commuted", "title": "Commuted Leave", "value": "150", "sub_text": "Medical (2x HPL)", "color": "#16a34a", "icon_type": "medical_cross", "leave_type": "Commuted Leave"},
		{"id": "ccl", "title": "Child Care Leave (CCL)", "value": "730", "sub_text": "Lifetime: 730 Days", "color": "#dc2626", "icon_type": "family", "leave_type": "Child Care Leave"},
		{"id": "rh", "title": "Restricted Holiday (RH)", "value": "2", "sub_text": "Available | Quota 2d", "color": "#9333ea", "icon_type": "star", "leave_type": "Restricted Holiday"},
		{"id": "pat", "title": "Paternity Leave", "value": "15", "sub_text": "Entitlement | Taken: 0d", "color": "#4f46e5", "icon_type": "family", "leave_type": "Paternity Leave"},
		{"id": "cea", "title": "Child Education (CEA)", "value": "₹0", "sub_text": "Sanctioned / Claimed", "color": "#0d9488", "icon_type": "academic", "doctype": "CEA Claim"},
		{"id": "cghs", "title": "Medical Claim (MRC-S)", "value": "₹0", "sub_text": "Sanctioned / Claimed", "color": "#0284c7", "icon_type": "hospital", "doctype": "CGHS Medical Claim"}
	]
