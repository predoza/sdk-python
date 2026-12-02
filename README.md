# predoza

Sign your site's logged-in members in to embedded Predoza games.

[![PyPI](https://img.shields.io/pypi/v/predoza)](https://pypi.org/project/predoza/)
[![Python](https://img.shields.io/pypi/pyversions/predoza)](https://pypi.org/project/predoza/)
[![CI](https://github.com/predoza/sdk-python/actions/workflows/ci.yml/badge.svg)](https://github.com/predoza/sdk-python/actions/workflows/ci.yml)
[![License](https://img.shields.io/pypi/l/predoza)](LICENSE)

Predoza games show on your pages through embed.js. With auto sign-in, a member who is logged in to your site plays
signed in: embed.js asks a route on your own site who is logged in, and this package answers with a ticket for that
member (signed with your site key and sealed so only Predoza can read it), or with `204` for a guest.

## Contents

- [Install](#install)
- [Site key](#site-key)
- [Members](#members)
- [Django](#django)
- [Flask](#flask)
- [FastAPI](#fastapi)
- [Any framework](#any-framework)
- [Embed the game](#embed-the-game)
- [Sites](#sites)
- [Consent](#consent)
- [Check your setup](#check-your-setup)
- [Testing](#testing)
- [Security](#security)
- [Requirements](#requirements)

## Install

```bash
pip install "predoza[django]"    # Django
pip install "predoza[flask]"     # Flask
pip install "predoza[fastapi]"   # FastAPI or Starlette
pip install predoza              # anything else
```

## Site key

On the **Auto sign-in** page of the Predoza client panel, press **Create site key**. Copy the value into your
server's environment as `PREDOZA_SITE_KEY`; it is shown only once.

```dotenv
PREDOZA_SITE_KEY=pzsk.…
```

Creating a new key replaces the old one immediately. Never commit the key, print it or log it.

## Members

Tell the package who plays signed in: a class with `member_for(user)`, or a plain function, that receives your
logged-in user and returns a `predoza.Member`, or `None` when the user should play as a guest.

```python
from predoza import Member


class Members:
    def member_for(self, user):
        if not user.is_active or user.is_banned or user.is_shared_account:
            return None

        return Member(
            id=str(user.pk),
            nickname=user.display_name,
            locale=user.language,
            confirmed_email=user.email if user.email_confirmed else None,
        )
```

| Field | Description |
|---|---|
| `id` | Required. The member's permanent id on your site: 1-64 letters, digits, `_` or `-`. |
| `nickname` | The name shown in the game. |
| `locale` | The member's language, e.g. `pl` or `pt_BR`. |
| `confirmed_email` | The member's email address, only once your site has confirmed it. |

Rules for the mapping:

- **id** is the user's permanent primary key as a string, never the email address or a username that can change.
  If your key has other characters or is longer than 64, pass `base64url(sha256(key))` (43 characters) instead.
- **nickname** is the public display name, never an email address.
- **confirmed_email** only once your site has confirmed the address: Predoza keys accounts by address, so an
  unconfirmed one could claim someone else's account.
- **No member** (`None`) for disabled or banned accounts, shared or demo accounts, and sessions where staff
  impersonate a member.

## Django

```bash
pip install "predoza[django]"
```

```python
# settings.py
INSTALLED_APPS = [
    # ...
    "predoza.django",
]

PREDOZA = {
    "MEMBERS": "myapp.predoza.Members",
    "REGISTER_URL": "signup",
}
```

```python
# urls.py
from django.urls import include, path

urlpatterns = [
    # ...
    path("", include("predoza.django.urls")),
]
```

This adds `POST /predoza/handoff` (URL name `predoza:handoff`), which the game calls to find out who is logged in.
It is exempt from the CSRF check, because embed.js can't send a token; don't put it behind `login_required`: guests
must reach it too. The member is `request.user`.

| `PREDOZA` key | Default | Description |
|---|---|---|
| `MEMBERS` | | Required. Your members class or function, or its dotted path. |
| `SITE_KEY` | `PREDOZA_SITE_KEY` from the environment | Your site key. |
| `LOGIN_URL` | `settings.LOGIN_URL` | Where the game's "Log in" button sends the member: a path, a URL or a URL name. |
| `REGISTER_URL` | `None` | Where the game's "Create an account" button sends the member: a path, a URL or a URL name. |
| `REFUSE_WHEN` | `[]` | Functions (or dotted paths) taking the request; when one returns `True`, the user plays as a guest. |

Sessions impersonated with django-hijack or django-impersonate always play as guests. For other impersonation
tools, add a rule to `REFUSE_WHEN`.

Embed a game in a template:

```django
{% load predoza %}
{% predoza_game "sf_CDSofyqv" %}
{% predoza_game "sf_another1" title="Weekend predictor" theme="dark" class="my-6" %}
{% predoza_hub "hb_K3v9QwLm" %}
```

`predoza_hub` embeds a hub with the same options. The game follows the active language unless you pass `lang`. The
script is added once per page when the template has `request` in its context (the default `django.template.context_processors.request`).

Behind a load balancer or proxy, set `SECURE_PROXY_SSL_HEADER` (and `USE_X_FORWARDED_HOST` if the proxy changes the
host) so the request has your site's real `https` origin. With django-cors-headers, keep this path out of
`CORS_URLS_REGEX`.

Check your setup on the server:

```bash
python manage.py predoza_doctor --origin=https://www.example.com --handoff-url=https://www.example.com/predoza/handoff
```

## Flask

```bash
pip install "predoza[flask]"
```

```python
from flask import Flask
from predoza.flask import Predoza

from myapp.predoza import Members

app = Flask(__name__)
predoza = Predoza(app, members=Members(), login_url="/login", register_url="auth.register")
```

This adds `POST /predoza/handoff` (endpoint `predoza.handoff`), exempt from Flask-WTF's CSRF check, and the
`predoza_game()` and `predoza_hub()` template functions. The member is Flask-Login's `current_user`; without
Flask-Login, pass `current_user=` a function that returns the logged-in user or `None`.

| `Predoza()` argument | Default | Description |
|---|---|---|
| `members` | | Required. Your members class or function. |
| `site_key` | `PREDOZA_SITE_KEY` from `app.config` or the environment | Your site key. |
| `current_user` | Flask-Login's `current_user` | A function returning the logged-in user, or `None`. |
| `handoff_path` | `/predoza/handoff` | The route the game calls. |
| `login_url`, `register_url` | `None` | Where the game's "Log in" and "Create an account" buttons send the member: a path, a URL or an endpoint name. |
| `refuse_when` | `[]` | Functions taking the request; when one returns `True`, the user plays as a guest (e.g. staff impersonating a member). |

```jinja
{{ predoza_game("sf_CDSofyqv") }}
{{ predoza_game("sf_another1", lang="pl", title="Weekend predictor", class="my-6") }}
{{ predoza_hub("hb_K3v9QwLm") }}
```

Behind a proxy, wrap the app in `werkzeug.middleware.proxy_fix.ProxyFix` so the request has your site's real
`https` origin. With Flask-CORS, don't allow other origins on this path.

Check your setup on the server with `predoza doctor` (see [Check your setup](#check-your-setup)).

## FastAPI

```bash
pip install "predoza[fastapi]"
```

```python
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from predoza import HostSignIn
from predoza.fastapi import handoff_router, install_templates

from myapp.auth import user_from_session
from myapp.predoza import Members

app = FastAPI()
app.include_router(handoff_router(lambda: HostSignIn.from_env(Members()), current_user=user_from_session))

templates = Jinja2Templates(directory="templates")
install_templates(templates, login_url="/login", register_url="/register")
```

`handoff_router()` adds `POST /predoza/handoff`. `current_user` receives the `Request` and returns the logged-in user
or `None` (it may be `async`); without it, the user of Starlette's `AuthenticationMiddleware` is used.
`refuse_when=[...]` takes functions of the request that make the user a guest, e.g. while staff impersonate a member.
The first argument is a `HostSignIn` or a function that makes one on the first request, so the app imports without
the key.

Templates rendered with `request` in their context get `predoza_game()` and `predoza_hub()`:

```jinja
{{ predoza_game("sf_CDSofyqv", theme="dark") }}
{{ predoza_hub("hb_K3v9QwLm") }}
```

Plain Starlette: `predoza.starlette.handoff_route(...)` returns a `Route` with the same arguments.

Run uvicorn with `--proxy-headers` (and `--forwarded-allow-ips`) behind a proxy, so the request has your site's real
`https` origin. With `CORSMiddleware`, don't allow other origins on this path.

Check your setup on the server with `predoza doctor` (see [Check your setup](#check-your-setup)).

## Any framework

Pass the request's method, headers and raw body, with your site's origin as the browser sees it, and send back
what the endpoint returns:

```python
from predoza import HandoffInput, HostSignIn

host_sign_in = HostSignIn.from_env(Members())

result = host_sign_in.handoff().handle(
    HandoffInput(method, headers, raw_body, "https://www.example.com"),
    current_user,
)

# send result.status, result.headers and result.body as they are
```

Route `POST /predoza/handoff` to it, without a CSRF check or a login requirement, and pass `None` as the user for
guests.

## Embed the game

The framework helpers above print this for you. Without one:

```python
from predoza import EmbedSnippet

snippet = EmbedSnippet(handoff_url="/predoza/handoff", login_url="/login", register_url="/register")

html = snippet.render("sf_CDSofyqv", lang="pl")
hub = snippet.render_hub("hb_K3v9QwLm")
```

Use one `EmbedSnippet` per page: it adds the script once, however many games and hubs the page shows.
`render_hub()` and `hub_element()` embed a hub (its id starts with `hb_`) and take the same arguments as `render()` and
`element()`; members sign in to the hub and its games through the same handoff route.

| `render()` argument | Description |
|---|---|
| `game` | Required. The game's id from the Predoza client panel (`hub` for `render_hub()`). |
| `lang` | Your page's language. The game uses it and hides its own language switcher. |
| `title` | The game frame's title, for screen readers. |
| `theme` | `light`, `dark` or `auto`. |
| `css_class` | Classes for the game's element (`class` in the template helpers). |

## Sites

Games and hubs show only on hosts listed under **Integrations, Sites** in the Predoza client panel, on https and the
default port. `www.example.com` and `example.com` are different sites. Any other site shows a Predoza notice instead
of the game.

`http://localhost` and `http://127.0.0.1` can frame games on any port for trying the embed, but without auto sign-in:
test sign-in and run the doctor on your listed https site.

## Consent

A game inside the frame doesn't ask for consent itself: your site's consent banner and privacy policy must name
Predoza's analytics and session recording. When a visitor refuses, call `window.Predoza.setConsent(false)` (and
`window.Predoza.setConsent(true)` if they accept later), or add `data-consent="denied"` to the game's or hub's element
when the answer is known before the script loads.

## Check your setup

Run the doctor where `PREDOZA_SITE_KEY` is set (usually the server), against your deployed https site:

```bash
predoza doctor --origin=https://www.example.com --handoff-url=https://www.example.com/predoza/handoff
```

Django: `python manage.py predoza_doctor` with the same options. `python -m predoza doctor` works too.

```
Predoza auto sign-in · predoza (Python)

 ✓ Site key       Xk3v9QmP2aLr7tYw · Predoza key p1
 ✓ Page origin    https://www.example.com
 ✓ Predoza check  ticket opened · client example
 ✓ Clock          in step with Predoza
 ✓ Handoff route  POST https://www.example.com/predoza/handoff → 204 for a guest
 ✓ Handoff guard  a call without X-Predoza-Handoff → 403
 ✓ CORS           no CORS headers for another site

7 checks · 7 passed · 0 failed · 0 warnings
```

It checks your key with Predoza without signing anyone in, and exits with `1` when a check fails. `--origin` and
`--handoff-url` are optional; without `--handoff-url` the route checks are skipped.

## Testing

`predoza.testing` lets you test your handoff route without Predoza:

```python
import json
import time

from predoza import HandoffInput, HostSignIn
from predoza.testing import FakeFrame, TestKeys

from myapp.predoza import Members


def test_a_member_is_signed_in_and_a_guest_is_not(user):
    keys = TestKeys.create()
    frame = FakeFrame()
    handoff = HostSignIn.create(keys.env_value, Members()).handoff()
    request = HandoffInput("POST", frame.headers("https://www.example.com"), frame.body(), "https://www.example.com")

    result = handoff.handle(request, user)

    ticket = json.loads(result.body)["ticket"]
    claims = keys.opener().open(ticket, frame.game, frame.verifier, int(time.time())).claims
    assert claims["sub"] == str(user.pk)
    assert handoff.handle(request, None).status == 204
```

With a framework's test client, set `PREDOZA_SITE_KEY` to `keys.env_value` and send `frame.body()` with
`frame.headers(origin)` to your handoff route.

## Security

- The handoff route answers only a `POST` with `X-Predoza-Handoff: 1`, an `Origin` equal to your page's own origin
  and, when the browser sends it, `Sec-Fetch-Site: same-origin`. A page on another site can't send that request
  without a CORS preflight, which the route never answers, so it needs no CSRF token. Don't add CORS headers to it.
- Every answer carries `Cache-Control: no-store`: a ticket is for one member and one page load. Don't cache the
  route in a CDN or proxy.
- Tickets are signed with your site key (Ed25519) and sealed to Predoza's public key (X25519 sealed box): page
  scripts only see ciphertext, and only your server can make them. They live 60 seconds and are single use.
- Keep `PREDOZA_SITE_KEY` in the environment or a secrets manager. If it leaks, create a new one in Predoza: the old
  one stops working at once.

Report security problems to [dev@predoza.com](mailto:dev@predoza.com).

## Requirements

- Python 3.10 or later.
- [PyNaCl](https://pypi.org/project/PyNaCl/) (installed with the package).
- Django 4.2 or later, Flask 2.3 or later, or FastAPI 0.100 or later for the framework helpers.

## Releasing

Set the version in `src/predoza/_version.py`, add the CHANGELOG entry, then push a tag with the same version
(`git tag v1.2.3 && git push origin v1.2.3`). The Release workflow tests, builds and publishes it to PyPI through
trusted publishing.

## License

MIT. See [LICENSE](LICENSE).
