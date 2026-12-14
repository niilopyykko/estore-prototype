import hashlib
import hmac
import os

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

API_URL = os.environ["API_URL"]
REGION = os.environ["REGION"]
SECRET_KEY = os.environ["SECRET_KEY"]

app = FastAPI(title="E-Store Frontend")
templates = Jinja2Templates(directory="templates")
templates.env.globals["region"] = REGION

CATEGORIES = ["Electronics", "Home & Garden", "Clothing & Shoes", "Books", "Sports & Outdoors",
              "Toys & Games", "Beauty & Health", "Food & Drink", "Other"]


def sign(text):
    """in: text. out: text plus an HMAC signature, so the cookie can not be edited"""
    return text + "." + hmac.new(SECRET_KEY.encode(), text.encode(), hashlib.sha256).hexdigest()


def current_user(request: Request):
    """in: request. out: {id, name, role} from the login cookie, None if not logged in or the cookie was changed"""
    text, _, sig = request.cookies.get("user", "").rpartition(".")
    if text and hmac.compare_digest(sign(text), text + "." + sig):
        id, name, role = text.split("|")
        return {"id": id, "name": name, "role": role}


def render(request: Request, page: str, status_code=200, **context):
    """in: request, template file, template variables. out: HTML response that also knows the logged in user"""
    return templates.TemplateResponse(request, page, {"user": current_user(request), **context}, status_code=status_code)


def not_implemented(request: Request, what: str):
    """in: request, name of the feature. out: error page with status 501"""
    return render(request, "error.html", status_code=501, what=what)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def product_list(request: Request):
    """in: request. out: HTML table of products from the API"""
    products = httpx.get(f"{API_URL}/products", timeout=10).json()
    return render(request, "products.html", products=products, categories=CATEGORIES)


# TODO: search and password reset only show "not implemented"

@app.get("/search")
def search(request: Request):
    """in: query q, category, sort. out: filtered product list"""
    return not_implemented(request, "Search and filters")


@app.get("/login")
def login_page(request: Request):
    """in: request. out: login form"""
    return render(request, "login.html")


@app.post("/login")
def login_submit(request: Request, email: str = Form(...), password: str = Form(...)):
    """in: form email, password. out: cookie and redirect to the product list, or the form again with an error"""
    r = httpx.post(f"{API_URL}/login", json={"email": email, "password": password}, timeout=10)
    if r.status_code != 200:
        return render(request, "login.html", error="Wrong email or password")
    u = r.json()
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("user", sign(f"{u['id']}|{u['name']}|{u['role']}"), httponly=True)
    return response


@app.get("/logout")
def logout():
    """in: none. out: removes the cookie, redirect to the product list"""
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("user")
    return response


@app.get("/register")
def register_page(request: Request):
    """in: request. out: registration form"""
    return render(request, "register.html")


@app.post("/register")
def register_submit(request: Request, role: str = Form(...), name: str = Form(...),
                    email: str = Form(...), password: str = Form(...)):
    """in: form role (customer or vendor), name, email, password. out: redirect to login, or the form again with an error"""
    r = httpx.post(f"{API_URL}/users", json={"role": role, "name": name, "email": email, "password": password}, timeout=10)
    if r.status_code != 201:
        return render(request, "register.html", error="Email already registered")
    return RedirectResponse("/login", status_code=303)


@app.get("/wip")
def forgot_password(request: Request):
    """in: request. out: password reset page"""
    return not_implemented(request, "Password reset")


@app.get("/products/add")
def add_product_page(request: Request):
    """in: request. out: add product form"""
    return render(request, "products/add.html", categories=CATEGORIES)

@app.post("/products/add")
def add_product_submit(request: Request, seller_id: str = Form(...), name: str = Form(...), description: str = Form(...), category: str = Form(...),
                       price_cents: int = Form(...), stock: int = Form(...)):
    """in: form seller_id, name, description, category, price_cents, stock. out: redirect to product list"""
    r = httpx.post(f"{API_URL}/products", json={"seller_id": seller_id, "name": name, "description": description, "category": category,
                                                "price_cents": price_cents, "stock": stock}, timeout=10)
    if r.status_code != 201:
        return render(request, "products/add.html", error="Failed to add product", categories=CATEGORIES)
    return RedirectResponse("/", status_code=303)

@app.get("/products/{product_id}")
def get_product(request: Request, product_id: int):
    """in: request, product_id. out: product page"""
    product = httpx.get(f"{API_URL}/products/{product_id}", timeout=10).json()
    return render(request, "product.html", product=product)

@app.get("/cart/{user_id}")
def get_cart(request: Request, user_id: str):
    """in: request, user_id. out: cart page"""
    cart_items = httpx.get(f"{API_URL}/cart/{user_id}", timeout=10).json()
    return render(request, "cart.html", cart_items=cart_items)