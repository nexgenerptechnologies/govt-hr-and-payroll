# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

class CEAClaim(Document):
	def validate(self):
		self.sync_approvers()
		self.validate_children_limit()
		self.calculate_claim_totals()
		self.sync_claim_status()

	def sync_approvers(self):
		if self.employee:
			emp_data = frappe.db.get_value("Govt Employee", self.employee, ["claims_dealing_hand", "claims_approver"], as_dict=True)
			if emp_data:
				if not getattr(self, "dealing_hand", None) and emp_data.claims_dealing_hand:
					self.dealing_hand = emp_data.claims_dealing_hand
				if not getattr(self, "sanctioning_authority", None) and emp_data.claims_approver:
					self.sanctioning_authority = emp_data.claims_approver

	def sync_claim_status(self):
		state_to_status = {
			"Claim Drafted": "Draft",
			"Returned for Rectification": "Draft",
			"Under Verification": "Submitted by Individual",
			"Scrutinized by Office": "Verified by Dealing Clerk",
			"Sanctioned for Payment": "Sanctioned by DDO",
			"Rejected": "Rejected",
		}
		wf_state = getattr(self, "workflow_state", None)
		if wf_state in state_to_status:
			self.status = state_to_status[wf_state]

	def before_workflow_action(self, action):
		user = frappe.session.user
		if user == "Administrator":
			return
		applicant_user = frappe.db.get_value("Govt Employee", self.employee, "user_id") or self.owner
		user_emp = frappe.db.get_value("Govt Employee", {"user_id": user}, "name")
		is_applicant = (user == applicant_user) or (user_emp and user_emp == self.employee)

		if action in ("Submit Claim", "Re-submit Claim") and not is_applicant and "System Manager" not in frappe.get_roles(user):
			frappe.throw(_("Only the applicant can submit or re-submit their CEA Claim."), title=_("Applicant Action Only"))

		if action in ("Verify & Forward to DDO", "Sanction Claim", "Countersign & Sanction", "Return to Individual", "Return with Queries"):
			if is_applicant:
				frappe.throw(_("You cannot verify or sanction your own CEA Claim."), title=_("Self-Approval Prohibited"))

	def validate_children_limit(self):
		if flt(self.no_of_children) > 2:
			frappe.throw(_("Under DoPT CEA Rules, Children Education Allowance is admissible strictly for up to 2 eldest surviving children. You entered {0}.").format(self.no_of_children), title=_("CEA Children Limit Exceeded"))
		if len(self.children or []) > 2:
			frappe.throw(_("Under DoPT CEA Rules, cannot claim CEA for more than 2 surviving children in a claim. Found {0} children.").format(len(self.children)), title=_("CEA Children Limit Exceeded"))

	def calculate_claim_totals(self):
		tot_claimed = 0.0
		tot_admissible = 0.0

		# DoPT Statutory CEA Ceiling: ₹2,250/month = ₹27,000/annum per child
		ANNUAL_CEA_CEILING = 27000.0
		ANNUAL_HOSTEL_CEILING = 81000.0  # ₹6,750/month = ₹81,000/annum per child

		for idx, item in enumerate(self.children, 1):
			child_exp = flt(item.tuition_fee) + flt(item.books_notebooks_fee) + flt(item.uniform_fee)
			hostel_exp = flt(item.hostel_subsidy_claimed)

			if child_exp > ANNUAL_CEA_CEILING:
				frappe.throw(
					_("Row #{0} ({1}): CEA reimbursement cannot exceed ₹2,250/month (₹27,000/annum) per child under DoPT Rules. You entered ₹{2:,.2f}.").format(
						idx, item.child_name or "Child", child_exp
					),
					title=_("CEA Ceiling Exceeded")
				)
			if hostel_exp > ANNUAL_HOSTEL_CEILING:
				frappe.throw(
					_("Row #{0} ({1}): Hostel Subsidy cannot exceed ₹6,750/month (₹81,000/annum) per child. You entered ₹{2:,.2f}.").format(
						idx, item.child_name or "Child", hostel_exp
					),
					title=_("Hostel Subsidy Ceiling Exceeded")
				)

			item.total_claimed_child = child_exp + hostel_exp
			tot_claimed += item.total_claimed_child

			adm_cea = min(child_exp, ANNUAL_CEA_CEILING)
			adm_hostel = min(hostel_exp, ANNUAL_HOSTEL_CEILING)
			tot_admissible += (adm_cea + adm_hostel)

		self.total_amount_claimed = tot_claimed
		self.total_amount_admissible = tot_admissible
		self.total_amount_sanctioned = tot_admissible
