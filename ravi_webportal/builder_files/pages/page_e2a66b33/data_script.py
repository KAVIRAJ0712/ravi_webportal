if frappe.session.user == "Guest":
	redirect("/account/login?redirect-to=/account/orders/" + (frappe.form_dict.get("order") or ""))
