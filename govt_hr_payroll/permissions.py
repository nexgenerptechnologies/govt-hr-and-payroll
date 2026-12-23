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
	dh_roles = {
		"Dealing Hand - Leave Management",
		"Dealing Hand - Payroll",
		"Dealing Hand - Income Tax",
		"Dealing Hand - Claims & Reimbursement",
		"Dealing Hand - Tour TA DA",
	}
	if has_full_access or (roles & dh_roles):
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

	dh_roles = {
		"Dealing Hand - Leave Management",
		"Dealing Hand - Payroll",
		"Dealing Hand - Income Tax",
		"Dealing Hand - Claims & Reimbursement",
		"Dealing Hand - Tour TA DA",
	}
	if (roles & dh_roles) and ptype in ("read", "select"):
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
	if user == "Administrator" or "System Manager" in roles:
		return ""

	escaped_user = frappe.db.escape(user)
	conditions = [f"`tabCCS Leave Application`.`owner` = {escaped_user}"]
	if emp_id:
		escaped_emp = frappe.db.escape(emp_id)
		conditions.append(f"`tabCCS Leave Application`.`employee` = {escaped_emp}")
		conditions.append(f"`tabCCS Leave Application`.`reports_to` = {escaped_emp}")

	if roles & {"Dealing Hand - Leave Management", "Dealing Assistant"}:
		dh_cond = f"(COALESCE(`tabCCS Leave Application`.`dealing_hand`, '') = '' OR `tabCCS Leave Application`.`dealing_hand` = {escaped_user})"
		conditions.append(
			f"({dh_cond} AND COALESCE(`tabCCS Leave Application`.`workflow_state`, '') IN "
			f"('Recommended', 'Recommended by RO', 'Verified by Dealing Hand', 'Sanctioned', 'Sanctioned by Competent Authority', 'Rejected'))"
		)
	if "Govt HR Admin" in roles:
		adm_cond = f"(COALESCE(`tabCCS Leave Application`.`leave_admin`, '') = '' OR `tabCCS Leave Application`.`leave_admin` = {escaped_user})"
		conditions.append(
			f"({adm_cond} AND COALESCE(`tabCCS Leave Application`.`workflow_state`, '') IN "
			f"('Verified by Dealing Hand', 'Sanctioned', 'Sanctioned by Competent Authority', 'Rejected', 'Returned to Employee'))"
		)

	return "(" + " OR ".join(conditions) + ")"


def has_leave_application_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if user == "Administrator" or "System Manager" in roles:
		return True

	if doc.owner == user or (emp_id and doc.employee == emp_id):
		return True

	state = getattr(doc, "workflow_state", "") or ""
	if emp_id and doc.reports_to == emp_id:
		return True

	if (roles & {"Dealing Hand - Leave Management", "Dealing Assistant"}) and state in (
		"Recommended",
		"Recommended by RO",
		"Verified by Dealing Hand",
		"Sanctioned",
		"Sanctioned by Competent Authority",
		"Rejected",
	):
		dh = getattr(doc, "dealing_hand", None)
		if not dh or dh == user:
			return True

	if "Govt HR Admin" in roles and state in (
		"Verified by Dealing Hand",
		"Sanctioned",
		"Sanctioned by Competent Authority",
		"Rejected",
		"Returned to Employee",
	):
		adm = getattr(doc, "leave_admin", None)
		if not adm or adm == user:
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


def _stage_claim_query_condition(doctype, user, role_state_map):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if user == "Administrator" or "System Manager" in roles:
		return ""

	escaped_user = frappe.db.escape(user)
	conditions = [f"`tab{doctype}`.`owner` = {escaped_user}"]
	if emp_id:
		escaped_emp = frappe.db.escape(emp_id)
		conditions.append(f"`tab{doctype}`.`employee` = {escaped_emp}")

	for role, cfg in role_state_map.items():
		if role in roles:
			allowed_states = cfg["states"]
			field = cfg.get("field")
			match_type = cfg.get("match", "user")
			states_sql = ", ".join(frappe.db.escape(s) for s in allowed_states)
			cond = f"COALESCE(`tab{doctype}`.`workflow_state`, '') IN ({states_sql})"
			if field:
				if match_type == "user":
					cond = f"({cond} AND (COALESCE(`tab{doctype}`.`{field}`, '') = '' OR `tab{doctype}`.`{field}` = {escaped_user}))"
				elif emp_id:
					cond = f"({cond} AND (COALESCE(`tab{doctype}`.`{field}`, '') = '' OR `tab{doctype}`.`{field}` = {frappe.db.escape(emp_id)}))"
			conditions.append(cond)

	return "(" + " OR ".join(conditions) + ")"


def _has_stage_claim_permission(doc, user, role_state_map):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if user == "Administrator" or "System Manager" in roles:
		return True

	if doc.owner == user or (emp_id and getattr(doc, "employee", None) == emp_id):
		return True

	state = getattr(doc, "workflow_state", "") or ""
	for role, cfg in role_state_map.items():
		if role in roles and state in cfg["states"]:
			field = cfg.get("field")
			match_type = cfg.get("match", "user")
			assigned = getattr(doc, field, None) if field else None
			if not assigned:
				return True
			if match_type == "user" and assigned == user:
				return True
			if match_type == "emp" and emp_id and assigned == emp_id:
				return True

	return False


_DA_DDO_CLAIM_STAGE_MAP = {
	"Dealing Assistant": {"states": ("Under Verification", "Scrutinized by Office", "Sanctioned for Payment", "Rejected"), "field": "dealing_hand", "match": "user"},
	"Dealing Hand - Claims & Reimbursement": {"states": ("Under Verification", "Scrutinized by Office", "Sanctioned for Payment", "Rejected"), "field": "dealing_hand", "match": "user"},
	"Drawing and Disbursing Officer": {"states": ("Scrutinized by Office", "Sanctioned for Payment", "Rejected"), "field": "sanctioning_authority", "match": "user"},
}

_TADA_STAGE_MAP = {
	"Dealing Assistant": {"states": ("Under Verification", "Scrutinized by Office", "Countersigned by Controlling Officer", "Sanctioned for Payment", "Rejected"), "field": "dealing_hand", "match": "user"},
	"Dealing Hand - Tour TA DA": {"states": ("Under Verification", "Scrutinized by Office", "Countersigned by Controlling Officer", "Sanctioned for Payment", "Rejected"), "field": "dealing_hand", "match": "user"},
	"Controlling Officer": {"states": ("Scrutinized by Office", "Countersigned by Controlling Officer", "Sanctioned for Payment", "Rejected"), "field": "controlling_officer", "match": "emp"},
	"Drawing and Disbursing Officer": {"states": ("Countersigned by Controlling Officer", "Sanctioned for Payment", "Rejected"), "field": "sanctioning_authority", "match": "user"},
}


def get_cea_claim_permission_query_conditions(user=None):
	return _stage_claim_query_condition("CEA Claim", user, _DA_DDO_CLAIM_STAGE_MAP)


def has_cea_claim_permission(doc, ptype="read", user=None):
	return _has_stage_claim_permission(doc, user, _DA_DDO_CLAIM_STAGE_MAP)


def get_tour_order_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if user == "Administrator" or "System Manager" in roles:
		return ""

	escaped_user = frappe.db.escape(user)
	conditions = [f"`tabTour Movement Order`.`owner` = {escaped_user}"]
	if emp_id:
		escaped_emp = frappe.db.escape(emp_id)
		conditions.append(f"`tabTour Movement Order`.`employee` = {escaped_emp}")
		if is_approver or "Section Officer" in roles:
			conditions.append(
				f"(`tabTour Movement Order`.`reports_to` = {escaped_emp} "
				f"AND COALESCE(`tabTour Movement Order`.`workflow_state`, '') NOT IN ('Draft', 'Returned to Employee', ''))"
			)
			conditions.append(
				f"(`tabTour Movement Order`.`leave_approver` = {escaped_emp} "
				f"AND COALESCE(`tabTour Movement Order`.`workflow_state`, '') IN ('Recommended', 'Approved', 'Rejected'))"
			)

	return "(" + " OR ".join(conditions) + ")"


def has_tour_order_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if user == "Administrator" or "System Manager" in roles:
		return True

	if doc.owner == user or (emp_id and getattr(doc, "employee", None) == emp_id):
		return True

	state = getattr(doc, "workflow_state", "") or ""
	if emp_id:
		if getattr(doc, "reports_to", None) == emp_id and state not in ("Draft", "Returned to Employee", ""):
			return True
		if getattr(doc, "leave_approver", None) == emp_id and state in ("Recommended", "Approved", "Rejected"):
			return True

	return False


def get_tada_claim_permission_query_conditions(user=None):
	return _stage_claim_query_condition("TADA Final Claim", user, _TADA_STAGE_MAP)


def has_tada_claim_permission(doc, ptype="read", user=None):
	return _has_stage_claim_permission(doc, user, _TADA_STAGE_MAP)


def get_cghs_claim_permission_query_conditions(user=None):
	return _stage_claim_query_condition("CGHS Medical Claim", user, _DA_DDO_CLAIM_STAGE_MAP)


def has_cghs_claim_permission(doc, ptype="read", user=None):
	return _has_stage_claim_permission(doc, user, _DA_DDO_CLAIM_STAGE_MAP)


def get_leave_ledger_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if has_full_access or ("Dealing Hand - Leave Management" in roles):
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
	if has_full_access or ("Dealing Hand - Leave Management" in roles):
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
	if roles & {"Administrator", "System Manager", "Govt HR Admin", "Dealing Assistant", "Dealing Hand - Leave Management", "Drawing and Disbursing Officer"}:
		return ""

	if emp_id:
		return f"(`tabDO Part Two Order`.`docstatus` = 1 AND `tabDO Part Two Order`.`employee` = {frappe.db.escape(emp_id)})"
	return "1=0"


def has_do_part_two_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin", "Dealing Assistant", "Dealing Hand - Leave Management", "Drawing and Disbursing Officer"}:
		return True

	if getattr(doc, "docstatus", 0) == 1 and emp_id and getattr(doc, "employee", None) == emp_id:
		return True

	return False


def get_income_tax_permission_query_conditions(user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin", "Dealing Hand - Income Tax", "Dealing Assistant", "Drawing and Disbursing Officer", "Pay and Accounts Officer"}:
		return ""
	if emp_id:
		return f"`tabGovt Income Tax Statement`.`employee` = {frappe.db.escape(emp_id)}"
	return "1=0"


def has_income_tax_permission(doc, ptype="read", user=None):
	user, roles, emp_id, has_full_access, is_approver = _get_user_context(user)
	if roles & {"Administrator", "System Manager", "Govt HR Admin", "Dealing Hand - Income Tax", "Dealing Assistant", "Drawing and Disbursing Officer", "Pay and Accounts Officer"}:
		return True
	if ptype in ("read", "print", "select") and emp_id and getattr(doc, "employee", None) == emp_id:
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
