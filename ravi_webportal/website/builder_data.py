"""Page data for the Ravi Builder pages (Builder's `builder_page_data` hook).

Bindings read these keys as `ravi_webportal.<key>`. Bound text renders as raw HTML, so every
value that comes from a document is escaped here, except Text Editor content (sanitised on save).

Every portal page (under /dealer) gets `nav` for the header (the Item Groups on the home page and the distributor's
outstanding balance). It is the viewer's own data, so Builder renders these pages per request:
it never caches a page that has page data.
"""

from functools import cached_property

import frappe
from frappe.utils import escape_html

from ravi_webportal.shop import invoices
from ravi_webportal.shop import wishlist as saved
from ravi_webportal.shop.cart import cart_quantities
from ravi_webportal.shop.catalog import Catalog, card_price
from ravi_webportal.shop.pricing import get_distributor
from ravi_webportal.shop.settings import products_per_group
from ravi_webportal.shop.utils import PORTAL_ROUTE

class PageContext:
	"""What a page's data is built from: the viewer, their cart and the catalogue priced for them,
	each loaded once per render and only when a page needs it."""

	@cached_property
	def distributor(self):
		return get_distributor()

	@cached_property
	def catalog(self) -> Catalog:
		return Catalog(self.distributor)

	@cached_property
	def quantities(self) -> dict:
		return cart_quantities()["quantities"]

	@cached_property
	def sections(self) -> list[dict]:
		return self.catalog.sections(self.quantities)

	@cached_property
	def outstanding(self) -> dict | None:
		if not self.distributor:
			return None
		return invoices.outstanding_balance(self.distributor.customer, self.distributor.company)


def get_page_data(page) -> dict:
	route = (page.route or "").strip("/")
	# Builder asks every app about every page, and never caches a page that gets data: the Ravi
	# Products website's pages get none from the portal, so they stay cached
	if not is_portal_route(route):
		return {}
	ensure_csrf_token()
	context = PageContext()
	provider = PROVIDERS.get(route)
	data = provider(context) if provider else {}
	data["nav"] = nav(context)
	return data


def is_portal_route(route: str) -> bool:
	return route == PORTAL_ROUTE or route.startswith(PORTAL_ROUTE + "/")


def ensure_csrf_token() -> None:
	"""Website sessions started through /api/method/login carry no CSRF token, so Frappe skips
	CSRF validation for them. Creating one here makes Frappe enforce the header (which the
	storefront's scripts always send) for every POST from this browser session."""
	if frappe.session.user != "Guest" and getattr(frappe.local, "session_obj", None):
		frappe.sessions.get_csrf_token()


def nav(context: PageContext) -> dict:
	"""The header: who is signed in, and what they owe."""
	return account_state(context)


def account_state(context: PageContext) -> dict:
	distributor, outstanding = context.distributor, context.outstanding
	signed_in = frappe.session.user != "Guest"
	return {
		"is_distributor": bool(distributor),
		"is_guest": not signed_in,
		"is_unlinked": signed_in and not distributor,
		"customer_name": escape_html(distributor.customer_name) if distributor else "",
		"outstanding_caption": f"Distributor {outstanding['label']}" if outstanding else "",
		"outstanding_amount": outstanding["amount_label"] if outstanding else "",
		"outstanding_state": ("advance" if outstanding["is_advance"] else "due") if outstanding else "",
	}


def price_notice(context: PageContext) -> str:
	"""Why a signed-in distributor sees no prices: no price list is assigned to them."""
	distributor = context.distributor
	if not distributor or distributor.price_list:
		return ""
	return escape_html(context.catalog.unpriced_message())


TILE_COLOURS = ["#FBF3E4", "#FDEBE4", "#E9F5E6", "#EFECFA"]


def line_icon(paths: str) -> str:
	return (
		'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"'
		f' stroke-linejoin="round" aria-hidden="true" focusable="false">{paths}</svg>'
	)


# line icons for the categories the app installs, by their slug
CATEGORY_ICONS = {
	"straight-powders": line_icon(
		'<path d="M2.5 17.5h19"/><path d="M4.5 17.5c.6-3.6 3.4-6.3 7.5-6.3s6.9 2.7 7.5 6.3"/><path d="M8.5 11.9c.3-2 1.7-3.4 3.5-3.4s3.2 1.4 3.5 3.4"/>'
	),
	"blended-masalas": line_icon(
		'<path d="M3 11h18"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M9 21h6"/><path d="M12 18v3"/><path d="m13.5 9.5 6-6.5"/>'
	),
	"pickles-pastes": line_icon(
		'<path d="M8 2.5h8"/><path d="M9 2.5v2.5"/><path d="M15 2.5v2.5"/><rect x="5" y="5" width="14" height="16.5" rx="3"/><path d="M5 10h14"/>'
	),
	"whole-spices": line_icon(
		'<ellipse cx="6.5" cy="7" rx="3.2" ry="2" transform="rotate(-35 6.5 7)"/><ellipse cx="15" cy="6" rx="2.2" ry="3.4" transform="rotate(25 15 6)"/><ellipse cx="9" cy="16" rx="3.4" ry="2.2" transform="rotate(20 9 16)"/><ellipse cx="18" cy="15" rx="2" ry="3.2" transform="rotate(-20 18 15)"/>'
	),
	"hair-care": line_icon(
		'<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5S5 13 5 15a7 7 0 0 0 7 7z"/>'
	),
	"sona-masoori-rice": line_icon(
		'<path d="M2 22 16 8"/><path d="M3.5 12.5 5 11l1.5 1.5a3.5 3.5 0 0 1 0 5L5 19l-1.5-1.5a3.5 3.5 0 0 1 0-5z"/><path d="M7.5 8.5 9 7l1.5 1.5a3.5 3.5 0 0 1 0 5L9 15l-1.5-1.5a3.5 3.5 0 0 1 0-5z"/><path d="M11.5 4.5 13 3l1.5 1.5a3.5 3.5 0 0 1 0 5L13 11l-1.5-1.5a3.5 3.5 0 0 1 0-5z"/>'
	),
}
DEFAULT_CATEGORY_ICON = line_icon(
	'<path d="m7.5 4.3 9 5.2"/><path d="M21 8a2 2 0 0 0-1-1.7l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.7l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="M3.3 7 12 12l8.7-5"/><path d="M12 22V12"/>'
)


def card(product: dict, context: PageContext) -> dict:
	"""A product card: one orderable Item with the distributor's price at the quantity in the cart
	and the - and + buttons that hold that quantity."""
	code = product["item_code"]
	qty = context.quantities.get(code, 0)
	pack_size = product["pack_size"] or ""
	# a non-breaking space keeps "500 g" on one line
	title = product["item_name"] + (f" \u2013 {pack_size.replace(' ', '\u00a0')}" if pack_size else "")
	catalog = context.catalog
	price = card_price(product, qty, catalog.currency, catalog.unpriced_label(), catalog.prices_items)
	return {
		**price,
		"item_code": code,
		"item_name": escape_html(product["item_name"]),
		"title": escape_html(title),
		"sku_label": "Item Code: " + escape_html(code),
		"url": product["url"],
		"image": product["image"],
		"cart_item_code": code,
		"qty": str(qty),
	}


def home(context: PageContext) -> dict:
	"""Every product the distributor can see, one section per Item Group in display order. A
	section shows its first products and keeps the rest for its View All button."""
	limit = products_per_group()
	sections = [home_section(section, context, limit) for section in context.sections]
	notice = price_notice(context)
	return {
		"sections": sections,
		"no_sections": not sections,
		"has_sections": bool(sections),
		"tiles": category_tiles(context.sections),
		# the All Products row of the phones' category list
		"products_url": f"#{context.sections[0]['anchor']}" if sections else "",
		"products_count": str(sum(section["total"] for section in context.sections)),
		"price_notice": notice,
		"has_price_notice": bool(notice),
		**account_state(context),
	}


def home_section(section: dict, context: PageContext, limit: int) -> dict:
	"""A category's section: its first products, and the rest behind its View All button."""
	cards = [card(product, context) for product in section["products"]]
	total = len(cards)
	return {
		"anchor": section["anchor"],
		"slug": section["slug"],
		"label": escape_html(section["label"]),
		"count_label": f"{total} product{'' if total == 1 else 's'}",
		"products": cards[:limit],
		"more": cards[limit:],
		"has_more": total > limit,
		"more_label": f"View All ({total})",
	}


def category_tiles(sections: list[dict]) -> list[dict]:
	"""The home page's Item Group shortcuts, one per section in the same order: tiles, and on phones
	the rows of the Categories button's list."""
	return [
		{
			"label": escape_html(section["label"]),
			"url": f"#{section['anchor']}",
			"anchor": section["anchor"],
			"count": str(section["total"]),
			"icon": CATEGORY_ICONS.get(section["slug"], DEFAULT_CATEGORY_ICON),
			"colour": TILE_COLOURS[index % len(TILE_COLOURS)],
		}
		for index, section in enumerate(sections)
	]


def wishlist(context: PageContext) -> dict:
	products = saved.products(frappe.session.user, context.catalog)
	cards = [card(product, context) for product in products]
	return {"products": cards, "has_products": bool(cards), "no_products": not cards}


def login(context: PageContext) -> dict:
	"""Shoppers who are already signed in skip the login page; staff can still preview and edit it."""
	signed_in_shopper = (
		frappe.session.user != "Guest" and frappe.session.data.get("user_type") == "Website User"
	)
	return {"redirect_logged_in": signed_in_shopper}


def account(context: PageContext) -> dict:
	user = frappe.session.user
	return {"full_name": escape_html(frappe.utils.get_fullname(user)) if user != "Guest" else ""}


PROVIDERS = {
	PORTAL_ROUTE: home,
	f"{PORTAL_ROUTE}/wishlist": wishlist,
	f"{PORTAL_ROUTE}/account": account,
	f"{PORTAL_ROUTE}/account/login": login,
}
