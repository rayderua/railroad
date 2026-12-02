#!/usr/bin/env python3
"""Generate the interface translation catalogs (lib/web/locales/<lang>.json) for the wiki.

Two sources, both ultimately the game's own words:
  * GAME_KEYS: wiki interface strings that exist in the game's text table — taken from
    there, so they read exactly as the game does, in every language.
  * locales_src.json: the wiki's own strings (sentences the game doesn't have), authored
    per language next to this script.

Only entries whose %(...)s placeholders match the English source are kept; anything else
is dropped so the page falls back to English instead of breaking. es-419 inherits es and
pt-BR inherits pt for any string they don't override.

usage:  python tools/make_locales.py      (writes lib/web/locales/*.json)
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "lib", "web")
TEXTS = os.path.join(WEB, "gamedata", "texts")
LOCALES = os.path.join(WEB, "locales")

# languages the site is built in (every game language except English, the base)
LANGS = ["ru", "de", "fr", "es", "es-419", "it", "pl", "pt", "pt-BR", "tr",
         "id", "vi", "th", "ja", "ko", "zh"]
INHERIT = {"es-419": "es", "pt-BR": "pt"}  # fall back to the parent language first

# wiki interface string -> game text key (its translation is taken from the game)
GAME_KEYS = {
    "Factories": "notifications_factory_order_completed_channel",
    "Mines": "template_warehouse_booster_labl_mine",
    "Warehouse": "screen_warehouse_btn_warehouse",
    "Levels": "view_model_season_pass_offer_state_labl_levels",
    "Level": "popup_corporation_info_labl_level",
    "Capacity": "popup_upgrade_lbl_capacity",
    "Refill": "popup_upgrade_lbl_recovery",
    "Slots": "popup_upgrade_lbl_slots",
    "Produces": "window_station_factories_labl_factory_produce",
    "Deliver": "screen_missions_labl_deliver",
    "Reset": "popup_corporation_search_labl_btn_drop",
    "Event": "storage_window_labl_events_tab",
    "Other": "window_craft_event_leaderboard_labl_diagram_other",
    "Resource": "storage_window_labl_resources_tab",
}

PLACE = re.compile(r"%\([a-z_]+\)s")


def smart_title(s):
    """Game UI labels are often ALL CAPS; make them Title Case for Latin scripts, and
    leave non-Latin scripts (which have no case) as they are."""
    if s and s.upper() == s and s.lower() != s:  # all-caps Latin
        return " ".join(w[:1] + w[1:].lower() for w in s.split(" "))
    return s


def game_catalog():
    """{lang: {english: game translation}} for the GAME_KEYS strings."""
    out = {}
    for lang in LANGS:
        src = INHERIT.get(lang, lang)
        with open(os.path.join(TEXTS, f"{src}.json"), encoding="utf-8") as f:
            texts = json.load(f)
        out[lang] = {en: smart_title(texts[key]) for en, key in GAME_KEYS.items()
                     if texts.get(key)}
    return out


def main():
    with open(os.path.join(HERE, "locales_src.json"), encoding="utf-8") as f:
        src = json.load(f)  # {english: {lang: translation}}
    game = game_catalog()

    os.makedirs(LOCALES, exist_ok=True)
    kept = {}
    for lang in LANGS:
        cat = dict(game.get(lang, {}))
        parent = INHERIT.get(lang)
        for en, per in src.items():
            text = per.get(lang) or (per.get(parent) if parent else None)
            if not text:
                continue
            if sorted(PLACE.findall(text)) != sorted(PLACE.findall(en)):
                print(f"  ! {lang}: placeholder mismatch, skipping {en!r}")
                continue
            cat[en] = text
        with open(os.path.join(LOCALES, f"{lang}.json"), "w", encoding="utf-8") as f:
            json.dump(dict(sorted(cat.items())), f, ensure_ascii=False, indent=1)
        kept[lang] = len(cat)
    total = len(set(GAME_KEYS) | set(src))
    print("strings:", total, "target; kept per language:",
          ", ".join(f"{k} {v}" for k, v in kept.items()))


if __name__ == "__main__":
    sys.exit(main())
