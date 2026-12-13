// Copyright (c) 2026, NexGen ERP Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on('TADA Final Claim', {
	refresh(frm) {
		if (frm.is_new() && !frm.doc.employee) {
			frappe.db.get_value('Govt Employee', { user_id: frappe.session.user }, 'name', (r) => {
				if (r && r.name) {
					frm.set_value('employee', r.name);
				}
			});
		}

		const is_privileged = frappe.user.has_role('System Manager')
			|| frappe.user.has_role('Administrator')
			|| frappe.user.has_role('Establishment Officer');
		if (!is_privileged) {
			frm.set_df_property('employee', 'read_only', 1);
		}

		// Filter Movement Order Reference to the claimant's approved Tour Movement Orders
		frm.set_query('movement_order', () => {
			const filters = { docstatus: 1 };
			if (frm.doc.employee) {
				filters.employee = frm.doc.employee;
			}
			return { filters };
		});
	},

	movement_order(frm) {
		if (!frm.doc.movement_order) return;
		frappe.db.get_value(
			'Tour Movement Order',
			frm.doc.movement_order,
			['station_from', 'station_to', 'departure_date', 'return_date', 'ta_advance_sanctioned', 'employee'],
			(r) => {
				if (!r) return;
				if (r.station_from) frm.set_value('station_from', r.station_from);
				if (r.station_to) frm.set_value('station_to', r.station_to);
				if (r.departure_date) frm.set_value('dep_date', r.departure_date);
				if (r.return_date) frm.set_value('return_date', r.return_date);
				if (r.ta_advance_sanctioned !== undefined && r.ta_advance_sanctioned !== null) {
					frm.set_value('advance_drawn', r.ta_advance_sanctioned);
				}
				if (!frm.doc.employee && r.employee) {
					frm.set_value('employee', r.employee);
				}
			}
		);
	},

	advance_drawn(frm) {
		recalculate_tada_totals(frm);
	}
});

frappe.ui.form.on('TADA Journey Item', {
	amount_claimed(frm) {
		recalculate_tada_totals(frm);
	},
	journey_items_remove(frm) {
		recalculate_tada_totals(frm);
	}
});

frappe.ui.form.on('TADA Hotel Item', {
	daily_rate_claimed(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const total = flt(row.no_of_days || 1) * flt(row.daily_rate_claimed);
		frappe.model.set_value(cdt, cdn, 'total_hotel_claimed', total);
		recalculate_tada_totals(frm);
	},
	no_of_days(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const total = flt(row.no_of_days || 1) * flt(row.daily_rate_claimed);
		frappe.model.set_value(cdt, cdn, 'total_hotel_claimed', total);
		recalculate_tada_totals(frm);
	},
	hotel_items_remove(frm) {
		recalculate_tada_totals(frm);
	}
});

frappe.ui.form.on('TADA Food Item', {
	food_amount_claimed(frm) {
		recalculate_tada_totals(frm);
	},
	food_items_remove(frm) {
		recalculate_tada_totals(frm);
	}
});

function recalculate_tada_totals(frm) {
	let total = 0;
	(frm.doc.journey_items || []).forEach((j) => {
		total += flt(j.amount_claimed);
	});
	(frm.doc.hotel_items || []).forEach((h) => {
		total += flt(h.total_hotel_claimed || (flt(h.no_of_days || 1) * flt(h.daily_rate_claimed)));
	});
	(frm.doc.food_items || []).forEach((f) => {
		total += flt(f.food_amount_claimed);
	});
	if (frm.fields_dict.total_amount_claimed) {
		frm.set_value('total_amount_claimed', total);
	}
	if (frm.fields_dict.net_payable_amount) {
		frm.set_value('net_payable_amount', total - flt(frm.doc.advance_drawn));
	}
}
