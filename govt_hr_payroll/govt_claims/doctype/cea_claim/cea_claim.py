# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

class CEAClaim(Document):
	def validate(self):
		self.validate_children_limit()
		self.calculate_claim_totals()
		self.sync_claim_status()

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
		if action in ("Verify & Forward to DDO", "Sanction Claim", "Countersign & Sanction", "Return to Individual", "Return with Queries"):
			applicant_user = frappe.db.get_value("Govt Employee", self.employee, "user_id") or self.owner
			user_emp = frappe.db.get_value("Govt Employee", {"user_id": user}, "name")
			if user == applicant_user or (user_emp and user_emp == self.employee):
				frappe.throw(_("You cannot verify or sanction your own CEA Claim."), title=_("Self-Approval Prohibited"))

	def validate_children_limit(self):
		if flt(self.no_of_children) > 3:
			frappe.throw(_("Number of Surviving Children Claimed cannot be more than 3. You entered {0}.").format(self.no_of_children))
		if len(self.children or []) > 3:
			frappe.throw(_("Cannot claim CEA for more than 3 children in a single claim. Found {0} children in table.").format(len(self.children)))
		if len(self.children or []) > 2 and flt(self.no_of_children) <= 2:
			frappe.msgprint(_("Central Govt CEA rules normally restrict claims to the two oldest surviving children, unless twins/triplets born in second birth."))

	def calculate_claim_totals(self):
		tot_claimed = 0.0
		tot_admissible = 0.0

		# 7th CPC Statutory limits (DA >= 50% raises limit by 25%: ₹2,812.50/pm = ₹33,750/year per child)
		ANNUAL_CEA_CEILING = 33750.0
		ANNUAL_HOSTEL_CEILING = 101250.0

		for item in self.children:
			child_exp = flt(item.tuition_fee) + flt(item.books_notebooks_fee) + flt(item.uniform_fee)
			hostel_exp = flt(item.hostel_subsidy_claimed)
			item.total_claimed_child = child_exp + hostel_exp
			tot_claimed += item.total_claimed_child

			# Admissible cap per child
			adm_cea = min(child_exp, ANNUAL_CEA_CEILING)
			adm_hostel = min(hostel_exp, ANNUAL_HOSTEL_CEILING)
			tot_admissible += (adm_cea + adm_hostel)

		self.total_amount_claimed = tot_claimed
		self.total_amount_admissible = tot_admissible

		if not self.total_amount_sanctioned or self.total_amount_sanctioned == 0:
			self.total_amount_sanctioned = tot_admissible
