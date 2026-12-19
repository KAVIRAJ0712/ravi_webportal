if frappe.session.user == "Guest":
	redirect("/dealer/account/login?redirect-to=/dealer/account/invoices")
