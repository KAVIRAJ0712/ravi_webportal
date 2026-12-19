app_name = "ravi_webportal"
app_title = "Ravi Webportal"
app_publisher = "Vintrosys"
app_description = "Ravi Products distributor portal"
app_email = "vintrosys@gmail.com"
app_license = "mit"

# Apps
# ------------------

# the distributor portal is built on ERPNext and Frappe Builder
required_apps = ["erpnext", "builder"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "ravi_webportal",
# 		"logo": "/assets/ravi_webportal/logo.png",
# 		"title": "Ravi Webportal",
# 		"route": "/ravi_webportal",
# 		"has_permission": "ravi_webportal.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `ravi_webportal/dock/ravi_webportal/ravi_webportal.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/ravi_webportal/css/ravi_webportal.css"
# app_include_js = "/assets/ravi_webportal/js/ravi_webportal.js"

# include js, css files in header of web template
# web_include_css = "/assets/ravi_webportal/css/ravi_webportal.css"
# web_include_js = "/assets/ravi_webportal/js/ravi_webportal.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "ravi_webportal/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "ravi_webportal/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "ravi_webportal.utils.jinja_methods",
# 	"filters": "ravi_webportal.utils.jinja_filters"
# }

# Installation
# ------------

# before_install takes the portal over from the app that held it before (rp_vintrosys or ravi_products);
# after_install adds the custom fields and default shop settings
before_install = "ravi_webportal.install.before_install"
after_install = "ravi_webportal.install.after_install"
after_migrate = "ravi_webportal.install.after_migrate"

# Uninstallation
# ------------

# before_uninstall = "ravi_webportal.uninstall.before_uninstall"
# after_uninstall = "ravi_webportal.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "ravi_webportal.utils.before_app_install"
# after_app_install = "ravi_webportal.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "ravi_webportal.utils.before_app_uninstall"
# after_app_uninstall = "ravi_webportal.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "ravi_webportal.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "ravi_webportal.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "ravi_webportal.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["ravi_webportal.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# cached distributor prices are dropped whenever a document they depend on changes
def _price_events(handler: str = "clear_cache") -> dict:
	events = ("on_update", "on_trash", "after_rename")
	return {event: f"ravi_webportal.shop.pricing.{handler}" for event in events}


_portal_price_events = _price_events()

doc_events = {
	"Item": _price_events("clear_cache_for_item"),
	"Item Price": _price_events("clear_cache_for_item_price"),
	"Pricing Rule": _price_events("clear_cache_for_pricing_rule"),
	# section slugs and the price cache
	"Item Group": {"validate": "ravi_webportal.shop.catalog.validate_item_group", **_portal_price_events},
	# one login per distributor: the portal finds the distributor from the login
	"Customer": {"validate": "ravi_webportal.shop.customer.validate_portal_users"},
	**{
		doctype: _portal_price_events
		for doctype in ("Price List", "Customer Group", "Selling Settings", "Ravi Shop Settings")
	},
}

# Distributor portal pages
# ------------------------

# storefront data for the Ravi Builder pages, read in bindings as `ravi_webportal.<key>`
builder_page_data = ["ravi_webportal.website.builder_data.get_page_data"]

# Sales Order names hold slashes (SO/2627/1643), which a Builder ":order" route segment can't
# match, so the order page is served from its own route with the whole name in form_dict.order
website_route_rules = [
	{"from_route": "/account/orders/<path:order>", "to_route": "account/order"},
]

# every product is on the home page now, in its category's section: the old products pages go there,
# and so do the marketing pages (blog, about, contact) the portal no longer has
website_redirects = [
	# the portal's short address: <domain>/dealer opens the portal, /dealer/<page> that page (/dealer/cart).
	# 302, not 301: browsers keep a 301 for good, so /dealer could never be pointed elsewhere later
	# (?i): /Dealer too, as phones may capitalise it; Frappe matches the path without its leading slash
	{"source": r"(?i)dealer", "target": "/home", "redirect_http_status": 302, "forward_query_parameters": True},
	{"source": r"(?i)dealer/(.*)", "target": r"/\1", "redirect_http_status": 302, "forward_query_parameters": True},
	{"source": "/shop", "target": "/"},
	{"source": r"/shop/.*", "target": "/"},
	{"source": "/blog", "target": "/"},
	{"source": r"/blog/.*", "target": "/"},
	{"source": "/about", "target": "/"},
	{"source": "/contact", "target": "/"},
]

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"ravi_webportal.tasks.all"
# 	],
# 	"daily": [
# 		"ravi_webportal.tasks.daily"
# 	],
# 	"hourly": [
# 		"ravi_webportal.tasks.hourly"
# 	],
# 	"weekly": [
# 		"ravi_webportal.tasks.weekly"
# 	],
# 	"monthly": [
# 		"ravi_webportal.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "ravi_webportal.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "ravi_webportal.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "ravi_webportal.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "ravi_webportal.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["ravi_webportal.utils.before_request"]
# after_request = ["ravi_webportal.utils.after_request"]

# Job Events
# ----------
# before_job = ["ravi_webportal.utils.before_job"]
# after_job = ["ravi_webportal.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"ravi_webportal.auth.validate"
# ]

# on_social_login = "ravi_webportal.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

