/* Ravi cart page: quantities save through Ravi.cart; lines and totals reload from the server after each save. */
(function () {
	"use strict";
	const Ravi = window.Ravi;
	const root = document.getElementById("rv-cart");
	if (!Ravi || !root) return;
	const lines = document.getElementById("rv-cart-lines");
	const empty = document.getElementById("rv-cart-empty");
	const clearButton = document.getElementById("rv-cart-clear");
	const submit = document.getElementById("rv-submit-order");
	const fix = document.getElementById("rv-cart-fix");
	const message = document.getElementById("rv-cart-message");
	const done = document.getElementById("rv-order-done");
	const setText = (id, value) => {
		const node = document.getElementById(id);
		if (node) node.textContent = value;
	};
	let current = null;
	// one id per order: a retry after a network failure sends the same id, so the server returns the order it already made
	let requestId = null;

	// shown while the cart holds a draft order being edited: submitting then updates that order
	const banner = Ravi.el("div", "rv-panel");
	banner.style.cssText = "display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center;justify-content:space-between;margin-bottom:24px";
	banner.hidden = true;
	const bannerText = Ravi.el("div");
	const stopEditing = Ravi.el("button", "rv-link", "Stop editing");
	stopEditing.type = "button";
	banner.append(bannerText, stopEditing);
	root.before(banner);

	const showEditing = (editing) => {
		banner.hidden = !editing;
		submit.textContent = editing ? "Update Order" : "Submit Order";
		if (!editing) return;
		bannerText.textContent = "";
		const text = Ravi.el("div", "", editing.problem || "Your changes are saved when you press Update Order. Until then the order stays as it was.");
		text.style.marginTop = "4px";
		const title = Ravi.el("strong", "", "Editing order " + editing.name);
		title.style.fontSize = "18px";
		if (editing.problem) text.style.color = "#9b2316";
		bannerText.append(title, text);
	};

	const newRequestId = () => {
		if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
		if (window.crypto && crypto.getRandomValues) return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
		return Date.now().toString(36) + Math.random().toString(36).slice(2);
	};

	const meta = (line) => [line.size, "SKU: " + line.item_code, line.rate_label && line.rate_label + " each"].filter(Boolean).join(" · ");

	const lineRow = (line) => {
		const row = Ravi.el("div", "rv-line");
		row.dataset.item = line.item_code;
		const media = Ravi.el(line.url ? "a" : "div", "rv-line-media");
		if (line.url) media.href = line.url;
		const image = Ravi.el("img");
		image.src = line.image;
		image.alt = "";
		media.appendChild(image);
		const info = Ravi.el("div");
		const name = Ravi.el(line.url ? "a" : "span", "rv-line-name", line.item_name);
		if (line.url) name.href = line.url;
		const alert = Ravi.el("div", "rv-line-alert");
		info.append(name, Ravi.el("div", "rv-line-meta"), alert);
		const side = Ravi.el("div", "rv-line-side");
		const remove = Ravi.el("button", "rv-remove", "Remove");
		remove.type = "button";
		remove.setAttribute("aria-label", "Remove " + line.item_name);
		remove.addEventListener("click", () => {
			row.classList.add("is-removing");
			Ravi.cart.set(line.item_code, 0);
			Ravi.cart.flush();
		});
		side.append(Ravi.el("div", "rv-line-amount"), Ravi.stepper(line.item_code, line.can_buy, line.item_name), remove);
		row.append(media, info, side);
		return row;
	};

	// rows are updated in place, so a quantity box being typed in keeps its focus
	const fillRow = (row, line) => {
		row.querySelector(".rv-line-meta").textContent = meta(line);
		const alert = row.querySelector(".rv-line-alert");
		alert.textContent = line.message || "";
		alert.hidden = !line.message;
		row.querySelector(".rv-line-amount").textContent = line.amount_label || "";
		row.querySelector("[data-ravi-qty]").dataset.canBuy = line.can_buy ? "1" : "0";
		row.classList.toggle("is-unavailable", !line.valid);
		row.classList.remove("is-removing");
	};

	const render = (cart) => {
		current = cart;
		const hasLines = cart.lines.length > 0;
		done.hidden = true;
		root.hidden = !hasLines;
		empty.hidden = hasLines;
		clearButton.hidden = !hasLines || Boolean(cart.editing);
		showEditing(cart.editing);
		const rows = new Map(Array.from(lines.querySelectorAll(".rv-line")).map((row) => [row.dataset.item, row]));
		lines.querySelectorAll(":scope > :not(.rv-line)").forEach((node) => node.remove());
		cart.lines.forEach((line) => {
			const row = rows.get(line.item_code) || lines.appendChild(lineRow(line));
			rows.delete(line.item_code);
			fillRow(row, line);
		});
		rows.forEach((row) => row.remove());
		Ravi.cart.adopt(Object.fromEntries(cart.lines.map((line) => [line.item_code, line.qty])));
		const totals = cart.totals;
		setText("rv-sum-subtotal", totals.subtotal_label);
		setText("rv-sum-shipping", totals.shipping_label);
		setText("rv-sum-tax", totals.tax_label);
		setText("rv-sum-total", totals.grand_total_label);
		const unavailable = cart.lines.filter((line) => !line.valid);
		fix.hidden = !unavailable.length;
		submit.disabled = !cart.can_checkout;
		Ravi.showMessage(message, unavailable.length ? "Some items need your attention before you can submit the order." : "");
	};

	const reload = () =>
		Ravi.call("cart.get_cart", {}, { method: "GET" })
			.then(render)
			.catch((error) => Ravi.toast(error.message, "error"));

	const showDone = (order, edited) => {
		root.hidden = empty.hidden = clearButton.hidden = banner.hidden = true;
		Ravi.cart.adopt({});
		done.textContent = "";
		const head = Ravi.el("div", "rv-done-head");
		head.append(Ravi.el("h2", "", edited ? "Order updated" : "Order submitted"), Ravi.el("span", "rv-badge", order.status));
		const details = Ravi.el("dl", "rv-done-details");
		[
			["Order ID", order.name],
			["Order date", order.date],
			["Customer", order.customer_name],
			["Order total", order.total_label],
			["Status", order.status + " (awaiting confirmation)"],
		].forEach(([label, value]) => details.append(Ravi.el("dt", "", label), Ravi.el("dd", "", value)));
		const view = Ravi.el("a", "rv-btn", "View Order");
		view.href = order.url;
		const more = Ravi.el("a", "rv-link", "Continue ordering");
		more.href = "/dealer";
		const actions = Ravi.el("div", "rv-done-actions");
		actions.append(view, more);
		done.append(head, Ravi.el("p", "rv-hint", (edited ? "Your changes are saved." : "Your order is saved as a draft.") + " Our team will review and confirm it."), details, actions);
		done.hidden = false;
		done.scrollIntoView({ behavior: "smooth", block: "start" });
		view.focus({ preventScroll: true });
	};

	document.addEventListener("ravi:cart-changed", () => {
		requestId = null;
		reload();
	});

	clearButton.addEventListener("click", async () => {
		if (!window.confirm("Remove all items from your cart?")) return;
		await Ravi.cart.settle();
		try {
			render(await Ravi.call("cart.clear_cart", {}));
			requestId = null;
		} catch (error) {
			Ravi.toast(error.message, "error");
		}
	});

	stopEditing.addEventListener("click", async () => {
		const { name, url } = current.editing;
		if (!window.confirm(`Stop editing order ${name}? The order stays as it was and your cart is emptied.`)) return;
		Ravi.busy(stopEditing, true);
		try {
			await Ravi.cart.settle();
			await Ravi.call("cart.clear_cart", {});
			location.href = url;
		} catch (error) {
			Ravi.toast(error.message, "error");
			Ravi.busy(stopEditing, false);
		}
	});

	fix.addEventListener("click", () => {
		current.lines
			.filter((line) => !line.valid)
			.forEach((line) => Ravi.cart.set(line.item_code, 0));
		Ravi.cart.flush();
	});

	submit.addEventListener("click", async () => {
		if (!Ravi.isLoggedIn()) {
			location.href = Ravi.loginUrl("/dealer/cart");
			return;
		}
		Ravi.busy(submit, true);
		Ravi.showMessage(message, "");
		try {
			// the order must match the total on screen: quantities still being saved change it, so show it first
			const changing = Ravi.cart.busy();
			await Ravi.cart.settle();
			if (changing) {
				await reload();
				Ravi.showMessage(message, `Your cart was just updated. Please check the total, then press ${submit.textContent} again.`, "info");
				return;
			}
			if (!current || !current.can_checkout) return;
			requestId = requestId || newRequestId();
			const edited = Boolean(current.editing);
			showDone(await Ravi.call("checkout.submit_order", { request_id: requestId, expected_total: current.totals.grand_total }), edited);
		} catch (error) {
			if (error.data && error.data.exc_type === "PricesChangedError") {
				requestId = null;
				await reload();
				Ravi.showMessage(message, error.message, "info");
			} else {
				Ravi.toast(error.message, "error");
				// the team may have confirmed or changed the order meanwhile: the page then says so
				if (current && current.editing) await reload();
			}
		} finally {
			Ravi.busy(submit, false);
			submit.disabled = !current || !current.can_checkout;
		}
	});

	Ravi.call("cart.get_cart", {}, { method: "GET" })
		.then(render)
		.catch((error) => {
			lines.textContent = "";
			lines.appendChild(Ravi.el("p", "rv-message is-error", error.message));
		});
})();
