"""Languages: the interface (en, ru, uk) and the game texts (17 languages of the client).

The wiki renders in English; this module is kept so the data layer is unchanged and
Russian/Ukrainian can be switched on later. Interface strings are written in English in
the code and wrapped in _() or ngettext(). locales/<lang>.json maps each English string to
its translation; plural strings map the English singular to the list of forms of the
language. A missing translation shows the English text.
"""
import contextvars
import json
import os

GAME_LANGS = {
    "en": "English", "ru": "Русский", "de": "Deutsch", "fr": "Français", "es": "Español",
    "es-419": "Español (Latinoamérica)", "it": "Italiano", "pl": "Polski", "pt": "Português",
    "pt-BR": "Português (Brasil)", "tr": "Türkçe", "id": "Bahasa Indonesia", "vi": "Tiếng Việt",
    "th": "ไทย", "ja": "日本語", "ko": "한국어", "zh": "简体中文",
}
# The wiki is built in every game language, so each one is also an interface language;
# Ukrainian is offered as an interface language with Russian game text (the game has no uk).
UI_LANGS = {**GAME_LANGS, "uk": "Українська"}
# Interface language -> game language for its texts (same code, except uk uses ru).
GAME_LANG_OF_UI = {**{c: c for c in GAME_LANGS}, "uk": "ru"}

_DIR = os.path.join(os.path.dirname(__file__), "locales")
_ui = contextvars.ContextVar("ui_lang", default="en")
_game = contextvars.ContextVar("game_lang", default=None)


def _load(lang):
    try:
        with open(os.path.join(_DIR, f"{lang}.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


CATALOGS = {lang: _load(lang) for lang in UI_LANGS if lang != "en"}


def ui_lang():
    return _ui.get()


def game_lang():
    return _game.get() or GAME_LANG_OF_UI.get(_ui.get(), "en")


def activate(ui, game=None):
    """Set the languages of the current request."""
    _ui.set(ui if ui in UI_LANGS else "en")
    _game.set(game if game in GAME_LANGS else None)


def from_request(cookies, accept_language=""):
    """(interface language, chosen game language or None) for a request."""
    ui = cookies.get("lang")
    if ui not in UI_LANGS:
        ui = "en"
        for part in (accept_language or "").split(","):
            code = part.split(";")[0].strip().lower().split("-")[0]
            if code in UI_LANGS:
                ui = code
                break
    game = cookies.get("glang")
    return ui, game if game in GAME_LANGS else None


def plural_form(lang, n):
    """Index of the plural form: English has 2 forms, Russian and Ukrainian 3."""
    n = abs(int(n or 0))
    if lang in ("ru", "uk"):
        if n % 10 == 1 and n % 100 != 11:
            return 0
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return 1
        return 2
    return 0 if n == 1 else 1


def gettext(message):
    """The translation of `message` (not formatted)."""
    found = CATALOGS.get(_ui.get(), {}).get(message)
    return found if isinstance(found, str) and found else message


def ngettext(singular, plural, n):
    lang = _ui.get()
    forms = CATALOGS.get(lang, {}).get(singular)
    if isinstance(forms, list) and forms:
        return forms[min(plural_form(lang, n), len(forms) - 1)]
    return singular if n == 1 else plural


def _(message, **values):
    """Translate and format for Python code: _("%(n)s days", n=3)."""
    text = gettext(message)
    return text % values if values else text


def n_(singular, plural, n, **values):
    return ngettext(singular, plural, n) % {"num": n, **values}


def N_(message):
    """Mark a string for translation where it is defined; _() translates it when shown."""
    return message


def install(env):
    """Give templates _(), gettext() and ngettext() (Jinja's i18n extension, new style:
    _("Level %(n)s", n=5); ngettext() gets `num` by itself)."""
    env.add_extension("jinja2.ext.i18n")
    env.install_gettext_callables(gettext, ngettext, newstyle=True)
    env.globals.update(ui_lang=ui_lang, game_lang=game_lang, UI_LANGS=UI_LANGS, GAME_LANGS=GAME_LANGS)
