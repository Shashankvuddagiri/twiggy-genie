from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE restaurants (
            id text PRIMARY KEY, name text NOT NULL, city text NOT NULL,
            cuisine text NOT NULL, description text NOT NULL,
            lat double precision NOT NULL, lng double precision NOT NULL,
            rating double precision NOT NULL, open_hours text NOT NULL,
            is_open boolean NOT NULL, price_band integer NOT NULL
        )
    """)
    op.create_index("restaurants_city", "restaurants", ["city"])
    op.execute("""
        CREATE TABLE dishes (
            id text PRIMARY KEY, restaurant_id text NOT NULL REFERENCES restaurants(id),
            name text NOT NULL, veg_type text NOT NULL, jain_friendly boolean NOT NULL,
            spice_level integer NOT NULL, allergens text[], price integer NOT NULL,
            prep_minutes integer NOT NULL, rating double precision NOT NULL
        )
    """)
    op.create_index("dishes_menu", "dishes", ["restaurant_id", "id"])


def downgrade():
    op.drop_table("dishes")
    op.drop_table("restaurants")
