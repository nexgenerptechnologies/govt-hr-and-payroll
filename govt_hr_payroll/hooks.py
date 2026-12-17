app_name = "govt_hr_payroll"
app_title = "Government HR & Payroll"
app_publisher = "NexGen ERP Technologies"
app_description = "Comprehensive 7th CPC Government HR and Payroll System for Frappe Framework v16"
app_email = "support@nexgenerptechnologies.com"
app_license = "mit"

# Installation and migration hooks for automated master setup
after_install = "govt_hr_payroll.setup.install.after_install"
after_migrate = "govt_hr_payroll.setup.install.after_migrate"

# Automatic Fixture import for Client Intranet
fixtures = [
	"Govt Office Unit",
	"Govt Employee"
]

# Include client-side desk enhancement
app_include_js = "/assets/govt_hr_payroll/js/govt_sidebar.js"
app_include_css = "/assets/govt_hr_payroll/css/govt_desk.css"

# Frappe v16 Apps Launcher Screen
add_to_apps_screen = [
	{
		"name": "govt_hr_payroll",
		"logo": "/assets/govt_hr_payroll/images/govt_logo.svg",
		"title": "Government HR & Payroll",
		"route": "/desk/govt-masters",
		"sequence_id": 1
	}
]

# Role-based record isolation (restricts Employee ID dropdown, User list, and list views for general staff)
permission_query_conditions = {
	"User": "govt_hr_payroll.permissions.get_user_permission_query_conditions",
	"Govt Employee": "govt_hr_payroll.permissions.get_govt_employee_permission_query_conditions",
	"CCS Leave Application": "govt_hr_payroll.permissions.get_leave_application_permission_query_conditions",
	"CEA Claim": "govt_hr_payroll.permissions.get_cea_claim_permission_query_conditions",
	"Tour Movement Order": "govt_hr_payroll.permissions.get_tour_order_permission_query_conditions",
	"TADA Final Claim": "govt_hr_payroll.permissions.get_tada_claim_permission_query_conditions",
	"CGHS Medical Claim": "govt_hr_payroll.permissions.get_cghs_claim_permission_query_conditions",
	"CCS Leave Ledger Entry": "govt_hr_payroll.permissions.get_leave_ledger_permission_query_conditions",
	"DO Part Two Order": "govt_hr_payroll.permissions.get_do_part_two_permission_query_conditions",
	"Govt Income Tax Statement": "govt_hr_payroll.permissions.get_income_tax_permission_query_conditions",
}

has_permission = {
	"User": "govt_hr_payroll.permissions.has_user_permission",
	"Govt Employee": "govt_hr_payroll.permissions.has_govt_employee_permission",
	"CCS Leave Application": "govt_hr_payroll.permissions.has_leave_application_permission",
	"CEA Claim": "govt_hr_payroll.permissions.has_cea_claim_permission",
	"Tour Movement Order": "govt_hr_payroll.permissions.has_tour_order_permission",
	"TADA Final Claim": "govt_hr_payroll.permissions.has_tada_claim_permission",
	"CGHS Medical Claim": "govt_hr_payroll.permissions.has_cghs_claim_permission",
	"CCS Leave Ledger Entry": "govt_hr_payroll.permissions.has_leave_ledger_permission",
	"DO Part Two Order": "govt_hr_payroll.permissions.has_do_part_two_permission",
	"Govt Income Tax Statement": "govt_hr_payroll.permissions.has_income_tax_permission",
}
