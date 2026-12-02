# RailRoad Empire Wiki

A standalone, read-only **RailRoad Empire wiki** built from the game client's own config:
story tasks with their dependency graph, factory recipes and slot upgrades, mines, the
warehouse, repair stations, and a level calculator. No server, no database, no accounts —
plain HTML, CSS, images and a little JavaScript (the task filter and the level calculator
run in the browser).

**This folder is the repository root, and it has everything needed to work on its own.**
All the build sources live under `src/`: the generator, the data layer, a snapshot of the
game config, and the extractor that refreshes that data from a game APK. The built site
(`site/`) is produced by `src/build.py` and published to **GitHub Pages** by a GitHub
Actions workflow on every push (so `site/` is not committed). No other repo, server,
account or secret is involved.

The whole loop is: **pull → extract from a new APK → commit → push** (the workflow
rebuilds and deploys).

## Layout

```
.                 (repository root)
  README.md
  requirements.txt              jinja2 (build) + UnityPy (extract)
  site/                         BUILT output (gitignored; the workflow publishes it)
  .github/workflows/pages.yml   builds and deploys site/ to Pages on push
  src/
    build.py                    the static-site generator
    tools/extract_gamedata.py   refresh lib/web from a game APK
    tools/make_locales.py       build the interface catalogs (lib/web/locales/)
    tools/locales_src.json      authored interface translations (edit here)
    lib/web/                    data layer + game-config snapshot (self-contained)
    lib/web/locales/            generated interface catalogs, one per language
    templates/                  Jinja templates (own base; strings wrapped in _())
    assets/                     wiki.css + the JS (task filter, level calculator)
```

## Build

```
python3 -m venv .venv            # once
.venv/bin/pip install -r requirements.txt
.venv/bin/python src/build.py    # regenerates site/
```

Preview locally:

```
python3 -m http.server -d site 8099   # then open http://localhost:8099/
```

Every page uses **relative** links, so the site works under any path — a project page
(`user.github.io/<repo>/`), a user/org page, or a custom domain.

## Publish on GitHub Pages (one time)

1. Create a **public** GitHub repo (e.g. `railroad-wiki`) and push this folder to it.
2. In **Settings → Pages**, set *Source* to **GitHub Actions**.

That's it — the `pages.yml` workflow builds `site/` and deploys it on every push to
`main`. The site goes live at `https://<you>.github.io/railroad-wiki/`.

## Updating to a new game version

The reference data lives under `src/lib/web/` (`gamedata/` JSON + `static/` sprites) and is
produced straight from the game's data-pack APK by the bundled extractor. Point it at the
new APK — it writes into `src/lib/web/` by default:

```
.venv/bin/python src/tools/extract_gamedata.py <datapack.apk>
git add -A && git commit -m "Update to <new-version>" && git push
```

The game version shown in the page footer is read from the APK's manifest automatically
(written to `src/lib/web/GAME_VERSION`); pass `--version X.Y.Z` to override it. After the
push, the GitHub Actions workflow rebuilds `site/` and redeploys — no local build needed.
The extractor (UnityPy) is the only thing that touches the APK; nothing here needs the game
client, an account or any secret.

The `<datapack.apk>` is the game's data-pack split (the one carrying the
`baltimore_configs` bundle); the extractor reads the config and sprites straight out of
it.

## Languages

The site is built in all **17 game languages**: English at the site root, each other
language under `/<code>/` (e.g. `/de/`, `/ja/`), with a language switcher in the navbar.
Game text (names, descriptions) comes from the client's own localisation table. The wiki's
own interface strings are translated through `src/lib/web/locales/<lang>.json`, generated
by `make_locales.py` from two sources: words the game already has (taken from its text
table) and the sentences the wiki adds itself (authored in `src/tools/locales_src.json`).

To change or add an interface translation, edit `src/tools/locales_src.json` and rerun:

```
.venv/bin/python src/tools/make_locales.py   # rewrites lib/web/locales/*.json
.venv/bin/python src/build.py
```

`make_locales.py` keeps a translation only if its `%(...)s` placeholders match the English
source (otherwise that string falls back to English), so a typo can't break a page.

## What is and isn't here

Included: everything that is pure game reference. Only what the game runs now is shown —
the config's switched-off production lines, second mine system and future-region repair
stations are omitted.
