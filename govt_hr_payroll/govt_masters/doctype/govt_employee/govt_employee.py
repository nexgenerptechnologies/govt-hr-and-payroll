# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import calendar
import frappe
from frappe.model.document import Document
from frappe.utils import add_years, getdate, flt, cint

class GovtEmployee(Document):
	def validate(self):
		self.set_full_name()
		self.calculate_dor()
		self.set_basic_pay_from_matrix()
		self.set_cgegis_deduction()
		self.calculate_annual_tax_gross()

	def on_update(self):
		self.sync_portal_role_and_user()
		self.ensure_assigned_ro_has_role()

	def ensure_assigned_ro_has_role(self):
		"""Ensure the employee selected as Reporting Officer (RO) holds the Reporting Officer role."""
		if getattr(self, "reports_to", None):
			ro_user = frappe.db.get_value("Govt Employee", self.reports_to, "user_id")
			if ro_user and frappe.db.exists("User", ro_user) and frappe.db.exists("Role", "Reporting Officer"):
				if not frappe.db.exists("Has Role", {"parent": ro_user, "parenttype": "User", "role": "Reporting Officer"}):
					u = frappe.get_doc("User", ro_user)
					u.append("roles", {"role": "Reporting Officer"})
					u.flags.ignore_permissions = True
					u.save()

	def sync_portal_role_and_user(self):
		"""Auto-create User (if login_email given) and sync Frappe roles & module isolation from portal_role."""
		if not getattr(self, "portal_role", None):
			return
		sess_roles = set(frappe.get_roles(frappe.session.user))
		if frappe.session.user != "Administrator" and not (sess_roles & {"System Manager", "Govt HR Admin"}):
			return
		if not self.is_new():
			prev = self.get_doc_before_save()
			prev_role = getattr(prev, "portal_role", None) if prev else None
			# Do not overwrite existing roles if portal_role was previously unset on legacy records unless explicitly changed to a non-Employee role
			if not prev_role and self.portal_role == "Employee":
				return

		target_user = self.user_id
		if not target_user and getattr(self, "login_email", None):
			email = self.login_email.strip().lower()
			if frappe.db.exists("User", email):
				target_user = email
			else:
				u = frappe.new_doc("User")
				u.email = email
				u.first_name = self.first_name or self.employee_id
				u.last_name = self.last_name or ""
				u.user_type = "System User"
				u.send_welcome_email = 0
				u.enabled = 1
				u.flags.ignore_permissions = True
				u.insert()
				target_user = u.name
			self.db_set("user_id", target_user, update_modified=False)

		if not target_user or not frappe.db.exists("User", target_user):
			return

		role_map = {
			"Employee": ["Govt Employee", "Employee Master", "Desk User"],
			"Reporting Officer": ["Govt Employee", "Employee Master", "Desk User", "Reporting Officer"],
			"Dealing Hand - Leave Management": ["Desk User", "Dealing Hand - Leave Management"],
			"Dealing Hand - Payroll": ["Desk User", "Dealing Hand - Payroll"],
			"Dealing Hand - Income Tax": ["Desk User", "Dealing Hand - Income Tax"],
			"Dealing Hand - Claims & Reimbursement": ["Desk User", "Dealing Hand - Claims & Reimbursement"],
			"Dealing Hand - Tour TA DA": ["Desk User", "Dealing Hand - Tour TA DA"],
			"Admin": ["Govt Employee", "Employee Master", "Desk User", "Govt HR Admin"],
		}
		managed_roles = {
			"System Manager",
			"Workspace Manager",
			"Drawing and Disbursing Officer",
			"Pay and Accounts Officer",
			"Govt Employee",
			"Employee Master",
			"Reporting Officer",
			"Dealing Hand - Leave Management",
			"Dealing Hand - Payroll",
			"Dealing Hand - Income Tax",
			"Dealing Hand - Claims & Reimbursement",
			"Dealing Hand - Tour TA DA",
			"Govt HR Admin",
			"Dealing Assistant",
			"Competent Authority",
			"Controlling Officer",
			"Section Officer",
		}
		desired = set(role_map.get(self.portal_role, ["Govt Employee", "Employee Master", "Desk User"]))

		if target_user == "Administrator":
			return

		user_doc = frappe.get_doc("User", target_user)
		existing_roles = {r.role for r in user_doc.get("roles", [])}
		if (existing_roles & managed_roles) != desired:
			keep_roles = (existing_roles - managed_roles) | desired
			user_doc.set("roles", [])
			for r in sorted(keep_roles):
				if frappe.db.exists("Role", r):
					user_doc.append("roles", {"role": r})
		if hasattr(user_doc, "default_workspace"):
			user_doc.default_workspace = "Govt Masters"
		if hasattr(user_doc, "default_app"):
			user_doc.default_app = "govt_hr_payroll"

		# Dedicated Dealing Hands are NOT employees: block all other Govt HR modules except their assigned module
		dh_module_map = {
			"Dealing Hand - Leave Management": "Govt Leave Management",
			"Dealing Hand - Payroll": "Govt Payroll",
			"Dealing Hand - Income Tax": "Govt Income Tax",
			"Dealing Hand - Claims & Reimbursement": "Govt Claims",
			"Dealing Hand - Tour TA DA": "Govt Tour TA DA",
		}
		all_govt_modules = {
			"Govt Leave Management",
			"Govt Payroll",
			"Govt Income Tax",
			"Govt Claims",
			"Govt Tour TA DA",
		}
		if self.portal_role in dh_module_map:
			allowed_mod = dh_module_map[self.portal_role]
			other_govt = sorted(all_govt_modules - {allowed_mod})
			user_doc.set("block_modules", [b for b in user_doc.get("block_modules", []) if b.module != allowed_mod])
			cur_blocked = {b.module for b in user_doc.get("block_modules", [])}
			for m in other_govt:
				if m not in cur_blocked:
					user_doc.append("block_modules", {"module": m})
		else:
			self_service_mods = {"Govt Leave Management", "Govt Claims", "Govt Tour TA DA", "Govt Income Tax"}
			user_doc.set("block_modules", [b for b in user_doc.get("block_modules", []) if b.module not in self_service_mods])
			if self.portal_role in ("Employee", "Reporting Officer"):
				cur_blocked = {b.module for b in user_doc.get("block_modules", [])}
				if "Govt Payroll" not in cur_blocked:
					user_doc.append("block_modules", {"module": "Govt Payroll"})
			elif self.portal_role == "Admin":
				user_doc.set("block_modules", [b for b in user_doc.get("block_modules", []) if b.module != "Govt Payroll"])

		user_doc.flags.ignore_permissions = True
		user_doc.save()

	def set_full_name(self):
		parts = [self.first_name, self.last_name]
		self.employee_name = " ".join([p.strip() for p in parts if p])

	def calculate_dor(self):
		"""Central Govt retirement is last day of the month in which employee turns 60."""
		if self.dob and not self.dor:
			dob_date = getdate(self.dob)
			sixtieth_year = dob_date.year + 60
			month = dob_date.month
			last_day = calendar.monthrange(sixtieth_year, month)[1]
			self.dor = f"{sixtieth_year}-{month:02d}-{last_day:02d}"

	def set_basic_pay_from_matrix(self):
		"""Auto-populate Basic Pay from Pay Matrix Level (entry pay or cell pay)."""
		if self.pay_matrix_level:
			if self.cell_no:
				cell = frappe.db.get_value(
					"CPC Pay Cell",
					{"parent": self.pay_matrix_level, "cell_no": self.cell_no},
					"basic_pay"
				)
				if cell:
					self.basic_pay = flt(cell)
					return

			# If basic_pay is empty or 0, default to entry pay of the selected Pay Level
			if not self.basic_pay or self.basic_pay == 0:
				entry_pay = frappe.db.get_value("CPC Pay Level", self.pay_matrix_level, "entry_pay")
				if entry_pay:
					self.basic_pay = flt(entry_pay)

	def set_cgegis_deduction(self):
		"""Auto-populate monthly CGEGIS deduction according to Central Govt Group."""
		cgegis_map = {
			"Group A": 120.0,
			"Group B": 60.0,
			"Group C": 30.0,
			"Group D": 15.0
		}
		if self.cgegis_group in cgegis_map:
			if not self.cgegis_monthly_deduction or self.cgegis_monthly_deduction == 0 or self.has_value_changed("cgegis_group"):
				self.cgegis_monthly_deduction = cgegis_map[self.cgegis_group]

	def calculate_annual_tax_gross(self):
		"""Calculates total annual gross salary including arrears, leave encashment, bonus, and CEA."""
		bp = flt(self.basic_pay)
		if (not self.annual_regular_gross or self.annual_regular_gross == 0) and bp > 0:
			da = round(bp * 0.53)
			tpt = flt(self.tpt_allowance or 7200)
			da_tpt = round(tpt * 0.53)
			self.annual_regular_gross = (bp + da + tpt + da_tpt) * 12.0

		self.total_annual_gross_salary = (
			flt(self.annual_regular_gross)
			+ flt(self.leave_encashment_taxable)
			+ flt(self.arrears_taxable)
			+ flt(self.bonus_taxable)
			+ flt(self.cea_received_taxable)
			+ flt(self.other_taxable_earnings)
		)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_employees_by_role(doctype, txt, searchfield, start, page_len, filters):
	"""Return active Govt Employees whose linked User holds any of the given Frappe roles, excluding self."""
	filters = filters or {}
	roles = filters.get("roles") or []
	exclude_emp = filters.get("exclude_employee") or ""

	if not roles:
		return []

	return frappe.db.sql(
		"""
		SELECT DISTINCT ge.name, ge.employee_name, ge.designation
		FROM `tabGovt Employee` ge
		INNER JOIN `tabHas Role` hr
			ON hr.parent = ge.user_id AND hr.parenttype = 'User'
		WHERE ge.status = 'Active'
		  AND ge.name != %(exclude_emp)s
		  AND hr.role IN %(roles)s
		  AND (ge.name LIKE %(txt)s OR ge.employee_name LIKE %(txt)s OR ge.designation LIKE %(txt)s)
		ORDER BY ge.employee_name ASC
		LIMIT %(page_len)s OFFSET %(start)s
		""",
		{
			"exclude_emp": exclude_emp,
			"roles": tuple(roles),
			"txt": f"%{txt}%",
			"page_len": cint(page_len) or 20,
			"start": cint(start) or 0,
		},
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_users_by_role(doctype, txt, searchfield, start, page_len, filters):
	"""Return enabled Desk Users holding any of the given Frappe roles (for non-employee Dealing Hands / Admins)."""
	filters = filters or {}
	roles = filters.get("roles") or []
	exclude_user = filters.get("exclude_user") or ""

	if not roles:
		return []

	return frappe.db.sql(
		"""
		SELECT DISTINCT u.name, u.full_name
		FROM `tabUser` u
		INNER JOIN `tabHas Role` hr
			ON hr.parent = u.name AND hr.parenttype = 'User'
		WHERE u.enabled = 1
		  AND u.name NOT IN ('Administrator', 'Guest', %(exclude_user)s)
		  AND hr.role IN %(roles)s
		  AND (u.name LIKE %(txt)s OR u.full_name LIKE %(txt)s)
		ORDER BY u.full_name ASC
		LIMIT %(page_len)s OFFSET %(start)s
		""",
		{
			"exclude_user": exclude_user,
			"roles": tuple(roles),
			"txt": f"%{txt}%",
			"page_len": cint(page_len) or 20,
			"start": cint(start) or 0,
		},
	)


@frappe.whitelist()
def create_operator_user(email, full_name, portal_role, password=None):
	"""Create a pure Dealing Hand or Admin User login without creating a Govt Employee record."""
	sess_roles = set(frappe.get_roles(frappe.session.user))
	if frappe.session.user != "Administrator" and not (sess_roles & {"System Manager", "Govt HR Admin"}):
		frappe.throw(frappe._("Only Administrator or Govt HR Admin can create Dealing Hand / Admin logins."))

	email = (email or "").strip().lower()
	full_name = (full_name or "").strip()
	if not email or not full_name or not portal_role:
		frappe.throw(frappe._("Full Name, Email, and Role are required."))

	role_map = {
		"Dealing Hand - Leave Management": ["Desk User", "Dealing Hand - Leave Management"],
		"Dealing Hand - Payroll": ["Desk User", "Dealing Hand - Payroll"],
		"Dealing Hand - Income Tax": ["Desk User", "Dealing Hand - Income Tax"],
		"Dealing Hand - Claims & Reimbursement": ["Desk User", "Dealing Hand - Claims & Reimbursement"],
		"Dealing Hand - Tour TA DA": ["Desk User", "Dealing Hand - Tour TA DA"],
		"Admin": ["Desk User", "Govt HR Admin"],
		"DDO": ["Desk User", "Drawing and Disbursing Officer"],
	}
	target_roles = role_map.get(portal_role)
	if not target_roles:
		frappe.throw(frappe._("Invalid operator role selected."))

	is_new_user = not frappe.db.exists("User", email)
	if is_new_user:
		parts = full_name.split(None, 1)
		user_doc = frappe.new_doc("User")
		user_doc.email = email
		user_doc.first_name = parts[0]
		user_doc.last_name = parts[1] if len(parts) > 1 else ""
		user_doc.user_type = "System User"
		user_doc.send_welcome_email = 0
		user_doc.enabled = 1
	else:
		user_doc = frappe.get_doc("User", email)

	if hasattr(user_doc, "default_workspace"):
		user_doc.default_workspace = "Govt Masters"
	if hasattr(user_doc, "default_app"):
		user_doc.default_app = "govt_hr_payroll"

	existing_roles = {r.role for r in user_doc.get("roles", [])}
	for r in target_roles:
		if not frappe.db.exists("Role", r):
			role_doc = frappe.new_doc("Role")
			role_doc.role_name = r
			role_doc.desk_access = 1
			role_doc.flags.ignore_permissions = True
			role_doc.insert()
		if r not in existing_roles:
			user_doc.append("roles", {"role": r})

	dh_module_map = {
		"Dealing Hand - Leave Management": "Govt Leave Management",
		"Dealing Hand - Payroll": "Govt Payroll",
		"Dealing Hand - Income Tax": "Govt Income Tax",
		"Dealing Hand - Claims & Reimbursement": "Govt Claims",
		"Dealing Hand - Tour TA DA": "Govt Tour TA DA",
	}
	all_govt_modules = {
		"Govt Leave Management",
		"Govt Payroll",
		"Govt Income Tax",
		"Govt Claims",
		"Govt Tour TA DA",
	}
	if portal_role in dh_module_map:
		allowed_mod = dh_module_map[portal_role]
		other_govt = sorted(all_govt_modules - {allowed_mod})
		user_doc.set("block_modules", [b for b in user_doc.get("block_modules", []) if b.module != allowed_mod])
		cur_blocked = {b.module for b in user_doc.get("block_modules", [])}
		for m in other_govt:
			if m not in cur_blocked:
				user_doc.append("block_modules", {"module": m})
	else:
		user_doc.set("block_modules", [b for b in user_doc.get("block_modules", []) if b.module not in all_govt_modules])

	user_doc.flags.ignore_permissions = True
	if is_new_user:
		user_doc.insert()
	else:
		user_doc.save()

	if password and password.strip():
		from frappe.utils.password import update_password
		update_password(user_doc.name, password.strip())

	frappe.db.commit()
	return {"user": user_doc.name, "full_name": user_doc.full_name, "role": portal_role}
