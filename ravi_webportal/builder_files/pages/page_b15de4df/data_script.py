if (data.get("ravi_webportal") or {}).get("redirect_logged_in"):
	redirect("/dealer/account")
