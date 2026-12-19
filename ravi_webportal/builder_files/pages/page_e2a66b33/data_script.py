if frappe.session.user == "Guest":
	redirect("/dealer/account/login?redirect-to=/dealer/account/orders/" + (frappe.form_dict.get("order") or ""))
