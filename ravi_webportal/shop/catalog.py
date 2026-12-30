from collections import defaultdict
from functools import cached_property

import frappe
from frappe import _
from frappe.utils import cint, cstr, escape_html, flt

from ravi_webportal.shop.pricing import PriceBook, get_distributor, quote_key
from ravi_webportal.shop.settings import get_currency, get_settings
from ravi_webportal.shop.utils import money, portal_url, slugify

PLACEHOLDER_IMAGE = "/assets/ravi_webportal/images/product-placeholder.svg"
# the Item fields the home page, the cart and the wishlist read
ITEM_FIELDS = [
	"name",
	"item_name",
	"item_group",
	"image",
	"stock_uom",
	"sales_uom",
	"has_variants",
	"variant_of",
	"ravi_pack_size",
	"ravi_display_order",
	"safety_stock",
]
UNSET_ORDER = 10**6
MAX_VARIANTS = 100
# the home page anchors each category's section as #group-<slug>
SECTION_PREFIX = "group-"
UNSET = object()


def group_order(group) -> tuple[int, int]:
	"""Webportal Display Order first, then the Item Group tree's order."""
	return cint(group.ravi_display_order) or UNSET_ORDER, group.lft


def claim_slug(base: str, taken: set) -> str:
	"""base, or base-2, base-3… when it is taken; the slug returned is taken from then on."""
	slug, counter = base, 1
	while slug in taken:
		counter += 1
		slug = f"{base}-{counter}"
	taken.add(slug)
	return slug


class Catalog:
	"""Webportal products with the signed-in distributor's prices.

	An instance lives for one request and one viewer: categories, variants and prices are loaded for
	many items at once (see `prefetch`) and reused. Prices come from ERPNext for the viewer's
	Customer (see `ravi_webportal.shop.pricing`); guests and logins without a Customer see no prices
	and cannot order. Stock does not limit ordering: every order is a draft the team confirms, so an
	item out of stock today can still be ordered, in any quantity.
	"""

	def __init__(self, distributor=UNSET):
		self.settings = get_settings()
		self.distributor = get_distributor() if distributor is UNSET else distributor
		self.prices = PriceBook(self.distributor)
		self.currency = self.distributor.currency if self.distributor else get_currency(self.settings)
		self._categories: list[dict] | None = None
		self._section_slugs: dict[str, str] | None = None
		self._placements: dict[str | None, tuple[str, str] | None] = {}
		self._variants: dict[str, list] = {}
		self._templates: dict[str, frappe._dict] = {}
		self._labels: dict[str, str] = {}

	# categories: the home page has one section for each category, a child of the root Item Group
	# (Webportal Item Groups Root) with an Item shown on the webportal anywhere under it. Inside a
	# section, products are listed sub-group by sub-group (the category's own children):
	#
	#     root → Straight Powders (section) → Coriander Powder (sub-group) → … → Item
	#
	# Items on the category itself come after its sub-groups', and Items on the root itself make a
	# section of the root's.

	def categories(self) -> list[dict]:
		"""Categories holding a listed product, ordered by their Webportal Display Order, then as in
		the Item Group tree; each with the sub-groups that hold its listed products, in that order."""
		if self._categories is None:
			held = defaultdict(set)
			for name in {product.item_group for product in self.listed_products}:
				place = self.placement(name)
				if place:
					held[place[0]].add(place[1])
			groups = sorted((self.tree[name] for name in held), key=group_order)
			taken = set()
			self._categories = [self.category_info(group, taken, held[group.name]) for group in groups]
		return self._categories

	@cached_property
	def root_bounds(self) -> tuple[int, int]:
		return frappe.get_cached_value("Item Group", self.settings.root_item_group, ["lft", "rgt"])

	@cached_property
	def tree(self) -> dict[str, frappe._dict]:
		"""The root Item Group and every group under it, by name."""
		lft, rgt = self.root_bounds
		rows = frappe.get_all(
			"Item Group",
			filters={"lft": (">=", lft), "rgt": ("<=", rgt)},
			fields=["name", "item_group_name", "parent_item_group", "ravi_slug", "ravi_display_order", "lft"],
		)
		return {row.name: row for row in rows}

	def placement(self, item_group: str | None) -> tuple[str, str] | None:
		"""(category, sub-group) for an Item Group under the root: the root's child it is or sits
		under, and that category's child it is or sits under. A category is its own sub-group, and
		the root is both. None for a group outside the root."""
		if item_group not in self._placements:
			self._placements[item_group] = self._place(item_group)
		return self._placements[item_group]

	def _place(self, item_group: str | None) -> tuple[str, str] | None:
		root = self.settings.root_item_group
		path = []  # from the group up to the root: [group, …, sub-group, category, root]
		name = item_group
		while name in self.tree:
			path.append(name)
			if name == root:
				break
			name = self.tree[name].parent_item_group
		if not path or path[-1] != root:
			return None
		if len(path) == 1:
			return root, root
		category = path[-2]
		return category, path[-3] if len(path) > 2 else category

	def category_info(self, group, taken: set, subgroups=()) -> dict:
		"""A section's label, anchor and sub-groups in order; two Item Groups whose names make the
		same slug get -2, -3."""
		slug = claim_slug(group.ravi_slug or slugify(group.name) or "group", taken)
		return {
			"name": group.name,
			"label": group.item_group_name,
			"slug": slug,
			"anchor": SECTION_PREFIX + slug,
			"url": f"{portal_url()}#{SECTION_PREFIX}{slug}",
			"subgroups": self.subgroup_order(group.name, subgroups),
		}

	def subgroup_order(self, category: str, names) -> list[str]:
		"""A section's sub-groups in display order, the category itself (its own Items) last."""
		return sorted(names, key=lambda name: (name == category, group_order(self.tree[name])))

	def section_slugs(self) -> dict[str, str]:
		"""Item Group -> the slug of the home page section its products are in."""
		if self._section_slugs is None:
			slugs = {category["name"]: category["slug"] for category in self.categories()}
			self._section_slugs = {
				name: slugs[place[0]]
				for name in self.tree
				if (place := self.placement(name)) and place[0] in slugs
			}
		return self._section_slugs

	# eligibility

	@cached_property
	def requires_safety_stock(self) -> bool:
		return bool(cint(self.settings.require_safety_stock))

	@cached_property
	def hides_unpriced(self) -> bool:
		"""A distributor with a price list sees only what it prices, unless the settings show the
		rest as Price Unavailable. Without a list (or a login) every product is shown unpriced."""
		return bool(cint(self.settings.hide_unpriced_products) and self.prices_items)

	def with_safety_stock(self, filters: dict) -> dict:
		"""Add the portal's Safety Stock rule to Item filters: only Items whose Safety Stock in Item
		Master is above zero are shown or sold (an empty Safety Stock is stored as 0)."""
		if self.requires_safety_stock:
			filters["safety_stock"] = (">", 0)
		return filters

	def listed_filters(self, **filters) -> dict:
		return self.with_safety_stock(
			{"disabled": 0, "is_sales_item": 1, "ravi_show_on_webportal": 1, **filters}
		)

	def has_safety_stock(self, item) -> bool:
		return not self.requires_safety_stock or flt(item.safety_stock) > 0

	@cached_property
	def listed_products(self) -> list:
		"""Listed products under the root: Items without sizes and the templates of Items with sizes.
		The categories and the home page's cards both come from this one query."""
		filters = self.listed_filters(variant_of=("is", "not set"), item_group=("in", list(self.tree)))
		return frappe.get_all("Item", filters=filters, fields=ITEM_FIELDS, limit=1000)

	def section_url(self, item_group: str) -> str:
		slug = self.section_slugs().get(item_group)
		return f"{portal_url()}#{SECTION_PREFIX}{slug}" if slug else portal_url()

	# the home page: every item that can be ordered, once, in its category's section

	def sellable(self) -> list:
		"""Every Item a distributor orders: listed Items without sizes, and each size (variant) of
		a listed product with sizes. Templates themselves are never sold."""
		products = self.listed_products
		for product in products:
			self._templates[product.name] = product
		self.load_variants([product.name for product in products if product.has_variants])
		items = []
		for product in products:
			items.extend(self._variants[product.name] if product.has_variants else [product])
		items.sort(key=self.sellable_order)
		return items

	def sellable_order(self, item):
		listed = self.template_of(item) or item
		return (
			cint(listed.ravi_display_order) or UNSET_ORDER,
			cstr(listed.item_name).lower(),
			cint(item.ravi_display_order) if item.variant_of else 0,
			cstr(item.item_name).lower(),
		)

	def sections(self, quantities: dict | None = None) -> list[dict]:
		"""The categories' sections in display order, each with every item it sells (priced at the
		quantity in the cart, else 1), sub-group by sub-group. Sections with nothing to show this
		viewer are left out."""
		quantities = quantities or {}
		items = self.sellable()
		self.prefetch(items, quantities)
		slugs = self.section_slugs()
		members = defaultdict(list)
		for item in items:
			if self.hides_unpriced and not self.price(item, quantities.get(item.name)):
				continue
			slug = slugs.get(self.listed_group(item))
			if slug:
				members[slug].append(item)
		sections = []
		for category in self.categories():
			rows = members.get(category["slug"])
			if not rows:
				continue
			subgroup_of = {row.name: self.placement(self.listed_group(row))[1] for row in rows}
			order = {name: index for index, name in enumerate(category["subgroups"])}
			rows.sort(key=lambda row: order.get(subgroup_of[row.name], len(order)))  # stable: keeps item order
			products = [self.describe_item(row, quantities.get(row.name)) for row in rows]
			sections.append({**category, "products": products, "total": len(rows)})
		return sections

	def listed_group(self, item) -> str:
		"""The Item Group of the product an orderable Item belongs to (a variant's is its template's)."""
		return (self.template_of(item) or item).item_group

	def describe_item(self, item, qty=None) -> dict:
		"""One orderable Item as a home page card."""
		listed = self.template_of(item) or item
		size = self.size(item, qty)
		pack_size = item.ravi_pack_size or (self.attribute_label(item) if item.variant_of else "")
		return {
			"item_code": item.name,
			"item_name": listed.item_name if item.variant_of else item.item_name,
			"pack_size": pack_size or "",
			"image": item.image or listed.image or PLACEHOLDER_IMAGE,
			"category": listed.item_group,
			"url": self.section_url(listed.item_group),
			"price": size["price"],
			"price_label": size["price_label"],
			"mrp_label": size["mrp_label"],
			"uom": size["uom"] or item.stock_uom or "",
			"has_price": size["price"] is not None,
			"can_buy": size["can_buy"],
			"availability": size["availability"],
			"cart_item_code": item.name,
		}

	def products_for_codes(self, codes: list[str]) -> list[dict]:
		"""Orderable Items for these codes, in the order given (wishlists)."""
		items = self.cart_line_items(codes)
		return [self.describe_item(items[code]) for code in codes if items.get(code)]

	# sizes and prices

	def prefetch(self, items, quantities: dict | None = None) -> None:
		"""Load variants, attribute labels and prices for many items in a few queries."""
		self.load_variants([item.name for item in items if item.has_variants])
		sellable = [item for item in items if not item.has_variants]
		sellable += [variant for item in items if item.has_variants for variant in self._variants[item.name]]
		if not sellable:
			return
		self.load_labels([item.name for item in sellable if item.variant_of and not item.ravi_pack_size])
		quantities = quantities or {}
		self.prices.quote_many([(item.name, quantities.get(item.name) or 1) for item in sellable])

	def size(self, item, qty=None) -> dict:
		"""What one Item costs this distributor at `qty` (1 when not given). Anything priced for
		them can be ordered, whatever the stock; `availability` says why an unpriced one can't."""
		price = self.price(item, qty)
		return {
			"item_code": item.name,
			"label": item.ravi_pack_size or self.attribute_label(item) or item.item_name,
			"price": price["rate"] if price else None,
			"price_label": price["label"] if price else "",
			"mrp_label": price["mrp_label"] if price else "",
			"uom": price["uom"] if price else "",
			"can_buy": bool(price),
			"availability": "" if price else self.unpriced_message(),
			"image": item.image or "",
		}

	def unpriced_message(self) -> str:
		if not self.distributor:
			if frappe.session.user == "Guest":
				return _("Log in to see your price.")
			return _("Your login is not linked to a distributor account yet. Please contact us.")
		if not self.distributor.price_list:
			return _("No price list is assigned to your account yet. Please contact us.")
		return _("This product has no price for your account yet. Please contact us.")

	@property
	def prices_items(self) -> bool:
		"""Whether this viewer gets prices at all (a distributor with a price list)."""
		return bool(self.distributor and self.distributor.price_list)

	def unpriced_label(self) -> str:
		"""What a card shows in place of a price."""
		if not self.distributor and frappe.session.user == "Guest":
			return _("Log in to see your price")
		return _("Price Unavailable")

	def load_variants(self, templates: list[str]) -> None:
		missing = [name for name in templates if name not in self._variants]
		if not missing:
			return
		by_template = defaultdict(list)
		filters = self.with_safety_stock({"variant_of": ("in", missing), "disabled": 0, "is_sales_item": 1})
		for variant in frappe.get_all("Item", filters=filters, fields=ITEM_FIELDS):
			by_template[variant.variant_of].append(variant)
		for name in missing:
			variants = by_template[name]
			variants.sort(
				key=lambda variant: (cint(variant.ravi_display_order) or UNSET_ORDER, variant.item_name)
			)
			self._variants[name] = variants[:MAX_VARIANTS]

	def attribute_label(self, item) -> str:
		if not item.variant_of:
			return ""
		self.load_labels([item.name])
		return self._labels[item.name]

	def load_labels(self, codes: list[str]) -> None:
		missing = [code for code in codes if code not in self._labels]
		if not missing:
			return
		values = defaultdict(list)
		for row in frappe.get_all(
			"Item Variant Attribute",
			filters={"parent": ("in", missing), "parenttype": "Item"},
			fields=["parent", "attribute_value"],
			order_by="idx",
		):
			if row.attribute_value:
				values[row.parent].append(row.attribute_value)
		for code in missing:
			self._labels[code] = " / ".join(values[code])

	def price(self, item, qty=None) -> dict | None:
		"""The distributor's price for one unit at this quantity, from ERPNext (see PriceBook)."""
		quote = self.prices.quote_many([(item.name, qty or 1)])[quote_key(item.name, qty or 1)]
		return self.price_info(quote)

	def price_info(self, quote: dict | None) -> dict | None:
		if not quote or flt(quote["rate"]) <= 0:
			return None
		rate, list_rate = flt(quote["rate"]), flt(quote["price_list_rate"])
		return {
			"rate": rate,
			"label": money(rate, self.currency),
			# the list price, shown struck through when a pricing rule lowers it
			"mrp_label": money(list_rate, self.currency) if list_rate > rate else "",
			"uom": quote["uom"],
			"conversion_factor": flt(quote["conversion_factor"]) or 1,
		}

	# cart

	def cart_line_items(self, codes: list[str]) -> dict:
		"""Item code -> the Item a cart line may hold (a sales Item that is, or belongs to, a listed
		webportal product, and passes the Safety Stock rule along with its product), or None."""
		codes = list(dict.fromkeys(codes))
		if not codes:
			return {}
		rows = frappe.get_all(
			"Item",
			filters={"name": ("in", codes)},
			fields=[*ITEM_FIELDS, "disabled", "is_sales_item", "ravi_show_on_webportal"],
		)
		self.load_templates([row.variant_of for row in rows if row.variant_of])
		items = {}
		for row in rows:
			listed = self._templates.get(row.variant_of) if row.variant_of else row
			if (
				listed
				and not row.has_variants
				and not cint(row.disabled)
				and not cint(listed.disabled)
				and cint(row.is_sales_item)
				and cint(listed.is_sales_item)
				and cint(listed.ravi_show_on_webportal)
				and self.has_safety_stock(row)
				and self.has_safety_stock(listed)
			):
				items[row.name] = row
		return {code: items.get(code) for code in codes}

	def cart_line_item(self, item_code: str):
		return self.cart_line_items([item_code]).get(item_code)

	def template_of(self, item):
		"""The template (product) row of a variant, loaded by `sellable` or `cart_line_items`."""
		return self._templates.get(item.variant_of) if item.variant_of else None

	def load_templates(self, names: list[str]) -> None:
		missing = list({name for name in names if name not in self._templates})
		if not missing:
			return
		for row in frappe.get_all(
			"Item",
			filters={"name": ("in", missing)},
			fields=[*ITEM_FIELDS, "disabled", "is_sales_item", "ravi_show_on_webportal"],
		):
			self._templates[row.name] = row


def card_price(size: dict, qty: int, currency: str, unpriced_label: str, explain_unpriced: bool = True) -> dict:
	"""How a product card shows an Item's price at the quantity in the cart (`size` is a
	`Catalog.size` or `Catalog.describe_item` result). Values are escaped for binding as HTML.
	`explain_unpriced` adds the reason under a missing price; leave it off when the page already
	says why nothing is priced (guests, logins without a distributor or a price list)."""
	priced = size["price"] is not None
	qty = cint(qty)
	note = "" if size["can_buy"] or not (priced or explain_unpriced) else escape_html(size["availability"])
	return {
		"price_text": size["price_label"] if priced else escape_html(unpriced_label),
		"unit_label": f"/ {escape_html(size['uom'])}" if priced and size["uom"] else "",
		"mrp_label": size["mrp_label"] if priced else "",
		"subtotal_text": _("Subtotal {0}").format(money(flt(size["price"]) * qty, currency))
		if priced and qty
		else "",
		"has_price": "1" if priced else "0",
		"can_buy": "1" if size["can_buy"] else "0",
		"note": note,
	}


def validate_item_group(doc, method=None):
	# an empty slug is made from the Item Group's name when its section is shown
	if doc.get("ravi_slug"):
		doc.ravi_slug = slugify(doc.ravi_slug)
