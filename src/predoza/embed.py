from __future__ import annotations

from html import escape
from typing import Optional

SCRIPT_URL = "https://play.predoza.com/embed/v1.js"
HANDOFF_PATH = "/predoza/handoff"


def _attributes(attributes: dict[str, Optional[str]]) -> str:
    return "".join(f' {name}="{escape(value, quote=True)}"' for name, value in attributes.items() if value)


class EmbedSnippet:
    """The HTML for a Predoza game or hub on your page: the game's element and embed.js, which loads once per page.

    Use one instance per page render: ``render()`` and ``render_hub()`` print the script with the first element only.
    """

    SCRIPT_URL = SCRIPT_URL

    def __init__(
        self,
        handoff_url: Optional[str] = HANDOFF_PATH,
        login_url: Optional[str] = None,
        register_url: Optional[str] = None,
        script_url: str = SCRIPT_URL,
    ) -> None:
        self.handoff_url = handoff_url
        self.login_url = login_url
        self.register_url = register_url
        self.script_url = script_url
        self.script_printed = False

    def render(
        self,
        game: str,
        lang: Optional[str] = None,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        css_class: Optional[str] = None,
    ) -> str:
        return self._with_script(self.element(game, lang, title, theme, css_class))

    def render_hub(
        self,
        hub: str,
        lang: Optional[str] = None,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        css_class: Optional[str] = None,
    ) -> str:
        return self._with_script(self.hub_element(hub, lang, title, theme, css_class))

    def element(
        self,
        game: str,
        lang: Optional[str] = None,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        css_class: Optional[str] = None,
    ) -> str:
        return self._element("data-predoza-game", game, lang, title, theme, css_class)

    def hub_element(
        self,
        hub: str,
        lang: Optional[str] = None,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        css_class: Optional[str] = None,
    ) -> str:
        return self._element("data-predoza-hub", hub, lang, title, theme, css_class)

    def _with_script(self, html: str) -> str:
        if not self.script_printed:
            self.script_printed = True
            html += "\n" + self.script()
        return html

    @staticmethod
    def _element(
        attribute: str,
        public_id: str,
        lang: Optional[str],
        title: Optional[str],
        theme: Optional[str],
        css_class: Optional[str],
    ) -> str:
        attributes = {
            "class": css_class,
            attribute: public_id,
            "data-lang": lang,
            "data-title": title,
            "data-theme": theme,
        }
        return "<div" + _attributes(attributes) + "></div>"

    def script(self) -> str:
        attributes = {
            "src": self.script_url,
            "data-auth-url": self.handoff_url,
            "data-login-url": self.login_url,
            "data-register-url": self.register_url,
        }
        return "<script async" + _attributes(attributes) + "></script>"
