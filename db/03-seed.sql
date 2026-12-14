-- example data, needs a lot more
INSERT INTO products (name, description, category, price_cents, stock) VALUES
    ('USB-C cable',      '1 m, braided',        'Electronics', 899,  100),
    ('Notebook',         'A5, 120 pages',       'Office',      499,  250),
    ('Coffee mug',       'Ceramic, 300 ml',     'Home',        1290, 80),
    ('Desk lamp',        'LED, dimmable',       'Home',        2990, 40),
    ('Wireless mouse',   '2.4 GHz, silent',     'Electronics', 1990, 60);

-- test users (EU), password for both: test1234
INSERT INTO users (email, password_hash, name, role, home_region) VALUES
    ('customer@test.com', '068ecf3bdc079270e0973a6e63238c67$e314254f070afa8f97ffad385443bcd0129bc4e1a1cb5a9f7dc0de72e0a3713272cfca83fcf0dff9c6c16076eccb31dba2545cd44fbe81c4236ed6992e0c8244', 'Test Customer', 'customer', 'eu'),
    ('vendor@test.com',   'af452a170a8f4b410c07c7ef576837bb$999de714112475c54ef578366f5757d2de2033b472badf6635f8ecb2a174989ccc5b9be82f10670bbbec63fcb8c5a593d407f3d51cc9caec0c8d6bf33ab92943', 'Test Vendor',   'vendor',   'eu');

-- 10 placeholder vendors (EU), password for all: test1234
INSERT INTO users (email, password_hash, name, role, home_region)
SELECT 'vendor' || n || '@test.com',
       'af452a170a8f4b410c07c7ef576837bb$999de714112475c54ef578366f5757d2de2033b472badf6635f8ecb2a174989ccc5b9be82f10670bbbec63fcb8c5a593d407f3d51cc9caec0c8d6bf33ab92943',
       'Placeholder Vendor ' || n, 'vendor', 'eu'
FROM generate_series(1, 10) AS n;

-- 50 generated products for each placeholder vendor (k = 1..500 runs over all of them)
WITH v AS (
    SELECT id, substring(email FROM 'vendor(\d+)@')::int AS vn
    FROM users WHERE email ~ '^vendor\d+@test\.com$'
), g AS (
    SELECT v.id AS seller_id, (v.vn - 1) * 50 + i AS k
    FROM v CROSS JOIN generate_series(1, 50) AS i
), w AS (
    SELECT ARRAY['Electronics', 'Home & Garden', 'Clothing & Shoes', 'Books',
                 'Sports & Outdoors', 'Toys & Games', 'Beauty & Health', 'Food & Drink'] AS cats,
           ARRAY[['Headphones', 'Charger', 'Keyboard', 'Speaker', 'Webcam', 'Power bank'],
                 ['Plant pot', 'Garden hose', 'Cushion', 'Candle', 'Rake', 'Lamp'],
                 ['T-shirt', 'Sneakers', 'Jacket', 'Scarf', 'Boots', 'Hoodie'],
                 ['Novel', 'Cookbook', 'Travel guide', 'Comic', 'Biography', 'Notebook'],
                 ['Yoga mat', 'Water bottle', 'Tent', 'Backpack', 'Football', 'Dumbbell'],
                 ['Puzzle', 'Board game', 'Toy car', 'Plush bear', 'Card game', 'Building set'],
                 ['Shampoo', 'Face cream', 'Toothbrush', 'Soap', 'Sunscreen', 'Lip balm'],
                 ['Coffee beans', 'Green tea', 'Chocolate', 'Olive oil', 'Honey', 'Granola']] AS nouns,
           ARRAY['Basic', 'Premium', 'Compact', 'Classic', 'Eco', 'Deluxe',
                 'Mini', 'Pro', 'Vintage', 'Smart'] AS adjs
)
INSERT INTO products (seller_id, name, description, category, price_cents, stock, image_url)
SELECT g.seller_id,
       w.adjs[1 + (g.k * 3) % 10] || ' ' || w.nouns[1 + g.k % 8][1 + (g.k / 8) % 6],
       'Placeholder product #' || g.k,
       w.cats[1 + g.k % 8],
       199 + (g.k * 7919) % 20000,
       (g.k * 31) % 200,
       -- one picture per product type: "Power bank" -> /static/products/power-bank.jpg
       '/static/products/' || trim(BOTH '-' FROM regexp_replace(lower(w.nouns[1 + g.k % 8][1 + (g.k / 8) % 6]), '[^a-z0-9]+', '-', 'g')) || '.jpg'
FROM g CROSS JOIN w
ORDER BY g.k;

-- the hand-written example products belong to the test vendor
UPDATE products SET seller_id = (SELECT id FROM users WHERE email = 'vendor@test.com'),
                    image_url = '/static/products/' || trim(BOTH '-' FROM regexp_replace(lower(name), '[^a-z0-9]+', '-', 'g')) || '.jpg'
WHERE seller_id IS NULL;

-- 50 placeholder customers (EU), password for all: test1234
INSERT INTO users (email, password_hash, name, role, home_region)
SELECT 'customer' || n || '@test.com',
       '068ecf3bdc079270e0973a6e63238c67$e314254f070afa8f97ffad385443bcd0129bc4e1a1cb5a9f7dc0de72e0a3713272cfca83fcf0dff9c6c16076eccb31dba2545cd44fbe81c4236ed6992e0c8244',
       'Placeholder Customer ' || n, 'customer', 'eu'
FROM generate_series(1, 50) AS n;

-- 300 past orders for the placeholder customers, 2025-01 .. 2026-12 (both partitions get rows),
-- 1-4 lines each, line name and price copied from the product, total = sum of the lines
WITH c AS (
    SELECT id, substring(email FROM 'customer(\d+)@')::int AS cn
    FROM users WHERE email ~ '^customer\d+@test\.com$'
), o AS MATERIALIZED (
    SELECT j, gen_random_uuid() AS id, c.id AS user_id,
           timestamptz '2025-01-01 08:00+00' + ((j * 7919) % 700) * interval '1 day'
                                              + ((j * 13) % 12) * interval '1 hour' AS created_at
    FROM generate_series(1, 300) AS j JOIN c ON c.cn = 1 + j % 50
), l AS MATERIALIZED (
    SELECT o.id AS order_id, p.name, p.price_cents, 1 + (o.j + n) % 3 AS quantity
    FROM o CROSS JOIN LATERAL generate_series(1, 1 + o.j % 4) AS n
    JOIN products p ON p.id = 1 + (o.j * 37 + n * 101) % 505
), lines AS (
    INSERT INTO order_lines (order_id, name, price_cents, quantity)
    SELECT order_id, name, price_cents, quantity FROM l
)
INSERT INTO orders (id, user_id, total_cents, created_at)
SELECT o.id, o.user_id, sum(l.price_cents * l.quantity), o.created_at
FROM o JOIN l ON l.order_id = o.id
GROUP BY o.id, o.user_id, o.created_at;

-- about 1000 reviews from the placeholder customers, mostly positive, a few pairs collide and are skipped
WITH c AS (
    SELECT id, name, substring(email FROM 'customer(\d+)@')::int AS cn
    FROM users WHERE email ~ '^customer\d+@test\.com$'
), t AS (
    SELECT ARRAY[5, 4, 5, 3, 4, 5, 2, 4, 1, 5] AS ratings,
           ARRAY[['Broke after a week. Would not buy again.', 'Not as described, very disappointed.', 'Poor quality for the price.'],
                 ['Below my expectations.', 'Works, but feels cheap.', 'Arrived late and the packaging was damaged.'],
                 ['Okay for the price.', 'Does the job, nothing special.', 'Average quality, fast delivery.'],
                 ['Good product, would recommend.', 'Nice quality, small flaws.', 'Very happy with this, works well.'],
                 ['Excellent! Exactly what I needed.', 'Great value for money.', 'Best purchase this year, five stars.']] AS comments
)
INSERT INTO reviews (product_id, user_id, user_name, rating, comment, created_at)
SELECT 1 + (k * 7) % 505, c.id, c.name,
       t.ratings[1 + (k * 7) % 10],
       t.comments[t.ratings[1 + (k * 7) % 10]][1 + (k / 3) % 3],
       timestamptz '2025-01-01 12:00+00' + ((k * 4241) % 700) * interval '1 day'
FROM generate_series(1, 1000) AS k
JOIN c ON c.cn = 1 + (k * 13) % 50
CROSS JOIN t
ON CONFLICT (product_id, user_id) DO NOTHING;
