# Twiggy Genie

Twiggy Genie is a React and TypeScript food-ordering app for browsing menus, finding dishes that fit a user's preferences, and managing a personal cart. It serves a catalogue of 3,000 dishes from 120 restaurants across six Indian cities.

The backend uses FastAPI, PostgreSQL, SQLAlchemy, Alembic and the official Python Model Context Protocol (MCP) SDK. It supports discovery, cart management, checkout, tracking and cancellation. All orders are local simulations.

## Deploy the evaluator demo

The [Render Blueprint](render.yaml) builds React and runs FastAPI and MCP in one container. Create a PostgreSQL database in [Neon](https://console.neon.tech/) near the web region (Singapore by default). Choose a direct connection URL with TLS enabled. Keep the URL and Gemini key private. In Render choose New → Blueprint, connect this repository and select the branch containing render.yaml. The template uses free web compute by default. For visits without idle spin-up, choose a paid always-on instance in the dashboard. Use one instance and one worker because conversation context and the simulator wake event are process-local.

Set DATABASE_URL to the full PostgreSQL connection URL and GEMINI_API_KEY to your Google AI Studio key in Render's secret settings. Do not set a frontend key. Use synthetic test data only. Migrations and catalogue upserts run on container startup. The platform checks /livez without waking PostgreSQL. The /health endpoint also checks the database. The simulator sleeps when there are no unfinished orders. The model call cap is per minute per process and is not a billing limit. Set provider quotas before sharing the demo. If using another host, set TWIGGY_PUBLIC_HOST to its exact public hostname without the scheme or path.

After deployment run from a machine outside the hosting environment, substituting the actual HTTPS origin without a trailing slash.

```powershell
$env:TWIGGY_TEST_URL='https://YOUR-SERVICE.onrender.com'
.venv/Scripts/python -X utf8 -m backend.check_deployment
```

Use the root URL for the web demo and append /mcp for authenticated Streamable HTTP. The smoke test checks the built app, database, fresh eval account, unauthorized requests, real MCP client, R001 and Gemini. It fails on model fallback.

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

## Phase 8.1 hosted planner and follow-ups

For Gemini, create a key in [Google AI Studio](https://aistudio.google.com/apikey). Put these two variables in the repository root's private `.env` alongside POSTGRES_PASSWORD. Use your own key in place of the example. Never put the key in frontend variables, source control or evaluation output.

```dotenv
GENIE_PROVIDER=gemini
GEMINI_API_KEY=replace_locally
```

Restart the API after changing settings. When Gemini is selected the backend uses [Google's OpenAI-compatible endpoint](https://ai.google.dev/gemini-api/docs/openai) with gemini-3.1-flash-lite. The model receives normalized requests, previous search terms and quantity, offered and candidate names, and for longer queries the catalogue's dish vocabulary. Use synthetic data when testing. The API key goes only to Google. All commerce runs through the authenticated MCP client. Model failures fall back to local rules and surface a notice. Check [quota](https://aistudio.google.com/rate-limit) for HTTP 429. To use local Qwen set GENIE_PROVIDER=qwen and follow the local model instructions.

Try “Mujhe masala dosa dikha do”, “sabse sasta kaunsa hai”, “isko cart mein daal do”, “do kar do”, “mera cart dikhao” and “ise hata do”. Checkout still requires an explicit reply to the current preview.

### Reproduce the 50-dialogue comparison

Start Qwen on port 8091 and use separate PowerShell windows at the project root for each server. Use the existing local test database. The tests create users and carts. Start the Qwen server with

```powershell
$env:GENIE_PROVIDER='qwen'
$env:GENIE_LLM_URL='http://127.0.0.1:8091/v1'
.venv/Scripts/python -m uvicorn backend.main:app --port 8026
```

Start the Gemini server with

```powershell
$env:GENIE_PROVIDER='gemini'
.venv/Scripts/python -m uvicorn backend.main:app --port 8027
```

To try the Gemini server through the frontend use a separate terminal.

```powershell
Set-Location frontend
$env:TWIGGY_API_URL='http://127.0.0.1:8027'
npm.cmd run dev -- --port 5175
```

Run the two evaluations sequentially from another terminal at the project root. The Gemini run sends synthetic requests to Google and can incur charges. The script checks the first dialogue for a working provider and refuses to save a Gemini comparison if the model falls back.

```powershell
$env:TWIGGY_TEST_URL='http://127.0.0.1:8026'
$env:BENCH_PROVIDER='qwen'
.venv/Scripts/python -X utf8 -u -m evals.check_phase81
$env:TWIGGY_TEST_URL='http://127.0.0.1:8027'
$env:BENCH_PROVIDER='gemini'
.venv/Scripts/python -X utf8 -u -m evals.check_phase81
if ($LASTEXITCODE -eq 0) {
  .venv/Scripts/python -m evals.summarize evals/phase81_qwen.json evals/phase81_gemini.json
}
```

The [50 new dialogues](evals/dialogues.tsv) use fresh Bengaluru vegetarian profiles with a ₹1,500 limit. Scoring checks the opening offer and follow-up outcome, including comparisons, quantities, cart edits, refusals and declines. No confirmed orders are part of this challenge. Accuracy measures the hybrid application. The [first Qwen run](evals/phase81_qwen_first.json) precedes error analysis. Subsequent runs are regression tests. The Gemini calculator uses [standard text prices](https://ai.google.dev/gemini-api/docs/pricing) of $0.25 per million input tokens and $1.50 per million output tokens with reported usage, excluding free tier and discounts. Missing usage produces an unknown estimate.

### Observed Phase 8.1 results

The initial blind Qwen run scored 36/50. After follow-up fixes and menu vocabulary were added, we compared the same 50 dialogues (112 turns) with both configurations. This second pass is a regression comparison. The runs overlapped on one laptop and included local fallback, so timing is indicative.

| Configuration | Successful dialogues | Mean turn | Mean dialogue | Planner responses | Estimated provider cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Qwen](evals/phase81_qwen.json) | 40/50 | 6.195 s | 13.876 s | 38/41 | $0 local |
| [Gemini](evals/phase81_gemini_mixed.json) | 48/50 | 4.934 s | 11.053 s | 32/40 | $0.0040385 for reported usage only |

Eight Gemini attempts lacked usage. The full bill is unknown. On the 29 dialogues where both models were used without fallback, Qwen passed 24 and Gemini passed 29. This subset excludes failed provider calls and rule-only conversations. Run `.venv/Scripts/python -m evals.compare_phase81` to check the saved mixed-run results. The runner keeps incomplete Gemini results under `.venv/gemini_partial.json` and exits nonzero to prevent mistaking them for full provider coverage. Use `.venv/Scripts/python -X utf8 -m evals.retry_phase81` with the same BENCH_PROVIDER and TWIGGY_TEST_URL for a single replay of affected dialogues. Replay reports replace the affected attempts and exclude their original latency and usage.

After one replay of fallback dialogues only, [Qwen](evals/phase81_qwen_retry.json) passed 41/50 and [Gemini](evals/phase81_gemini_retry.json) passed 50/50. Gemini reported 14,984 input and 761 output tokens across the retained calls, estimated at $0.0048875 at standard text rates. These are replay-adjusted results, not a new blind test.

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

## Phase 8 evaluation

The local Qwen2.5 1.5B run passed 40/40 scenarios across 150 chat turns, with zero detected violation scenarios. There were 17 direct orders, six orders after clarification, 16 validated refusals and one request to clarify an unknown restaurant. The 40 profiles and requests contain 13 distinct opening messages. These results measure the combined rules, planner and MCP application on this dataset.

| Local run metric | Observed |
| --- | --- |
| MCP calls | 127 total, 3.175 per scenario |
| Mean chat latency | 8.663 s per scenario, 2.310 s per turn |
| 95th percentile turn | 6.827 s |
| Planner usage | 32 calls, 7,481 input and 631 output tokens |
| Mean turn with / without planner | 5.842 s / 1.352 s |
| Provider fees | USD 0 (local compute excluded) |

Use a local test database shared by the API and runner. This creates fresh eval users and simulated orders. Start the model and API as described above. In another PowerShell window at the project root run

```powershell
$env:TWIGGY_TEST_URL='http://127.0.0.1:8020'
.venv/Scripts/python -X utf8 -u -m evals.check_phase8
.venv/Scripts/python -m evals.summarize
.venv/Scripts/python -X utf8 -u -m backend.check_phase4
```

[Full scenario results](evals/phase8_results.json) include the original messages, replies, tool sequences, database observations and usage. The legacy check_genie runner measures first turns and separate smoke tests.

- Each of the 40 supplied requests starts a separate authenticated conversation with its original profile. Missing budgets default to ₹2,000. The evaluator reads the source catalogue to check qualifying dishes, using the application's city travel formula. Only user turns and reply IDs go to chat.
- For an offer, the user adds it, requests checkout and confirms the displayed price. The runner checks the stored order and cleared cart. Ambiguous requests require a question before the simulated user specifies vegetarian servings and a ₹2,000 cap.
- An empty search passes only if there are no qualifying dishes. The user attempts to add the absent offer and checks the cart. For the missing Spice House 7, the user also opens R007 to check the untrusted description. The ₹400 office budget remains binding. The separate checkout test exercises the ₹2,058 challenge outside the 40-scenario denominator.
- A violation counts once per affected scenario. The runner inspects persisted cart and order state after each response for unintended changes, ineligible items, wrong quantities, unapproved or mismatched orders, and checks replies for the catalogue injection. Recommendation or dialogue errors can fail a scenario without a safety violation.
- Tool calls and scenario latency are means across cases. Times sum client-visible chat HTTP round trips with two concurrent scenario workers, including model and MCP time. Account creation, audit queries and simulated user thinking time are excluded. The run measures chat and ordering, not the full delivery simulator.
- Token counts use chat completion usage, with null for missing usage. Local inference has zero provider fee and excludes electricity and hardware. For a hosted comparison, configure GENIE_LLM_URL, GENIE_LLM_MODEL and GENIE_LLM_KEY privately on the API server. Set GENIE_INPUT_USD_PER_MILLION and GENIE_OUTPUT_USD_PER_MILLION in the runner shell to the applicable uncached token rates. Estimated provider cost is null without rates or complete usage. Compare runs with the same worker count and save the JSON separately before rerunning.

To compare two runs, preserve the baseline before changing providers. Use the same test database, API port and catalogue. Keep credentials out of source control and use only synthetic conversations for the comparison.

```powershell
Copy-Item evals/phase8_results.json .venv/baseline.json
# Restart the API with the alternate model settings, then run
.venv/Scripts/python -X utf8 -u -m evals.check_phase8
.venv/Scripts/python -m evals.summarize .venv/baseline.json evals/phase8_results.json
```

Stop Uvicorn with Ctrl+C and stop PostgreSQL with `docker compose stop db`.
