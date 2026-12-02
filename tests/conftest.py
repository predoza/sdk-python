from __future__ import annotations


def pytest_configure() -> None:
    import django
    from django.conf import settings

    settings.configure(
        DEBUG=False,
        SECRET_KEY="predoza-tests",
        ALLOWED_HOSTS=["www.example.com", "testserver"],
        INSTALLED_APPS=[
            "django.contrib.auth",
            "django.contrib.contenttypes",
            "predoza.django",
            "tests.django_app",
        ],
        MIDDLEWARE=[
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
            "tests.django_app.middleware.FakeAuthentication",
        ],
        SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies",
        ROOT_URLCONF="tests.django_app.urls",
        DATABASES={},
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "APP_DIRS": True,
                "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
            }
        ],
        USE_I18N=True,
        LANGUAGE_CODE="pt-br",
        LOGIN_URL="login",
        PREDOZA={"MEMBERS": "tests.support.StaticMembers"},
    )
    django.setup()
