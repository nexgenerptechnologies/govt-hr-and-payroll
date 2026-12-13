# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class CGHSMedicalClaim(Document):
	def validate(self):
		self.calculate_claim()
		self.sync_claim_status()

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

		if not self.sanctioned_amount or self.sanctioned_amount == 0:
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
		"""Prevent self-approval by the applicant on their own CGHS medical claim."""
		action = action or frappe.form_dict.get("action") or ""
		if action in ("Verify & Forward to DDO", "Sanction Claim", "Reject Claim", "Reject"):
			emp_user = frappe.db.get_value("Govt Employee", self.employee, "user_id")
			if emp_user and emp_user == frappe.session.user and frappe.session.user != "Administrator":
				frappe.throw(_("You cannot verify, sanction, or reject your own CGHS Medical Claim."))
