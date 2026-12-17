# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Set up a whole variant template from one grid.

A template carries the price and the discount for every size it covers, and a
new product is normally entered with its opening stock already known. Creating
each size as its own Item and then posting a separate stock document for it is
the slow way to say that. The grid on the Variants tab sends the sizes here in
one call, and this module creates the missing variants, lets the template's
price cascade onto them and posts the opening stock in a single reconciliation.
"""

import json

import frappe
from frappe import _
from frappe.utils import flt

from erpnext.controllers.item_variant import create_variant

PRICE_LIST = "Standard Selling"


@frappe.whitelist()
def bulk_create_variants(template, rows, warehouse=None):
	"""Create every size in `rows` for `template` and post the opening stock.

	rows: JSON list of {"attribute": str, "value": str, "qty": float, "rate": float}
	Returns the created item codes and the reconciliation, if one was needed.
	"""
	if isinstance(rows, str):
		rows = json.loads(rows)

	doc = frappe.get_doc("Item", template)
	if not doc.has_variants:
		frappe.throw(_("Item {0} is not a template").format(frappe.bold(template)))

	attribute = _template_attribute(doc)
	created, stock_rows = [], []

	for row in rows:
		value = (row.get("value") or "").strip()
		if not value:
			continue

		item_code = find_variant_by_value(template, attribute, value)
		if not item_code:
			item_code = _create_one(template, attribute, value)
			created.append(item_code)

		qty = flt(row.get("qty"))
		# A Stock Reconciliation rejects a line that changes nothing, so a size
		# that already holds this quantity must not reach the document.
		current = flt(
			frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty")
		)
		if warehouse and qty != current:
			stock_rows.append(
				{
					"item_code": item_code,
					"warehouse": warehouse,
					"qty": qty,
					"valuation_rate": flt(row.get("rate")),
				}
			)

	reconciliation = _post_opening_stock(stock_rows) if stock_rows else None

	# Saving the template is what cascades its price and discount onto the
	# sizes that were just created.
	if created:
		doc.save()

	return {"created": created, "reconciliation": reconciliation}


@frappe.whitelist()
def get_variant_grid(template, warehouse=None):
	"""Return one row per existing size, with its stock on `warehouse`."""
	doc = frappe.get_doc("Item", template)
	attribute = _template_attribute(doc)

	variants = frappe.get_all(
		"Item Variant Attribute",
		filters={"attribute": attribute, "parenttype": "Item"},
		fields=["parent as item_code", "attribute_value as value"],
	)
	codes = [
		v.item_code
		for v in variants
		if frappe.db.get_value("Item", v.item_code, "variant_of") == template
	]
	rows = [v for v in variants if v.item_code in codes]

	bins = {}
	if warehouse and codes:
		for b in frappe.get_all(
			"Bin",
			filters={"item_code": ["in", codes], "warehouse": warehouse},
			fields=["item_code", "actual_qty", "valuation_rate"],
		):
			bins[b.item_code] = b

	for row in rows:
		bin_row = bins.get(row.item_code) or {}
		row["qty"] = flt(bin_row.get("actual_qty"))
		row["rate"] = flt(bin_row.get("valuation_rate"))

	return {"attribute": attribute, "rows": rows, "values": _attribute_values(attribute)}


def find_variant_by_value(template, attribute, value):
	for row in frappe.get_all(
		"Item Variant Attribute",
		filters={"attribute": attribute, "attribute_value": value, "parenttype": "Item"},
		fields=["parent"],
	):
		if frappe.db.get_value("Item", row.parent, "variant_of") == template:
			return row.parent


def _template_attribute(doc):
	if doc.variant_based_on != "Item Attribute" or not doc.attributes:
		frappe.throw(_("Template {0} has no item attribute to vary on").format(frappe.bold(doc.name)))
	return doc.attributes[0].attribute


def _attribute_values(attribute):
	return [
		row.attribute_value
		for row in frappe.get_all(
			"Item Attribute Value",
			filters={"parent": attribute, "parenttype": "Item Attribute"},
			fields=["attribute_value"],
			order_by="idx asc",
		)
	]


def _create_one(template, attribute, value):
	variant = create_variant(template, {attribute: value})
	variant.insert()
	return variant.name


def _post_opening_stock(stock_rows):
	doc = frappe.new_doc("Stock Reconciliation")
	doc.purpose = "Stock Reconciliation"
	doc.set("items", stock_rows)
	doc.insert()
	doc.submit()
	return doc.name


def cascade_price_to_variants(doc, method=None):
	"""Carry the template's rate and discount down to the sizes it covers.

	A variant never drives its own price: the template is the one place a rate
	is entered, and every size it covers sells for that rate less the discount
	held on the template.
	"""
	if doc.variant_of:
		return

	variants = frappe.get_all("Item", filters={"variant_of": doc.name}, pluck="name")
	# ERPNext refuses an Item Price on a template, so until a template has
	# variants there is nothing to cascade onto.
	targets = variants if doc.has_variants else [doc.name]

	if doc.standard_rate:
		_sync_prices(targets, doc.standard_rate)

	percent = flt(doc.get("custom_discount_percent"))
	_sync_discount_rule(doc.name, targets, percent)

	after = flt(doc.standard_rate) * (100 - percent) / 100
	for item_code in [doc.name, *variants]:
		frappe.db.set_value(
			"Item", item_code, "custom_price_after_discount", after, update_modified=False
		)


def _sync_prices(targets, rate):
	for item_code in targets:
		existing = frappe.get_all(
			"Item Price", filters={"item_code": item_code, "price_list": PRICE_LIST}, pluck="name"
		)
		if existing:
			price = frappe.get_doc("Item Price", existing[0])
			if price.price_list_rate != rate:
				price.price_list_rate = rate
				price.save()
		else:
			frappe.get_doc(
				{
					"doctype": "Item Price",
					"item_code": item_code,
					"price_list": PRICE_LIST,
					"price_list_rate": rate,
				}
			).insert()


def _sync_discount_rule(template, targets, percent):
	title = f"Discount {template}"
	# A Pricing Rule is named by series, so it can only be found by its title.
	existing = frappe.get_all("Pricing Rule", filters={"title": title}, pluck="name")

	if not (percent and targets):
		for name in existing:
			frappe.delete_doc("Pricing Rule", name)
		return

	rule = frappe.get_doc("Pricing Rule", existing[0]) if existing else frappe.new_doc("Pricing Rule")
	rule.title = title
	rule.apply_on = "Item Code"
	rule.price_or_product_discount = "Price"
	rule.rate_or_discount = "Discount Percentage"
	rule.discount_percentage = percent
	rule.selling = 1
	rule.applicable_for = ""
	rule.company = frappe.db.get_single_value("Global Defaults", "default_company")
	rule.set("items", [{"item_code": code} for code in targets])
	rule.save()

	for extra in existing[1:]:
		frappe.delete_doc("Pricing Rule", extra)
