import hashlib
import hmac
import os

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

API_URL = os.environ["API_URL"]
REGION = os.environ["REGION"]
SECRET_KEY = os.environ["SECRET_KEY"]

app = FastAPI(title="E-Store Frontend")
app.mount("/static", StaticFiles(directory="static"), name="static")  # product images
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
        id, rest = text.split("|", 1)
        name, role = rest.rsplit("|", 1)  # the name may contain "|"
        return {"id": id, "name": name, "role": role}


def login_cookie(response, u):
    """in: response, user {id, name, role}. out: the response with the signed login cookie set"""
    response.set_cookie("user", sign(f"{u['id']}|{u['name']}|{u['role']}"), httponly=True)
    return response


def render(request: Request, page: str, status_code=200, **context):
    """in: request, template file, template variables. out: HTML response that also knows the logged in user"""
    return templates.TemplateResponse(request, page, {"user": current_user(request), **context}, status_code=status_code)


def not_implemented(request: Request, what: str):
    """in: request, name of the feature. out: error page with status 501"""
    return render(request, "error.html", status_code=501, what=what)


@app.get("/health")
def health():
    return {"status": "ok"}


PER_PAGE = 50


@app.get("/")
def product_list(request: Request, page: int = 1):
    """in: request, query page (starts from 1). out: HTML table of one page of products from the API"""
    page = max(page, 1)
    r = httpx.get(f"{API_URL}/products", params={"limit": PER_PAGE, "offset": (page - 1) * PER_PAGE}, timeout=10)
    pages = max(1, -(-int(r.headers.get("X-Total-Count", 0)) // PER_PAGE))  # ceil
    return render(request, "products.html", products=r.json(), categories=CATEGORIES, current=page, pages=pages)


# TODO: search only shows "not implemented"

@app.get("/search")
def search(request: Request, q: str = "", category: str = "", sort: str = "name"):
    #"""in: query q, category, sort. out: filtered product list"""

    #parameter for backend
    params = {"q": q, "category": category, "sort": sort} #add available
    #request product from backend server
    r = httpx.get(f"{API_URL}/search/products", params=params, timeout=10)
    #if ERROR
    if r.status_code != 200: 
        return render(request, "error.html", status_code = r.status_code, what="Error in product search")
    return render(request, "products.html", products = r.json(), categories = CATEGORIES, current = 1, pages = 1, q = q,
                selected_category = category, sort = sort
    )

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
    return login_cookie(RedirectResponse("/", status_code=303), r.json())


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


PAYMENT_METHODS = {"": "Not chosen", "card": "Card", "invoice": "Invoice", "paypal": "PayPal"}


def profile_page(request: Request, status_code=200, **context):
    """in: request, extra template variables. out: profile page of the logged in user, or redirect to login"""
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    profile = httpx.get(f"{API_URL}/users/{user['id']}", timeout=10).json()
    return render(request, "profile.html", status_code=status_code, profile=profile, methods=PAYMENT_METHODS, **context)


@app.get("/profile")
def profile(request: Request):
    """in: request. out: profile page"""
    return profile_page(request)


@app.post("/profile")
def profile_submit(request: Request, name: str = Form(...), email: str = Form(...),
                   address: str = Form(""), payment_method: str = Form("")):
    """in: form name, email, address, payment_method. out: profile page with a message, new cookie if the name changed"""
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    r = httpx.put(f"{API_URL}/users/{user['id']}", timeout=10,
                  json={"name": name, "email": email, "address": address, "payment_method": payment_method})
    if r.status_code != 200:
        error = r.json().get("detail") if r.status_code == 409 else "Could not save, check the fields"
        return profile_page(request, status_code=400, error=error)
    return login_cookie(RedirectResponse("/profile?saved=1", status_code=303), r.json())


@app.post("/profile/password-code")
def profile_password_code(request: Request):
    """in: request. out: profile page that shows a password code (prototype: no email is sent)"""
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    email = httpx.get(f"{API_URL}/users/{user['id']}", timeout=10).json()["email"]
    code = httpx.post(f"{API_URL}/users/password-code", json={"email": email}, timeout=10).json()["code"]
    return profile_page(request, code_sent=True, code=code)


@app.post("/profile/password")
def profile_password(request: Request, email_code: str = Form(...), new_password: str = Form(...)):
    """in: form email_code, new_password. out: profile page with a message"""
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    r = httpx.post(f"{API_URL}/users/{user['id']}/password", timeout=10,
                   json={"email_code": email_code, "new_password": new_password})
    if r.status_code != 204:
        return profile_page(request, status_code=400, code_sent=True, password_error=password_error(r))
    return profile_page(request, password_changed=True)


def password_error(r):
    """in: API response of a failed password change. out: message for the user"""
    return "The new password must be at least 8 characters" if r.status_code == 422 else "Wrong or expired code"


@app.get("/forgot-password")
def forgot_password(request: Request):
    """in: request. out: form that asks the email"""
    return render(request, "forgot_password.html")


@app.post("/forgot-password")
def forgot_password_submit(request: Request, email: str = Form(...)):
    """in: form email. out: form that shows the code (prototype: no email is sent) and asks it with the new password"""
    r = httpx.post(f"{API_URL}/users/password-code", json={"email": email}, timeout=10)
    if r.status_code != 200:
        return render(request, "forgot_password.html", status_code=404, error=r.json().get("detail"))
    return render(request, "forgot_password.html", email=email, code=r.json()["code"])


@app.post("/forgot-password/reset")
def forgot_password_reset(request: Request, email: str = Form(...), email_code: str = Form(...),
                          new_password: str = Form(...)):
    """in: form email, email_code, new_password. out: redirect to login, or the form again with an error"""
    r = httpx.post(f"{API_URL}/users/password-reset", timeout=10,
                   json={"email": email, "email_code": email_code, "new_password": new_password})
    if r.status_code != 204:
        return render(request, "forgot_password.html", status_code=400, email=email, error=password_error(r))
    return RedirectResponse("/login?reset=1", status_code=303)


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

def product_page(request: Request, product_id: int, status_code=200, **context):
    """in: request, product_id, extra template variables. out: product page with its reviews"""
    product = httpx.get(f"{API_URL}/products/{product_id}", timeout=10).json()
    reviews = httpx.get(f"{API_URL}/products/{product_id}/reviews", timeout=10).json()
    return render(request, "product.html", status_code=status_code, product=product, reviews=reviews, **context)


@app.get("/products/{product_id}")
def get_product(request: Request, product_id: int):
    """in: request, product_id. out: product page"""
    return product_page(request, product_id)


@app.post("/products/{product_id}/reviews")
def add_review(request: Request, product_id: int, rating: int = Form(...), comment: str = Form("")):
    """in: form rating (1-5), comment. The reviewer is the logged in user.
    out: redirect back to the product page, or the page again with an error"""
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    r = httpx.post(f"{API_URL}/products/{product_id}/reviews",
                   json={"user_id": user["id"], "rating": rating, "comment": comment}, timeout=10)
    if r.status_code != 201:
        error = r.json().get("detail") if r.status_code in (404, 409) else "Could not save the review"
        return product_page(request, product_id, status_code=400, review_error=error)
    return RedirectResponse(f"/products/{product_id}", status_code=303)

@app.post("/cart/items")
def add_to_cart(request: Request, product_id: int = Form(...), quantity: int = Form(1)):
    """in: form product_id, quantity. out: redirect to the cart, login if not logged in,
    "not implemented" page while the cart API is a stub"""
    user = current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    r = httpx.post(f"{API_URL}/cart/{user['id']}/items", json={"user_id": user['id'], "product_id": product_id, "quantity": quantity}, timeout=10)
    if r.status_code == 501:
        return not_implemented(request, "Add to cart")
    return RedirectResponse(f"/cart/{user['id']}", status_code=303)


@app.get("/cart/{user_id}")
def get_cart(request: Request, user_id: str):
    """in: request, user_id. out: cart page"""
    cart_items = httpx.get(f"{API_URL}/cart/{user_id}", timeout=10).json()
    return render(request, "cart.html", cart_items=cart_items)


@app.get("/inventory/{user_id}")
def get_inventory(request: Request, user_id: str):
    """in: request, user_id. out: inventory page"""
    products = httpx.get(f"{API_URL}/inventory/{user_id}", timeout=10).json()
    return render(request, "inventory.html", products=products)