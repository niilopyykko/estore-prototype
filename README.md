# E-Store

Amazon style marketplace prototype for CT80A0000 Data-Intensive Systems, Part 2.
The infrastructure is done. Add the features on top.

## Architecture

- Two regions, `eu` and `us`. Each has its own database: 1 primary + 1 replica (synchronous replication inside the region).
- Each region has 1 API and 1 frontend. The frontend only talks to the API.
- nginx is the edge (stand-in for Cloudflare) and routes by domain.
- The product catalogue is written in EU and copied read-only to US (asynchronous logical replication). A write in US is forwarded to EU and comes back through replication, so it shows up with a small delay.
- Orders are partitioned by year. Users have a `home_region`.
- Not implemented: identity directory between regions, more regions.

## Status

- Working: product list in both regions, `GET/POST /products` in the API, register and login, replication, edge routing.
- Login: a signed cookie holds the user. An account only exists in the region where it was registered (no identity directory yet), so log in in the same region.
- Frontend: search and password reset pages exist, but show "501 Not implemented".
- API: all other endpoints are stubs (docstring only, return 501).
- `POST /products` has no login or role check yet. Only vendors should be allowed to add products.

## Run

    docker compose up --build

| What | URL |
|---|---|
| EU shop | http://eu.localhost:8080 |
| US shop | http://us.localhost:8080 |
| EU API docs | http://localhost:8001/docs |
| US API docs | http://localhost:8002/docs |

`*.localhost` should resolve to your own machine in browsers. If it does not, add `eu.localhost` and `us.localhost` to your hosts file.

Reset everything (the schema and seed only run on empty volumes): `docker compose down -v`

Passwords are development defaults. Copy `.env.example` to `.env` to change them.

## Folders

    docker-compose.yml
    edge/nginx.conf       routing by domain
    db/                   replication setup, schema, seed data, catalogue publication and subscription
    backend/app.py        API: working endpoints and stubs
    frontend/             pages and templates

## Adding a feature

1. Table: add it to `db/02-schema.sql`, then `docker compose down -v` and `up --build`.
2. Endpoint: fill in a stub in `backend/app.py`. Use `read()` for SELECT and `write()` for the rest.
3. Page: add a route in `frontend/app.py` and a template that extends `base.html`.
4. Mock data: add rows to `db/03-seed.sql` (loaded into EU only).

## Libraries

FastAPI, uvicorn, psycopg 3, Jinja2, httpx, PostgreSQL 16, nginx.
Replication follows the PostgreSQL docs (streaming replication, logical replication).

## If something breaks

Python webdev never again.
