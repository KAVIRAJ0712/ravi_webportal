"""Distributor prices, worked out by ERPNext's own pricing engine.

    login → Customer (Customer → Portal Users)
          → selling price list: the Customer's Default Price List, else its Customer Group's
            (ERPNext's party default, `erpnext.accounts.party.get_default_price_list`)
          → Item Price in that list: the customer's own price first, then UOM, validity dates,
            packing unit (`erpnext.stock.get_item_details.get_price_list_rate_for`)
          → Pricing Rules: customer, customer group, territory, item, item group, brand, price list,
            quantity, UOM and dates (`get_pricing_rule_for_item`, applied by the Sales Order controller)

Prices are read off an unsaved Sales Order that ERPNext fills in exactly as it fills one in Desk
(`set_missing_item_details`, then `calculate_taxes_and_totals`), so the portal shows and orders at
the rate the team would get for that customer. The portal never prices from Selling Settings'
default list (Standard Selling): a customer without a list of their own gets no prices, and when
ERPNext's "fallback to default price list" is switched on, a rate is accepted only if it came from
the customer's own list or a Rate pricing rule.

Listing prices are cached per customer and price list, under a version that every change to the
prices, rules or listed items they depend on replaces (see `clear_cache`). A change to the customer's
price list, group or territory gives them a new cache key instead.
"""

import hashlib
from contextlib import contextmanager
from dataclasses import dataclass

import frappe
from frappe.utils import add_days, cint, flt, nowdate

from ravi_webportal.shop.customer import get_customer
from ravi_webportal.shop.settings import get_settings
from ravi_webportal.shop.utils import elevated

# changes replace the version (see clear_cache) and the date is in the key, so this only bounds staleness
# from changes made without document events (direct database updates)
CACHE_SECONDS = 6 * 60 * 60
VERSION_KEY = "ravi_webportal:portal_pricing_version"
# fields ERPNext sets on a priced Sales Order row that a quote keeps
QUOTE_FIELDS = (
	"uom",
	"conversion_factor",
	"price_list_rate",
	"discount_percentage",
	"discount_amount",
	"rate",
	"amount",
)


@dataclass(frozen=True)
class Distributor:
	"""A signed-in distributor: their Customer and the price list ERPNext assigns them."""

	user: str
	customer: str
	customer_name: str
	customer_group: str | None
	territory: str | None
	company: str
	currency: str
	price_list: str | None


def get_distributor(user: str | None = None) -> Distributor | None:
	"""The distributor for this login, or None for guests and logins not linked to a Customer."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return None
	customer = get_customer(user)
	if not customer:
		return None
	row = frappe.db.get_value(
		"Customer",
		customer,
		["customer_name", "customer_group", "territory", "default_price_list"],
		as_dict=True,
	)
	company = get_settings().company
	currency = frappe.get_cached_value("Company", company, "default_currency")
	return Distributor(
		user=user,
		customer=customer,
		customer_name=row.customer_name or customer,
		customer_group=row.customer_group,
		territory=row.territory,
		company=company,
		currency=currency,
		price_list=assigned_price_list(row, currency),
	)


def assigned_price_list(customer, currency: str) -> str | None:
	"""ERPNext's order (Customer, then Customer Group) without its last step, the Selling
	Settings default: a list counts only when it is enabled, for selling and in the company's
	currency."""
	group_list = (
		frappe.get_cached_value("Customer Group", customer.customer_group, "default_price_list")
		if customer.customer_group
		else None
	)
	for price_list in (customer.default_price_list, group_list):
		if is_usable_price_list(price_list, currency):
			return price_list
	return None


def is_usable_price_list(price_list: str | None, currency: str) -> bool:
	if not price_list:
		return False
	details = frappe.get_cached_value("Price List", price_list, ["enabled", "selling", "currency"], as_dict=True)
	return bool(details and details.enabled and details.selling and details.currency == currency)


# pricing


def new_order(distributor: Distributor, transaction_date: str | None = None):
	"""An unsaved Sales Order for this distributor that ERPNext can price."""
	settings = get_settings()
	date = transaction_date or nowdate()
	so = frappe.new_doc("Sales Order")
	so.update(
		{
			"company": distributor.company,
			"customer": distributor.customer,
			"customer_name": distributor.customer_name,
			"customer_group": distributor.customer_group,
			"territory": distributor.territory,
			"order_type": "Shopping Cart",
			"transaction_date": date,
			"delivery_date": add_days(date, cint(settings.delivery_days) or 3),
			"selling_price_list": distributor.price_list,
			"currency": distributor.currency,
			"price_list_currency": distributor.currency,
			"conversion_rate": 1,
			"plc_conversion_rate": 1,
			# the rules are what makes a distributor's price: never skip them
			"ignore_pricing_rule": 0,
		}
	)
	return so


def add_row(so, item_code: str, qty: int, warehouse: str | None = None):
	"""A row with only what the distributor chose. ERPNext fills in the UOM (the item's Sales
	UOM, else its stock UOM), the conversion factor and every price field."""
	return so.append(
		"items",
		{"item_code": item_code, "qty": qty, "delivery_date": so.delivery_date, "warehouse": warehouse},
	)


@contextmanager
def pricing_access():
	"""ERPNext checks that the session user may read each Item while it prices a row, which
	website users may not. The order being priced is the distributor's own, built here from items
	the catalogue has already checked, so it is priced as Administrator, as checkout saves it."""
	if frappe.session.user == "Administrator":
		yield
	else:
		with elevated():
			yield


def price_order(so) -> list:
	"""Price every row the way Desk does, and return the rows that have no price for this
	customer. Rows ERPNext refuses (an item past its end of life, say) are unpriced too."""
	messages = list(frappe.local.message_log)
	try:
		with pricing_access():
			try:
				so.set_missing_item_details()
				so.calculate_taxes_and_totals()
			except frappe.ValidationError:
				return price_rows_one_by_one(so)
			return [row for row in so.items if not has_own_price(so, row)]
	finally:
		# ERPNext's notes about rules and prices are for Desk users, not distributors
		frappe.local.message_log = messages


def price_rows_one_by_one(so) -> list:
	rows, unpriced = list(so.items), []
	for row in rows:
		so.set("items", [row])
		try:
			so.set_missing_item_details()
			so.calculate_taxes_and_totals()
			if not has_own_price(so, row):
				unpriced.append(row)
		except frappe.ValidationError:
			unpriced.append(row)
	so.set("items", rows)
	return unpriced


def drop_rows(so, rows: list) -> None:
	"""Take unpriced rows off the order and total what is left."""
	so.set("items", [row for row in so.items if not any(row is other for other in rows)])
	if so.items:
		so.calculate_taxes_and_totals()


def has_own_price(so, row) -> bool:
	if flt(row.rate) <= 0 or flt(row.price_list_rate) <= 0:
		return False
	if not frappe.get_single_value("Selling Settings", "fallback_to_default_price_list"):
		return True
	# ERPNext may have taken this rate from Standard Selling: accept it only from the customer's list
	return list_price_exists(so, row) or has_rate_rule(row)


def list_price_exists(so, row) -> bool:
	from erpnext.stock.get_item_details import get_price_list_rate_for

	ctx = frappe._dict(
		price_list=so.selling_price_list,
		customer=so.customer,
		uom=row.uom,
		stock_uom=row.stock_uom,
		conversion_factor=row.conversion_factor,
		qty=row.qty,
		transaction_date=so.transaction_date,
	)
	template = frappe.get_cached_value("Item", row.item_code, "variant_of")
	return any(
		get_price_list_rate_for(ctx, code) is not None for code in (row.item_code, template) if code
	)


def has_rate_rule(row) -> bool:
	from erpnext.accounts.doctype.pricing_rule.utils import get_applied_pricing_rules

	return any(
		frappe.get_cached_value("Pricing Rule", rule, "rate_or_discount") == "Rate"
		for rule in get_applied_pricing_rules(row.pricing_rules)
	)


def quote_from_row(row) -> dict:
	quote = {field: flt(row.get(field)) for field in QUOTE_FIELDS if field != "uom"}
	quote.update(
		{
			"uom": row.uom or row.stock_uom,
			"stock_uom": row.stock_uom,
			"qty": flt(row.qty),
			"pricing_rules": row.pricing_rules or "",
		}
	)
	return quote


class PriceBook:
	"""Prices for one distributor, for listing: each item priced on its own at a quantity.

	The cart and the order are priced together on one Sales Order instead (see `price_order`),
	so rules that look at the whole order apply there.
	"""

	def __init__(self, distributor: Distributor | None):
		self.distributor = distributor
		self.quotes: dict[str, dict | None] = {}
		self.cache_key = cache_key(distributor) if distributor and distributor.price_list else None

	def quote(self, item_code: str, qty: int = 1) -> dict | None:
		return self.quote_many([(item_code, qty)])[quote_key(item_code, qty)]

	def quote_many(self, wanted: list[tuple[str, int]]) -> dict[str, dict | None]:
		"""quote_key(item_code, qty) -> the price ERPNext gives this distributor, or None."""
		keys = {quote_key(code, qty): (code, max(cint(qty), 1)) for code, qty in wanted}
		if not self.cache_key:
			return dict.fromkeys(keys)
		missing = [key for key in keys if key not in self.quotes]
		if missing:
			self.quotes.update(self.load(missing, keys))
		return {key: self.quotes[key] for key in keys}

	def load(self, missing: list[str], keys: dict) -> dict:
		cached = frappe.cache.get_value(self.cache_key) or {}
		found = {key: cached[key] for key in missing if key in cached}
		to_price = [keys[key] for key in missing if key not in cached]
		if to_price:
			found.update(self.price(to_price))
			cached.update(found)
			frappe.cache.set_value(self.cache_key, cached, expires_in_sec=CACHE_SECONDS)
		return found

	def price(self, lines: list[tuple[str, int]]) -> dict:
		so = new_order(self.distributor)
		quotes = {}
		with pricing_access():
			for code, qty in lines:
				so.set("items", [])
				row = add_row(so, code, qty)
				unpriced = price_order(so)
				quotes[quote_key(code, qty)] = None if unpriced else quote_from_row(row)
		return quotes


def quote_key(item_code: str, qty) -> str:
	return f"{item_code}|{max(cint(qty), 1)}"


def cache_key(distributor: Distributor) -> str:
	"""One key per customer, so one distributor's prices can never be served to another; the
	price list, group and territory are in it too, as they decide which prices and rules apply."""
	parts = (
		pricing_version(),
		nowdate(),
		distributor.company,
		distributor.customer,
		distributor.price_list,
		distributor.customer_group or "",
		distributor.territory or "",
	)
	digest = hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:32]
	return f"ravi_webportal:portal_prices:{digest}"


def pricing_version() -> str:
	version = frappe.cache.get_value(VERSION_KEY)
	if not version:
		version = frappe.generate_hash(length=10)
		frappe.cache.set_value(VERSION_KEY, version)
	return version


def clear_cache(doc=None, method=None, *args) -> None:
	"""Every cached distributor price is dropped at once: hooked to the documents prices depend on
	(Price List, Customer Group, Item Group, settings), and through the filters below to Items, Item
	Prices and Pricing Rules. Customers need no hook: their price list, group and territory are in
	the cache key. after_rename handlers also get the old and new names, hence *args."""
	frappe.cache.set_value(VERSION_KEY, frappe.generate_hash(length=10))


def clear_cache_for_item(doc, method=None, *args) -> None:
	"""Items are saved all day; only a listed product, or a size of one, is priced on the portal."""
	if any(is_portal_item(item) for item in (doc, doc.get_doc_before_save())):
		clear_cache()


def clear_cache_for_item_price(doc, method=None, *args) -> None:
	"""Buying prices, and prices of items the portal does not list, change no distributor price."""
	for price in (doc, doc.get_doc_before_save()):
		if price and price.selling and is_portal_item_code(price.item_code):
			clear_cache()
			return


def clear_cache_for_pricing_rule(doc, method=None, *args) -> None:
	if any(rule and rule.selling for rule in (doc, doc.get_doc_before_save())):
		clear_cache()


def is_portal_item(item) -> bool:
	if not item:
		return False
	return bool(item.get("ravi_show_on_webportal")) or is_portal_item_code(item.get("variant_of"))


def is_portal_item_code(item_code: str | None) -> bool:
	"""An Item with Show on Webportal ticked, or a size (variant) of one."""
	if not item_code:
		return False
	row = frappe.db.get_value("Item", item_code, ["ravi_show_on_webportal", "variant_of"], as_dict=True)
	if not row:
		return False
	return bool(row.ravi_show_on_webportal) or bool(
		row.variant_of and frappe.db.get_value("Item", row.variant_of, "ravi_show_on_webportal")
	)
