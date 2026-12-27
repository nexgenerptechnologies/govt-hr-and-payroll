# Copyright (c) 2026, NexGen ERP Technologies and contributors
# For license information, please see license.txt

from frappe.model.document import Document
from frappe.utils import getdate


class GovtHoliday(Document):
	def validate(self):
		if self.holiday_date:
			self.year = getdate(self.holiday_date).year
