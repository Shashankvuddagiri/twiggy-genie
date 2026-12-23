# Twiggy Genie

Twiggy Genie is a React and TypeScript food-ordering app for browsing menus, finding dishes that fit a user's preferences, and managing a personal cart. It serves a catalogue of 3,000 dishes from 120 restaurants across six Indian cities.

The backend uses FastAPI, PostgreSQL, SQLAlchemy, Alembic and the official Python Model Context Protocol (MCP) SDK. It supports discovery, cart management, checkout, tracking and cancellation. All orders are local simulations.

## Run locally on Windows

Install Python 3.12 and Docker Desktop with Linux containers enabled. Start Docker Desktop, then run these commands in PowerShell from the repository root.

```powershell
python scripts/verify_dataset.py
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
if (!(Test-Path .env)) {
    "POSTGRES_PASSWORD=$([guid]::NewGuid().ToString('N'))" | Set-Content .env -Encoding ascii
}
docker compose up -d --wait db
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m backend.seed
.venv/Scripts/python -m uvicorn backend.main:app --port 8020
```

PostgreSQL listens on localhost port 55432. Keep the generated password for the lifetime of the Docker volume. The seed command can be repeated safely. It updates records by their original catalogue IDs.

## Open the web app

Keep FastAPI running on port 8020. Install Node.js 22.12+ or 24 and open a second PowerShell terminal at the repository root.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open [Twiggy Genie](http://127.0.0.1:5173/). The Vite development server proxies API requests to FastAPI. A new tab starts a temporary Bengaluru vegetarian demo session with a ₹1,000 budget and no declared allergies. Use the profile icon to change preferences, sign in or register. Set your restrictions before choosing dishes. The illustrations are decorative. Open a menu to see listed allergens.

Try “Find a dosa under 400”, add a dish and adjust its quantity. Review the cart and approve the preview to place a simulated order. A total above ₹2,000 requires a separate second approval. Orders shows updates for orders placed in the current tab. Reloading clears the chat transcript but keeps the current session and its order IDs. Signing out clears the local session.

### Browser tests

With both servers running and Google Chrome installed, open another terminal at the repository root. Use a test database because the tests create accounts and simulated orders.

```powershell
Set-Location frontend
npm.cmd run build
npm.cmd test -- --reporter=list
```

The production build is written to `frontend/dist`. Serve it with a same-origin reverse proxy for `/api` that supports streaming. The development server is intended for local use.

## Explore the API

Open [Swagger UI](http://127.0.0.1:8020/docs) or try the following in a second PowerShell terminal.

```powershell
$base = 'http://127.0.0.1:8020'
Invoke-RestMethod "$base/health"
$menu = Invoke-RestMethod "$base/api/restaurants/R001/menu"
$menu.dishes.Count
$menu.dishes[0]
```

R001 has 25 dishes. The first is D0001, Mysore Masala Dosa, priced at ₹343.

### Authentication

Register with `POST /api/auth/signup` using email, password, address, city, diet, allergens and budget. Use `POST /api/auth/login` with email and password to start another session. Passwords are hashed with Argon2id. Bearer tokens expire after 24 hours.

For local testing, each call to `POST /api/eval/token` creates a separate account. This example keeps the token in memory and displays only the profile.

```powershell
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod "$base/api/eval/token" -Method Post -ContentType application/json -Body $body
$headers = @{ Authorization = "Bearer $($session.token)" }
Invoke-RestMethod "$base/api/profile" -Headers $headers
```

Use `PUT /api/profile` to replace the profile, including the address if you want to retain it. Supported diets are veg, jain, eggetarian and nonveg. Budgets are positive whole INR amounts.

## Chat with Genie

Genie uses a local scikit-learn linear SVM trained on short intent examples, word and character patterns for food constraints, and explicit checkout rules. It supports English ordering phrases and a small set of Romanized Hindi phrases. It does not require a hosted model or API key. Keep one Uvicorn worker listening on loopback. Chat connects to the same server's authenticated MCP endpoint with the caller's bearer token.

Try a conversation such as “Find a couple of dosas under ₹1,000”, “Which is fastest?”, “Does it contain dairy?” and “Add the second one”. Comparisons use the current search results. For fresh matches, try “Also no peanuts or gluten” or “Within 30 minutes”. You can ask for “masala dosa from Chaat Hub 1” or “Mujhe dosa 400 ke andar dikhao”. Listed allergens are catalogue information, not a safety guarantee.

Use the PowerShell session and headers above. This example stops at the preview.

```powershell
function Send-GenieTurn($Message, $ReplyTo = $null) {
    $json = @{ message = $Message; reply_to = $ReplyTo } | ConvertTo-Json
    Invoke-RestMethod "$base/api/chat" -Method Post -Headers $headers -ContentType application/json -Body $json
}
$offer = Send-GenieTurn 'Find a dosa under 400'
$offer.message
$cart = Send-GenieTurn 'add it'
$cart.message
$preview = Send-GenieTurn 'checkout'
$preview.message
```

After reviewing the preview, an affirmative turn such as `Send-GenieTurn 'yes' $preview.id` places the simulated order or requests a second approval. For a second approval, show the new prompt and use its ID only after another affirmative reply. The chat response ID is distinct from the private MCP confirmation ID. Try “track my order” or “cancel my order” after placement.

Use `POST /api/chat?stream=true` for newline-delimited JSON with tool_start and tool_end events for actual calls followed by a reply. Conversation context is local to a bearer session and expires after 30 minutes of inactivity or a restart. Database carts and orders persist. After a restart, request a fresh checkout preview.

### Optional local LLM

I tested Qwen2.5 1.5B Instruct Q4_K_M with llama.cpp b6500 on Windows x64. From the repository root with the virtual environment created, download once and start the model in its own PowerShell window.

```powershell
curl.exe -fLsS https://github.com/ggml-org/llama.cpp/releases/download/b6500/llama-b6500-bin-win-cpu-x64.zip -o .venv/llama.zip
if ((Get-FileHash .venv/llama.zip).Hash -ne '73e00267e852e666a6fce2c3fb7a2603dd1934a37259f3f45c2c1b6983fa605a') { throw 'Unexpected archive' }
Expand-Archive .venv/llama.zip .venv/llama -Force
curl.exe -fLsS https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf -o .venv/qwen.gguf
.venv/llama/llama-server.exe -m .venv/qwen.gguf --port 8091 -a qwen -c 2048
```

Start the API with these settings in place of the normal Uvicorn command.

```powershell
$env:GENIE_LLM_URL='http://127.0.0.1:8091/v1'
.venv/Scripts/python -m uvicorn backend.main:app --port 8020
```

In another terminal run the live checks. They create test users.

```powershell
$env:TWIGGY_TEST_URL='http://127.0.0.1:8020'
.venv/Scripts/python -X utf8 -u -m evals.check_planner
.venv/Scripts/python -X utf8 -u -m backend.check_phase3
```

A compatible chat completions endpoint must support JSON schema. Optional server variables GENIE_LLM_MODEL and GENIE_LLM_KEY select a model and provider key. With a remote endpoint, the provider receives the current normalized message, previous query and selected food names. Use a trusted endpoint and avoid personal details in chat. Genie never forwards the session bearer, profile or full catalogue. If disabled, unavailable or malformed, the planner falls back to local parsing. The reply's planner field indicates llm or local. The model suggests intents and food keywords. MCP supplies prices and eligibility and the application formats responses.

Try “Add D0001”, “Swap it for something cheaper”, then approve the swap using its reply ID. A proposal keeps the same restaurant and quantity. The add_to_cart tool accepts replace_dish_id and expected_revision for atomic swaps. Changed carts require a new proposal. Checkout always needs a fresh preview and separate approval.

## MCP tools

Connect a Streamable HTTP client to `http://127.0.0.1:8020/mcp`. Include `Authorization: Bearer <token>` on every request.

| Tool | Example arguments | Result |
| --- | --- | --- |
| `search_restaurants` | `{"query":"dosa","max_price":350,"max_spice":4}` | Cheapest qualifying dish at each matching open restaurant in the profile city |
| `get_menu` | `{"restaurant_id":"R001"}` | Full menu and availability, including dishes outside the user's restrictions |
| `add_to_cart` | `{"dish_id":"D0001","quantity":1}` | Updated cart after checking the entire proposed order |
| `view_cart` | `{}` | Current items, prices, total, budget, revision and eligibility issues |
| `preview_order` | `{}` | Current cart, delivery details, estimated time, expiry and confirmation ID |
| `place_order` | `{"confirmation_id":"<uuid>","confirmed":true}` | A placed order or a request for a second approval |
| `track_order` | `{"order_id":"<uuid>"}` | Current status, restaurant, INR total, cancellation eligibility and timestamped history |
| `cancel_order` | `{"order_id":"<uuid>"}` | Cancel an undelivered order and return its final history |

### Checkout

The external MCP client must display the preview and wait for a subsequent affirmative user reply before sending approval. The server validates the bearer identity and confirmation ID. It cannot independently verify the conversation.

Previews expire after five minutes. Cart edits and profile updates require a fresh preview. Above ₹2,000 the first approval returns `SECOND_APPROVAL_REQUIRED` with a new confirmation ID. Display the total again and wait for a separate affirmative reply before using that ID. The original expiry still applies. Successful placement consumes the confirmation and empties the cart. Checkout ETA uses the slowest preparation time plus travel to the profile city reference point.

Search and add accept optional `restrictions`, for example `{"diet":"jain","allergens":["soy"],"budget":450}`. Repeat search restrictions on add to apply them to the cart. Successful additions retain stricter limits. Each cart holds dishes from one restaurant. The total is the sum of unit prices times quantities, with no extra fees.

Allergen checks use catalogue metadata. A missing allergen entry does not guarantee a dish is safe. Search estimates delivery time from preparation time and travel at 20 km/h. Supply both `lat` and `lng` for a delivery location, otherwise search uses a city reference point.

### Tracking and cancellation

Use the order ID returned by successful checkout. Only the owner can track or cancel an order. The server advances active orders in PostgreSQL about every five seconds per step, independently of client requests.

`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`

This accelerated simulation is independent of the estimated delivery time. While the server is stopped progress pauses. On startup the worker resumes from the last committed event, including previously placed orders. Cancellation is allowed until delivery. Repeating a cancellation returns the same history. Neither DELIVERED nor CANCELLED can advance.

For live updates, send an authenticated GET to `/api/orders/{order_id}/events` with the same bearer header. This server-sent event stream replays the order history, emits committed changes and closes at a final state.

## Run integration checks

With the server running on port 8020, run these commands from the repository root in a second terminal. Use a local test database because the live checks create users, carts and orders. The checkout check also sets one test preview to expired in the same database.

```powershell
.venv/Scripts/python -m backend.check
$env:TWIGGY_TEST_URL='http://127.0.0.1:8020'
.venv/Scripts/python -m backend.check_phase2
.venv/Scripts/python -m backend.check_phase3
.venv/Scripts/python -m backend.check_phase4
.venv/Scripts/python -m backend.check_phase5
.venv/Scripts/python -u -m evals.check_genie
.venv/Scripts/python -X utf8 -m evals.check_language
```

The checks compare stored records with the source catalogue and exercise authentication, MCP discovery, menu retrieval, search filters, cart isolation concurrent budget enforcement, checkout and order ownership. The tracking test follows a full delivery cycle and verifies the event stream and concurrent cancellation.

The chat runner sends all 40 supplied first turns with separate accounts, defaulting missing budgets to INR 2,000. It writes measured latency, tool names, reply text and first-turn checks to `evals/genie_results.json`. The checks cover routing, clarification and selected catalogue constraints. They allow a no-match response and do not measure complete order success. Separate multi-turn tests cover approvals, edits, cancellation and isolation. Hosted model usage and cost are zero. Local compute costs are excluded.

Stop Uvicorn with Ctrl+C and stop PostgreSQL with `docker compose stop db`.
