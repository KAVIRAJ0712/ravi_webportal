"""Bring the distributor portal over from the app that held it before.

The portal lived in the ravi_products app, then in rp_vintrosys, as the module "Ravi Products". A
site that ran either still names the old app and module in its records. `take_over` runs before
Frappe installs this app, so the module is already this app's when the install looks for it, and
the portal's DocTypes keep their tables and data:

- the module "Ravi Products" becomes "Ravi Webportal", this app's module; the rename carries every
  link to it (the DocTypes, the workspace)
- Builder pages are filed under this app and its project folder, and the old app's name is
  rewritten wherever Builder keeps it. Blocks, scripts and snapshots hold image paths
  (/assets/<app>/...), API paths and page-data bindings (<app>.<key>), and pages render each
  component from the version pinned in a snapshot. Fields are rewritten without touching
  `modified`, so Builder's import of builder_files on migrate still treats the database copy as
  current.
- the log of the old app's portal patches goes. Frappe marks a new app's patches as run without
  running them, so `finish`, called after install, redoes their work instead; each is safe
  to run again.
- the settings, "Ravi Shop Settings" then, become "Ravi Portal Settings": the Ravi Products website
  keeps that name for its own settings.
- in `finish`, the fields named for the website (Item → Website tab → Show on Website, and the
  Website sections of Item Group and Sales Order) take their webportal names, with their values.

Sites that never had the portal have none of these and are left as they are. Neither are sites that run
the Ravi Products website (ravi_products, without the portal): its "Ravi Products" module stays its own,
and the portal installs beside it at /dealer."""

import os
import re

import frappe
from frappe.model.rename_doc import rename_doc

from ravi_webportal.setup.custom_fields import rename_old_fields

APP = "ravi_webportal"
OLD_APPS = ("rp_vintrosys", "ravi_products")
OLD_MODULE = "Ravi Products"
MODULE = "Ravi Webportal"
OLD_NAME = re.compile(r"\b(?:rp_vintrosys|ravi_products)\b")
OLD_SETTINGS = "Ravi Shop Settings"
SETTINGS = "Ravi Portal Settings"
# only the portal has carts: a "Ravi Products" module that still ships them still holds the portal
PORTAL_DOCTYPE_FOLDER = "ravi_cart"
OLD_HOME_PAGE = "page-89d0c91b"

# the Builder fields that can name the app
BUILDER_FIELDS = {
	"Builder Page": (
		"blocks",
		"draft_blocks",
		"page_data_script",
		"head_html",
		"body_html",
		"favicon",
		"meta_image",
	),
	"Builder Component": ("block", "component_data_script"),
	"Builder Client Script": ("script",),
	"Builder Snapshot": ("data",),
}
# the old apps' portal patches, in the order they ran; the first six live on in setup/cleanups
CLEANUPS = (
	"remove_unused_storefront_features",
	"remove_products_pages",
	"set_distributor_display_defaults",
	"remove_item_group_website_checkbox",
	"remove_marketing_pages",
	"remove_unused_portal_fields",
)
OLD_PATCHES = (*CLEANUPS, "move_ravi_products_app")


def take_over() -> bool:
	"""Move the portal's records to this app. Returns whether the site had the portal before."""
	if not frappe.db.exists("Module Def", OLD_MODULE) or an_installed_app_ships_the_module():
		return False
	move_module()
	rename_settings()
	rewrite_builder_fields()
	move_project_folders()
	old_patches = [f"{app}.patches.{patch}" for app in OLD_APPS for patch in OLD_PATCHES]
	frappe.db.delete("Patch Log", {"patch": ("in", old_patches)})
	frappe.clear_cache()
	return True


def finish() -> None:
	"""After install, on a site `take_over` moved: redo the old patches' work and rebuild the files
	Builder generates from the records rewritten before install."""
	for name in CLEANUPS:
		frappe.get_attr(f"{APP}.setup.cleanups.{name}.execute")()
	# the old app's Show on Website was the portal's: its ticks move to Show on Webportal. An install
	# marks the patch that does this elsewhere as run without running it.
	rename_old_fields()
	delete_old_home_page()
	rebuild_script_files()


def delete_old_home_page() -> None:
	"""The portal's home page moved to /dealer under a new name: the website's home page has the old one."""
	if frappe.db.get_value("Builder Page", OLD_HOME_PAGE, "app") == APP:
		frappe.delete_doc("Builder Page", OLD_HOME_PAGE, ignore_permissions=True, force=True)


def rebuild_script_files() -> None:
	"""Builder serves each client script from a file it writes when the script is saved, and the
	rewrite changed the scripts without saving them: the served files still call the old app's API."""
	names = frappe.get_all("Builder Client Script", filters={"script": ("like", f"%{APP}%")}, pluck="name")
	for name in names:
		script = frappe.get_doc("Builder Client Script", name)
		script.update_script_file()
		script.clear_page_cache()


def an_installed_app_ships_the_module() -> bool:
	"""Whether an installed app still ships the module, which then is not this app's to take. The
	Ravi Products website does, and keeps it. An app whose module still holds the portal would bring
	the portal back on the next migrate, with its own copy of the DocTypes and Builder pages: update
	or remove that app first."""
	apps = [app for app in frappe.get_installed_apps() if app != APP and OLD_MODULE in frappe.get_module_list(app)]
	for app in apps:
		if os.path.isdir(frappe.get_app_path(app, frappe.scrub(OLD_MODULE), "doctype", PORTAL_DOCTYPE_FOLDER)):
			frappe.throw(
				f"The app {app} still ships the distributor portal (module {OLD_MODULE}) that this app "
				f"replaces. Update {app} to a version without the portal, or remove it from the site "
				"(bench remove-from-installed-apps, which keeps its data), then install this app again."
			)
	return bool(apps)


def rename_settings() -> None:
	if not frappe.db.exists("DocType", OLD_SETTINGS) or frappe.db.exists("DocType", SETTINGS):
		return
	# renames the records only: this app already ships the DocType's files under the new name
	in_patch, frappe.flags.in_patch = frappe.flags.in_patch, True
	try:
		rename_doc(
			doctype="DocType",
			old=OLD_SETTINGS,
			new=SETTINGS,
			force=True,
			ignore_permissions=True,
			show_alert=False,
		)
	finally:
		frappe.flags.in_patch = in_patch


def move_module() -> None:
	# Frappe renames only a site's own (custom) modules. This one changes app as it is renamed, so it
	# passes as custom for the rename and is this app's module again right after.
	frappe.db.set_value("Module Def", OLD_MODULE, "custom", 1, update_modified=False)
	rename_doc(
		doctype="Module Def",
		old=OLD_MODULE,
		new=MODULE,
		merge=bool(frappe.db.exists("Module Def", MODULE)),
		force=True,
		ignore_permissions=True,
		show_alert=False,
	)
	frappe.db.set_value("Module Def", MODULE, {"app_name": APP, "custom": 0}, update_modified=False)


def rewrite_builder_fields() -> None:
	for doctype, fields in BUILDER_FIELDS.items():
		fields = [field for field in fields if frappe.db.has_column(doctype, field)]
		or_filters = [[field, "like", f"%{old}%"] for field in fields for old in OLD_APPS]
		for row in frappe.get_all(doctype, or_filters=or_filters, fields=["name", *fields]):
			changes = {
				field: OLD_NAME.sub(APP, row[field])
				for field in fields
				if row[field] and OLD_NAME.search(row[field])
			}
			if changes:
				frappe.db.set_value(doctype, row.name, changes, update_modified=False)

	for old in OLD_APPS:
		frappe.db.set_value("Builder Page", {"app": old}, "app", APP, update_modified=False)


def move_project_folders() -> None:
	for old in OLD_APPS:
		if not frappe.db.exists("Builder Project Folder", old):
			continue
		if not frappe.db.exists("Builder Project Folder", APP):
			folder = {"doctype": "Builder Project Folder", "folder_name": APP, "is_standard": 1}
			frappe.get_doc(folder).insert(ignore_permissions=True)
		frappe.db.set_value(
			"Builder Page", {"project_folder": old}, "project_folder", APP, update_modified=False
		)
		frappe.delete_doc("Builder Project Folder", old, ignore_permissions=True, force=True)
