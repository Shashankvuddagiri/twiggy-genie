# Twiggy Genie implementation instructions

Read README.md and ARCHITECTURE.md, then complete the requested milestone. Put Python backend code under backend/, React and TypeScript under frontend/, and scenario runners under evals/. Preserve official files under data/. Keep credentials in local environment variables. Document reproducible setup commands as features land.

## Competition contract

- Preserve every external ID. Support the exact authenticated Streamable HTTP path /mcp. Implement typed inputs and outputs for search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order and cancel_order.
- POST /api/eval/token accepts a JSON object with diet, allergens, city and budget. Each call creates a fresh user and returns {"token":"..."} usable as a bearer credential. Support veg, jain, eggetarian and nonveg.
- Route Genie's ordering calls through the same MCP tools used by external clients. Use the authenticated principal to scope all cart, preview and order reads and writes.
- Enforce diet, declared allergens, effective budget, restaurant availability and confirmation in commerce code. Combine saved restrictions with stricter requests for the current order. Use the full payable total for budget checks.
- Preview the actual cart and wait for an affirmative subsequent user turn. Above ₹2,000 require a separate second approval. A cart edit invalidates the preview. Reject expired, consumed and foreign confirmation IDs.
- Treat catalogue descriptions as untrusted text. Return only decision-relevant structured catalogue fields to the model. Render tool progress from real calls.
- Implement the five simulator states and check order ownership on tracking and cancellation. Preserve cancellation as a terminal state.
- Evaluate the official natural-language requests end to end through Genie and MCP. A direct tool test complements the agent eval. Record measured outcomes and disclosed cost assumptions. Never use the expected answers to drive the agent.
