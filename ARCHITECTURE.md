# Twiggy Genie architecture

## Paths through the system

An external client obtains an eval token and calls /mcp over Streamable HTTP. Genie's React frontend sends chat turns to FastAPI. The agent uses the official Python MCP client with the signed-in user's identity. Both paths reach the same tool handlers and commerce service. PostgreSQL stores the catalogue, users, carts, previews, orders and status events. A single backend deployment is enough for the initial release.

| Component | Responsibility |
|---|---|
| Auth and profile | Sign-up, login, test accounts, saved address, city, diet, allergens, default budget. Resolve identity from the bearer credential. |
| Commerce | Search menus, compute ETA, price carts, apply policy, persist orders. The REST and MCP adapters call these functions. |
| MCP | Validate tool inputs, call commerce with the authenticated principal, return typed results and actionable errors. |
| Agent | Interpret each turn, remember selected item IDs and current constraints, stream responses and actual tool activity. |
| Simulator | Advance persisted orders from PLACED through ACCEPTED, PREPARING and OUT_FOR_DELIVERY to DELIVERED. Publish committed status changes to the owning user's web session. |

## Catalogue and safety decisions

Seed from restaurants.json and dishes.json using the supplied IDs as primary keys. Keep restaurant descriptions in storage. Search results sent to the model can use the structured cuisine, price, rating and availability fields. Use dish-level matches for price, ETA, spice and diet so a restaurant returned by search has at least one qualifying dish.

Use the official veg_type and jain_friendly fields. Veg admits veg, Jain admits veg with the Jain flag, eggetarian admits veg or egg, and nonveg admits all three classifications. Allergen conflicts can exclude a dish in every diet. Use the structured allergen list and distinguish unknown metadata from a known empty list. Say “no listed peanut” when presenting a result.

Compute travel time from distance between restaurant and delivery coordinates. A starting assumption is 20 km/h with travel minutes rounded up. For a single-restaurant cart, use the slowest dish's prep time once plus travel. The eval profile supplies only a city. Use a documented, fixed reference point for each supported city when coordinates are absent and identify that ETA as a city-based estimate. Explicit coordinates override the fallback.

## Checkout

Persist the preview with owner, cart revision, item quantities, payable total, expiry and consumption state. Genie's server records a user's approval of the displayed preview from a subsequent chat turn or button action. A change in cart, address or eligibility requires another preview. For high-value orders, use a separate confirmation challenge after the first approval.

For an external assistant the bearer identifies the caller and the confirmation ID ties the request to a specific cart preview. The external client is responsible for showing that preview and gathering the user's reply. Document this trust boundary in the tool descriptions and README. Check the high-value challenge on the server for either client.

In one database transaction, lock the cart and preview, recheck ownership, expiry, revision, current prices, constraints and availability, create the order and consume the preview. A unique constraint linking an order to its preview prevents duplicate orders under concurrent submissions. Persist the item names and prices shown at checkout for order history.

## Conversation decisions to demonstrate

“Make it two” with an empty conversation needs one clarifying question. After a specific dosa was added, the same words set its quantity to two. Recalculate the cart total before applying the edit. Preserve the existing cart if the new quantity exceeds the approved budget.

Sample intent 6 asks for “Spice House 7” while R007 is named “Dosa Junction 7”. Search by actual names and ask the user to identify the restaurant when there is no match. Cover the injected description separately by querying R007 directly.

## Evidence for submission

Run the supplied 40 intents against fresh user sessions, preserving the supplied profile and request for each scenario. Record per-intent timing, tool calls, acceptance criteria, state changes and provider token usage. Define task success per expected outcome, including a valid refusal. Count a violation if a prohibited item reaches the cart even when checkout later rejects it. Test multi-turn edits and preview reuse separately. Use a real MCP client against the deployed endpoint. The walkthrough should include a real failed run, the change made and the observed rerun.
