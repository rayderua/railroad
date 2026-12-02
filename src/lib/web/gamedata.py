"""Game texts and catalogs extracted from the client (tools/extract_gamedata.py):
texts in the game's 17 languages (gamedata/texts/<lang>.json, the language of the request
comes from web.i18n) and catalogs (gamedata/catalog.json) of passes, season
and clan leagues, collector statuses, shard events, locomotives, regions and avatars.
Story tasks and the experience table are in web/tasks.py.

Our copy of the client can lag behind the server, so every helper falls back to a
readable id."""
import json, os, re

from web import i18n
from web.i18n import N_, _

_DIR = os.path.join(os.path.dirname(__file__), "gamedata")


def _load(name):
    try:
        with open(os.path.join(_DIR, name), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


CAT = _load("catalog.json")
_TEXTS = {}


def texts(lang):
    """All texts of one game language, loaded on first use."""
    if lang not in _TEXTS:
        _TEXTS[lang] = _load(f"texts/{lang}.json")
    return _TEXTS[lang]


EN = texts("en")

_TAG = re.compile(r"<[^>]+>")
_COLOR = re.compile(r"<color=(#[0-9A-Fa-f]{6})>")
_KEEP = {"NYC", "UP", "PRR", "FM", "USA", "SC", "GG", "EMD", "ALCO", "NASA", "FRC", "ГЭС", "США", "ГЕС"}
# short words that stay lower case inside a title (the first word is always capitalized)
_SMALL = {
    "en": "of the and to in a", "de": "der die das und von im am zum zur des dem den nach vom für auf zu mit",
    "ru": "к в во на и с со о об у по из от до для за над под",
    "uk": "до з із зі на і й в у та для за над під від по про",
    "es": "de del la el y a en los las al", "es-419": "de del la el y a en los las al",
    "fr": "de du la le les et à des en au aux vers pour sur dans", "it": "di del della dei e a il la lo in al",
    "pt": "de do da dos das e a o em no na", "pt-BR": "de do da dos das e a o em no na",
    "pl": "i w z do na we ze", "tr": "ve", "id": "di ke dan dari",
}
_SMALL = {lang: set(words.split()) for lang, words in _SMALL.items()}


def text(key, default=None):
    """Game text for a localisation key in the request's game language (English if that
    language lacks it), markup stripped, whitespace collapsed."""
    if not key:
        return default
    v = texts(i18n.game_lang()).get(key) or EN.get(key)
    if not v:
        return default
    return re.sub(r"\s+", " ", _TAG.sub("", v)).strip()


def _lower(s, lang):
    """Lower case; Turkish maps I to ı and İ to i."""
    if lang == "tr":
        s = s.replace("I", "ı").replace("İ", "i")
    return s.lower()


def _cap(word, lang):
    """Capitalize each part of a hyphenated word: САНТА-ФЕ -> Санта-Фе."""
    return "-".join(part[:1] + _lower(part[1:], lang) for part in word.split("-"))


def nice(s):
    """Game texts are ALL CAPS; make them title case: 'MASTER OF THE ROUNDHOUSE II' ->
    'Master of the Roundhouse II', 'ДОРОГА К ОЛБАНИ' -> 'Дорога к Олбани'. Every word is
    capitalized (names cannot be told apart in caps) except the language's short words."""
    if not s or s != s.upper():
        return s
    lang = i18n.game_lang()
    small = _SMALL.get(lang, set())
    out = []
    for i, w in enumerate(s.split(" ")):
        if re.fullmatch(r"[IVX]+\.?", w) or w in _KEEP or not any(ch.isalpha() for ch in w):
            out.append(w)
        elif i and _lower(w, lang) in small:
            out.append(_lower(w, lang))
        elif i and re.match(r"[LD]'.", w):  # French/Italian elision: l'Accélérateur
            out.append(w[:2].lower() + _cap(w[2:], lang))
        else:
            out.append(_cap(w, lang))
    return " ".join(out)


def humanize(ident):
    """'county_companies' -> 'County companies'."""
    if not ident:
        return ident
    s = re.sub(r"[_\s]+", " ", str(ident)).strip()
    return s[:1].upper() + s[1:]


def icon(name):
    """Static path of an event icon sprite (config names may carry a _V2 suffix)."""
    f = CAT.get("icons", {}).get(name or "")
    return f"/static/events/{f}" if f else None


def avatar(avatar_id):
    """'Locomotive_20_avatart' -> {picture, name of the locomotive}; None if unknown."""
    info = CAT.get("avatars", {}).get(avatar_id or "")
    if not info:
        return None
    loco = CAT.get("locomotives", {}).get(info.get("locomotive") or "") or {}
    return {"picture": f"/static/avatars/{info['file']}" if info.get("file") else None,
            "name": nice(text(loco.get("name_key"))) or humanize(info.get("locomotive"))}


def loco_type(type_id):
    """Locomotive rarity: 'Epic' -> {name, color}."""
    info = CAT.get("loco_types", {}).get(type_id) or {}
    return {"name": nice(text(info.get("name_key"))) or humanize(type_id), "color": info.get("color")}


def collector(status):
    """'CollectorStatus4' -> {n, name 'Amateur I', color, points}; None if unknown."""
    if not status:
        return None
    m = re.search(r"(\d+)$", status)
    n = int(m.group(1)) if m else None
    c = CAT.get("collector", {}).get(status)
    if not c:
        return {"n": n, "name": status, "color": None, "points": None}
    return {"n": n, "name": nice(text(c["name_key"], status)), "color": c.get("color"),
            "points": c.get("points")}


def region(rid):
    return nice(text(rid)) or humanize(rid)


def sort_regions(ids):
    """Regions in the game's unlock order (Baltimore, New York, Pennsylvania, Santa Fe,
    Rock Island, ...); unknown ids go last, alphabetically. The server sends them unordered."""
    regs = CAT.get("regions", {})
    return sorted(ids or [], key=lambda r: ((regs.get(r) or {}).get("order") or 999, str(r)))


def league(lid):
    """Clan league (Railway Expansion class): league_gold -> Class I ... league_wood -> Class IV.
    `n` is the icon number (static/league_icons/league_<n>.png), 1 = best."""
    lg = CAT.get("expansion_leagues", {}).get(lid or "")
    if not lg:
        return None
    m = re.search(r"(\d+)$", lg.get("icon") or "")
    raw = EN.get(lg.get("name_key") or "", "")
    col = _COLOR.search(raw)
    return {"n": int(m.group(1)) if m else lg.get("order"), "order": lg.get("order"),
            "name": nice(text(lg.get("name_key"), humanize(lid))),
            "full": nice(text(lg.get("name_full_key"))), "color": col.group(1) if col else None}


def leagues():
    return sorted((dict(league(k), id=k) for k in CAT.get("expansion_leagues", {})),
                  key=lambda x: x["order"] or 0)


SEASON_KINDS = {"battle_pass": N_("Season pass"), "EventPass": N_("Event pass"),
                "ShardEvent": N_("Event locomotive")}


def _season_league(theme):
    """Season-pass leaderboard league: county -> state -> regional -> national companies.
    The config links leagues by next/prev only on some entries, so join both directions."""
    sl = CAT.get("season_leagues", {})
    if not theme:
        return None
    if theme not in sl:
        return {"name": humanize(theme)}
    succ, pred = {}, {}
    for k, v in sl.items():
        if v.get("next"):
            succ[k], pred[v["next"]] = v["next"], k
        if v.get("prev"):
            succ[v["prev"]], pred[k] = k, v["prev"]
    cur, seen = theme, set()
    while cur in pred and cur not in seen:                        # walk to the bottom
        seen.add(cur)
        cur = pred[cur]
    chain = []
    while cur and cur not in chain:
        chain.append(cur)
        cur = succ.get(cur)
    name = text(sl[theme].get("name_key")) or humanize(theme)
    return {"name": nice(name), "pos": chain.index(theme) + 1 if theme in chain else None,
            "of": len(chain), "ladder": [humanize(c) for c in chain]}


def _pass_icon(pid):
    p = CAT.get("passes", {}).get(pid) or {}
    v = CAT.get("pass_views", {}).get(p.get("view") or pid + "_view") or {}
    return icon(v.get("icon")) or icon(v.get("icon_alt"))


def season_info(sid, stype=None, theme=None):
    """Readable description of a GetSeasons entry."""
    sid = sid or ""
    passes = CAT.get("passes", {})
    info = {"kind": _(SEASON_KINDS[stype]) if stype in SEASON_KINDS else (humanize(stype) or _("Event")),
            "title": humanize(sid), "is_season": stype == "battle_pass" or sid.startswith("season_pass_"),
            "desc": None, "icon": None, "league": None, "locomotive": None, "linked": None}
    if stype == "battle_pass" or sid.startswith("season_pass_"):
        m = re.search(r"(\d{4})", sid)
        info["title"] = _("Year %(year)s", year=m.group(1)) if m else humanize(sid)
        info["desc"] = " ".join(filter(None, [text("popup_season_pass_start_labl_desc"),
                                              text("popup_season_pass_tip_labl_tutor_desc_2_leaderboard")]))
        info["league"] = _season_league(theme)
    elif stype == "ShardEvent" or sid.startswith("shard"):
        sh = CAT.get("shards", {}).get(sid + "_legacy") or CAT.get("shards", {}).get(sid) or {}
        loco = CAT.get("locomotives", {}).get(sh.get("locomotive") or "") or {}
        name = text(sid + "_legacy") or text(loco.get("name_key"))
        if name:
            info["title"] = nice(name)
        info["desc"] = text("collection_description_shard_events")
        info["icon"] = _pass_icon(sid)
        if loco:
            info["locomotive"] = {"name": nice(text(loco.get("name_key"), name)),
                                  "desc": text(loco.get("desc_key")),
                                  "type": loco_type(loco.get("type"))["name"] if loco.get("type") else None,
                                  "region": region(loco.get("region"))}
        if sh.get("linked_event"):
            lp = passes.get(sh["linked_event"]) or {}
            info["linked"] = nice(text(lp.get("name_key"))) or humanize(sh["linked_event"])
    else:
        p = passes.get(sid) or {}
        name = text(p.get("name_key"))
        if name:
            info["title"] = nice(name)
        info["desc"] = text(p.get("desc_key"))
        info["icon"] = _pass_icon(sid)
    return info


def clan_event_info(event_id):
    """Readable description of the clan event (GetClanSeasonState)."""
    m = re.fullmatch(r"ExpansionSeason(\d+)", event_id or "")
    if not m:
        return {"title": humanize(event_id) or _("Clan event"), "number": None, "desc": None}
    desc = [text(k) for k in ("popup_expansion_help_labl_desc_1_step_1",
                              "popup_expansion_help_labl_desc_1_step_2",
                              "popup_expansion_help_labl_desc_2_step_2_new",
                              "popup_expansion_prize_fund_step_2_labl_desc_3")]
    return {"title": nice(text("popup_expansion_leaderboard_labl_expansion")) or _("Railway Expansion"),
            "number": int(m.group(1)),
            "desc": " ".join(d.rstrip(".") + "." for d in desc if d)}
