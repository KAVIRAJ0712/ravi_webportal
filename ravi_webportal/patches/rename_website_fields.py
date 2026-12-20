"""The portal's fields named for the website are named for the webportal now: Item → Webportal tab →
Show on Webportal, and the Webportal sections of Item Group and Sales Order. The Ravi Products website
can run on the same site, and its catalogue once used the old names. Ticked Items stay ticked."""

from ravi_webportal.setup.custom_fields import rename_old_fields


def execute():
	rename_old_fields()
