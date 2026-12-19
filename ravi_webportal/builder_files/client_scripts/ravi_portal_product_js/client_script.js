/* Ravi wishlist page: a product taken off the list leaves the page. */
(function () {
	"use strict";
	const Ravi = window.Ravi;
	if (!Ravi) return;

	const wishlist = document.getElementById("rv-wishlist");
	if (wishlist && window.events) {
		window.events.listen("ravi:wishlist", ({ itemCode, saved }) => {
			if (saved) return;
			const card = wishlist.querySelector(`[data-item-code="${CSS.escape(itemCode)}"]`);
			if (card) card.remove();
			if (!wishlist.querySelector("[data-item-code]")) location.reload();
		});
	}
})();
