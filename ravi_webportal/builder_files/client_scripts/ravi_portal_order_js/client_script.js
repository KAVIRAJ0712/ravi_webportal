/* Ravi order page: status, items and totals of one of the distributor's orders. */
(function () {
	"use strict";
	const Ravi = window.Ravi;
	const root = document.getElementById("rv-order");
	if (!Ravi || !root) return;
	// the whole rest of the path: order names hold slashes (/dealer/account/orders/SO/2627/1643)
	const name = decodeURIComponent(location.pathname.replace(/^\/dealer\/account\/orders\//, "").replace(/\/+$/, ""));
	const banner = document.getElementById("rv-order-message");
	const BADGE = { placed: "", confirmed: "is-green", dispatched: "is-green", delivered: "is-green", cancelled: "is-red", closed: "is-grey", "on-hold": "is-red" };

	const row = (label, value, total) => {
		const line = Ravi.el("div", "rv-summary-row" + (total ? " is-total" : ""));
		line.append(Ravi.el("span", "", label), Ravi.el("span", "", value));
		return line;
	};

	const cancelControl = (order) => {
		const box = Ravi.el("div");
		box.style.cssText = "display:flex;flex-wrap:wrap;gap:12px 16px;align-items:center";
		const start = Ravi.el("button", "rv-btn rv-btn-outline", "Cancel order");
		start.type = "button";
		const ask = () => {
			box.textContent = "";
			const question = Ravi.el("span", "", "Cancel this order? This can't be undone.");
			question.style.fontWeight = "700";
			const yes = Ravi.el("button", "rv-btn", "Yes, cancel order");
			yes.type = "button";
			const keep = Ravi.el("button", "rv-link", "Keep my order");
			keep.type = "button";
			keep.addEventListener("click", () => {
				box.textContent = "";
				box.appendChild(start);
				start.focus();
			});
			yes.addEventListener("click", async () => {
				Ravi.busy(yes, true);
				keep.disabled = true;
				try {
					render(await Ravi.call("account.cancel_order", { name: order.name }));
					Ravi.showMessage(banner, "Your order has been cancelled.", "success");
					banner.scrollIntoView({ behavior: "smooth", block: "center" });
				} catch (error) {
					Ravi.toast(error.message, "error");
					Ravi.busy(yes, false);
					keep.disabled = false;
				}
			});
			box.append(question, yes, keep);
			yes.focus();
		};
		start.addEventListener("click", ask);
		box.appendChild(start);
		return box;
	};

	// the order's items go into the cart, and submitting the cart updates the order
	const editControl = (order) => {
		const box = Ravi.el("div");
		box.style.cssText = "display:flex;flex-wrap:wrap;gap:12px 16px;align-items:center";
		const start = Ravi.el("button", "rv-btn", "Edit order");
		start.type = "button";
		const reset = () => {
			box.textContent = "";
			box.style.flexBasis = "";
			box.appendChild(start);
			start.focus();
		};
		// cartItems: what to do with the items already in the cart, once the distributor has chosen
		const edit = async (button, cartItems) => {
			Ravi.busy(button, true);
			const others = Array.from(box.querySelectorAll("button")).filter((other) => other !== button);
			others.forEach((other) => (other.disabled = true));
			try {
				await Ravi.cart.settle();
				const result = await Ravi.call("account.edit_order", { name: order.name, cart_items: cartItems });
				if (!result.confirm) {
					location.href = result.url;
					return;
				}
				ask(result.editing);
			} catch (error) {
				Ravi.toast(error.message, "error");
			}
			Ravi.busy(button, false);
			others.forEach((other) => (other.disabled = false));
		};
		const ask = (editing) => {
			box.textContent = "";
			box.style.flexBasis = "100%";
			const question = Ravi.el("span", "", editing ? `Your cart has unsaved changes to order ${editing}. They will be lost if you replace the cart.` : "Your cart already has items. What do you want to do?");
			question.style.cssText = "font-weight:700;flex-basis:100%";
			const choice = (className, label, action) => {
				const button = Ravi.el("button", className, label);
				button.type = "button";
				button.addEventListener("click", () => action(button));
				return button;
			};
			const replace = choice("rv-btn", "Replace cart", (button) => edit(button, "replace"));
			box.append(question, replace);
			if (!editing) box.appendChild(choice("rv-btn rv-btn-outline", "Add cart items to this order", (button) => edit(button, "add")));
			box.appendChild(choice("rv-link", "Don't edit", reset));
			replace.focus();
		};
		start.addEventListener("click", () => edit(start));
		box.appendChild(start);
		return box;
	};

	const statusNote = (order) => {
		if (order.state === "cancelled") return "This order has been cancelled.";
		if (order.state === "placed") return "Submitted as a draft. Our team will review and confirm it." + (order.edit ? " You can edit it until then." : "");
		return "";
	};

	const render = (order) => {
		root.textContent = "";
		const head = Ravi.el("div", "rv-panel");
		const top = Ravi.el("div");
		top.style.cssText = "display:flex;flex-wrap:wrap;gap:16px;justify-content:space-between;align-items:center;margin-bottom:12px";
		const heading = Ravi.el("div");
		heading.append(Ravi.el("h2", "", "Order " + order.name), Ravi.el("p", "rv-hint", [order.customer_name, "Submitted on " + order.date].filter(Boolean).join(" · ")));
		top.append(heading, Ravi.el("span", "rv-badge " + (BADGE[order.state] || ""), order.status));
		head.appendChild(top);
		const note = statusNote(order);
		if (note) head.appendChild(Ravi.el("p", "", note));
		const actions = Ravi.el("div");
		actions.style.cssText = "display:flex;flex-wrap:wrap;gap:12px 16px;align-items:center;margin-top:16px";
		if (order.edit) actions.appendChild(editControl(order));
		if (order.cancel === "self") actions.appendChild(cancelControl(order));
		if (order.cancel === "contact") {
			const text = `Need to cancel? Our team is already preparing this order, so please contact us with your order number ${order.name}.`;
			actions.appendChild(Ravi.el("p", "rv-hint", text));
		}
		if (actions.childElementCount) head.appendChild(actions);

		const items = Ravi.el("div", "rv-panel");
		items.appendChild(Ravi.el("h2", "", "Items"));
		order.lines.forEach((line) => {
			// no product image here, so the row drops the image column the cart's rows have
			const item = Ravi.el("div", "rv-line");
			item.style.gridTemplateColumns = "minmax(0,1fr) auto";
			const info = Ravi.el("div");
			const title = Ravi.el(line.url ? "a" : "span", "rv-line-name", line.item_name);
			if (line.url) title.href = line.url;
			info.append(title, Ravi.el("div", "rv-line-meta", `SKU: ${line.item_code} · ${line.qty} × ${line.rate_label}`));
			item.append(info, Ravi.el("div", "rv-line-amount", line.amount_label));
			items.appendChild(item);
		});

		const summary = Ravi.el("div", "rv-panel");
		summary.appendChild(Ravi.el("h2", "", "Summary"));
		summary.append(
			row("Subtotal", order.totals.subtotal_label),
			row("Shipping", order.totals.shipping_label),
			row("Tax", order.totals.tax_label),
			row("Total", order.totals.grand_total_label, true)
		);
		if (order.address) {
			summary.appendChild(Ravi.el("h3", "", "Delivery address"));
			const address = Ravi.el("div", "rv-address-text", order.address);
			address.style.whiteSpace = "pre-line";
			summary.appendChild(address);
		}
		if (order.notes) summary.append(Ravi.el("h3", "", "Your notes"), Ravi.el("p", "rv-address-text", order.notes));

		const grid = Ravi.el("div");
		grid.style.cssText = "display:grid;grid-template-columns:minmax(0,1fr) minmax(0,0.62fr);gap:28px;align-items:start";
		grid.className = "rv-order-grid";
		grid.append(items, summary);
		root.append(head, grid);
	};

	Ravi.call("account.get_order", { name }, { method: "GET" })
		.then(render)
		.catch((error) => {
			root.textContent = "";
			const empty = Ravi.el("div", "rv-empty rv-panel");
			const link = Ravi.el("a", "rv-btn", "View my orders");
			link.href = "/dealer/account/orders";
			empty.append(Ravi.el("h2", "", "Order not found"), Ravi.el("p", "", error.status === 404 ? "We couldn’t find this order in your account." : error.message), link);
			root.appendChild(empty);
		});
})();
