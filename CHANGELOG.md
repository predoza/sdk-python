# Changelog

## 1.0.0 - 2026-12-02

First release.

- Auto sign-in tickets (protocol v1): Ed25519-signed claims sealed to Predoza's X25519 key, built from
  `PREDOZA_SITE_KEY`.
- The handoff endpoint with every check of the protocol: `POST` only, `X-Predoza-Handoff: 1`, the page's own
  `Origin`, `Sec-Fetch-Site`, a JSON body with `challenge` and `game`, `204` for guests, `Cache-Control: no-store`.
- `Member` and `MemberDirectory` (or a plain function) to map your users to members.
- Django app `predoza.django`: `POST /predoza/handoff`, the `{% predoza_game %}` tag, `predoza_doctor`, guests for
  django-hijack and django-impersonate sessions.
- Flask extension `predoza.flask.Predoza`: the handoff blueprint (exempt from Flask-WTF CSRF) and `predoza_game()`.
- FastAPI and Starlette: `predoza.fastapi.handoff_router()`, `predoza.starlette.handoff_route()` and
  `install_templates()`.
- `EmbedSnippet` for a game's or hub's element and embed.js (`render()`, `element()`, `render_hub()`,
  `hub_element()`); the script is printed once per page. Hubs in templates: `{% predoza_hub %}` (Django) and
  `predoza_hub()` (Flask, FastAPI and Starlette).
- The doctor (`predoza doctor`): site key, page origin, Predoza's check endpoint, clock, handoff route, guard and
  CORS.
- `predoza.testing`: `TestKeys`, `FakeFrame` and `TicketOpener` to test your handoff route without Predoza.
