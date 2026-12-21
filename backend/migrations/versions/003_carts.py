from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""
        CREATE TABLE carts (
            user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            revision bigint NOT NULL DEFAULT 0,
            diet text, allergens text[] NOT NULL DEFAULT '{}', budget integer
        )
    """)
    op.execute("""
        CREATE TABLE cart_items (
            user_id uuid REFERENCES carts(user_id) ON DELETE CASCADE,
            dish_id text REFERENCES dishes(id),
            quantity integer NOT NULL CHECK (quantity > 0),
            PRIMARY KEY(user_id, dish_id)
        )
    """)


def downgrade():
    op.drop_table("cart_items")
    op.drop_table("carts")
