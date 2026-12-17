# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Fields the variant grid and the price cascade need on Item.

The template is the one place a selling rate and a discount are entered, so it
needs somewhere to hold them, somewhere to show what the discount leaves, and
somewhere to render the grid of sizes.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

CUSTOM_FIELDS = {
	"Item": [
		{
			"fieldname": "custom_sku",
			"label": "SKU",
			"fieldtype": "Data",
			"insert_after": "item_code",
		},
		{
			"fieldname": "custom_discount_percent",
			"label": "Discount %",
			"fieldtype": "Percent",
			"insert_after": "standard_rate",
			"depends_on": "eval:doc.is_sales_item && !doc.variant_of",
		},
		{
			"fieldname": "custom_price_after_discount",
			"label": "Price After Discount",
			"fieldtype": "Currency",
			"read_only": 1,
			"insert_after": "custom_discount_percent",
			"depends_on": "eval:doc.is_sales_item",
		},
		{
			"fieldname": "custom_variant_grid",
			"label": "Sizes, Stock and Cost",
			"fieldtype": "HTML",
			"insert_after": "attributes",
			"depends_on": "eval:doc.has_variants",
		},
	]
}


def execute():
	create_custom_fields(CUSTOM_FIELDS, ignore_validate=True)

	# ERPNext only shows the rate while the item is new. The template keeps
	# driving the price of its variants long after that, so it has to stay.
	make_property_setter(
		"Item",
		"standard_rate",
		"depends_on",
		"eval:doc.is_sales_item",
		"Data",
		validate_fields_for_doctype=False,
	)
	make_property_setter(
		"Item", "standard_rate", "description", "", "Text", validate_fields_for_doctype=False
	)
