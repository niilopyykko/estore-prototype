# E-Store

Marketplace prototype with regional databases, CT80A0000 Data-Intensive Systems, Part 2, LUT University.
Group: Samuli Lento, Valtteri Lento, Jan-Erik Meriö and Niilo Pyykkö.

## Run

Needs [Docker](https://docs.docker.com/get-docker/) with Compose. On Windows, run it in WSL.

    docker compose up --build

- Shops: http://eu.localhost:8080 and http://us.localhost:8080
- API docs: http://localhost:8001/docs (EU) and http://localhost:8002/docs (US)
- Reset the databases: `docker compose down -v`

## Test accounts

Log in at the EU shop, password `test1234`:
`customer@test.com`, `customer1…50@test.com`, `vendor@test.com`, `vendor1…10@test.com`.
In US, register a new account.

## Features

- Browse 500+ products with pictures: search, filter by category, sort and page through them.
- Read and write product reviews.
- Register, log in, edit your profile and reset your password (the code is shown on the page instead of an email).
- Add products to your cart (EU shop).
- Vendors add products and follow their stock on the inventory page.

Next steps: orders and payment, vendor product editing, admin tools.

## Architecture

- nginx routes by domain to a region. Each region has a frontend, an API and a primary + replica PostgreSQL (synchronous replication).
- The catalogue (products, reviews) is written in EU and copied to US (asynchronous logical replication).
- Users, carts and orders stay in their home region. Orders are partitioned by year.

## Sources

FastAPI, uvicorn, psycopg 3, Jinja2, httpx, PostgreSQL 16, nginx. Product pictures: CC0 and public domain photos from [Openverse](https://openverse.org), listed in `frontend/static/products/CREDITS.md`.
