from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""
        CREATE TABLE order_events (
            order_id uuid REFERENCES orders(id) ON DELETE CASCADE,
            status text NOT NULL CHECK (status IN
                ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')),
            occurred_at timestamptz NOT NULL,
            PRIMARY KEY (order_id, status)
        )
    """)
    op.execute("INSERT INTO order_events SELECT id,status,placed_at FROM orders")
    op.execute("""
        CREATE FUNCTION record_order_status() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                INSERT INTO order_events VALUES (NEW.id, NEW.status, NEW.placed_at);
            ELSIF NEW.status <> OLD.status THEN
                IF OLD.status IN ('CANCELLED','DELIVERED') THEN
                    RAISE EXCEPTION 'Order is already final';
                END IF;
                INSERT INTO order_events VALUES (NEW.id, NEW.status, clock_timestamp());
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER order_status AFTER INSERT OR UPDATE OF status ON orders
        FOR EACH ROW EXECUTE FUNCTION record_order_status()
    """)
    op.execute("""
        CREATE INDEX active_orders ON orders (id)
        WHERE status NOT IN ('DELIVERED','CANCELLED')
    """)


def downgrade():
    op.drop_index("active_orders", table_name="orders")
    op.execute("DROP TRIGGER order_status ON orders")
    op.execute("DROP FUNCTION record_order_status()")
    op.drop_table("order_events")
