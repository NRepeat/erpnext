// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

// A template's sizes, their stock and their cost, as one editable grid on the
// Variants tab. The template already holds the price for every size it covers,
// so the grid only asks for what differs per size: how many are in stock and
// what they cost.
frappe.ui.form.on("Item", {
	refresh(frm) {
		if (frm.doc.has_variants && !frm.is_new() && frm.doc.variant_based_on === "Item Attribute") {
			new erpnext.ItemVariantGrid(frm);
		}
	},
	// The rate and the discount only mean anything together, so show what they
	// leave while they are being typed rather than after the save.
	standard_rate: (frm) => set_price_after_discount(frm),
	custom_discount_percent: (frm) => set_price_after_discount(frm),
});

function set_price_after_discount(frm) {
	const rate = frm.doc.standard_rate || 0;
	const percent = frm.doc.custom_discount_percent || 0;
	frm.set_value("custom_price_after_discount", (rate * (100 - percent)) / 100);
}

erpnext.ItemVariantGrid = class ItemVariantGrid {
	constructor(frm) {
		this.frm = frm;
		this.warehouse = null;
		this.data = [];
		this.render();
	}

	async render() {
		const field = this.frm.get_field("custom_variant_grid");
		if (!field) return;

		this.wrapper = field.$wrapper;
		this.wrapper.empty();

		const state = await this.fetch();
		this.attribute = state.attribute;
		this.values = state.values;
		this.data = state.rows.map((r) => ({ value: r.value, qty: r.qty, rate: r.rate }));

		this.make_warehouse_field();
		this.make_grid();
		this.make_button();
	}

	fetch() {
		return frappe.xcall("erpnext.stock.doctype.item.variant_grid.get_variant_grid", {
			template: this.frm.doc.name,
			warehouse: this.warehouse,
		});
	}

	make_warehouse_field() {
		this.warehouse_field = frappe.ui.form.make_control({
			df: {
				fieldname: "variant_grid_warehouse",
				label: __("Warehouse"),
				fieldtype: "Link",
				options: "Warehouse",
				get_query: () => ({ filters: { is_group: 0 } }),
				onchange: () => {
					this.warehouse = this.warehouse_field.get_value();
					this.reload_quantities();
				},
			},
			parent: this.wrapper,
			render_input: true,
		});
	}

	make_grid() {
		const grid_wrapper = $('<div class="mt-3"></div>').appendTo(this.wrapper);
		this.grid = frappe.ui.form.make_control({
			df: {
				fieldname: "variant_grid_rows",
				fieldtype: "Table",
				cannot_add_rows: false,
				in_place_edit: true,
				data: this.data,
				get_data: () => this.data,
				fields: [
					{
						fieldname: "value",
						label: __(this.attribute),
						fieldtype: "Select",
						options: this.values,
						in_list_view: 1,
						columns: 3,
						reqd: 1,
					},
					{
						fieldname: "qty",
						label: __("Qty"),
						fieldtype: "Float",
						in_list_view: 1,
						columns: 3,
					},
					{
						fieldname: "rate",
						label: __("Valuation Rate"),
						fieldtype: "Currency",
						in_list_view: 1,
						columns: 3,
					},
				],
			},
			parent: grid_wrapper,
			render_input: true,
		});
	}

	make_button() {
		$('<button class="btn btn-primary btn-sm mt-3"></button>')
			.text(__("Apply"))
			.appendTo(this.wrapper)
			.on("click", () => this.apply());
	}

	async reload_quantities() {
		if (!this.warehouse) return;
		const state = await this.fetch();
		const stock = {};
		state.rows.forEach((r) => (stock[r.value] = r));
		this.data.forEach((row) => {
			const found = stock[row.value];
			row.qty = found ? found.qty : 0;
			row.rate = found && found.rate ? found.rate : row.rate;
		});
		this.grid.grid.refresh();
	}

	apply() {
		const rows = (this.grid.grid.get_data() || []).filter((r) => r.value);
		if (!rows.length) {
			frappe.msgprint(__("Add at least one {0}", [this.attribute]));
			return;
		}
		if (rows.some((r) => r.qty) && !this.warehouse) {
			frappe.msgprint(__("Select a warehouse to post stock against"));
			return;
		}

		frappe.xcall("erpnext.stock.doctype.item.variant_grid.bulk_create_variants", {
			template: this.frm.doc.name,
			warehouse: this.warehouse,
			rows: JSON.stringify(rows),
		}).then((r) => {
			let message = __("Variants created: {0}", [(r.created || []).length]);
			if (r.reconciliation) {
				message += `<br>${__("Stock posted")}: <a href="/app/stock-reconciliation/${
					r.reconciliation
				}">${r.reconciliation}</a>`;
			}
			frappe.show_alert({ message: message, indicator: "green" }, 7);
			this.frm.reload_doc();
		});
	}
};
