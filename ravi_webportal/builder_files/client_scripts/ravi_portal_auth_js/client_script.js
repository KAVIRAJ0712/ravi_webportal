/* Ravi log in and password reset: Frappe's own auth endpoints do the work. Distributor logins
are created by the Ravi Products team, so there is no registration form. */
(function () {
	"use strict";
	const Ravi = window.Ravi;
	if (!Ravi) return;
	const params = new URLSearchParams(location.search);
	const next = () => Ravi.safeNext(params.get("redirect-to"), "/dealer/account");

	const login = document.getElementById("rv-login-form");
	if (login) {
		const box = document.getElementById("rv-login-message");
		login.addEventListener("submit", async (event) => {
			event.preventDefault();
			const values = Ravi.values(login);
			const invalid = [];
			if (!Ravi.patterns.email.test(values.usr || "")) invalid.push("usr");
			if (!values.pwd) invalid.push("pwd");
			Ravi.markInvalid(login, invalid);
			if (invalid.length) return Ravi.showMessage(box, "Please enter your email and password.");
			const button = login.querySelector("[type=submit]");
			Ravi.busy(button, true);
			try {
				await Ravi.call("/api/method/login", { usr: values.usr, pwd: values.pwd });
				Ravi.showMessage(box, "Logged in. Taking you there…", "success");
				location.href = next();
			} catch (error) {
				Ravi.showMessage(box, error.status === 401 ? "That email and password don’t match. Please try again." : error.message);
				Ravi.busy(button, false);
			}
		});
	}

	const forgot = document.getElementById("rv-forgot-form");
	if (forgot) {
		const box = document.getElementById("rv-forgot-message");
		forgot.addEventListener("submit", async (event) => {
			event.preventDefault();
			const values = Ravi.values(forgot);
			if (!Ravi.patterns.email.test(values.email || "")) {
				Ravi.markInvalid(forgot, ["email"]);
				return Ravi.showMessage(box, "Please enter a valid email address.");
			}
			Ravi.markInvalid(forgot, []);
			const button = forgot.querySelector("[type=submit]");
			Ravi.busy(button, true);
			try {
				await Ravi.call("frappe.core.doctype.user.user.reset_password", { user: values.email });
			} catch (error) {
				if (error.status === 429) {
					Ravi.busy(button, false);
					return Ravi.showMessage(box, "Too many attempts. Please wait a while and try again.");
				}
			}
			Ravi.busy(button, false);
			forgot.reset();
			Ravi.showMessage(box, "If an account exists for that email, we have sent a link to reset your password.", "success");
		});
	}
})();
