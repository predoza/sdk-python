from predoza import EmbedSnippet


def test_the_script_loads_once_per_page_with_the_sign_in_urls() -> None:
    snippet = EmbedSnippet("/predoza/handoff", "/login", "/register")

    first = snippet.render("sf_CDSofyqv", lang="pl")
    second = snippet.render("sf_another1")

    assert first == (
        '<div data-predoza-game="sf_CDSofyqv" data-lang="pl"></div>\n'
        '<script async src="https://play.predoza.com/embed/v1.js" data-auth-url="/predoza/handoff" '
        'data-login-url="/login" data-register-url="/register"></script>'
    )
    assert second == '<div data-predoza-game="sf_another1"></div>'
    assert "integrity" not in first


def test_the_element_takes_classes() -> None:
    assert EmbedSnippet().element("x", css_class="predoza-game mt-4") == '<div class="predoza-game mt-4" data-predoza-game="x"></div>'


def test_values_are_escaped() -> None:
    assert EmbedSnippet().element("x", title="\"'><script>") == (
        '<div data-predoza-game="x" data-title="&quot;&#x27;&gt;&lt;script&gt;"></div>'
    )


def test_without_sign_in_urls_the_script_is_plain() -> None:
    assert EmbedSnippet(None).script() == '<script async src="https://play.predoza.com/embed/v1.js"></script>'


def test_a_hub_shares_the_page_script_with_games() -> None:
    snippet = EmbedSnippet("/predoza/handoff", "/login", "/register")

    hub = snippet.render_hub("hb_K3v9QwLm", lang="pl", title="All games", theme="dark", css_class="my-6")
    game = snippet.render("sf_CDSofyqv")

    assert hub == (
        '<div class="my-6" data-predoza-hub="hb_K3v9QwLm" data-lang="pl" data-title="All games" data-theme="dark"></div>\n'
        '<script async src="https://play.predoza.com/embed/v1.js" data-auth-url="/predoza/handoff" '
        'data-login-url="/login" data-register-url="/register"></script>'
    )
    assert game == '<div data-predoza-game="sf_CDSofyqv"></div>'


def test_the_hub_element_is_escaped() -> None:
    assert EmbedSnippet().hub_element('hb_"x') == '<div data-predoza-hub="hb_&quot;x"></div>'
