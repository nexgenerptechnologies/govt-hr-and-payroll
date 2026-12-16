# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import nowdate


class TourMovementOrder(Document):
	def validate(self):
		self.validate_destinations()
		self.sync_station_to()
		self.sync_approvers()
		self.sync_status()

	def after_insert(self):
		"""Auto-generate Movement Order No if not already populated."""
		if not self.order_no:
			year = (str(self.order_date)[:4] if self.order_date else nowdate()[:4])
			generated_no = f"MO/{year}/{self.name}"
			self.db_set("order_no", generated_no, update_modified=False)

	def validate_destinations(self):
		if self.places_to_visit and len(self.places_to_visit) > 10:
			frappe.throw(
				_("Maximum 10 places of visit are allowed in a single Tour Movement Order. Found {0}.").format(
					len(self.places_to_visit)
				)
			)

	def sync_station_to(self):
		if self.places_to_visit:
			destinations = [
				d.station_name.strip()
				for d in self.places_to_visit
				if d.station_name and d.station_name.strip()
			]
			if destinations:
				self.station_to = ", ".join(destinations)

	def sync_approvers(self):
		"""Ensure Reporting Officer and Sanctioning Authority are synced from Govt Employee."""
		if not self.employee:
			return
		emp_data = frappe.db.get_value(
			"Govt Employee", self.employee, ["reports_to", "tour_controlling_officer", "leave_approver"], as_dict=True
		)
		if emp_data:
			if not self.reports_to and emp_data.reports_to:
				self.reports_to = emp_data.reports_to
			co = emp_data.tour_controlling_officer or emp_data.leave_approver
			if not self.leave_approver and co:
				self.leave_approver = co

	def sync_status(self):
		"""Keep Status synchronized with workflow_state."""
		state = self.workflow_state
		if not state:
			return
		mapping = {
			"Draft": "Draft",
			"Applied": "Applied",
			"Recommended": "Recommended",
			"Approved": "Approved",
			"Returned to Employee": "Returned",
			"Rejected": "Rejected",
		}
		if state in mapping:
			self.status = mapping[state]

	def before_workflow_action(self, action=None):
		"""Enforce zero self-approval and strict RO -> CO hierarchy on Tour Movement Orders."""
		action = action or frappe.form_dict.get("action") or ""
		user = frappe.session.user
		if user == "Administrator":
			return

		applicant_user = frappe.db.get_value("Govt Employee", self.employee, "user_id") or self.owner
		user_emp = frappe.db.get_value("Govt Employee", {"user_id": user}, "name")
		is_applicant = (user == applicant_user) or (user_emp and user_emp == self.employee)

		if action in ("Submit Tour Order", "Re-submit Tour Order") and not is_applicant and "System Manager" not in frappe.get_roles(user):
			frappe.throw(_("Only the applicant can submit or re-submit their Tour Movement Order."))

		if action in ("Recommend Tour", "Approve Tour", "Reject Tour", "Return to Employee") and is_applicant:
			frappe.throw(_("You cannot recommend, approve, return, or reject your own Tour Movement Order."))

		if action == "Recommend Tour" and self.reports_to:
			ro_user = frappe.db.get_value("Govt Employee", self.reports_to, "user_id")
			if ro_user and ro_user != user:
				frappe.throw(_("Only the designated Reporting Officer can recommend this Tour Movement Order."))

		if action == "Approve Tour" and self.leave_approver:
			sa_user = frappe.db.get_value("Govt Employee", self.leave_approver, "user_id")
			if sa_user and sa_user != user:
				frappe.throw(_("Only the designated Sanctioning / Controlling Authority can approve this Tour Movement Order."))
