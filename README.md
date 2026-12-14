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

- Working: product list with pages (50 per page, `GET /products?limit=&offset=`, total in the `X-Total-Count` header) in both regions, `GET/POST /products` in the API, register and login, replication, edge routing.
- Reviews: `GET/POST /products/{id}/reviews` and the product page. Reviews are catalogue data like products: written in EU (other regions forward them) and replicated to the other regions, with the reviewer name copied because users are not replicated. One review per user and product.
- Login: a signed cookie holds the user. An account only exists in the region where it was registered (no identity directory yet), so log in in the same region.
- Test data (EU only, from `db/03-seed.sql`), password `test1234` for all users: `customer@test.com`, `vendor@test.com` (owns the 5 example products), placeholder vendors `vendor1@test.com` … `vendor10@test.com` (50 generated products each), placeholder customers `customer1@test.com` … `customer50@test.com` with 300 past orders (2025-2026) and about 1000 reviews.
- Users: profile page (`GET/PUT /users/{id}`: name, email, address, payment method) and password change and reset with a 6 digit code (`POST /users/password-code`, `/users/{id}/password`, `/users/password-reset`). Prototype: no email is sent, the code is shown on the page. A code is valid 15 minutes, for 5 tries and once.
- Frontend: the search page and the "Add to cart" buttons (product list and product page) exist, but show "501 Not implemented" until the API has them.
- Product images: one CC0 or public domain photo per product type in `frontend/static/products/`, sources in `CREDITS.md` there.
- API: all other endpoints are stubs (docstring only, return 501).
- `POST /products` has no login or role check yet. Only vendors should be allowed to add products.

## Requirements

- Docker with the Compose plugin:
  - Windows and macOS: [Docker Desktop](https://docs.docker.com/desktop/), started before you run anything.
  - Linux: [Docker Engine](https://docs.docker.com/engine/install/) and the [Compose plugin](https://docs.docker.com/compose/install/linux/).
- Git, to get the code.
- Free ports 8080, 8001 and 8002.
- An internet connection for the first build (images and Python packages are downloaded).

You do not need Python, PostgreSQL or nginx on your own machine, they run in the containers.

Check that Docker works before you start. Both commands must run without errors:

    docker compose version
    docker ps

### Windows with WSL

Run the commands in the WSL terminal (for example Ubuntu) and keep the project in the WSL file system (under `~`), not under `/mnt/c`. Get Docker in one of these ways:

- Docker Desktop: turn on your distribution in Settings > Resources > [WSL integration](https://docs.docker.com/desktop/features/wsl/).
- Without Docker Desktop: install [Docker Engine](https://docs.docker.com/engine/install/ubuntu/) and the Compose plugin inside WSL.

Open the shop addresses below in your normal Windows browser.

If `docker ps` says `permission denied` (Linux or WSL), run `sudo usermod -aG docker $USER`, then close the terminal and open a new one. In WSL, run `wsl --shutdown` in PowerShell first.

## Run

Run this in the project folder (the one with `docker-compose.yml`). `--build` is written without a space.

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
