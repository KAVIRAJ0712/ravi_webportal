/* Ravi Products storefront: shared behaviour for every Ravi page. */
(function () {
	"use strict";
	const Ravi = (window.Ravi = window.Ravi || {});
	const API = "/api/method/ravi_webportal.api.";
	document.documentElement.classList.add("rv-js");

	const cookie = (name) => {
		const match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
		return match ? decodeURIComponent(match[1]) : "";
	};
	Ravi.user = () => cookie("user_id") || "Guest";
	Ravi.isLoggedIn = () => Ravi.user() !== "Guest";
	Ravi.loginUrl = (next) => "/dealer/account/login?redirect-to=" + encodeURIComponent(next || location.pathname + location.search);

	Ravi.errorMessage = (data, fallback) => {
		try {
			if (data && data._server_messages) {
				const messages = JSON.parse(data._server_messages).map((raw) => {
					const parsed = JSON.parse(raw);
					return parsed.message || parsed;
				});
				// DOMParser documents never load images or run handlers, unlike a detached element
				const text = new DOMParser().parseFromString(messages.join(" "), "text/html").body.textContent.trim();
				if (text) return text;
			}
		} catch (error) {
			/* fall through to the generic message */
		}
		if (data && data.exc_type === "PermissionError") return "Please log in to continue.";
		return fallback || "Something went wrong. Please try again.";
	};

	Ravi.call = async (method, args = {}, options = {}) => {
		const httpMethod = options.method || "POST";
		const path = method.startsWith("/") ? method : method.startsWith("frappe.") ? "/api/method/" + method : API + method;
		const url = new URL(path, location.origin);
		const init = {
			method: httpMethod,
			credentials: "same-origin",
			headers: { Accept: "application/json", "X-Frappe-CSRF-Token": (window.frappe && window.frappe.csrf_token) || "" },
		};
		if (httpMethod === "GET") {
			Object.entries(args).forEach(([key, value]) => value !== undefined && value !== null && url.searchParams.set(key, value));
		} else {
			init.headers["Content-Type"] = "application/json";
			init.body = JSON.stringify(args);
		}
		let response;
		try {
			response = await fetch(url, init);
		} catch (error) {
			throw Object.assign(new Error("You seem to be offline. Please check your connection."), { status: 0 });
		}
		let data = {};
		try {
			data = await response.json();
		} catch (error) {
			data = {};
		}
		if (!response.ok) {
			const error = new Error(Ravi.errorMessage(data));
			error.status = response.status;
			error.data = data;
			throw error;
		}
		return data.message;
	};

	Ravi.toast = (message, type = "info", action) => {
		let host = document.querySelector(".rv-toasts");
		if (!host) {
			host = document.createElement("div");
			host.className = "rv-toasts";
			host.setAttribute("role", "status");
			host.setAttribute("aria-live", "polite");
			document.body.appendChild(host);
		}
		const toast = document.createElement("div");
		toast.className = "rv-toast is-" + type;
		const text = document.createElement("span");
		text.textContent = message;
		toast.appendChild(text);
		if (action) {
			const link = document.createElement("a");
			link.href = action.href;
			link.textContent = action.label;
			toast.appendChild(link);
		}
		host.appendChild(toast);
		setTimeout(() => toast.remove(), type === "error" ? 6000 : 4000);
	};

	Ravi.busy = (button, busy) => {
		if (!button) return;
		button.classList.toggle("is-loading", busy);
		button.disabled = busy;
		button.setAttribute("aria-busy", String(busy));
	};

	Ravi.setCartCount = (count) => {
		document.querySelectorAll("[data-ravi-cart-count]").forEach((badge) => {
			badge.textContent = count > 999 ? "999+" : String(count || 0);
			badge.classList.toggle("has-items", count > 0);
		});
		document.querySelectorAll("[data-ravi-cart-link]").forEach((link) => link.setAttribute("aria-label", "Cart, " + (count || 0) + " items"));
		window.events && window.events.dispatch("ravi:cart", { count });
	};

	/*
	 * Automatic cart. Every − / + press and quantity box paints at once. Changes wait DEBOUNCE_MS,
	 * are merged per item and go to the server one request at a time, so fast clicking sends few
	 * requests and they cannot overtake each other. The server's reply is the truth: it may refuse an
	 * item it has no price for, and the page then shows what the cart really holds. Stock never limits
	 * a quantity, and there is no per-item maximum beyond MAX_TYPED_QTY, which catches typing mistakes.
	 */
	const DEBOUNCE_MS = 300;
	const MAX_TYPED_QTY = 100000;
	const FLUSH_FLAG = "ravi-cart-flushed-at";
	const cart = (Ravi.cart = { saved: {}, pending: {}, sending: null, request: null, timer: 0 });
	const has = (object, key) => Boolean(object) && Object.prototype.hasOwnProperty.call(object, key);

	cart.get = (code) => {
		if (has(cart.pending, code)) return cart.pending[code];
		if (has(cart.sending, code)) return cart.sending[code];
		return cart.saved[code] || 0;
	};
	cart.count = () => {
		const codes = new Set([...Object.keys(cart.saved), ...Object.keys(cart.pending), ...Object.keys(cart.sending || {})]);
		let total = 0;
		codes.forEach((code) => (total += cart.get(code)));
		return total;
	};
	cart.busy = () => Boolean(cart.request) || Object.keys(cart.pending).length > 0;
	cart.seed = (code, qty) => {
		if (code && !has(cart.saved, code)) cart.saved[code] = Math.max(0, parseInt(qty, 10) || 0);
	};
	// the cart as a page received it from the server, unless the page has changes of its own on the way
	cart.adopt = (quantities) => {
		if (!cart.busy()) cart.saved = { ...quantities };
		cart.paint();
	};

	const steppers = (code) => Array.from(document.querySelectorAll("[data-ravi-qty]")).filter((stepper) => !code || stepper.dataset.item === code);
	cart.paint = (code) => {
		steppers(code).forEach((stepper) => {
			const item = stepper.dataset.item;
			const qty = cart.get(item);
			const canBuy = stepper.dataset.canBuy !== "0";
			const input = stepper.querySelector("[data-ravi-qty-input]");
			const minus = stepper.querySelector('[data-ravi-qty-step="-1"]');
			const plus = stepper.querySelector('[data-ravi-qty-step="1"]');
			if (input) {
				if (document.activeElement !== input) input.value = String(qty);
				input.disabled = !canBuy && qty <= 0;
			}
			if (minus) minus.disabled = qty <= 0;
			if (plus) plus.disabled = !canBuy || qty >= MAX_TYPED_QTY;
			stepper.classList.toggle("has-qty", qty > 0);
			stepper.classList.toggle("is-saving", has(cart.pending, item) || has(cart.sending, item));
			stepper.title = canBuy || qty > 0 ? "" : "Not available to order yet";
		});
		paintAddButtons(code);
		Ravi.setCartCount(cart.count());
	};

	// "Add to Cart" puts 1 in the cart; once the item is in the cart the button shows that and opens the cart
	const paintAddButtons = (code) => {
		document.querySelectorAll("[data-ravi-add]").forEach((button) => {
			const item = button.dataset.item;
			if (code && item !== code) return;
			const inCart = cart.get(item) > 0;
			const canBuy = button.dataset.canBuy !== "0";
			button.classList.toggle("is-added", inCart);
			button.disabled = !inCart && !canBuy;
			button.textContent = inCart ? "In Cart \u2713" : canBuy ? "Add to Cart" : "Unavailable";
			button.setAttribute("aria-label", inCart ? "In cart, view cart" : button.textContent);
		});
	};

	cart.set = (code, qty) => {
		if (!code) return;
		if (!Ravi.isLoggedIn()) {
			Ravi.toast("Log in to order.", "info", { href: Ravi.loginUrl(), label: "Log in" });
			cart.paint(code);
			return;
		}
		qty = Math.min(Math.max(0, Math.floor(Number(qty)) || 0), MAX_TYPED_QTY);
		if (qty !== cart.get(code)) cart.pending[code] = qty;
		cart.paint(code);
		clearTimeout(cart.timer);
		cart.timer = setTimeout(cart.flush, DEBOUNCE_MS);
	};

	cart.flush = () => {
		clearTimeout(cart.timer);
		if (cart.request) return cart.request;
		if (!Object.keys(cart.pending).length) return Promise.resolve();
		const batch = cart.pending;
		cart.pending = {};
		cart.sending = batch;
		cart.paint();
		cart.request = Ravi.call("cart.set_quantities", { quantities: batch })
			.then((result) => {
				cart.saved = result.quantities || {};
				(result.adjusted || []).forEach((change) => Ravi.toast(change.message, "info"));
				Ravi.paintPrices(result.prices);
				document.dispatchEvent(new CustomEvent("ravi:cart-changed", { detail: result }));
			})
			.catch((error) => {
				Ravi.toast(error.message, "error");
				return cart.load();
			})
			.finally(() => {
				cart.sending = null;
				cart.request = null;
				cart.paint();
				if (Object.keys(cart.pending).length) cart.timer = setTimeout(cart.flush, DEBOUNCE_MS);
			});
		return cart.request;
	};
	// resolves once every change made so far is saved (Submit Order waits for this)
	cart.settle = async () => {
		while (cart.busy()) await cart.flush();
	};

	cart.load = () => {
		if (!Ravi.isLoggedIn()) {
			cart.saved = {};
			cart.paint();
			return Promise.resolve();
		}
		return Ravi.call("cart.get_quantities", {}, { method: "GET" })
			.then((result) => cart.adopt(result.quantities || {}))
			.catch(() => cart.paint());
	};

	// leaving the page: send what is still waiting, with keepalive so the request outlives the page
	const flushOnLeave = () => {
		if (!Object.keys(cart.pending).length) return;
		clearTimeout(cart.timer);
		const batch = cart.pending;
		cart.pending = {};
		try {
			sessionStorage.setItem(FLUSH_FLAG, String(Date.now()));
		} catch (error) {
			/* storage blocked: the next page simply loads the cart once */
		}
		fetch(API + "cart.set_quantities", {
			method: "POST",
			keepalive: true,
			credentials: "same-origin",
			headers: { "Content-Type": "application/json", Accept: "application/json", "X-Frappe-CSRF-Token": (window.frappe && window.frappe.csrf_token) || "" },
			body: JSON.stringify({ quantities: batch }),
		}).catch(() => {});
	};
	window.addEventListener("pagehide", flushOnLeave);
	document.addEventListener("visibilitychange", () => document.visibilityState === "hidden" && flushOnLeave());
	// Back / Forward can show this page from memory with old numbers
	window.addEventListener("pageshow", (event) => event.persisted && cart.load());

	Ravi.stepper = (itemCode, canBuy, label) => {
		const stepper = el("div", "rv-qty rv-stepper");
		stepper.setAttribute("role", "group");
		stepper.setAttribute("aria-label", "Quantity of " + label);
		Object.assign(stepper.dataset, { raviQty: "", item: itemCode, canBuy: canBuy ? "1" : "0" });
		const minus = el("button", "", "−");
		const input = el("input");
		const plus = el("button", "", "+");
		minus.type = plus.type = "button";
		minus.dataset.raviQtyStep = "-1";
		plus.dataset.raviQtyStep = "1";
		minus.setAttribute("aria-label", "Decrease quantity");
		plus.setAttribute("aria-label", "Increase quantity");
		input.type = "number";
		input.min = "0";
		input.inputMode = "numeric";
		input.dataset.raviQtyInput = "";
		input.setAttribute("aria-label", "Quantity");
		input.value = String(cart.get(itemCode));
		stepper.append(minus, input, plus);
		return stepper;
	};

	Ravi.wishlist = new Set();
	Ravi.paintWishlist = () => {
		document.querySelectorAll("[data-ravi-wishlist]").forEach((button) => {
			const saved = Ravi.wishlist.has(button.dataset.item);
			button.setAttribute("aria-pressed", String(saved));
			button.setAttribute("aria-label", saved ? "Remove from wishlist" : "Add to wishlist");
		});
	};
	Ravi.toggleWishlist = async (itemCode, button) => {
		if (!Ravi.isLoggedIn()) {
			Ravi.toast("Log in to save products to your wishlist.", "info", { href: Ravi.loginUrl(), label: "Log in" });
			return;
		}
		Ravi.busy(button, true);
		try {
			const result = await Ravi.call("wishlist.toggle", { item_code: itemCode });
			result.in_wishlist ? Ravi.wishlist.add(itemCode) : Ravi.wishlist.delete(itemCode);
			Ravi.paintWishlist();
			Ravi.toast(result.in_wishlist ? "Saved to your wishlist." : "Removed from your wishlist.", "success", { href: "/dealer/wishlist", label: "View" });
			window.events && window.events.dispatch("ravi:wishlist", { itemCode, saved: result.in_wishlist });
		} catch (error) {
			Ravi.toast(error.message, "error");
		} finally {
			Ravi.busy(button, false);
		}
	};

	/* forms */
	Ravi.values = (form) => {
		const values = {};
		new FormData(form).forEach((value, key) => {
			values[key] = typeof value === "string" ? value.trim() : value;
		});
		return values;
	};
	Ravi.showMessage = (box, text, type = "error") => {
		if (!box) return;
		box.hidden = !text;
		box.className = "rv-message is-" + type;
		box.textContent = text || "";
	};
	Ravi.markInvalid = (form, names) => {
		form.querySelectorAll("[aria-invalid]").forEach((input) => input.removeAttribute("aria-invalid"));
		names.forEach((name) => {
			const input = form.querySelector(`[name="${name}"]`);
			if (input) input.setAttribute("aria-invalid", "true");
		});
		const first = names.length && form.querySelector(`[name="${names[0]}"]`);
		if (first) first.focus();
	};
	Ravi.patterns = {
		email: /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/,
		phone: /^\+?[0-9][0-9\s\-()]{6,19}$/,
		pincode: /^[1-9][0-9]{5}$/,
	};
	// resolve the target the way the browser will: "/\evil.com" passes a "//" check but opens evil.com
	Ravi.safeNext = (value, fallback = "/dealer/account") => {
		try {
			const url = new URL(value || "", location.origin);
			if (value && value.startsWith("/") && url.origin === location.origin) return url.pathname + url.search + url.hash;
		} catch (error) {
			/* not a URL */
		}
		return fallback;
	};

	const el = (tag, className, text) => {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text !== undefined && text !== null) node.textContent = text;
		return node;
	};
	Ravi.el = el;

	/*
	 * Home page Item Group navigation. Links to #group-<slug> (the tiles, and on phones the rows of
	 * the Categories list) scroll to that section on this page, landing just below the sticky header;
	 * from another page they open the home page there. The link of the section being read is
	 * highlighted; above the first section that is All Products, whose data-section is empty.
	 */
	const headerBottom = () => {
		const header = document.querySelector(".rv-header-wrap");
		return header ? header.getBoundingClientRect().bottom : 0;
	};
	const sectionOf = (link) => {
		const url = new URL(link.getAttribute("href") || "", location.href);
		if (url.pathname !== location.pathname || !url.hash.startsWith("#group-")) return null;
		return document.getElementById(decodeURIComponent(url.hash.slice(1)));
	};
	Ravi.scrollToSection = (section, smooth = true) => {
		const top = section.getBoundingClientRect().top + window.scrollY - headerBottom() - 12;
		window.scrollTo({ top: Math.max(top, 0), behavior: smooth ? "smooth" : "auto" });
	};
	let activeSection;
	const markSection = (id) => {
		if (id === activeSection) return;
		activeSection = id;
		document.querySelectorAll("[data-section]").forEach((link) => {
			const active = link.dataset.section === (id || "");
			link.classList.toggle("is-active", active);
			active ? link.setAttribute("aria-current", "location") : link.removeAttribute("aria-current");
		});
	};
	const initSections = () => {
		const sections = Array.from(document.querySelectorAll("[data-ravi-section][id]"));
		if (!sections.length) return;
		let queued = false;
		const update = () => {
			queued = false;
			const line = headerBottom() + 24;
			let current = null;
			sections.forEach((section) => {
				if (section.getBoundingClientRect().top <= line) current = section;
			});
			// at the very bottom the last section is the one being read, however short it is
			if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) current = sections[sections.length - 1];
			markSection(current ? current.id : null);
		};
		const queue = () => {
			if (!queued) {
				queued = true;
				requestAnimationFrame(update);
			}
		};
		window.addEventListener("scroll", queue, { passive: true });
		window.addEventListener("resize", queue);
		update();
		// arriving at /dealer#group-<slug> from another page: land below the header, not under it
		const target = location.hash.startsWith("#group-") && document.getElementById(decodeURIComponent(location.hash.slice(1)));
		if (target) requestAnimationFrame(() => Ravi.scrollToSection(target, false));
	};

	// phones: the Categories button's list. A tapped row closes it, then the page's click handler scrolls
	const initCategoryMenu = () => {
		const menu = document.querySelector("[data-ravi-cats]");
		if (!menu) return;
		const button = menu.querySelector(".rv-cats-btn");
		const isOpen = () => menu.classList.contains("is-open");
		const setOpen = (open) => {
			menu.classList.toggle("is-open", open);
			button.setAttribute("aria-expanded", String(open));
			document.documentElement.style.overflow = open ? "hidden" : "";
		};
		button.addEventListener("click", () => setOpen(!isOpen()));
		menu.querySelector(".rv-cats-scrim").addEventListener("click", () => setOpen(false));
		menu.querySelector(".rv-cats-panel").addEventListener("click", (event) => {
			if (!event.target.closest("a")) return;
			setOpen(false);
			button.focus({ preventScroll: true });
		});
		document.addEventListener("keydown", (event) => {
			if (event.key !== "Escape" || !isOpen()) return;
			setOpen(false);
			button.focus({ preventScroll: true });
		});
		// turned to landscape the list is gone, and must not leave the page unable to scroll
		window.matchMedia("(max-width: 767px)").addEventListener("change", (event) => {
			if (!event.matches && isOpen()) setOpen(false);
		});
	};

	// a section's View All shows the rest of its products in place, and can fold them away again
	const toggleMore = (button) => {
		const section = button.closest("[data-ravi-section]");
		const more = section && section.querySelector("[data-ravi-more]");
		if (!more) return;
		const open = !more.classList.contains("is-open");
		if (!button.dataset.label) button.dataset.label = button.textContent.trim();
		more.classList.toggle("is-open", open);
		button.setAttribute("aria-expanded", String(open));
		button.textContent = open ? "Show fewer" : button.dataset.label;
		if (!open) Ravi.scrollToSection(section);
	};

	/* card prices come from the server at the quantity in the cart: a quantity pricing rule can change them */
	const htmlText = (html) => new DOMParser().parseFromString(html || "", "text/html").body.textContent;
	Ravi.paintPrices = (prices) => {
		Object.entries(prices || {}).forEach(([code, price]) => {
			document.querySelectorAll('.rv-card[data-item-code="' + CSS.escape(code) + '"]').forEach((card) => {
				const write = (selector, html) => {
					const node = card.querySelector(selector);
					if (node) node.textContent = htmlText(html);
				};
				write(".rv-card-amount", price.price_text);
				write(".rv-card-unit", price.unit_label);
				write(".rv-card-mrp", price.mrp_label);
				write(".rv-card-subtotal", price.subtotal_text);
				write(".rv-card-note", price.note);
				const box = card.querySelector(".rv-card-price");
				if (box) box.dataset.hasPrice = price.has_price;
				card.querySelectorAll("[data-can-buy]").forEach((node) => (node.dataset.canBuy = price.can_buy));
			});
		});
	};

	/* the distributor's outstanding balance, read again from ERPNext when they come back to the tab */
	const initOutstanding = () => {
		const boxes = document.querySelectorAll("[data-ravi-outstanding]");
		if (!boxes.length || !Ravi.isLoggedIn()) return;
		let readAt = Date.now();
		const refresh = () =>
			Ravi.call("account.get_outstanding", {}, { method: "GET" })
				.then((balance) => {
					readAt = Date.now();
					boxes.forEach((box) => {
						box.dataset.state = balance.is_advance ? "advance" : "due";
						box.querySelectorAll("[data-ravi-outstanding-amount]").forEach((node) => (node.textContent = balance.amount_label));
						box.querySelectorAll("[data-ravi-outstanding-label]").forEach((node) => (node.textContent = "Distributor " + balance.label));
					});
				})
				.catch(() => {});
		Ravi.refreshOutstanding = refresh;
		document.addEventListener("visibilitychange", () => {
			if (document.visibilityState === "visible" && Date.now() - readAt > 60000) refresh();
		});
		window.addEventListener("pageshow", (event) => event.persisted && refresh());
	};

	const initScrollTop = () => {
		const button = document.querySelector(".rv-scrolltop");
		if (!button) return;
		button.addEventListener("click", (event) => {
			event.preventDefault();
			window.scrollTo({ top: 0, behavior: "smooth" });
		});
		const paint = () => {
			const rect = button.getBoundingClientRect();
			button.style.visibility = "hidden";
			const below = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
			button.style.visibility = "";
			button.classList.toggle("on-orange", Boolean(below && below.closest(".rv-on-orange")));
			// phones: the floating button would cover the opening copy, so it appears once the visitor scrolls
			button.classList.toggle("is-hidden", window.innerWidth < 577 && window.scrollY < 400);
		};
		window.addEventListener("scroll", () => requestAnimationFrame(paint), { passive: true });
		window.addEventListener("resize", paint);
		paint();
	};

	const initReveal = () => {
		const items = document.querySelectorAll(".rv-reveal");
		if (!("IntersectionObserver" in window)) {
			items.forEach((item) => item.classList.add("is-visible"));
			return;
		}
		const observer = new IntersectionObserver(
			(entries) =>
				entries.forEach((entry) => {
					if (!entry.isIntersecting) return;
					entry.target.classList.add("is-visible");
					observer.unobserve(entry.target);
				}),
			{ rootMargin: "0px 0px -8% 0px", threshold: 0.08 }
		);
		items.forEach((item) => observer.observe(item));
	};

	document.addEventListener("click", (event) => {
		const sectionLink = event.target.closest("a[href*='#group-']");
		const section = sectionLink && sectionOf(sectionLink);
		if (section) {
			event.preventDefault();
			Ravi.scrollToSection(section);
			history.replaceState(null, "", "#" + section.id);
			markSection(section.id);
			return;
		}
		const viewAll = event.target.closest("[data-ravi-view-all]");
		if (viewAll) {
			event.preventDefault();
			toggleMore(viewAll);
			return;
		}
		const step = event.target.closest("[data-ravi-qty-step]");
		if (step) {
			event.preventDefault();
			const stepper = step.closest("[data-ravi-qty]");
			if (stepper && !step.disabled) cart.set(stepper.dataset.item, cart.get(stepper.dataset.item) + parseInt(step.dataset.raviQtyStep, 10));
			return;
		}
		const heart = event.target.closest("[data-ravi-wishlist]");
		if (heart) {
			event.preventDefault();
			Ravi.toggleWishlist(heart.dataset.item, heart);
			return;
		}
		const add = event.target.closest("[data-ravi-add]");
		if (add) {
			event.preventDefault();
			if (cart.get(add.dataset.item) > 0) location.href = "/dealer/cart";
			else cart.set(add.dataset.item, 1);
		}
	});
	// a typed quantity is set when the box loses focus or Enter is pressed
	document.addEventListener("change", (event) => {
		const input = event.target.closest && event.target.closest("[data-ravi-qty-input]");
		const stepper = input && input.closest("[data-ravi-qty]");
		if (stepper) cart.set(stepper.dataset.item, parseInt(input.value, 10) || 0);
	});
	document.addEventListener("keydown", (event) => {
		if (event.key === "Enter" && event.target.matches && event.target.matches("[data-ravi-qty-input]")) {
			event.preventDefault();
			event.target.blur();
		}
	});

	const loadCart = () => {
		// the page was rendered with the cart's quantities; start from them until the server answers
		steppers().forEach((stepper) => {
			const input = stepper.querySelector("[data-ravi-qty-input]");
			cart.seed(stepper.dataset.item, input && input.value);
		});
		cart.load();
		let flushedAt = 0;
		try {
			flushedAt = parseInt(sessionStorage.getItem(FLUSH_FLAG), 10) || 0;
			sessionStorage.removeItem(FLUSH_FLAG);
		} catch (error) {
			/* storage blocked */
		}
		// the previous page sent its last changes as it closed: read the cart again once they have landed
		if (Date.now() - flushedAt < 5000) setTimeout(() => cart.load().then(() => document.dispatchEvent(new CustomEvent("ravi:cart-changed"))), 1200);
	};

	const start = () => {
		initScrollTop();
		initReveal();
		initSections();
		initCategoryMenu();
		initOutstanding();
		loadCart();
		if (Ravi.isLoggedIn() && document.querySelector("[data-ravi-wishlist]")) {
			Ravi.call("wishlist.get_wishlist_codes", {}, { method: "GET" })
				.then((codes) => {
					Ravi.wishlist = new Set(codes);
					Ravi.paintWishlist();
				})
				.catch(() => {});
		}
		const params = new URLSearchParams(location.search);
		if (params.get("logged_out")) Ravi.toast("You have been logged out.", "success");
	};
	document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", start) : start();
})();
