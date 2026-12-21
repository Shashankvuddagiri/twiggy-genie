from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""
        CREATE TABLE previews (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users(id),
            confirmation_id uuid UNIQUE NOT NULL,
            snapshot jsonb NOT NULL,
            expires_at timestamptz NOT NULL DEFAULT clock_timestamp() + interval '5 minutes',
            first_approved_at timestamptz,
            consumed_at timestamptz,
            UNIQUE (id, user_id)
        )
    """)
    op.execute("""
        CREATE TABLE orders (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users(id),
            preview_id uuid NOT NULL UNIQUE,
            snapshot jsonb NOT NULL,
            status text NOT NULL DEFAULT 'PLACED',
            placed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            FOREIGN KEY (preview_id, user_id) REFERENCES previews(id, user_id)
        )
    """)
    op.create_index("orders_owner", "orders", ["user_id", "placed_at"])


def downgrade():
    op.drop_table("orders")
    op.drop_table("previews")
