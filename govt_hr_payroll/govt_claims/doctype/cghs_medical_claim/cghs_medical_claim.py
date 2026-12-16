# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class CGHSMedicalClaim(Document):
	def validate(self):
		self.sync_approvers()
		self.calculate_claim()
		self.sync_claim_status()

	def sync_approvers(self):
		if self.employee:
			emp_data = frappe.db.get_value("Govt Employee", self.employee, ["claims_dealing_hand", "claims_approver"], as_dict=True)
			if emp_data:
				if not getattr(self, "dealing_hand", None) and emp_data.claims_dealing_hand:
					self.dealing_hand = emp_data.claims_dealing_hand
				if not getattr(self, "sanctioning_authority", None) and emp_data.claims_approver:
					self.sanctioning_authority = emp_data.claims_approver

	def calculate_claim(self):
		"""Calculate total and net CGHS medical claim amounts."""
		tot = (
			flt(self.opd_amount)
			+ flt(self.test_investigations_amount)
			+ flt(self.indoor_treatment_amount)
			+ flt(self.medicines_amount)
		)
		self.total_amount_claimed = tot
		adv = flt(self.medical_advance_taken)
		self.net_amount_claimed = max(0.0, tot - adv)

		if self.workflow_state == "Sanctioned for Payment" and not flt(self.sanctioned_amount):
			self.sanctioned_amount = self.net_amount_claimed

	def sync_claim_status(self):
		"""Keep status synchronized with workflow_state."""
		state = self.workflow_state
		if not state:
			return
		mapping = {
			"Claim Drafted": "Draft",
			"Under Verification": "Submitted",
			"Scrutinized by Office": "Verified by Dealing Assistant",
			"Sanctioned for Payment": "Sanctioned by DDO",
			"Returned for Rectification": "Draft",
			"Rejected": "Rejected",
		}
		if state in mapping:
			self.status = mapping[state]

	def before_workflow_action(self, action=None):
		"""Prevent self-approval and non-applicant submission on CGHS medical claim."""
		action = action or frappe.form_dict.get("action") or ""
		user = frappe.session.user
		if user == "Administrator":
			return
		applicant_user = frappe.db.get_value("Govt Employee", self.employee, "user_id") or self.owner
		user_emp = frappe.db.get_value("Govt Employee", {"user_id": user}, "name")
		is_applicant = (user == applicant_user) or (user_emp and user_emp == self.employee)

		if action in ("Submit Claim", "Re-submit Claim") and not is_applicant and "System Manager" not in frappe.get_roles(user):
			frappe.throw(_("Only the applicant can submit or re-submit their CGHS Medical Claim."))
		if action in ("Verify & Forward to DDO", "Sanction Claim", "Reject Claim", "Reject", "Return to Individual", "Return with Queries") and is_applicant:
			frappe.throw(_("You cannot verify, sanction, or reject your own CGHS Medical Claim."))
