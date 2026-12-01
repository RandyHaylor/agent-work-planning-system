## SHORT
Level 1 "What we're doing" (URL shortener service): the user's words: "a tiny URL shortener for our team, internal only"; "short codes should be 6 characters"; "I want to see how many times each link was clicked".
Level 2 "High-level plan": a small HTTP service that stores links, redirects short codes and counts clicks.

## FULL
Level 1 "What we're doing" (URL shortener service): the user's words: "a tiny URL shortener for our team, internal only"; "short codes should be 6 characters"; "I want to see how many times each link was clicked"; "no login, it sits behind our VPN"; "same long URL twice should give back the same code".
Level 2 "High-level plan": Python 3.11, FastAPI, SQLite file database, pytest with FastAPI's TestClient; runs with `uvicorn shortener.app:app`.
Level 3 "Spikes": FastAPI `RedirectResponse` with status 307 (cited docs); SQLite `UNIQUE` constraint on the long URL enforces "same URL, same code" (cited).
Level 4 "Technical plan": code generation and storage are separate from HTTP; storage behind a small repository class so tests use an in-memory SQLite. Repo: existing team GitHub repo `tools/shortener`, PRs to `main`.
Level 5 "Module specs" (approved):
- code_generator (`shortener/codes.py`): `new_code(rng) -> str`: 6 characters from `[A-Za-z0-9]`.
- link_store (`shortener/store.py`): `LinkStore(db_path)`; `get_or_create(url: str) -> Link`; `resolve(code: str) -> Link | None`; `record_click(code: str) -> None`; `Link = {code: str, url: str, clicks: int, created_at: datetime}`; retries on a code collision.
- http_api (`shortener/app.py`): `POST /links {url}` -> 201 `{code, short_url}` (200 if it already existed); `GET /{code}` -> 307 redirect and a click recorded, 404 if unknown; `GET /links/{code}/stats` -> `{code, url, clicks, created_at}`; 422 on an invalid URL.
