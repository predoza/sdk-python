from __future__ import annotations

from typing import Any, Optional

from django import template
from django.conf import settings
from django.shortcuts import resolve_url
from django.urls import NoReverseMatch, reverse
from django.utils import translation
from django.utils.safestring import SafeString, mark_safe

from predoza.django import conf
from predoza.embed import HANDOFF_PATH, EmbedSnippet

register = template.Library()

_PRINTED = "_predoza_script_printed"


def _url(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        return str(resolve_url(value))
    except NoReverseMatch:
        return value


def _handoff_url() -> str:
    try:
        return reverse("predoza:handoff")
    except NoReverseMatch:
        return HANDOFF_PATH


def _active_locale() -> Optional[str]:
    if not settings.USE_I18N:
        return None
    language = translation.get_language()
    return translation.to_locale(language) if language else None


def _script_printed(context: template.Context) -> bool:
    request = context.get("request")
    if request is not None:
        printed = bool(getattr(request, _PRINTED, False))
        setattr(request, _PRINTED, True)
        return printed
    printed = bool(context.render_context.get(_PRINTED, False))
    context.render_context[_PRINTED] = True
    return printed


def _embed(
    context: template.Context,
    kind: str,
    public_id: str,
    lang: Optional[str],
    title: Optional[str],
    theme: Optional[str],
    options: dict[str, Any],
) -> SafeString:
    css_class = options.pop("class", None) or options.pop("css_class", None)
    if options:
        raise template.TemplateSyntaxError(f"predoza_{kind} got unknown options: {', '.join(sorted(options))}")
    snippet = EmbedSnippet(_handoff_url(), _url(conf.login_url()), _url(conf.register_url()), conf.script_url())
    element = snippet.hub_element if kind == "hub" else snippet.element
    html = element(public_id, lang or _active_locale(), title, theme, css_class)
    if not _script_printed(context):
        html += "\n" + snippet.script()
    return mark_safe(html)


@register.simple_tag(takes_context=True)
def predoza_game(
    context: template.Context,
    game: str,
    lang: Optional[str] = None,
    title: Optional[str] = None,
    theme: Optional[str] = None,
    **options: Any,
) -> SafeString:
    return _embed(context, "game", game, lang, title, theme, options)


@register.simple_tag(takes_context=True)
def predoza_hub(
    context: template.Context,
    hub: str,
    lang: Optional[str] = None,
    title: Optional[str] = None,
    theme: Optional[str] = None,
    **options: Any,
) -> SafeString:
    return _embed(context, "hub", hub, lang, title, theme, options)
