CREATE TABLE users (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email         text UNIQUE NOT NULL,
    password_hash text NOT NULL,
    name          text NOT NULL,
    role          text NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'vendor', 'admin')),
    home_region   text NOT NULL DEFAULT 'eu',  -- account data stays in this region
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- catalogue: written in EU, copied read-only to the other regions
CREATE TABLE products (
    id          serial PRIMARY KEY,
    seller_id   uuid,  -- no foreign key: the seller may live in another region
    name        text NOT NULL,
    description text NOT NULL DEFAULT '',
    category    text NOT NULL DEFAULT 'Other',
    price_cents integer NOT NULL CHECK (price_cents >= 0),
    stock       integer NOT NULL DEFAULT 0 CHECK (stock >= 0)
);

CREATE TABLE cart_items (
    user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    product_id integer NOT NULL REFERENCES products ON DELETE CASCADE,
    quantity   integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (user_id, product_id)
);

-- partitioned by year
CREATE TABLE orders (
    id          uuid NOT NULL DEFAULT gen_random_uuid(),
    user_id     uuid REFERENCES users ON DELETE SET NULL,
    total_cents integer NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);
CREATE TABLE orders_2026  PARTITION OF orders FOR VALUES FROM ('2026-01-01') TO ('2027-01-01');
CREATE TABLE orders_2027  PARTITION OF orders FOR VALUES FROM ('2027-01-01') TO ('2028-01-01');
CREATE TABLE orders_other PARTITION OF orders DEFAULT;

CREATE TABLE order_lines (
    id          bigserial PRIMARY KEY,
    order_id    uuid NOT NULL,
    name        text NOT NULL,
    price_cents integer NOT NULL,
    quantity    integer NOT NULL
);
