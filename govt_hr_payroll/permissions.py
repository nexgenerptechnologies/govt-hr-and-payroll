# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import frappe


FULL_ACCESS_ROLES = {
	"Administrator",
	"System Manager",
	"Govt HR Admin",
	"Drawing and Disbursing Officer",
	"Dealing Assistant",
	"Section Officer",
	"Pay and Accounts Officer",
}

APPROVER_ROLES = {
	"Reporting Officer",
	"Competent Authority",
	"Controlling Officer",
}


def _get_user_context(user=None):
	if not user:
		user = frappe.session.user
	if user == "Administrator":
		return user, {"Administrator"}, None, True, True

	roles = set(frappe.get_roles(user))
	has_full_access = bool(roles & FULL_ACCESS_ROLES)
	is_approver = bool(roles & APPROVER_ROLES)
	emp_id = frappe.db.get_value("Govt Employee", {"user_id": user}, "name")
	return user, roles, emp_id, has_full_access, is_approver


# ---------------------------------------------------------------------------
# 1. Govt Employee Master (controls Employee ID Link Dropdown & List View)
# ---------------------------------------------------------------------------

def get_govt_employee_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access:
		return ""

	escaped_user = frappe.db.escape(user)
	if is_approver and emp_id:
		escaped_emp = frappe.db.escape(emp_id)
		return (
			f"(`tabGovt Employee`.`user_id` = {escaped_user} "
			f"OR `tabGovt Employee`.`reports_to` = {escaped_emp} "
			f"OR `tabGovt Employee`.`leave_approver` = {escaped_emp})"
		)

	return f"`tabGovt Employee`.`user_id` = {escaped_user}"


def has_govt_employee_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access:
		return True

	if doc.user_id == user:
		return True

	if is_approver and emp_id and ptype in ("read", "select"):
		if doc.reports_to == emp_id or doc.leave_approver == emp_id:
			return True

	return False


# ---------------------------------------------------------------------------
# 2. CCS Leave Application
# ---------------------------------------------------------------------------

def get_leave_application_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access:
		return ""

	escaped_user = frappe.db.escape(user)
	conditions = [f"`tabCCS Leave Application`.`owner` = {escaped_user}"]
	if emp_id:
		escaped_emp = frappe.db.escape(emp_id)
		conditions.append(f"`tabCCS Leave Application`.`employee` = {escaped_emp}")
		if is_approver:
			conditions.append(f"`tabCCS Leave Application`.`reports_to` = {escaped_emp}")
			conditions.append(f"`tabCCS Leave Application`.`leave_approver` = {escaped_emp}")

	return "(" + " OR ".join(conditions) + ")"


def has_leave_application_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access:
		return True

	if doc.owner == user or (emp_id and doc.employee == emp_id):
		return True

	if is_approver and emp_id:
		if doc.reports_to == emp_id or doc.leave_approver == emp_id:
			return True

	return False


# ---------------------------------------------------------------------------
# 3. Generic Employee-Owned Claims & Tour Applications
# ---------------------------------------------------------------------------

def _employee_doc_query_condition(doctype, user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access or is_approver:
		return ""

	table = f"`tab{doctype}`"
	escaped_user = frappe.db.escape(user)
	if emp_id:
		escaped_emp = frappe.db.escape(emp_id)
		return f"({table}.`owner` = {escaped_user} OR {table}.`employee` = {escaped_emp})"
	return f"{table}.`owner` = {escaped_user}"


def _has_employee_doc_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access or is_approver:
		return True

	if doc.owner == user or (emp_id and getattr(doc, "employee", None) == emp_id):
		return True

	return False


def get_cea_claim_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin"}:
		return ""

	escaped_user = frappe.db.escape(user)
	own_cond = f"(`tabCEA Claim`.`owner` = {escaped_user}"
	if emp_id:
		own_cond += f" OR `tabCEA Claim`.`employee` = {frappe.db.escape(emp_id)}"
	own_cond += ")"

	if has_full_access or is_approver:
		return f"({own_cond} OR COALESCE(`tabCEA Claim`.`workflow_state`, '') NOT IN ('Claim Drafted', 'Returned for Rectification', ''))"

	return own_cond


def has_cea_claim_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin"}:
		return True

	if doc.owner == user or (emp_id and getattr(doc, "employee", None) == emp_id):
		return True

	if (has_full_access or is_approver) and getattr(doc, "workflow_state", "") not in ("Claim Drafted", "Returned for Rectification", ""):
		return True

	return False


def get_tour_order_permission_query_conditions(user=None):
	return _employee_doc_query_condition("Tour Movement Order", user)


def has_tour_order_permission(doc, ptype="read", user=None):
	return _has_employee_doc_permission(doc, ptype, user)


def get_tada_claim_permission_query_conditions(user=None):
	return _employee_doc_query_condition("TADA Final Claim", user)


def has_tada_claim_permission(doc, ptype="read", user=None):
	return _has_employee_doc_permission(doc, ptype, user)


def get_cghs_claim_permission_query_conditions(user=None):
	return _employee_doc_query_condition("CGHS Medical Claim", user)


def has_cghs_claim_permission(doc, ptype="read", user=None):
	return _has_employee_doc_permission(doc, ptype, user)


# ---------------------------------------------------------------------------
# 4. Frappe User DocType (prevent non-admin employees from listing all users)
# ---------------------------------------------------------------------------

def get_user_permission_query_conditions(user=None):
	if not user:
		user = frappe.session.user
	if user == "Administrator":
		return ""

	roles = set(frappe.get_roles(user))
	if roles & {"System Manager", "Govt HR Admin"}:
		return ""

	escaped_user = frappe.db.escape(user)
	return f"`tabUser`.`name` = {escaped_user}"


def has_user_permission(doc, ptype="read", user=None):
	if not user:
		user = frappe.session.user
	if user == "Administrator":
		return True

	roles = set(frappe.get_roles(user))
	if roles & {"System Manager", "Govt HR Admin"}:
		return True

	return doc.name == user
