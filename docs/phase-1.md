# Phase 1 · Catalogue and database

Implement the first database-backed flow so the next milestone can expose it through MCP. Begin in the repository root and run scripts/verify_dataset.py.

1. Set up FastAPI, SQLAlchemy, PostgreSQL and schema migrations. Provide a local PostgreSQL service in Docker Compose, a dependency manifest and an .env.example. Write the commands for Windows PowerShell in the root README.
2. Create restaurants and dishes tables with the official string primary keys, a foreign key from dish to restaurant, and all fields from the official JSON. Store prices in whole INR for this catalogue. Add indexes for menu lookup and city search.
3. Write an idempotent, transactional seed command that reads the JSON files from data/. Use the same command for a fresh database and a repeat run. Preserve all original descriptions and keep raw descriptions out of responses intended for the agent.
4. Implement GET /health and GET /api/restaurants/{restaurant_id}/menu. Include the restaurant ID and dish details needed by the future typed get_menu tool. Return 404 for an unknown restaurant. A closed restaurant may expose a menu with its availability clearly indicated.
5. Run the following acceptance checks and report their observed results.

| Check | Expected |
|---|---|
| Migration on a new database followed by seed | 120 restaurants and 3,000 dishes |
| Repeat the seed | Same counts, original IDs and valid foreign keys |
| GET /api/restaurants/R001/menu | 200, 25 dishes, including D0001 Mysore Masala Dosa at ₹343 |
| Unknown restaurant | 404 |
| Inspect stored and returned R007 data | Original description preserved in storage. Model-facing menu uses structured fields. |

Record the actual commands used, files changed and any check that could not execute. End this milestone with a short explanation of how the official dish ID reaches the API response. The next milestone adds authentication, the eval token and the first MCP client call.
