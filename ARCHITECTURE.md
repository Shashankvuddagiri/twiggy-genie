# Twiggy Genie · From chat to checkout

The React app and FastAPI run together on Render. Neon PostgreSQL stores sessions, menus, carts, checkout previews and simulated orders.

## Two clients, one set of tools

- **Genie** receives a chat turn at `POST /api/chat`. Gemini and local rules help interpret the request. [Genie](backend/genie.py) uses the Python MCP client to call the same server’s `/mcp` endpoint over loopback, forwarding the user’s bearer token.
- **External clients** connect directly to [`/mcp`](https://twiggy-genie-5xam.onrender.com/mcp) over Streamable HTTP with their own bearer token. Evaluators can obtain one from `POST /api/eval/token`.

[Authentication](backend/auth.py) checks the token hash against an unexpired session. FastAPI checks identity at chat entry, and the [MCP endpoint](backend/main.py) checks it on every request. The tools use the resulting user ID to scope cart, preview and order operations. Missing or invalid tokens receive HTTP 401.

## Follow one order

1. **Find a dish.** `search_restaurants` calls [commerce](backend/commerce.py). It combines profile and order restrictions using the strictest diet, all excluded allergens and the lowest budget. It excludes closed restaurants and incompatible dishes. When allergens are excluded, unknown allergen data also disqualifies a dish. `get_menu` shows the full menu.
2. **Build the cart.** `add_to_cart` checks the proposed cart against current prices, availability, diet, allergens and the full payable budget before writing to PostgreSQL. All items must come from one restaurant.
3. **Review checkout.** `preview_order` rechecks the cart and saves an owner-specific snapshot of its revision, items, quantities, total and delivery details. The confirmation expires after five minutes. Genie keeps the confirmation ID server-side and requires an affirmative reply tied to the displayed preview. External clients must show the preview and collect approval themselves.
4. **Place and track.** [Checkout](backend/checkout.py) locks the cart and preview, checks ownership and expiry, and compares a freshly computed snapshot with the saved one. On final approval, one transaction consumes the preview, creates the order and clears the cart. A unique preview reference prevents duplicate orders. The [simulator](backend/orders.py) records status changes for `track_order` and the owner’s live event stream.

## When approval must be renewed

**Cart edits.** Every successful edit increments the cart revision. Even changing a quantity back to its original value leaves a different revision. `place_order` rejects the stale confirmation and requires a new preview.

**Totals above ₹2,000.** The first approval returns `SECOND_APPROVAL_REQUIRED`, replaces the confirmation ID and preserves the original expiry. The cart stays intact. Only a separate approval with the new ID can place the order, and all checkout checks run again.
