# How dohalo.com is built

Every page is written by one small generator. Python 3 with Pillow 11.3 or newer (for AVIF pictures) is all it needs.

```bash
python3 tools/build.py            # make missing pictures, write every page
python3 tools/build.py --refresh  # the same, but read the public App Store data first
python3 tools/check.py --store    # links, pictures, titles, words, sizes, App Store links
```

Look at it with `python3 -m http.server 8798` in the main folder. Never edit an `.html` file in the main folder or in `games/` by hand, the next build writes it again.

| What | Where |
| --- | --- |
| Games, hero slides, featured games, numbers | `tools/games.json` |
| Words of the legal, support and credits pages | `tools/pages/*.html` |
| Store texts of games that are not live yet | `tools/texts/<slug>.txt` |
| Page templates | `tools/build.py` |
| Look and behaviour | `style.css`, `site.js` |
| Written by the scripts, do not edit | `tools/store.json`, `tools/colors.json`, `img/g/`, `sitemap.xml` |

## Add a game

1. Add one line to `games` in `tools/games.json`:

   ```json
   {"id": "1234567890", "slug": "my-new-game", "name": "My New Game: Big City", "subtitle": "Build and drive", "kind": "Open world", "types": ["craft", "driving"], "credits": "credits-my-new-game.html", "portrait": false, "shots": [2, 1, 4, 3], "color": "#24407a"}
   ```

   - `id` is the Apple ID of the app. The slug becomes the address `games/<slug>.html`, so never change it later.
   - `types` are the filters of the catalogue, the list is in `site.types`. `kind` is the short label on the page.
   - `shots` says which store pictures to show and in which order, counted from 1. An empty list shows the page without a gallery.
   - `portrait` is true for games that are played upright. `color` is the deep page colour, white text stands on it. Without it the script takes one from the icon.
   - `credits` is empty when the game has no credits page.
   - `lead` is optional: the number of the paragraph of the store text that should come first on the page.
2. If the game is live already, run `python3 tools/build.py --refresh`. Name, text, icon, pictures, version and age rating come from the App Store.
3. If it is not live yet, save its store text as `tools/texts/<slug>.txt` and tell the script where its pictures are in `tools/local.json` (this file stays on your computer):

   ```json
   {"my-new-game": {"icon": "~/my-game/icon.png", "shots": ["~/my-game/01.jpg", "~/my-game/02.jpg"]}}
   ```

   Then run `python3 tools/build.py`. The game stands under Coming soon, without a store link.
4. A credits page is `tools/pages/credits-<game>.html`: the first line holds title and description, the rest is the inside of the page. Copy an existing one.

## A game goes live, changes its name or gets an update

Run `python3 tools/build.py --refresh`. The game moves from Coming soon to the catalogue and to New, gets its App Store badge and its share picture is made again. The number of games on the home page counts itself.

Pictures that exist are never made again by themselves. After a new icon or new screenshots:

```bash
python3 tools/build.py --refresh --force my-new-game
```

For a game that is live now but got its pictures from `tools/local.json`, delete its entry there first, so that the pictures come from the App Store.

Mira World and Naya World have no screenshots yet. When their store pictures are ready, add them in `tools/local.json`, fill `shots` in `tools/games.json` and build.

## Home page

- `hero` in `games.json` holds the slides after the key art. A slide needs three pictures in `img/hero/`: `<slug>.avif` 1400 x 1044, `<slug>-mid.avif` 1400 x 667 and `<slug>-tall.avif` 900 x 981, cut from a screenshot without game buttons in the way.
- The key art of the first slide is `wide` (desktop), `mid` (tablet) and `tall` (phone), each as `.avif` and `.webp`. `dock.webp` is its small round picture.
- `featured` are the five big cards. `shot` picks another screenshot for the card.
- `site.countries` is the number of countries where the games can be downloaded. Correct it when that changes.

## Rules

- GitHub Pages allows about 1 GB for the whole site and the review videos take most of it. Keep pictures small, `check.py` prints the sizes.
- Every address must keep working, the games and App Review link to them: `privacy.html`, `terms.html`, `eula.html`, `support.html`, `legal.html`, all `credits` pages, `app-ads.txt` and `review/`.
- Words that must never be on the website stand in `tools/local.json` as `"_words": ["example"]`, `check.py` looks for them.
- No cookies, no trackers, no files from other servers. The fonts Unbounded and Figtree are ours to host under the Open Font License, see `fonts/`.
