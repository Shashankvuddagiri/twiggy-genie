from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""
        CREATE TABLE users (
            id uuid PRIMARY KEY,
            email text UNIQUE,
            password_hash text,
            address text,
            city text NOT NULL,
            diet text NOT NULL CHECK (diet IN ('veg','jain','eggetarian','nonveg')),
            allergens text[] NOT NULL,
            budget integer NOT NULL CHECK (budget > 0),
            CHECK ((email IS NULL) = (password_hash IS NULL))
        )
    """)
    op.execute("""
        CREATE TABLE sessions (
            token_hash text PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours'
        )
    """)


def downgrade():
    op.drop_table("sessions")
    op.drop_table("users")
