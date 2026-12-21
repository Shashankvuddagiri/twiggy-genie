# Twiggy Genie

A hackathon project for ordering food from Genie's web chat or an external MCP client. This starter contains the official v1 data, a dataset check, architecture decisions and the first implementation task.

## Start locally

Open the folder containing this README in VS Code. From its integrated terminal, run the check with Python 3.9 or newer. It uses only the Python standard library.

```powershell
py -3 scripts/verify_dataset.py
```

On macOS or Linux use `python3 scripts/verify_dataset.py`. Expected output follows.

```text
PASS | 120 restaurants | 3000 dishes | 6 cities | 9 closed | 40 sample intents
```

## Phase 1 in PowerShell

Use Python 3.12 and Docker Desktop with Linux containers. From this directory run

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
if (!(Test-Path .env)) { "POSTGRES_PASSWORD=$([guid]::NewGuid().ToString('N'))" | Set-Content .env }
docker compose up -d --wait db
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m backend.seed
.venv/Scripts/python -m backend.check
.venv/Scripts/python -m backend.seed
.venv/Scripts/python -m backend.check
.venv/Scripts/python -m uvicorn backend.main:app
```

Keep the generated .env password for the lifetime of the database volume.
Compose binds PostgreSQL to localhost port 55432. An optional DATABASE_URL
(postgresql+psycopg) overrides the connection for an existing test database.
Run checks against a dedicated catalogue. They compare both complete tables
with the JSON and exercise FastAPI in-process. In a second terminal try

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
$menu = Invoke-RestMethod http://127.0.0.1:8000/api/restaurants/R001/menu
$menu.dishes.Count
$menu.dishes[0]
```

Prices are whole INR. Stop Uvicorn with Ctrl+C and use `docker compose stop db` to stop PostgreSQL.

If you already cloned your competition repository, place the starter contents beside its .git directory. Otherwise create the public repository under your GitHub account after brief unlock and use this directory as its root. The official JSON and CSV files contain the same catalogue in two formats. Seed from JSON once. The README under data/ belongs to the organisers.

## Phase 2 authentication and MCP

Start with the Phase 1 environment and seeded database above. From the repository
root in PowerShell, upgrade the existing installation and start the server.

```powershell
.venv/Scripts/python -m pip install -r backend/requirements.txt
docker compose up -d --wait db
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m alembic current
.venv/Scripts/python -m uvicorn backend.main:app --port 8012
```

In another PowerShell terminal in the same directory run

```powershell
.venv/Scripts/python -m backend.check_phase2
.venv/Scripts/python -m backend.check
```

The live check creates one registered and five eval users per run. It tests
profile persistence, distinct identities, missing and invalid credentials, then
uses the official Python MCP client to initialize, list tools and call
`get_menu` with `{"restaurant_id":"R001"}` at `http://127.0.0.1:8012/mcp`.
Expect 25 dishes including D0001 Mysore Masala Dosa at INR 343.
The tool returns the full menu even for restricted diets.

To create an eval user and inspect its profile without printing the token, run

```powershell
$base = 'http://127.0.0.1:8012'
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod "$base/api/eval/token" -Method Post -ContentType application/json -Body $body
$headers = @{ Authorization = "Bearer $($session.token)" }
Invoke-RestMethod "$base/api/profile" -Headers $headers
```

Each eval POST creates a fresh account. Supported diets are veg, jain,
eggetarian and nonveg. The budget is a positive whole INR default.
For a registered account use [Swagger](http://127.0.0.1:8012/docs) to POST
the same fields plus address, email and password (8–256 characters) to
`/api/auth/signup`. POST email and password to `/api/auth/login` for a new
session. Both return a token. Send it as an Authorization bearer header on
every MCP request and on GET or PUT /api/profile. PUT replaces the preferences
and address, clearing the address if omitted. Sessions expire after 24 hours.
Passwords use Argon2id. Only token digests are stored. Keep this test server
on loopback. Stop it with Ctrl+C.

## Phase 3 search and carts

With the Phase 2 dependencies and seeded catalogue, run in PowerShell

```powershell
docker compose up -d --wait db
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m alembic current
.venv/Scripts/python -m uvicorn backend.main:app --port 8013 --no-access-log
```

In a second terminal run the live SDK checks against the same server.
Each run adds test accounts and carts to the local database.

```powershell
.venv/Scripts/python -m backend.check_phase3
.venv/Scripts/python -c "import asyncio, backend.check_phase2 as p; p.BASE='http://127.0.0.1:8013'; asyncio.run(p.check(p.accounts()))"
```

Connect to `http://127.0.0.1:8013/mcp` with a bearer token from this server.

| Tool | Example arguments | Behavior |
|---|---|---|
| search_restaurants | `{"query":"dosa","max_price":350,"max_spice":4,"max_eta_minutes":60}` | One cheapest qualifying dish per open restaurant in the profile city. Optional cuisine filter. |
| add_to_cart | `{"dish_id":"D0001","quantity":1}` | Increment quantity, returning the updated cart. One restaurant per user cart. |
| view_cart | `{}` | Current prices, quantities, total, effective budget, revision and eligibility issues. |

Search and add accept optional `restrictions` such as
`{"diet":"jain","allergens":["soy"],"budget":450}`. Search is read-only.
Repeat order restrictions on add. Successful adds retain them for the cart.
The stricter diet, combined allergens and smaller budget apply. Use catalogue
allergen names, e.g. peanut or tree_nut. Unknown allergen metadata excludes
dishes for users with declared allergies. Search checks one dish against the
budget. Each edit checks the entire proposed cart under a user row lock.
Payable INR equals the sum of price times quantity. No additional fees are specified.

Search estimates travel at 20 km/h using great-circle distance rounded up
to whole travel minutes, plus dish prep time. Supply both lat and lng for
delivery coordinates. City estimates use Bengaluru (12.9716, 77.5946),
Mumbai (19.076, 72.8777), Delhi (28.6139, 77.209), Hyderabad (17.385, 78.4867),
Chennai (13.0827, 80.2707) and Pune (18.5204, 73.8567).

## Milestones

| Target (IST) | Evidence |
|---|---|
| Dec 21 | Repeatable database seed, first catalogue query and test token, then an external MCP menu lookup |
| Dec 22 | A complete order through Genie and through MCP with preview, approval, tracking and guardrails |
| Dec 23 | Deploy, exercise all 40 sample intents, check a real remote client, record results and rehearse |
| Dec 24 | Verify the public URLs and README from a clean client, then submit |
| Following submission | Reserve the following 24 hours for the walkthrough according to the organiser's instructions |

Record task success, safety violations, latency, tool calls and cost only after exercising the implemented agent. Keep one real failure trace and the rerun that shows what changed.
