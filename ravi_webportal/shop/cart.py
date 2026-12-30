import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.utils import cint, cstr, flt

from ravi_webportal.shop import pricing
from ravi_webportal.shop.catalog import PLACEHOLDER_IMAGE, Catalog, card_price
from ravi_webportal.shop.orders import calculate, editing_state, make_sales_order, summarize_totals
from ravi_webportal.shop.utils import money, require_login

# a page sends every change made within its debounce window in one call
MAX_CHANGES = 50
# a typed quantity above this is a typing mistake rather than an order (there is no per-item cap)
MAX_ACCEPTED_QTY = 100_000
SAVE_ATTEMPTS = 3


def not_editing() -> dict:
	"""Values that make a cart a new order again, not the edit of a draft (checkout.py). A new dict each
	time, as `frappe.db.set_value` adds its own timestamp to the one it is given."""
	return {"editing_order": None, "editing_version": None}


def session_user() -> str | None:
	return None if frappe.session.user == "Guest" else frappe.session.user


def find_cart(user: str, for_update: bool = False) -> str | None:
	return frappe.db.get_value(
		"Ravi Cart",
		{"user": user, "status": "Open"},
		"name",
		order_by="modified desc",
		for_update=for_update,
	)


def get_cart(create: bool = False, for_update: bool = False):
	"""The signed-in user's open cart. Guests have none: ordering needs a distributor login."""
	user = session_user()
	name = find_cart(user, for_update) if user else None
	if name:
		return frappe.get_doc("Ravi Cart", name)
	if not create:
		return None
	if not user:
		frappe.throw(_("Please log in to order."), frappe.PermissionError)
	cart = frappe.new_doc("Ravi Cart")
	cart.update({"user": user, "status": "Open"})
	cart.insert(ignore_permissions=True)
	return cart


def lock_cart(user: str) -> None:
	"""Serialise one user's cart changes. The User row is the lock because it exists before the
	first cart does: two tabs adding their first item at once would otherwise each create a cart."""
	frappe.db.get_value("User", user, "name", for_update=True)


def delete_order_cart(order, method=None) -> None:
	"""Delete a Sales Order's used cart along with the order (doc event). The cart only matters while
	its order exists, and the link between the two would otherwise stop either from being deleted."""
	for name in frappe.get_all("Ravi Cart", filters={"sales_order": order.name}, pluck="name"):
		frappe.delete_doc("Ravi Cart", name, force=True, ignore_permissions=True, delete_permanently=True)
	# an open cart that was editing it keeps its items, as a new order
	frappe.db.set_value("Ravi Cart", {"editing_order": order.name}, not_editing())
	# the deleted order's saved copy must not name the cart, or Frappe could not restore it
	order.ravi_cart = None


def cart_quantities(cart=None) -> dict:
	"""{count, quantities} of this cart, or of the signed-in user's open cart."""
	lines = [(row.item_code, row.qty) for row in cart.items] if cart else open_cart_lines()
	quantities = {code: cint(qty) for code, qty in lines}
	return {"count": sum(quantities.values()), "quantities": quantities}


def open_cart_lines() -> list[tuple[str, float]]:
	"""(item_code, qty) of the signed-in user's open cart in one query, for pages that only show
	quantities: loading the cart document takes three."""
	user = session_user()
	if not user:
		return []
	cart, line = frappe.qb.DocType("Ravi Cart"), frappe.qb.DocType("Ravi Cart Item")
	rows = (
		frappe.qb.from_(cart)
		.join(line)
		.on((line.parent == cart.name) & (line.parenttype == "Ravi Cart"))
		.select(cart.name, line.item_code, line.qty)
		.where((cart.user == user) & (cart.status == "Open"))
		.orderby(cart.modified, order=Order.desc)
		.orderby(line.idx)
	).run()
	# the newest open cart, as find_cart picks; a user has one (lock_cart serialises its creation)
	return [(code, qty) for name, code, qty in rows if name == rows[0][0]]


def find_row(cart, item_code: str):
	return next((row for row in cart.items if row.item_code == item_code), None) if cart else None


class CartView:
	"""The cart's lines and totals, priced again by ERPNext on every read: the lines that can be
	ordered go on one unsaved Sales Order for the distributor, exactly as checkout will save it."""

	def __init__(self, cart, catalog: Catalog | None = None):
		self.cart = cart
		self.catalog = catalog or Catalog()
		rows = cart.items if cart else []
		items = self.catalog.cart_line_items([row.item_code for row in rows])
		self.lines = [self.line(row, items.get(row.item_code)) for row in rows]
		self.order = self.price_lines()

	def line(self, row, item) -> dict:
		if not item:
			return self.unavailable_line(row)
		qty = cint(row.qty)
		size = self.catalog.size(item, qty)
		parent = self.catalog.template_of(item)
		message = "" if size["can_buy"] else size["availability"]
		return {
			"item_code": item.name,
			"item_name": parent.item_name if parent else item.item_name,
			"size": size["label"] if (parent or item.ravi_pack_size) else "",
			"url": self.catalog.section_url((parent or item).item_group),
			"image": item.image or (parent.image if parent else None) or PLACEHOLDER_IMAGE,
			"qty": qty,
			"uom": size["uom"],
			"can_buy": size["can_buy"],
			"rate": 0,
			"rate_label": "",
			"amount": 0,
			"amount_label": "",
			"valid": not message,
			"message": message,
		}

	@staticmethod
	def unavailable_line(row) -> dict:
		return {
			"item_code": row.item_code,
			"item_name": row.item_name or row.item_code,
			"size": "",
			"url": "",
			"image": PLACEHOLDER_IMAGE,
			"qty": cint(row.qty),
			"uom": "",
			"can_buy": False,
			"rate": 0,
			"rate_label": "",
			"amount": 0,
			"amount_label": "",
			"valid": False,
			"message": _("This product is no longer available."),
		}

	def price_lines(self):
		"""Put the orderable lines on a Sales Order that ERPNext prices, and copy its rates back;
		a line ERPNext finds no price for can't be ordered."""
		distributor = self.catalog.distributor
		lines = self.order_lines()
		if not (lines and distributor and distributor.price_list):
			return None
		so = make_sales_order(lines, distributor, editing_order=self.cart.editing_order)
		unpriced = {row.item_code for row in so.flags.unpriced_rows}
		if unpriced:
			pricing.drop_rows(so, so.flags.unpriced_rows)
		calculate(so)
		rows = {row.item_code: row for row in so.items}
		for line in lines:
			if line["item_code"] in unpriced:
				line.update({"valid": False, "can_buy": False, "message": self.catalog.unpriced_message()})
				continue
			row = rows[line["item_code"]]
			line.update(
				{
					"uom": row.uom,
					"rate": flt(row.rate),
					"rate_label": money(row.rate, so.currency),
					"amount": flt(row.amount),
					"amount_label": money(row.amount, so.currency),
				}
			)
		return so if so.items else None

	@property
	def can_checkout(self) -> bool:
		return bool(self.lines) and all(line["valid"] for line in self.lines) and self.order is not None

	def order_lines(self) -> list[dict]:
		return [line for line in self.lines if line["valid"]]

	def totals(self) -> dict:
		if self.order is None:
			zero = money(0, self.catalog.currency)
			return {
				"currency": self.catalog.currency,
				"subtotal": 0,
				"subtotal_label": zero,
				"shipping": 0,
				"shipping_label": zero,
				"tax": 0,
				"tax_label": zero,
				"grand_total": 0,
				"grand_total_label": zero,
				"charges": [],
			}
		return summarize_totals(self.order)

	def as_dict(self) -> dict:
		distributor = self.catalog.distributor
		editing = editing_state(self.cart, distributor.customer if distributor else None)
		return {
			"lines": self.lines,
			"count": sum(line["qty"] for line in self.lines),
			"totals": self.totals(),
			"can_checkout": self.can_checkout and not (editing and editing["problem"]),
			"editing": editing,
		}


def set_quantities(quantities) -> dict:
	"""Set exact cart quantities, {item_code: qty}, as the - and + buttons and quantity boxes ask.

	0 removes the line. Any quantity up to MAX_ACCEPTED_QTY may be ordered, in stock or not. An item
	that may no longer be ordered (no price for the distributor, or no longer sold) can be lowered or
	removed but not raised; each such refusal is reported in `adjusted`, so the page can show the
	number the cart really holds.
	"""
	user = require_login()
	wanted = clean_quantities(quantities)
	for attempt in range(SAVE_ATTEMPTS):
		try:
			return apply_quantities(user, wanted)
		except frappe.TimestampMismatchError, frappe.QueryDeadlockError:
			# another tab saved this cart after this request began reading it: start again from its version
			if attempt == SAVE_ATTEMPTS - 1:
				raise
			frappe.db.rollback()


def clean_quantities(quantities) -> dict[str, int]:
	if isinstance(quantities, str):
		quantities = frappe.parse_json(quantities)
	if not isinstance(quantities, dict) or not quantities:
		frappe.throw(_("Nothing to update."))
	if len(quantities) > MAX_CHANGES:
		frappe.throw(_("Too many changes at once. Please try again."))
	return {clean_item_code(code): clean_qty(qty) for code, qty in quantities.items()}


def clean_item_code(code) -> str:
	code = cstr(code).strip()
	if not code or len(code) > 140:
		frappe.throw(_("This product is not available."))
	return code


def clean_qty(qty) -> int:
	if isinstance(qty, str) and qty.strip().isdigit():
		qty = int(qty)
	elif isinstance(qty, float) and qty.is_integer():
		qty = int(qty)
	if isinstance(qty, bool) or not isinstance(qty, int) or not 0 <= qty <= MAX_ACCEPTED_QTY:
		frappe.throw(_("Please enter a valid quantity."))
	return qty


def apply_quantities(user: str, wanted: dict[str, int]) -> dict:
	lock_cart(user)
	catalog = Catalog()
	items = catalog.cart_line_items(list(wanted))
	cart = get_cart(create=any(wanted.values()), for_update=True)
	adjusted, changed = [], False
	for code, qty in wanted.items():
		row = find_row(cart, code)
		current = cint(row.qty) if row else 0
		allowed, message = allowed_qty(catalog, items.get(code), qty, current)
		if message:
			adjusted.append({"item_code": code, "qty": allowed, "message": message})
		if allowed == current:
			continue
		changed = True
		if not allowed:
			cart.remove(row)
		elif row:
			row.qty = allowed
		else:
			cart.append("items", {"item_code": code, "qty": allowed})
	if changed:
		cart.save(ignore_permissions=True)
	result = {**cart_quantities(cart), "adjusted": adjusted}
	result["prices"] = item_prices(catalog, items, result["quantities"])
	return result


def item_prices(catalog: Catalog, items: dict, quantities: dict) -> dict:
	"""The card price of each item at its new cart quantity, as ERPNext prices it: a quantity
	pricing rule can change the rate as the quantity changes."""
	prices = {}
	for code, item in items.items():
		if item:
			qty = quantities.get(code, 0)
			size = catalog.size(item, qty)
			prices[code] = card_price(size, qty, catalog.currency, catalog.unpriced_label(), catalog.prices_items)
	return prices


def allowed_qty(catalog: Catalog, item, qty: int, current: int) -> tuple[int, str]:
	"""The quantity a line may hold when `qty` is asked for, and the reason when that differs."""
	if not qty:
		return 0, ""
	size = catalog.size(item, qty) if item else None
	if not size or not size["can_buy"]:
		if qty <= current:
			return qty, ""
		return current, size["availability"] if size else _("This product is no longer available.")
	return qty, ""


def clear() -> dict:
	"""Empty the cart. A cart that was editing an order stops editing it; the order stays as it was."""
	cart = get_cart()
	if cart:
		cart.set("items", [])
		cart.update(not_editing())
		cart.save(ignore_permissions=True)
	return CartView(cart).as_dict()
