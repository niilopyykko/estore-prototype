import os

import httpx
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

API_URL = os.environ["API_URL"]
REGION = os.environ["REGION"]

app = FastAPI(title="E-Store Frontend")
templates = Jinja2Templates(directory="templates")
templates.env.globals["region"] = REGION

CATEGORIES = ["Electronics", "Home & Garden", "Clothing & Shoes", "Books", "Sports & Outdoors",
              "Toys & Games", "Beauty & Health", "Food & Drink", "Other"]


def not_implemented(request: Request, what: str):
    """in: request, name of the feature. out: error page with status 501"""
    return templates.TemplateResponse(request, "error.html", {"what": what}, status_code=501)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def product_list(request: Request):
    """in: request. out: HTML table of products from the API"""
    products = httpx.get(f"{API_URL}/products", timeout=10).json()
    return templates.TemplateResponse(request, "products.html", {"products": products, "categories": CATEGORIES})


# TODO: everything below only shows "not implemented", build the real pages

@app.get("/search")
def search(request: Request):
    """in: query q, category, sort. out: filtered product list"""
    return not_implemented(request, "Search and filters")


@app.get("/login")
def login_page(request: Request):
    """in: request. out: login form"""
    return templates.TemplateResponse(request, "login.html", {})


@app.post("/login")
def login_submit(request: Request):
    """in: form email, password. out: redirect to the product list after login"""
    return not_implemented(request, "Login")


@app.get("/register")
def register_page(request: Request):
    """in: request. out: registration form"""
    return templates.TemplateResponse(request, "register.html", {})


@app.post("/register")
def register_submit(request: Request):
    """in: form role (buyer or seller), email, password, name. out: redirect to login"""
    return not_implemented(request, "Registration")


@app.get("/wip")
def forgot_password(request: Request):
    """in: request. out: password reset page"""
    return not_implemented(request, "Password reset")
