# AoW4 pack diff tools

Reports in one interactive HTML viewer:

* **Mod vs live game** – every resource your mod overrides, compared field by field with the
  live game: what the mod changes, what the game changed since the copy was made, overrides
  whose target is gone, deletions.
* **Update report** – one game build against the next: removed / re-created / moved resources,
  new content, schema changes, systemic changes and every changed field. The page also has
  the *Check a mod (.acp)* button: drop your mod on it to see which overrides the update hit.

## In the browser (no install)

The mod report also runs in the browser: <https://ckaspers.github.io/aow4_diff_tools/>.
Pick the game folder (the one with `AOW4.exe`) and your mod's folder. The page runs this same Python code in the browser (Pyodide),
reading the files where they are. Nothing is uploaded, although the browser's prompt says
"upload": that is its standard wording for giving a page a folder. No snapshot is needed: the mod
report compares the mod with the game as installed now. Update reports, and the "Not merged"
section they feed, are desktop only.

The site is `web/` plus the files its worker loads, put together by `web/build_site.py` and
published by `.github/workflows/pages.yml` on every push to `main`. To try it locally:
`python web/build_site.py`, then `python -m http.server -d _site` and open <http://localhost:8000>.

## The routine after every game update

```
python aow4diff.py after-update
```
(or double-click `after_update.bat`)

1. rebuilds `schema_db.json` if `ResourceED.exe` changed (needs a disassembler, see below),
2. writes `reports/update_<old>_to_<new>.html` from the latest snapshot to the live game,
3. writes `reports/<mod>_vs_live_<build>.html` for every mod in your Mods folder,
4. snapshots the live game into `snapshots/<build>` so the *next* update can be compared.

Steam updates the game in place, so the snapshot has to exist **before** an update arrives. Each one is ~430 MB; delete
old ones whenever you like, but keep the newest two.

| command | what it does |
|---|---|
| `python aow4diff.py mod` | mod reports only (all mods, or `--acp path\to\mod.acp`) |
| `python aow4diff.py update [--old snapshots\<build>]` | update report only |
| `python aow4diff.py snapshot [--label NAME]` | snapshot only |
| `python aow4diff.py dump "<resource name>" [--acp mod.acp]` | print how one resource decodes |
| `python extract_schema.py --exe "<game>\ResourceED.exe"` | rebuild the schema by hand |
| `python modcompare.py OTHER [--base MOD] [--out FILE] [--history DIR]` | two mods side by side, each against the live game (see below) |

Paths live in `config.json`: game folder, Mods folder, snapshots, reports, and `"site"`, the website's folder.

## Setup on Windows

* Python 3.8 or newer (python.org, tick "Add to PATH").
* For the schema step only: `pip install capstone`. Without it the reports still work, using
  the schema that is here; field names may lag behind a game update until it is rebuilt.
* Copy `config.example.json` to `config.json` and set your game and Mods folders in it (the first
  run writes one with the defaults if it is missing). `config.json` stays out of Git, as do
  `snapshots`, `reports` and `cache`: those hold or are built from Paradox's game files.

## How it works

* `.rpk` packs and the `.acp` mod file are trees of records: `[count][(field id, offset)…][bodies]`.
  The files hold only numeric field ids.
* `extract_schema.py` reads `ResourceED.exe` (the mod editor, which is not DRM-wrapped like
  `AOW4.exe`): class ids and names from its vtables, each class's save routine for field
  ids / names / kinds, its editor property list for display names ("Screen Description"), its
  constructors for the class of every embedded member, and the trigger-script registry for
  script function names. That is what turns `field 9 / 11 / 2` into
  `IncomeFlat / Entries [Gold] / Value: 10 -> 5`.
* Resources are matched by id and compared after decoding, so moving list items, re-stamped
  script node ids or a reference's display name drifting are not reported as changes
  (they are counted as cosmetic).

## Two mods compared

`modcompare.py` compares another mod with yours, each against the live game, and writes
`reports/<base>_vs_<other>_<build>.html`. A mod is its folder or its `.acp`; a Workshop download is in
`steamapps\workshop\content\1669000\<item id>`. `--base` defaults to the first mod in the Mods folder.

Only what a mod changes takes part: overrides that differ from the live game, the resources of its own
packs, and `.po` texts that aren't the game's own words. The report's sections:

- **Both change it the same way**: resources whose changes match field for field.
- **Both change it, differently**: field by field, the game's value, the base mod's and the other's, or
  *keeps the game's*. A changed text link shows the words of each mod's text.
- **Only the other mod** and **only the base mod**: what one changes where the other leaves the game's.
  A badge says when the other mod overrides it too with a copy of the game's version.
- **New resources**: each mod's own packs, paired across the mods by type and name.
- **Texts**: msgids both `.po` files set, or one of them.

An override is a whole copy of its resource, so with both mods on, one mod's copy of a shared resource
is used and the other's changes to it are lost. A change that puts back what a game update replaced is
marked with that update, from the update reports in `reports/` and any `--history` folder. Updates before
those reports can't be told from the modder's own edits. Takes a few seconds.

## Tooltip keys (mod reports)

The mod report checks every tooltip in your overrides against its text (your .po, else the game's EN.MO;
a `.po` named after a game language, such as `EN.po`, is a reference copy of the game's text and is skipped):

- **Placeholders nothing fills**: a `{placeholder}` with no typed-in value and no data store of that
  name anywhere in the game or the mod. Data stores that exist are trusted: the check does not follow
  run-time links. `{GLOBAL.…}` and `{LOC.…}` are skipped.
- **Leftover keys**: keys in the list that the text never uses. Harmless; Ok in the Localized String
  Dialog plus a save drops them.

Findings the game's own version has too are folded away under "The same in the game's own version".
Code: `tooltips.py`.

## Possibly old content (mod reports)

Signs that an override is an old copy holding content the game has since removed:

- **Links to resources that no longer exist**: ids neither the game nor the mod has (the game's own
  dead links are left out).
- **Entries only your copy has**: list entries, script actions and things added inside an action
  (such as a prediction) that the game's current version lacks. Some are your own additions; the
  rest is old game content. Re-making the override clears it.

Code: `stale.py`.

## Data for a website

For an aow4db-style website: once the patched game has made a new DUMPALL dump (with the mod loaded) and it is copied into
the site, double-click `update_site.bat`. It runs the scripts below in the order they need (some read what others wrote) and
stops at the first that fails. It is a separate step, as the dump only exists after the game has run. Then run
`python checktooltips.py` and look over the changes in the site's folder.

Each takes `--site PATH` (default: `"site"` in `config.json`), and all that read the game take `--acp mod.acp` or `--no-mod`; the
default is the mod as released, Steam's Workshop copy of the first mod in your Mods folder. What a script writes and how it
finds it is told at the top of its file. Files are in the site's `Data/GEN/` unless said.

| script | writes |
|---|---|
| `abilities.py [--check]` | `LinkedAbilities.json`: abilities the texts link that the dump leaves out; `AbilityExtras.json`: action costs, medal ranks, which passives are classes and types |
| `alltexts.py [--dry-run]` | `Data/EN/all.json` and `concept_tooltips.json`: every text, filled in (see below) |
| `spawnsets.py` | `all_spawnsets.json`: unit categories, for summon spells' spawn chances |
| `tmlicons.py` | `Style/tmlicons.css` and `Icons/TML`: the game's text icons |
| `realmtraits.py` | `RealmTraits.json` |
| `citytree.py` | `CityTreeLinks.json`: which building follows which; `StructurePredictions.json`: what the dump leaves out of structures |
| `magicmaterials.py` | `MagicMaterials.json` |
| `ancientwonders.py` | `AncientWonders.json`: wonders, their stories, options and defenders |
| `worldmap.py` | `Infestations.json`, `Landmarks.json`, `Happenings.json` |
| `spells.py` | `SpellBook.json`: spells and siege projects, with what gives each |
| `artifacts.py [--verbose]` | `Relics.json`: artifacts and where they come from |
| `tomeunits.py [--why]` | `TomeUnits.json`: the units each tome gives; `--why` prints the way to each |
| `tomes.py` | `TomeExtras.json`: casting points, kinds, cultures, Ascensions, requirements |
| `affinityattacks.py` | `AffinityAttacks.json`: the Architect units' abilities by affinity |
| `unitextras.py` | `UnitExtras.json`: figures, upkeep, medals, evolutions...; `Cultures.json` |
| `freecities.py` | `FreeCities.json`: upgrade sets and House Trades |
| `prophecies.py` | `Prophecies.json`: the Archon Prophecy's Visions |
| `factions.py` | `FactionCreation.json`, `TraitExtras.json`: what a faction is made of and what can't go together |
| `empiretree.py` | `EmpireTree.json` |
| `pantheon.py` | `PantheonTree.json` and its pictures |
| `destinytraits.py` | `DestinyTraits.json`: what gives each Mark; warns of a condition it has no words for |
| `enchantments.py` | `UnitEnchantments.json`: which units each can go on and what it does |
| `heroskills.py` | `HeroSkillSources.json`: where hero skills come from, and what the Hero Builder goes by |
| `heroitems.py [--verbose]` | `HeroItemSources.json`: where hero items come from; `--verbose` lists what it can't tell |
| `statuseffects.py` | `StatusEffects.json` |
| `inplay.py [--verbose]` | `AbilitiesInPlay.json`: abilities and statuses no player meets, and what gives the others |
| `builderlookup.py [--dry-run]` | the lookup lists behind the share links: adds at their end, moves nothing |
| `sitedate.py` | the "Updated:" date at the top of the site: today |
| `changes/update.py [--vanilla FOLDER] [--page-only]` | `HTML/Changes.html`: everything the mod changes, next to the game without it |

`changes/update.py` needs a second DUMPALL dump, made with the mod switched off: move its files into a folder
`Vanilla <date>` in the game's `JSONDump` folder, once per game update. The newest is used; one older than the game stops it.

### How `alltexts.py` fills a text

Every text of the game's EN.MO with the mod's `.po` on top, in the site's markup. Entries the site has keep their order,
new texts are appended, and texts the game dropped are kept, as pages may still look them up.

- Concept links (`{GLOBAL.GoldConcept.Hyperlink}`) are the concept's own Hyperlink text. `{GLOBAL.PROPERTIES.TAG}`, `UNITS`,
  `STRUCTURE_UPGRADES`... are the resource with that DataStoreTag; of several, the one of the library's kind with the lowest id.
- Typed-in values come from the text links that show the text; where they differ, the values most of them have.
- `{TAG>Field}` is the field of the resource with that tag: the text's own, else the nearest its resources link to, else the
  lowest. A field at its default takes it from the schema. `Resolved...` is a percentage without its sign.
- A counted word takes the form of the number before it: "1 Turn", "2 Turns", but "a 3 Turn cooldown".
- Anything unfilled stays `<eventColor>{key}</eventColor>`. To check a rule, compare with the dump's rendering of the same words.

### Checking the links

`python checktooltips.py` opens the site in Edge (Playwright) and follows every link of its texts as a tooltip would. It lists
those whose tooltip is the thing the text belongs to, says what the text says, or has its name and nearly its words: the
site's `LinksElsewhere` (`Data/Builder.js`) should have sent these elsewhere. It should find none.

## Icons from the content libraries

The game's DUMPALL exports only some icon folders. `clbicons.py` reads the rest straight from the
game's content libraries (`.clb`, the files ContentEd opens) and saves them as PNG:

    python clbicons.py find UmbralRamblings
    python clbicons.py list Gameplay_Icons_EldritchRealms CombatEnchantment
    python clbicons.py export Gameplay_Icons_EldritchRealms CombatEnchantment_UmbralRamblings umbral_ramblings.png --crop
    python clbicons.py export-all Gameplay_Icons_EldritchRealms out CombatEnchantment --crop

A library is a path or its name. An atlas that ContentEd shows (CombatEnchantments) is assembled from
its images when the game loads; the library keeps each image separately, so export the images.
`--crop` trims the transparent border, which gives the size of the hand-made icons on the website
(218x248 for a combat enchantment). Icon images are 8-bit RGBA and export as is; other textures
(block-compressed) are listed but skipped.

## Images of the game's interface

`clbicons.py` sees images that are stored one by one. The interface's (the world map HUD's buttons and frames,
panels, the DLC skins) are kept as whole atlases, and the game's UI names each image in them in
`Content/Title/UI/Resources/Atlas/*.xaml`. `hudimages.py` finds them by those names and saves them as PNG:

    python hudimages.py find EmpireButton
    python hudimages.py export Button_Gem_DEFAULT out

A HUD button is drawn in layers, each its own image of the same size: the round Empire button is
`ResearchButton_Frame` (the ring), `EmpireButton_Gem_DEFAULT` (the glass) and `EmpireButton_Icon` (the picture),
stacked in that order from the top. Each state (`_DEFAULT`, `_OVER`, `_DOWN`, ...) is a separate image.

## Known limits

* Trigger scripts are rendered from the registry as `Type[Function, args]` pseudo-code; a few
  constructs (variables, some operators) read rougher than in the editor.
* Tag-filter condition modes are labelled from the editor's strings by best guess.
* Builds are labelled by the build number `AOW4.exe` stores and the exe's date (`build 127936 (exe of 2026-12-10)`).
  The number is the last part of the version the patch notes give (1.017.005.127936); the rest is not in the exe.
  The date is when Steam wrote the exe on your machine, which can be later than the release. With no `AOW4.exe`
  (`ResourceED.exe` only) the label is the date alone, and two updates on the same day then share it.
* Byte-level changes in assets (textures, sounds, FX data) show as "undecoded".
