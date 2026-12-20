import hashlib
import hmac
import os
import secrets
from typing import Literal

import httpx
import psycopg
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

app = FastAPI(title="E-Store API")

READ_DSN = os.environ["READ_DSN"]    # replica
WRITE_DSN = os.environ["WRITE_DSN"]  # whichever node is the primary
REGION = os.environ["REGION"]
CATALOG_WRITE_URL = os.environ.get("CATALOG_WRITE_URL")  # set outside the catalogue region

COLS = "id, name, description, category, price_cents, stock, image_url"


def read(sql, params=()):
    """in: SQL with %s placeholders, params tuple. out: list of row dicts (from a replica)"""
    with psycopg.connect(READ_DSN, row_factory=dict_row) as conn:
        return conn.execute(sql, params).fetchall()


def write(sql, params=()):
    """in: SQL with %s placeholders, params tuple. out: RETURNING rows as dicts, [] if none (on the primary)"""
    with psycopg.connect(WRITE_DSN, row_factory=dict_row) as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


class UserIn(BaseModel):
    email: str
    password: str
    name: str
    role: Literal["customer", "vendor"] = "customer"


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    email: str | None = Field(None, min_length=3, max_length=200)
    address: str | None = Field(None, max_length=500)
    payment_method: Literal["", "card", "invoice", "paypal"] | None = None


class CodeRequestIn(BaseModel):
    email: str


class PasswordChangeIn(BaseModel):
    email_code: str
    new_password: str = Field(min_length=8, max_length=200)


class PasswordResetIn(PasswordChangeIn):
    email: str


def hash_password(password, salt=None):
    """in: password, optional salt bytes. out: "salt$hash" as hex text"""
    salt = salt or os.urandom(16)
    return salt.hex() + "$" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()

class CartItemIn(BaseModel):
    user_id: str
    product_id: int
    quantity: int = Field(ge=1, le=100)

class ReviewIn(BaseModel):
    user_id: str
    rating: int = Field(ge=1, le=5)
    comment: str = Field("", max_length=2000)
    user_name: str | None = None  # filled in by the reviewer's region when it forwards the review to EU


class ProductIn(BaseModel):
    seller_id: str
    name: str
    description: str = ""
    category: str = "Other"
    price_cents: int
    stock: int = 0
    image_url: str = Field("", max_length=500)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


@app.get("/health")
def health():
    """in: none. out: {"status": "ok", "region": "eu"}"""
    return {"status": "ok", "region": REGION}


@app.get("/products")
def list_products(response: Response, limit: int | None = Query(None, ge=1, le=500), offset: int = Query(0, ge=0)):
    """in: optional query limit (1-500), offset. out: list of products, all of them without limit.
    The total count is in the X-Total-Count header, for page links"""
    response.headers["X-Total-Count"] = str(read("SELECT count(*) AS n FROM products")[0]["n"])
    return read(f"SELECT {COLS} FROM products ORDER BY id LIMIT %s OFFSET %s", (limit, offset))


@app.get("/products/{product_id}")
def get_product(product_id: int):
    """in: product_id. out: one product, 404 if missing"""
    rows = read(f"SELECT {COLS} FROM products WHERE id = %s", (product_id,))
    if not rows:
        raise HTTPException(404, "Product not found")
    return rows[0]


@app.post("/products", status_code=201)
def create_product(p: ProductIn):
    """in: JSON {name, description, category, price_cents, stock}. out: the new product.
    The catalogue is written in EU only, other regions forward the request and get the copy back by replication"""
    if CATALOG_WRITE_URL:
        r = httpx.post(f"{CATALOG_WRITE_URL}/products", json=p.model_dump(), timeout=10)
        r.raise_for_status()
        return r.json()
    return write(
        f"INSERT INTO products (seller_id, name, description, category, price_cents, stock, image_url) "
        f"VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {COLS}",
        (p.seller_id, p.name, p.description, p.category, p.price_cents, p.stock, p.image_url),
    )[0]


# TODO: stubs below, implement. Grouped by role as in the Part 1 requirements

# ---- customer

@app.post("/users", status_code=201)
def register_user(u: UserIn):
    """in: JSON {email, password, name, role (customer or vendor)}.
    out: the new user {id, email, name, role}. 409 if the email exists. Stored in this region (home_region)"""
    try:
        return write(
            "INSERT INTO users (email, password_hash, name, role, home_region) VALUES (%s, %s, %s, %s, %s) "
            "RETURNING id, email, name, role",
            (u.email, hash_password(u.password), u.name, u.role, REGION),
        )[0]
    except UniqueViolation:
        raise HTTPException(409, "Email already registered")


@app.post("/login")
def login(c: LoginIn):
    """in: JSON {email, password}. out: user {id, email, name, role}, 401 if wrong.
    Reads from the primary, a replica may not have a just registered user yet"""
    rows = write("SELECT id, email, name, role, password_hash FROM users WHERE email = %s", (c.email,))
    if rows:
        salt = bytes.fromhex(rows[0]["password_hash"].split("$")[0])
        if hmac.compare_digest(hash_password(c.password, salt), rows[0]["password_hash"]):
            del rows[0]["password_hash"]
            return rows[0]
    raise HTTPException(401, "Wrong email or password")


USER_COLS = "id, email, name, role, home_region, address, payment_method"
CODE_MINUTES = 15
CODE_ATTEMPTS = 5


def find_user(user_id: str):
    """in: user_id. out: user row from the primary (a replica may lag behind an update), 404 if missing or not a uuid"""
    try:
        rows = write(f"SELECT {USER_COLS} FROM users WHERE id = %s", (user_id,))
    except psycopg.errors.InvalidTextRepresentation:
        rows = []
    if not rows:
        raise HTTPException(404, "User not found")
    return rows[0]


def use_code(user_id, code: str, new_password: str):
    """in: user_id, code from the email, new password. out: none, the password is changed and the code removed.
    400 if the code is wrong, used up or expired. Each wrong try counts, after CODE_ATTEMPTS the code is dead"""
    with psycopg.connect(WRITE_DSN, row_factory=dict_row) as conn:
        row = conn.execute(
            "UPDATE password_codes SET attempts = attempts + 1 WHERE user_id = %s AND expires_at > now() "
            "RETURNING code_hash, attempts", (user_id,)).fetchone()
        if not row or row["attempts"] > CODE_ATTEMPTS or not hmac.compare_digest(
                hashlib.sha256(code.strip().encode()).hexdigest(), row["code_hash"]):
            conn.commit()  # keep the counted attempt
            raise HTTPException(400, "Wrong or expired code")
        conn.execute("UPDATE users SET password_hash = %s WHERE id = %s", (hash_password(new_password), user_id))
        conn.execute("DELETE FROM password_codes WHERE user_id = %s", (user_id,))


@app.get("/users/{user_id}")
def get_user(user_id: str):
    """in: user_id. out: user {id, email, name, role, home_region, address, payment_method}, 404 if missing"""
    return find_user(user_id)


@app.get("/cart/{user_id}")
def get_cart(user_id: str):
    """in: user_id. out: list of {product_id, name, price_cents, quantity}"""
    rows = read(
        "SELECT c.product_id, p.name, p.price_cents, c.quantity "
        "FROM cart_items c JOIN products p ON c.product_id = p.id WHERE c.user_id = %s",
        (user_id,),
    )
    return rows


@app.post("/cart/{user_id}/items", status_code=201)
def add_to_cart(user_id: str, c: CartItemIn):
    """in: user_id, JSON {product_id, quantity}. out: updated cart"""
    if CATALOG_WRITE_URL:
        resp = httpx.post(f"{CATALOG_WRITE_URL}/cart/{user_id}/items", json={}, timeout=10)
        if resp.status_code != 201:
            raise HTTPException(resp.status_code, resp.json().get("detail"))
        return resp.json()
    try:
        return write(
            f"INSERT INTO cart_items (user_id, product_id, quantity) VALUES (%s, %s, %s) "
            f"RETURNING product_id, quantity",
            (user_id, c.product_id, c.quantity)
        )[0]
    except ForeignKeyViolation:
        raise HTTPException(404, "Product not found")


@app.post("/orders", status_code=501)
def create_order():
    """in: JSON {user_id, idempotency_key}. out: new order.
    Check stock and price again, lower stock and empty the cart in one transaction. Same key twice must not create two orders"""


@app.get("/orders", status_code=501)
def list_orders():
    """in: query user_id. out: list of orders"""


@app.put("/users/{user_id}")
def update_profile(user_id: str, p: ProfileIn):
    """in: user_id, JSON {name, email, address, payment_method (card, invoice, paypal or empty)}, every field optional,
    only the given ones change. out: updated user. 404 if the user is missing, 409 if the email belongs to someone else"""
    find_user(user_id)
    fields = p.model_dump(exclude_none=True)
    if not fields:
        return find_user(user_id)
    sets = ", ".join(f"{k} = %s" for k in fields)  # keys come from ProfileIn, not from the request
    try:
        return write(f"UPDATE users SET {sets} WHERE id = %s RETURNING {USER_COLS}", (*fields.values(), user_id))[0]
    except UniqueViolation:
        raise HTTPException(409, "Email already registered")


@app.post("/users/password-code")
def send_password_code(c: CodeRequestIn):
    """in: JSON {email}. out: {"code": "123456"}, a 6 digit code valid for CODE_MINUTES, 404 if the email is unknown.
    Prototype: there is no email sending, the code is returned so the page can show it.
    A real shop would email the code and answer the same for unknown emails"""
    rows = write("SELECT id FROM users WHERE email = %s", (c.email,))
    if not rows:
        raise HTTPException(404, "No account with this email in this region")
    code = f"{secrets.randbelow(10**6):06d}"
    write(
        "INSERT INTO password_codes (user_id, code_hash, expires_at) VALUES (%s, %s, now() + %s * interval '1 minute') "
        "ON CONFLICT (user_id) DO UPDATE SET code_hash = EXCLUDED.code_hash, expires_at = EXCLUDED.expires_at, attempts = 0",
        (rows[0]["id"], hashlib.sha256(code.encode()).hexdigest(), CODE_MINUTES),
    )
    return {"code": code}


@app.post("/users/password-reset", status_code=204)
def reset_password(r: PasswordResetIn):
    """in: JSON {email, email_code, new_password (8+ chars)}. out: 204. For a user who is not logged in (forgot password).
    400 if the code is wrong or expired"""
    rows = write("SELECT id FROM users WHERE email = %s", (r.email,))
    if not rows:
        raise HTTPException(400, "Wrong or expired code")
    use_code(rows[0]["id"], r.email_code, r.new_password)


@app.post("/users/{user_id}/password", status_code=204)
def change_password(user_id: str, r: PasswordChangeIn):
    """in: user_id, JSON {email_code, new_password (8+ chars)}. out: 204. Get the code first
    (POST /users/password-code). 404 if the user is missing, 400 if the code is wrong or expired"""
    use_code(find_user(user_id)["id"], r.email_code, r.new_password)


@app.get("/search/products")
def search_products(q: str = Query("", max_length=200), category: str | None = None,
    sort: Literal["name", "price_asc", "price_desc", "reviews"] = "name"):

    #"""in: query q, category, sort (price, reviews, popularity). out: list of products"""
    base_sql_query = """SELECT p.id, p.name, p.description, p.category,
    p.price_cents, p.stock, p.image_url, 
    COALESCE(AVG(r.rating), 0) AS average_rating
    FROM products p 
    LEFT JOIN reviews r 
    ON r.product_id = p.id WHERE 1 = 1"""
    params = []

    #search either by name OR description
    if q:
        base_sql_query += """ AND (p.name ILIKE %s OR p.description ILIKE %s)"""
        search_param =f"%{q}%"
        params.extend([search_param, search_param])
    #filter by category
    if category:
        base_sql_query += " AND p.category = %s"
        params.append(category)
    #grouping products
    base_sql_query += " GROUP BY p.id"
    #sort by name, price                    add sort by popularity later
    sort_options = {
        "name": "name ASC",
        "price_asc": "price_cents ASC",
        "price_desc": "price_cents DESC",
        "reviews": "average_rating DESC"
    }
    base_sql_query += f" ORDER BY {sort_options[sort]}, id ASC"
    return read(base_sql_query, tuple(params))


@app.delete("/cart/{user_id}/items/{product_id}", status_code=501)
def remove_from_cart(user_id: str, product_id: int):
    """in: user_id, product_id. out: updated cart"""


@app.post("/cart/{user_id}/sale-code", status_code=501)
def apply_sale_code(user_id: str):
    """in: user_id, JSON {code}. out: cart with the discount applied"""


@app.get("/orders/{order_id}", status_code=501)
def get_order(order_id: str):
    """in: order_id. out: order with its lines and status"""


@app.post("/orders/{order_id}/pay", status_code=501)
def pay_order(order_id: str):
    """in: order_id, JSON {payment_method, idempotency_key}. out: order with payment status.
    Payment goes through an external partner in the real design"""


@app.post("/orders/{order_id}/cancel", status_code=501)
def cancel_order(order_id: str):
    """in: order_id. out: cancelled order, stock is returned"""


@app.post("/orders/{order_id}/refund", status_code=501)
def refund_order(order_id: str):
    """in: order_id. out: order with refund status"""


REVIEW_COLS = "id, product_id, user_id, user_name, rating, comment, created_at"


@app.get("/products/{product_id}/reviews")
def list_reviews(product_id: int):
    """in: product_id. out: list of reviews {id, product_id, user_id, user_name, rating, comment, created_at},
    newest first. 404 if the product is missing"""
    if not read("SELECT 1 FROM products WHERE id = %s", (product_id,)):
        raise HTTPException(404, "Product not found")
    return read(f"SELECT {REVIEW_COLS} FROM reviews WHERE product_id = %s ORDER BY created_at DESC, id DESC", (product_id,))


@app.post("/products/{product_id}/reviews", status_code=201)
def add_review(product_id: int, r: ReviewIn):
    """in: product_id, JSON {user_id, rating (1-5), comment}. out: the new review.
    404 if the user or product is missing, 409 if the user already reviewed the product.
    Reviews are catalogue data: the user is looked up in its own region, then the review is written in EU"""
    if r.user_name is None:
        try:
            rows = write("SELECT name FROM users WHERE id = %s", (r.user_id,))
        except psycopg.errors.InvalidTextRepresentation:
            rows = []
        if not rows:
            raise HTTPException(404, "User not found")
        r.user_name = rows[0]["name"]
    if CATALOG_WRITE_URL:
        resp = httpx.post(f"{CATALOG_WRITE_URL}/products/{product_id}/reviews", json=r.model_dump(), timeout=10)
        if resp.status_code != 201:
            raise HTTPException(resp.status_code, resp.json().get("detail"))
        return resp.json()
    try:
        return write(
            f"INSERT INTO reviews (product_id, user_id, user_name, rating, comment) VALUES (%s, %s, %s, %s, %s) "
            f"RETURNING {REVIEW_COLS}",
            (product_id, r.user_id, r.user_name, r.rating, r.comment),
        )[0]
    except ForeignKeyViolation:
        raise HTTPException(404, "Product not found")
    except UniqueViolation:
        raise HTTPException(409, "You have already reviewed this product")


# ---- vendor (only the seller of a product may change it)

@app.get("/inventory/{user_id}")
def vendor_products(user_id: str):
    """in: vendor user_id. out: list of the vendor's products"""
    return read(f"SELECT {COLS} FROM products WHERE seller_id = %s ORDER BY id", (user_id,))

@app.put("/products/{product_id}", status_code=501)
def update_product(product_id: int):
    """in: product_id, JSON {name, description, category, price_cents}. out: updated product"""


@app.delete("/products/{product_id}", status_code=501)
def delete_product(product_id: int):
    """in: product_id. out: 204"""


@app.patch("/products/{product_id}/stock", status_code=501)
def update_stock(product_id: int):
    """in: product_id, JSON {stock}. out: updated product"""


@app.get("/vendors/{user_id}/low-stock", status_code=501)
def low_stock(user_id: str):
    """in: vendor user_id, query threshold. out: list of the vendor's products below the threshold"""


@app.put("/products/{product_id}/auto-pricing", status_code=501)
def set_auto_pricing(product_id: int):
    """in: product_id, JSON {enabled, min_price_cents, max_price_cents}. out: updated settings"""


# ---- admin

@app.get("/admin/users", status_code=501)
def admin_list_users():
    """in: query role, status. out: list of users and vendors"""


@app.post("/admin/users/{user_id}/suspend", status_code=501)
def suspend_user(user_id: str):
    """in: user_id. out: user with status suspended"""


@app.post("/admin/users/{user_id}/reactivate", status_code=501)
def reactivate_user(user_id: str):
    """in: user_id. out: user with status active"""


@app.delete("/admin/users/{user_id}", status_code=501)
def delete_user(user_id: str):
    """in: user_id. out: 204"""


@app.delete("/admin/reviews/{review_id}", status_code=501)
def delete_review(review_id: int):
    """in: review_id. out: 204"""


@app.get("/admin/analytics", status_code=501)
def platform_analytics():
    """in: none. out: totals such as users, orders and revenue per region"""


@app.get("/admin/analytics/products", status_code=501)
def product_analytics():
    """in: query sort, limit. out: products with sales and view counts"""
