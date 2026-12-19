import frappe
from frappe.rate_limiter import rate_limit

from ravi_webportal.shop import checkout


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60 * 60, user_based=True, ip_based=False)
def submit_order(request_id: str, expected_total=None) -> dict:
	return checkout.submit_draft_order(request_id, expected_total)
