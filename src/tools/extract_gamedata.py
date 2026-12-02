#!/usr/bin/env python3
"""Extract static game data for the RailRoad Stats web UI from the client's data-pack APK.

The client ships its whole game config as JSON TextAssets named "Config" inside the
`baltimore_configs` Addressables bundle (two variants; merged, the larger one wins).
It holds the localisation table (17 languages, all kept) and the catalogs:
passes and events, season and clan leagues, collector statuses, shard events,
locomotives, regions, player levels, resources, persons, avatars, the story tasks and the
buildings (factories with recipes and slot upgrades, mines, warehouse, repair stations).
Pictures are Sprites in the local `ui_*` bundles.

usage:  extract_gamedata.py <datapack.apk> [--version X.Y.Z] [web-dir]
        web-dir defaults to the wiki's lib/web; refresh the site's data from a new APK.
        The version shown in the page footer is read from the APK automatically;
        pass --version to override it.
writes: <web>/gamedata/texts/<lang>.json   texts by key, one file per language (with markup)
        <web>/gamedata/catalog.json   catalogs
        <web>/gamedata/tasks.json     story tasks (player progression)
        <web>/static/{events,avatars,resources,persons,factories,mines}/<sprite>.png
        <web>/GAME_VERSION            the game versionName (shown in the page footer)
needs:  UnityPy (bundles have the Unity version stripped, fallback 6000.0.71f1)
"""
import json, os, re, sys, tempfile, warnings, zipfile

import UnityPy

warnings.filterwarnings("ignore")
UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.71f1"

BUNDLES = "assets/aa/Android/"
MAX_PICTURE = 160  # px; bigger sprites are scaled down
# language names in the config -> codes used by the site (web/i18n.py GAME_LANGS)
LANGUAGES = {
    "English": "en", "Russian": "ru", "German": "de", "French": "fr", "Spanish": "es",
    "Spanish_Latin_American": "es-419", "Italian": "it", "Polish": "pl", "Portuguese": "pt",
    "Portuguese_Brazilian": "pt-BR", "Turkish": "tr", "Indonesian": "id", "Vietnamese": "vi",
    "Thai": "th", "Japanese": "ja", "Korean": "ko", "ChineseSimplified": "zh",
}


def _axml_strings(data, pool_off):
    """Decode the string pool of a binary AndroidManifest.xml chunk."""
    import struct
    count, _styles, flags, strings_start = struct.unpack_from("<IIII", data, pool_off + 8)
    utf8 = bool(flags & 0x100)
    offsets = pool_off + 28
    base = pool_off + strings_start
    out = []
    for i in range(count):
        p = base + struct.unpack_from("<I", data, offsets + i * 4)[0]
        if utf8:  # two var-lengths (chars, bytes), then UTF-8
            for _ in range(2):
                n = data[p]; p += 1
                if n & 0x80:
                    n = ((n & 0x7F) << 8) | data[p]; p += 1
            out.append(data[p:p + n].decode("utf-8", "replace"))
        else:  # one var-length (chars), then UTF-16LE
            n = struct.unpack_from("<H", data, p)[0]; p += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]; p += 2
            out.append(data[p:p + n * 2].decode("utf-16-le", "replace"))
    return out


def apk_version_name(data):
    """versionName from a binary AndroidManifest.xml, or None if it can't be read."""
    import struct
    try:
        off = struct.unpack_from("<H", data, 2)[0]  # header size of the XML chunk
        strings = None
        while off + 8 <= len(data):
            ctype, _chdr, csize = struct.unpack_from("<HHI", data, off)
            if csize <= 0:
                break
            if ctype == 0x0001:  # string pool
                strings = _axml_strings(data, off)
            elif ctype == 0x0102 and strings is not None:  # START_ELEMENT
                name = strings[struct.unpack_from("<I", data, off + 20)[0]]
                if name == "manifest":
                    a_start, a_size, a_count = struct.unpack_from("<HHH", data, off + 24)
                    a_size = a_size or 20
                    abase = off + 16 + a_start
                    for i in range(a_count):
                        a = abase + i * a_size
                        if strings[struct.unpack_from("<I", data, a + 4)[0]] == "versionName":
                            raw = struct.unpack_from("<I", data, a + 8)[0]
                            if raw != 0xFFFFFFFF:
                                return strings[raw]
                            if data[a + 15] == 0x03:  # TYPE_STRING
                                return strings[struct.unpack_from("<I", data, a + 16)[0]]
                    return None
            off += csize
    except (struct.error, IndexError, UnicodeError):
        return None
    return None


def typ(x):
    return x.get("$type", "").split(",")[0].split(".")[-1]


def base(path):
    return path.rsplit("/", 1)[-1] if path else None


def load_configs(apk):
    names = [n for n in apk.namelist() if n.startswith(BUNDLES + "baltimore_configs")]
    configs = []
    for n in names:
        env = UnityPy.load(apk.read(n))
        for o in env.objects:
            if o.type.name != "TextAsset":
                continue
            d = o.read()
            if d.m_Name != "Config":
                continue
            s = d.m_Script
            raw = s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)
            configs.append(json.loads(raw))
    if not configs:
        sys.exit("no Config TextAsset found in baltimore_configs")
    configs.sort(key=len)                 # smaller first, larger variant overrides
    return configs


def build(configs):
    texts, by_id = {code: {} for code in LANGUAGES.values()}, {}
    for cfg in configs:
        for x in cfg:
            if typ(x) == "LocaleConfigData":
                key = x["Id"][len("locale_"):]
                for language, value in (x.get("Keys") or {}).items():
                    if value is not None and language in LANGUAGES:
                        texts[LANGUAGES[language]][key] = value
            elif x.get("Id"):
                by_id[(typ(x), x["Id"])] = x

    def all_of(t):
        return [x for (tt, _), x in by_id.items() if tt == t]

    cat = {"passes": {}, "pass_views": {}, "season_leagues": {}, "expansion_leagues": {},
           "collector": {}, "shards": {}, "locomotives": {}, "regions": {}, "event_regions": {},
           "player_levels": {}, "resources": {}, "persons": {}, "loco_types": {}, "avatars": {}}
    for x in all_of("PassConfig"):
        cat["passes"][x["Id"]] = {
            "type": x.get("PassType", 0), "name_key": x.get("PassName"),
            "desc_key": x.get("PassDescription"), "view": (x.get("PassView") or {}).get("Id"),
            "region": (x.get("EventRegion") or {}).get("Id")}
    for x in all_of("PassViewConfig"):
        cat["pass_views"][x["Id"]] = {"icon": base(x.get("EventIconPathV2Hud")),
                                      "icon_alt": base(x.get("EventIconPath"))}
    for x in all_of("SeasonLeagueConfig"):
        cat["season_leagues"][x["Id"]] = {"name_key": x.get("LeagueName"),
                                          "next": x.get("NextLeagueId"),
                                          "prev": x.get("PreviousLeagueId")}
    for x in all_of("ExpansionLeagueConfig"):
        cat["expansion_leagues"][x["Id"]] = {
            "order": x.get("Order"), "icon": base(x.get("Icon")),
            "name_key": x.get("LocalizationName"), "name_full_key": x.get("LocalizationNameFull")}
    for x in all_of("CollectorStatusConfig"):
        cat["collector"][x["Id"]] = {"name_key": x.get("Name"),
                                     "color": (x.get("Color") or {}).get("HexColor"),
                                     "points": x.get("PointsToReach", 0)}
    for x in all_of("ShardsEventClientConfig"):
        cat["shards"][x["Id"]] = {"locomotive": (x.get("UnlockLocomotive") or {}).get("Id"),
                                  "linked_event": x.get("LinkedEventId"),
                                  "min_level": x.get("PlayerMinLevel")}
    for x in all_of("RegionConfig"):
        cat["regions"][x["Id"]] = {"order": x.get("OpenOrder"), "level": x.get("PlayerLevel"),
                                   "name_key": x.get("LocalizationName"),
                                   "icon": base(x.get("IconSmallPath")),
                                   "unavailable": bool(x.get("IsUnavailable") or x.get("InDevelopment"))}
    for x in all_of("EventRegionConfig"):
        cat["event_regions"][x["Id"]] = {"parent": (x.get("ParentRegion") or {}).get("Id"),
                                         "name_key": x.get("EventProgressLocalizationName"),
                                         "icon": base(x.get("EventProgressIconPath"))}
    for x in all_of("PlayerLevelConfig"):
        cat["player_levels"][str(x["Level"])] = x.get("Exp", 0)
    for x in all_of("ResourceConfig"):
        cat["resources"][x["Id"]] = {"name_key": x["Id"], "icon": base(x.get("Icon")),
                                     "level": x.get("PlayerLevel")}
    for x in all_of("PersonConfig"):
        cat["persons"][x["Id"]] = {"name_key": x.get("Name"),
                                   "icon": base(x.get("IconHud") or x.get("Icon"))}
    for x in all_of("LocomotiveTypeConfig"):
        cat["loco_types"][x["Id"]] = {"name_key": x.get("LocalizationName"),
                                      "color": (x.get("ColorString") or {}).get("HexColor")}
    for x in all_of("AvatarConfig"):
        cat["avatars"][x["Id"]] = {"locomotive": (x.get("Locomotive") or {}).get("Id"),
                                   "icon": base(x.get("Icon"))}
    for x in all_of("LocomotiveConfig"):
        cat["locomotives"][x["Id"]] = {
            "name_key": x.get("LocalizationName"), "desc_key": x.get("LocalizationDescription"),
            "type": (x.get("TypeId") or {}).get("Id"), "region": (x.get("Region") or {}).get("Id"),
            "icon": base(x.get("Icon")), "small_icon": base(x.get("SmallIcon"))}
    add_buildings(cat, by_id, all_of)
    tasks = [task_record(x) for x in all_of("ScenarioDeliveryConfig")]
    return texts, cat, tasks


def price(items):
    """[{Id, Amount}] -> {resource: amount}."""
    return {i["Id"]: i.get("Amount", 0) for i in items or [] if i.get("Id")}


def add_buildings(cat, by_id, all_of):
    """Buildings as the game runs them now. Factories: fixed recipes (the "old line")
    and slot upgrades; the newer production lines and the second mine system are in
    the config but not switched on, so they are left out."""
    levels = {x["Id"]: x for x in all_of("FactoryLevelNewConfig")}
    cat["recipes"] = {x["Id"]: {"inputs": [[i["Id"], i.get("Count", 0)] for i in x.get("Input") or []],
                                "output": [x["Output"]["Id"], x["Output"].get("Count", 0)],
                                "seconds": duration(x.get("Duration"))}
                      for x in all_of("RecipeConfig")}
    conveyors = {x["Factory"]["Id"]: [i["Id"] for i in x.get("InitialLevels") or []]
                 for x in all_of("FactoryConveyorConfig")}
    cat["factories"] = {}
    for f in all_of("FactoryConfig"):
        if not f.get("IsAvailable"):
            continue
        event = next((r.get("Value") for r in (f.get("Requirements") or {}).get("All", [])
                      if "ActiveEventRequirement" in r.get("$type", "")), None)
        starts = conveyors.get(f["Id"], [])
        recipes = [r["Id"] for start in starts if start.endswith("old_line")
                   for r in levels.get(start, {}).get("Recipes", [])]
        slots, cur = [], levels.get(next((s for s in starts if "slot_lvl" in s), ""))
        while cur:
            slots.append({"level": cur.get("LevelNumber"), "queue": cur.get("QueueSlots"),
                          "output": cur.get("OutputSlots"), "price": price(cur.get("NextLevelPrice"))})
            cur = levels.get((cur.get("NextLevel") or {}).get("Id"))
        cat["factories"][f["Id"]] = {"name_key": f["Id"], "icon": base(f.get("Icon")),
                                     "level": f.get("RequiredLevel"), "event": event,
                                     "recipes": recipes, "slots": slots}
    mine_levels = {}
    for x in all_of("MineLevels"):
        mine_levels.setdefault(x["MineId"], []).append(
            {"level": x["Level"], "capacity": x.get("Capacity"), "refill": x.get("RestoreValue"),
             "refill_secs": x.get("RestoreTime"), "player_level": x.get("LevelLimit"),
             "price": price(x.get("UpgradePrice"))})
    cat["mines"] = {}
    for m in all_of("MiningConfig"):
        if not m.get("Available"):
            continue
        cat["mines"][m["Id"]] = {
            "name_key": m.get("ManufactoryPoint"), "desc_key": m.get("ManufactoryDescriptionKey"),
            "resource": m.get("TargetResourceId"), "region": (m.get("Region") or {}).get("Id"),
            "after": (m.get("RequiredOrders") or [None])[0], "icon": base(m.get("ManufactoryIcon")),
            "levels": sorted(mine_levels.get(m["Id"], []), key=lambda lv: lv["level"])}
    storage, cur = [], next((x for x in all_of("StorageLevelConfig")
                             if not any(y.get("NextLevelId") == x["Id"] for y in all_of("StorageLevelConfig"))), None)
    while cur:
        storage.append({"capacity": cur.get("Capacity"), "player_level": cur.get("PlayerLevel"),
                        "price": price(cur.get("UpgradePrice"))})
        cur = by_id.get(("StorageLevelConfig", cur.get("NextLevelId")))
    cat["storage"] = storage
    stations = {x["Id"]: {"region": (x.get("Region") or {}).get("Id"), "open_level": x.get("OpenLevel"),
                          "slots": x.get("SlotsCountWithBuilding"), "levels": []}
                for x in all_of("RepairStationConfig")}
    for x in all_of("RepairStationLevelConfig"):
        st = stations.get((x.get("StationConfig") or {}).get("Id"))
        if st is not None:
            st["levels"].append({"level": x.get("Level"), "add_slots": x.get("AddSlotCount"),
                                 "durability": x.get("DurabilityPerSec"), "price": price(x.get("UpgradePrice"))})
    for st in stations.values():
        st["levels"].sort(key=lambda lv: lv["level"])
    cat["repair"] = stations


def duration(text):
    """'00:05:30' or '1.02:00:00' -> seconds."""
    if not text:
        return 0
    days, _, clock = text.rpartition(".")
    hours, minutes, seconds = (int(v) for v in clock.split(":"))
    return (int(days) if days else 0) * 86400 + hours * 3600 + minutes * 60 + seconds


def task_record(x):
    """One story task (ScenarioDeliveryConfig), reduced to what the site shows."""
    task = {
        "id": x["Id"], "project": x.get("GroupId"), "step": x.get("NumberInGroup"),
        "region": (x.get("Region") or {}).get("Id"), "level": x.get("RequiredLevel", 0),
        "requires": x.get("RequiredOrders") or [],
        "resource": x.get("TargetResourceId"), "amount": x.get("TargetResourceCount"),
        "seconds": duration(x.get("LeadTime")), "person": (x.get("PersonId") or {}).get("Id"),
        "rewards": {r["Id"]: r.get("Amount") for r in x.get("Rewards") or []},
    }
    if x.get("RequiredLocomotiveTypeIds"):
        task["loco_types"] = [t.get("Id") if isinstance(t, dict) else t
                              for t in x["RequiredLocomotiveTypeIds"]]
    if x.get("RequiredDurability"):
        task["durability"] = x["RequiredDurability"]
    return task


def wanted_sprites(cat):
    """{static folder: {sprite name: catalog key}} of every picture we export."""
    events = set()
    for v in cat["pass_views"].values():
        for k in ("icon", "icon_alt"):
            if v.get(k):
                events.update({v[k], re.sub(r"_V2$", "", v[k])})
    return {
        "events": {name: None for name in events},
        "avatars": {v["icon"]: k for k, v in cat["avatars"].items() if v.get("icon")},
        "resources": {v["icon"]: k for k, v in cat["resources"].items() if v.get("icon")},
        "persons": {v["icon"]: k for k, v in cat["persons"].items() if v.get("icon")},
        "factories": {v["icon"]: k for k, v in cat["factories"].items() if v.get("icon")},
        "mines": {v["icon"]: k for k, v in cat["mines"].items() if v.get("icon")},
    }


def export_sprites(apk, cat, static_dir):
    """Save every wanted sprite as PNG (one pass over all local bundles).
    Config paths sometimes carry a `_V2` suffix the sprite does not have."""
    wanted = wanted_sprites(cat)
    folders_of = {}
    for folder, names in wanted.items():
        os.makedirs(os.path.join(static_dir, folder), exist_ok=True)
        for name in names:
            for variant in (name, re.sub(r"_V2$", "", name)):
                folders_of.setdefault(variant, set()).add(folder)
    found = {}
    with tempfile.TemporaryDirectory() as tmp:
        # load all local bundles together: sprites may use textures from another bundle
        files = []
        for n in apk.namelist():
            if n.startswith(BUNDLES) and n.endswith(".bundle"):
                files.append(apk.extract(n, tmp))
        env = UnityPy.load(*files)
        for o in env.objects:
            if o.type.name != "Sprite":
                continue
            try:
                name = o.peek_name()
            except Exception:
                name = None
            if name not in folders_of or name in found:
                continue
            try:
                image = o.read().image
            except Exception as e:
                print(f"skipped sprite {name}: {e}")
                continue
            image.thumbnail((MAX_PICTURE, MAX_PICTURE))
            for folder in folders_of[name]:
                image.save(os.path.join(static_dir, folder, name + ".png"))
            found[name] = name + ".png"

    def file_for(name):
        return found.get(name) or found.get(re.sub(r"_V2$", "", name))

    cat["icons"] = {name: file_for(name) for name in wanted["events"] if file_for(name)}
    for folder in ("avatars", "resources", "persons", "factories", "mines"):
        for entry in cat[folder].values():  # several entries may share one picture
            if entry.get("icon"):
                entry["file"] = file_for(entry["icon"])
    return found


def main(apk_path, web_dir, version=None):
    apk = zipfile.ZipFile(apk_path)
    if not version:  # read versionName straight from the APK unless overridden
        try:
            version = apk_version_name(apk.read("AndroidManifest.xml"))
        except KeyError:
            version = None
    texts, cat, tasks = build(load_configs(apk))
    found = export_sprites(apk, cat, os.path.join(web_dir, "static"))
    gd = os.path.join(web_dir, "gamedata")
    os.makedirs(gd, exist_ok=True)
    os.makedirs(os.path.join(gd, "texts"), exist_ok=True)
    for code, strings in texts.items():
        with open(os.path.join(gd, "texts", f"{code}.json"), "w", encoding="utf-8") as f:
            json.dump(dict(sorted(strings.items())), f, ensure_ascii=False, indent=0)
    with open(os.path.join(gd, "catalog.json"), "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, indent=1, sort_keys=True)
    with open(os.path.join(gd, "tasks.json"), "w", encoding="utf-8") as f:
        json.dump(sorted(tasks, key=lambda t: (t["level"], t["project"] or "", t["step"] or 0)),
                  f, ensure_ascii=False, separators=(",", ":"))
    if version:
        with open(os.path.join(web_dir, "GAME_VERSION"), "w", encoding="utf-8") as f:
            f.write(version.strip() + "\n")
    print(f"texts: {len(texts['en'])} strings x {len(texts)} languages; tasks: {len(tasks)}; "
          + ", ".join(f"{k}: {len(v)}" for k, v in cat.items()) + f"; pictures: {len(found)}")
    print(f"version: {version} -> GAME_VERSION" if version
          else "note: could not read versionName; pass --version X.Y.Z to set the footer")


if __name__ == "__main__":
    # wiki's lib/web, relative to this file (src/tools/ -> src/ -> src/lib/web)
    DEFAULT_WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib", "web")
    args, version, web_dir = sys.argv[1:], None, DEFAULT_WEB
    if "--version" in args:
        i = args.index("--version")
        try:
            version = args[i + 1]
        except IndexError:
            sys.exit(__doc__)
        del args[i:i + 2]
    if not args:
        sys.exit(__doc__)
    apk = args[0]
    if len(args) > 1:
        web_dir = args[1]
    main(apk, web_dir, version)
