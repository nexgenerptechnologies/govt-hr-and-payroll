# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import frappe


FULL_ACCESS_ROLES = {
	"Administrator",
	"System Manager",
	"Govt HR Admin",
	"Drawing and Disbursing Officer",
	"Dealing Assistant",
	"Pay and Accounts Officer",
}

APPROVER_ROLES = {
	"Reporting Officer",
	"Section Officer",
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
	if roles & {"Administrator", "System Manager"}:
		return ""

	escaped_user = frappe.db.escape(user)
	conditions = [f"`tabCCS Leave Application`.`owner` = {escaped_user}"]
	if emp_id:
		escaped_emp = frappe.db.escape(emp_id)
		conditions.append(f"`tabCCS Leave Application`.`employee` = {escaped_emp}")
		conditions.append(f"`tabCCS Leave Application`.`reports_to` = {escaped_emp}")
		conditions.append(f"`tabCCS Leave Application`.`leave_approver` = {escaped_emp}")

	return "(" + " OR ".join(conditions) + ")"


def has_leave_application_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager"}:
		return True

	if doc.owner == user or (emp_id and doc.employee == emp_id):
		return True

	if emp_id and (doc.reports_to == emp_id or doc.leave_approver == emp_id):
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


def _claim_query_condition(
	doctype,
	user,
	draft_states=("Claim Drafted", "Returned for Rectification", "Draft", ""),
	reviewer_roles=None,
):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin"}:
		return ""

	escaped_user = frappe.db.escape(user)
	own_cond = f"(`tab{doctype}`.`owner` = {escaped_user}"
	if emp_id:
		own_cond += f" OR `tab{doctype}`.`employee` = {frappe.db.escape(emp_id)}"
	own_cond += ")"

	allowed = reviewer_roles or {"Dealing Assistant", "Drawing and Disbursing Officer"}
	if roles & allowed:
		states_sql = ", ".join(frappe.db.escape(s) for s in draft_states)
		return f"({own_cond} OR COALESCE(`tab{doctype}`.`workflow_state`, '') NOT IN ({states_sql}))"

	return own_cond


def _has_claim_permission(
	doc,
	user,
	draft_states=("Claim Drafted", "Returned for Rectification", "Draft", ""),
	reviewer_roles=None,
):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin"}:
		return True

	if doc.owner == user or (emp_id and getattr(doc, "employee", None) == emp_id):
		return True

	allowed = reviewer_roles or {"Dealing Assistant", "Drawing and Disbursing Officer"}
	if (roles & allowed) and getattr(doc, "workflow_state", "") not in draft_states:
		return True

	return False


def get_cea_claim_permission_query_conditions(user=None):
	return _claim_query_condition("CEA Claim", user, ("Claim Drafted", "Returned for Rectification", ""))


def has_cea_claim_permission(doc, ptype="read", user=None):
	return _has_claim_permission(doc, user, ("Claim Drafted", "Returned for Rectification", ""))


def get_tour_order_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin"}:
		return ""

	escaped_user = frappe.db.escape(user)
	own_cond = f"(`tabTour Movement Order`.`owner` = {escaped_user}"
	if emp_id:
		own_cond += f" OR `tabTour Movement Order`.`employee` = {frappe.db.escape(emp_id)}"
	own_cond += ")"

	if emp_id and (is_approver or bool(roles & {"Section Officer"})):
		escaped_emp = frappe.db.escape(emp_id)
		approver_cond = (
			f"((`tabTour Movement Order`.`reports_to` = {escaped_emp} "
			f"OR `tabTour Movement Order`.`leave_approver` = {escaped_emp}) "
			f"AND COALESCE(`tabTour Movement Order`.`workflow_state`, '') NOT IN ('Draft', 'Returned to Employee', ''))"
		)
		return f"({own_cond} OR {approver_cond})"

	return own_cond


def has_tour_order_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin"}:
		return True

	if doc.owner == user or (emp_id and getattr(doc, "employee", None) == emp_id):
		return True

	state = getattr(doc, "workflow_state", "") or ""
	if state in ("Draft", "Returned to Employee", ""):
		return False

	if emp_id and (
		getattr(doc, "reports_to", None) == emp_id
		or getattr(doc, "leave_approver", None) == emp_id
	):
		return True

	return False


def get_tada_claim_permission_query_conditions(user=None):
	return _claim_query_condition(
		"TADA Final Claim",
		user,
		reviewer_roles={"Dealing Assistant", "Controlling Officer", "Drawing and Disbursing Officer"},
	)


def has_tada_claim_permission(doc, ptype="read", user=None):
	return _has_claim_permission(
		doc,
		user,
		reviewer_roles={"Dealing Assistant", "Controlling Officer", "Drawing and Disbursing Officer"},
	)


def get_cghs_claim_permission_query_conditions(user=None):
	return _claim_query_condition("CGHS Medical Claim", user)


def has_cghs_claim_permission(doc, ptype="read", user=None):
	return _has_claim_permission(doc, user)


def get_leave_ledger_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access:
		return ""

	if not emp_id:
		return "1=0"

	escaped_emp = frappe.db.escape(emp_id)
	if is_approver:
		return (
			f"(`tabCCS Leave Ledger Entry`.`employee` = {escaped_emp} "
			f"OR `tabCCS Leave Ledger Entry`.`employee` IN ("
			f"SELECT `name` FROM `tabGovt Employee` "
			f"WHERE `reports_to` = {escaped_emp} OR `leave_approver` = {escaped_emp}))"
		)

	return f"`tabCCS Leave Ledger Entry`.`employee` = {escaped_emp}"


def has_leave_ledger_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access:
		return True

	if not emp_id:
		return False

	doc_emp = getattr(doc, "employee", None)
	if doc_emp == emp_id:
		return True

	if is_approver and doc_emp:
		emp_meta = frappe.db.get_value("Govt Employee", doc_emp, ["reports_to", "leave_approver"], as_dict=True)
		if emp_meta and (emp_meta.reports_to == emp_id or emp_meta.leave_approver == emp_id):
			return True

	return False


def get_do_part_two_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin", "Dealing Assistant", "Drawing and Disbursing Officer"}:
		return ""

	if emp_id:
		return f"(`tabDO Part Two Order`.`docstatus` = 1 AND `tabDO Part Two Order`.`employee` = {frappe.db.escape(emp_id)})"
	return "1=0"


def has_do_part_two_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin", "Dealing Assistant", "Drawing and Disbursing Officer"}:
		return True

	if getattr(doc, "docstatus", 0) == 1 and emp_id and getattr(doc, "employee", None) == emp_id:
		return True

	return False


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
