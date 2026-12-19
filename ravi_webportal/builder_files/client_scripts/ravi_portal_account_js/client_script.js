/* Ravi account area: the Orders and Invoices pages, and the account page's addresses and profile tabs. */
(function () {
	"use strict";
	const Ravi = window.Ravi;
	if (!Ravi) return;
	const byId = (id) => document.getElementById(id);
	const STATE_BADGE = { placed: "", confirmed: "is-green", dispatched: "is-green", delivered: "is-green", cancelled: "is-red", closed: "is-grey", "on-hold": "is-red" };
	const INVOICE_BADGE = { paid: "is-green", unpaid: "", overdue: "is-red", return: "is-grey" };
	const showError = (list, error) => {
		list.textContent = "";
		list.appendChild(Ravi.el("p", "rv-message is-error", error.message));
	};

	/*
	 * Orders and invoices come a page at a time, as distributors have hundreds of each. A page asks
	 * for one row more than it shows, to know whether to offer Load more; a row already shown (an
	 * order placed meanwhile moves the rest down) is not shown twice.
	 */
	const PAGE = 50;
	const pagedList = async (list, method, renderRow, renderEmpty, moreLabel) => {
		let start = 0;
		const shown = new Set();
		const more = Ravi.el("button", "rv-btn rv-btn-outline rv-load-more", moreLabel);
		more.type = "button";
		const load = async () => {
			const rows = await Ravi.call(method, { start, page_length: PAGE + 1 }, { method: "GET" });
			if (!start) {
				list.textContent = "";
				if (!rows.length) return renderEmpty(list);
			}
			more.remove();
			rows.slice(0, PAGE).forEach((row) => {
				if (shown.has(row.name)) return;
				shown.add(row.name);
				list.appendChild(renderRow(row));
			});
			start += PAGE;
			if (rows.length > PAGE) list.appendChild(more);
		};
		more.addEventListener("click", async () => {
			Ravi.busy(more, true);
			try {
				await load();
			} catch (error) {
				Ravi.toast(error.message, "error");
			} finally {
				Ravi.busy(more, false);
			}
		});
		await load();
	};

	const orderRow = (order) => {
		const row = Ravi.el("a", "rv-order-row");
		row.href = order.url;
		row.append(
			Ravi.el("span", "rv-order-id", order.name),
			Ravi.el("span", "", order.date),
			Ravi.el("span", "rv-badge " + (STATE_BADGE[order.state] || ""), order.status),
			Ravi.el("span", "", order.total_label),
			Ravi.el("span", "rv-link", "View")
		);
		return row;
	};
	const noOrders = (list) => {
		const empty = Ravi.el("div", "rv-empty");
		const link = Ravi.el("a", "rv-btn", "Start ordering");
		link.href = "/dealer";
		empty.append(Ravi.el("p", "", "You haven’t placed any orders yet."), link);
		list.appendChild(empty);
	};
	const loadOrders = () => pagedList(byId("rv-account-orders"), "account.get_orders", orderRow, noOrders, "Load more orders");

	const invoiceRow = (invoice) => {
		const row = Ravi.el("div", "rv-invoice-row");
		const due = invoice.due_date ? "Due " + invoice.due_date : "";
		const download = Ravi.el("a", "rv-link", "Download PDF");
		download.href = invoice.pdf_url;
		download.setAttribute("aria-label", "Download invoice " + invoice.name + " as PDF");
		row.append(
			Ravi.el("span", "rv-order-id", invoice.name),
			Ravi.el("span", "", [invoice.date, due].filter(Boolean).join(" · ")),
			Ravi.el("span", "rv-badge " + (INVOICE_BADGE[invoice.state] || ""), invoice.status),
			Ravi.el("span", "", invoice.total_label),
			Ravi.el("span", "rv-hint", invoice.outstanding_label + " due"),
			download
		);
		return row;
	};
	const noInvoices = (list) =>
		list.appendChild(Ravi.el("p", "rv-hint", "No invoices yet. Invoices appear here once our team bills your orders."));
	const loadInvoices = () => pagedList(byId("rv-account-invoices"), "account.get_invoices", invoiceRow, noInvoices, "Load more invoices");

	// the Orders and Invoices pages each hold one list
	if (byId("rv-account-orders")) loadOrders().catch((error) => showError(byId("rv-account-orders"), error));
	if (byId("rv-account-invoices")) loadInvoices().catch((error) => showError(byId("rv-account-invoices"), error));

	const tabs = Array.from(document.querySelectorAll("[data-account-tab]"));
	if (!tabs.length) return;
	const panels = Array.from(document.querySelectorAll("[data-account-panel]"));
	const loaded = new Set();
	const addressForm = byId("rv-ac-address-form");
	const addressBox = byId("rv-ac-message");
	let editing = null;
	const fillAddress = (address) => {
		const values = address || { country: "India" };
		["full_name", "phone", "address_line1", "address_line2", "city", "state", "pincode", "country"].forEach((key) => {
			const input = addressForm.querySelector(`[name="${key}"]`);
			if (input) input.value = values[key] || (key === "country" ? "India" : "");
		});
		addressForm.querySelector("[name=is_default]").checked = Boolean(address && address.is_default);
	};
	const openAddressForm = (address) => {
		editing = address ? address.name : null;
		fillAddress(address);
		Ravi.showMessage(addressBox, "");
		addressForm.hidden = false;
		addressForm.querySelector("[name=full_name]").focus();
	};
	const renderAddresses = (addresses) => {
		const list = byId("rv-account-addresses");
		list.textContent = "";
		if (!addresses.length) list.appendChild(Ravi.el("p", "rv-hint", "No saved addresses yet. Add one to check out faster."));
		addresses.forEach((address) => {
			const card = Ravi.el("div", "rv-address");
			const body = Ravi.el("div");
			const name = Ravi.el("div", "rv-address-name", address.full_name);
			if (address.is_default) name.append(" ", Ravi.el("span", "rv-badge", "Default"));
			const actions = Ravi.el("div", "rv-address-actions");
			const action = (label, handler) => {
				const button = Ravi.el("button", "rv-link", label);
				button.type = "button";
				button.addEventListener("click", handler);
				actions.appendChild(button);
			};
			action("Edit", () => openAddressForm(address));
			if (!address.is_default) action("Make default", () => mutate("account.set_default_address", { name: address.name }));
			action("Delete", () => window.confirm("Delete this address?") && mutate("account.delete_address", { name: address.name }));
			body.append(name, Ravi.el("div", "rv-address-text", address.display), Ravi.el("div", "rv-address-text", address.phone), actions);
			card.appendChild(body);
			list.appendChild(card);
		});
	};
	const mutate = async (method, args) => {
		try {
			renderAddresses(await Ravi.call(method, args));
			Ravi.toast("Addresses updated.", "success");
		} catch (error) {
			Ravi.toast(error.message, "error");
		}
	};
	const loadAddresses = async () => renderAddresses(await Ravi.call("account.get_addresses", {}, { method: "GET" }));

	addressForm.addEventListener("submit", async (event) => {
		event.preventDefault();
		const values = Ravi.values(addressForm);
		const invalid = ["full_name", "phone", "address_line1", "city", "state", "pincode"].filter((key) => !values[key]);
		if (values.phone && !Ravi.patterns.phone.test(values.phone)) invalid.push("phone");
		if (values.pincode && values.country === "India" && !Ravi.patterns.pincode.test(values.pincode)) invalid.push("pincode");
		Ravi.markInvalid(addressForm, invalid);
		if (invalid.length) return Ravi.showMessage(addressBox, "Please complete the highlighted fields.");
		const button = addressForm.querySelector("[type=submit]");
		Ravi.busy(button, true);
		try {
			values.is_default = addressForm.querySelector("[name=is_default]").checked ? 1 : 0;
			renderAddresses(await Ravi.call("account.save_address", { address: JSON.stringify(values), name: editing }));
			addressForm.hidden = true;
			Ravi.toast("Address saved.", "success");
		} catch (error) {
			Ravi.showMessage(addressBox, error.message);
		} finally {
			Ravi.busy(button, false);
		}
	});
	byId("rv-ac-add").addEventListener("click", () => openAddressForm(null));
	byId("rv-ac-cancel").addEventListener("click", () => (addressForm.hidden = true));

	const profileForm = byId("rv-profile-form");
	const loadProfile = async () => {
		const profile = await Ravi.call("account.get_profile", {}, { method: "GET" });
		profileForm.querySelector("[name=full_name]").value = profile.full_name;
		profileForm.querySelector("[name=mobile]").value = profile.mobile;
		profileForm.querySelector("[name=email]").value = profile.email;
	};
	profileForm.addEventListener("submit", async (event) => {
		event.preventDefault();
		const values = Ravi.values(profileForm);
		const box = byId("rv-profile-message");
		const invalid = [];
		if ((values.full_name || "").length < 2) invalid.push("full_name");
		if (values.mobile && !Ravi.patterns.phone.test(values.mobile)) invalid.push("mobile");
		Ravi.markInvalid(profileForm, invalid);
		if (invalid.length) return Ravi.showMessage(box, "Please check the highlighted fields.");
		const button = profileForm.querySelector("[type=submit]");
		Ravi.busy(button, true);
		try {
			await Ravi.call("account.update_profile", { full_name: values.full_name, mobile: values.mobile });
			Ravi.showMessage(box, "Your profile has been updated.", "success");
		} catch (error) {
			Ravi.showMessage(box, error.message);
		} finally {
			Ravi.busy(button, false);
		}
	});

	const passwordForm = byId("rv-password-form");
	passwordForm.addEventListener("submit", async (event) => {
		event.preventDefault();
		const values = Ravi.values(passwordForm);
		const box = byId("rv-password-message");
		const invalid = [];
		if (!values.old_password) invalid.push("old_password");
		if ((values.new_password || "").length < 8) invalid.push("new_password");
		if (values.new_password !== values.confirm) invalid.push("confirm");
		Ravi.markInvalid(passwordForm, invalid);
		if (invalid.length) return Ravi.showMessage(box, invalid.includes("confirm") ? "The new passwords don’t match." : "Please check the highlighted fields.");
		const button = passwordForm.querySelector("[type=submit]");
		Ravi.busy(button, true);
		try {
			await Ravi.call("frappe.core.doctype.user.user.update_password", {
				new_password: values.new_password,
				old_password: values.old_password,
				logout_all_sessions: 0,
			});
			passwordForm.reset();
			Ravi.showMessage(box, "Your password has been changed.", "success");
		} catch (error) {
			Ravi.showMessage(box, error.message);
		} finally {
			Ravi.busy(button, false);
		}
	});

	const loaders = { profile: loadProfile, addresses: loadAddresses };
	const open = (key, push = true) => {
		tabs.forEach((tab) => {
			const active = tab.dataset.accountTab === key;
			tab.classList.toggle("is-active", active);
			tab.setAttribute("aria-selected", String(active));
		});
		panels.forEach((panel) => (panel.hidden = panel.dataset.accountPanel !== key));
		if (push) history.replaceState(null, "", key === "profile" ? location.pathname : `${location.pathname}?tab=${key}`);
		if (!loaded.has(key)) {
			loaded.add(key);
			loaders[key]().catch((error) => Ravi.toast(error.message, "error"));
		}
	};
	tabs.forEach((tab) => tab.addEventListener("click", () => open(tab.dataset.accountTab)));
	document.querySelectorAll("[data-account-logout]").forEach((button) =>
		button.addEventListener("click", async () => {
			await Ravi.call("/api/method/logout", {}).catch(() => {});
			location.href = "/dealer?logged_out=1";
		})
	);
	const wanted = new URLSearchParams(location.search).get("tab");
	open(loaders[wanted] ? wanted : "profile", false);
})();
