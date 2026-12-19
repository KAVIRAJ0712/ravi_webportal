if frappe.session.user == "Guest":
	redirect("/account/login?redirect-to=/wishlist")
