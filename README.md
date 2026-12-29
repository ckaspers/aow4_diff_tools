# AoW4 pack diff tools

Reports in the same interactive HTML viewer as the `update_…_to_….html` / `test_mod.html` files:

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

For an aow4db-style website, once the patched game has made a new DUMPALL dump (with the mod loaded) and
it is copied into the site: double-click `update_site.bat`. It runs `abilities.py`, `alltexts.py`, `spawnsets.py`, `tmlicons.py`,
`realmtraits.py`, `citytree.py`, `magicmaterials.py`, `ancientwonders.py`, `worldmap.py`, `spells.py`, `artifacts.py`, `tomeunits.py`, `tomes.py`, `affinityattacks.py`, `unitextras.py`, `freecities.py`, `prophecies.py`, `factions.py`, `empiretree.py`, `pantheon.py`, `destinytraits.py`, `enchantments.py`, `heroskills.py`, `heroitems.py`, `statuseffects.py`, `inplay.py`, `builderlookup.py`, `sitedate.py` and `changes/update.py` in that order (see below). It is a separate step because the dump only exists after the
game has run.

Steam updates the game in place, so the snapshot has to exist **before** an update arrives.
A baseline snapshot of the current build is already in `snapshots/`. Each one is ~430 MB;
delete old ones whenever you like.

Other commands:

| command | what it does |
|---|---|
| `python aow4diff.py mod` | mod reports only (all mods, or `--acp path\to\mod.acp`) |
| `python aow4diff.py update [--old snapshots\<build>]` | update report only |
| `python aow4diff.py snapshot [--label NAME]` | snapshot only |
| `python aow4diff.py dump "<resource name>" [--acp mod.acp]` | print how one resource decodes |
| `python extract_schema.py --exe "<game>\ResourceED.exe"` | rebuild the schema by hand |
| `python modcompare.py OTHER [--base MOD] [--out FILE] [--history DIR]` | two mods side by side, each against the live game (see below) |
| `python alltexts.py --site PATH [--acp mod.acp \| --no-mod] [--dry-run]` | all of the game's texts for an aow4db-style website (see below) |
| `python spawnsets.py --site PATH [--out FILE] [--acp mod.acp \| --no-mod]` | unit categories (summon spells' spawn chances) for the same website (see below) |
| `python citytree.py --site PATH [--out FILE] [--acp mod.acp \| --no-mod]` | city tree links for the same website (see below) |
| `python magicmaterials.py --site PATH [--out FILE] [--acp mod.acp \| --no-mod]` | magic material sets, texts and income for the same website (see below) |
| `python worldmap.py --site PATH [--acp mod.acp \| --no-mod]` | Infestations, Landmarks and Cosmic and Oceanic Happenings for the same website, and their icons |
| `python spells.py --site PATH [--acp mod.acp \| --no-mod]` | Spells and siege projects for the same website (run after `worldmap.py`, whose lists it links to), with each unit enchantment's upkeep per unit, and for Pirate Bond's six captain spells the captain each conjures and the House Trade that unlocks it |
| `python artifacts.py --site PATH [--acp mod.acp \| --no-mod] [--verbose]` | The artifacts for the same website's Artifacts page (`Data/GEN/Relics.json`): each one's texts, the spells it unlocks, the units it lets cities recruit, the blessing a menhir gives, and where it comes from (a fated region and the realm trait that brings it, a dwelling's House Trade with its bond and cost, a Free Captain's quest, an Ancient Wonder's story, a happening, or a story realm when nothing else gives it); run after `realmtraits.py`, `ancientwonders.py` and `worldmap.py`, whose lists it links to; `--verbose` prints the sources |
| `python tomeunits.py --site PATH [--acp mod.acp \| --no-mod] [--why]` | The units of each tome, for the same website's tome unit pages: those the tome lets cities recruit (its special province improvement's for a DLC's tome, of that DLC only), those its combat spells, siege projects and empire bonuses summon, raise or reanimate (not a city's towers) (a random draw of 5 units or fewer), and those its World Map spells summon outright, one unit a cast (one at random of 5 or fewer, not an army); not what those units summon in turn; `--why` prints the way to each unit |
| `python tomes.py --site PATH [--acp mod.acp \| --no-mod]` | What the dump leaves out of each tome, for the same website's Tomes pages: the casting points researching it gives, whether it is a culture's tome, a Dwelling's pact or General Research (its tags), the culture and sub-culture whose tome it is, the icons of its skills that are no spell, unit, structure or siege project (Empire Bonuses: Mentorship, Dragon Infusion), the tomes of each Ascension, one of which the empire needs for its heroes to be offered it, and what a tome asks for: how many tomes come before its tier, how many of the tier an empire can have, and the affinity it needs (`Data/GEN/TomeExtras.json`) |
| `python affinityattacks.py --site PATH [--acp mod.acp \| --no-mod]` | The Architect units' attacks by affinity, and the names and texts of their abilities that have one for each, which the dump gets wrong, for the same website |
| `python unitextras.py --site PATH [--acp mod.acp \| --no-mod]` | What the dump leaves out of each unit, for the same website: how many figures (models) it has, from its formation (the dump's own count is wrong for some formations), its link tag (DataStoreTag), its upkeep as its own upkeep modifiers change it (Low and High Maintenance, Faithful...: the dump's is its tier's alone) and when summoned, the experience each medal needs (its tier's Medal Experience), the units it evolves into (the dump names only the first of those the game draws one of: the Wyvern Fledgling's four Wyverns), its unit groups (giants and demigiants, its unit types), whether it takes the faction's form, whether it is a tome unit, whether an exotic mount mounts it, whether its sub-cultures are only the Architect's starting affinities, which Military Aid gives it (the Visions of Destiny's marks), whether nothing in the game fields it (the Siege Trebuchet, the warships), and the icons of its abilities the dump has none for (the Sealbearer's seals, by the plugin that names each); also each culture's word for its sub-cultures (School, Oath...) and its sub-cultures with their names, icons and the game's order, for its culture pages, culture cards and the Faction Creator (`Data/GEN/Cultures.json`) |
| `python freecities.py --site PATH [--acp mod.acp \| --no-mod]` | The free cities' upgrade sets for the same website's Free Cities page and its units' rally icon (`Data/GEN/FreeCities.json`): all 78, culture, thematic and dwelling, each with its tier and the tiers of free city that take it, Recruitment Points, what it always has and what it can gain, as the site's units, spells, enchantments, transformations, structures and hero classes, and a dwelling's House Trades (what each bond offers: tome skills, a random skill's pool, captain spells, hero items, artifacts, units, with cost); reports an upgrade naming what the game lacks |
| `python prophecies.py --site PATH [--acp mod.acp \| --no-mod]` | The Archon Prophecy's Visions for the same website's Prophecy tab and its units' Vision icon (`Data/GEN/Prophecies.json`): each of the 12 readings (a quest a Vision's opening event starts) with its name (its intro event's title: Destiny of Nature, Paradise, Lost), what it gives as it begins (the lines its button and its quest's intro event show: the affinity, Mana, Draft or Souls per turn, a Paladin or Glade Runner), its objectives and their counts, the armies its intro event spawns (Reclamation of Promise's ruins: one of three), the lines its completion event shows, filled in with the event's own values, what those lines name (a Mark, Age of Magic) and the Military Aid it gives |
| `python factions.py --site PATH [--acp mod.acp \| --no-mod]` | What a faction is made of, for the same website's Faction Traits page and Faction Creator (`Data/GEN/FactionCreation.json`): the ruler types with their clans, bloodlines and dragons, the cultures with their sub-cultures, the forms, the hero classes and the Visions' readings, in the game's order, each with its texts, affinity and DLC; and what can't go together (a class a ruler can't have, what a culture or sub-culture rules out, and in `Data/GEN/TraitExtras.json` what each form and society trait does), with the groups of form traits and which allow only one, and the points they may cost together |
| `python empiretree.py --site PATH [--acp mod.acp \| --no-mod]` | The Empire Tree as the game lays it out, for the same website's Empire Tree page (`Data/GEN/EmpireTree.json`): its paths in the game's order round the tree (General, Materium, Chaos, Shadow, Astral, Order, Nature), each path's emblem and its skills by tier, on the side of the path the game draws each on, the skills each is mutually exclusive with, and the experience each tier needs |
| `python pantheon.py --site PATH [--acp mod.acp \| --no-mod]` | The Pantheon's trees as the game lays them out, for the same website's Pantheon Tree page (`Data/GEN/PantheonTree.json`, and the pictures missing from `Icons/PantheonTree/` and those of the screen's background from `Icons/Interface/MagicFX/`): its two pages and the DLC trees, each unlock at its place with the game's lines to the ones it opens, what it unlocks (a society trait, a ruler origin, an infusion, a mount, an Item Forge weapon, armor or trinket, an outfit, a banner, a realm), its tooltip's name and text with the values the game fills in in play, the Pantheon level a realm needs, and the dump's trait, infusion, mount or Item Forge type it is |
| `python destinytraits.py --site PATH [--acp mod.acp \| --no-mod]` | What gives each destiny trait (a race's Mark), for the same website's Destiny Traits page (`Data/GEN/DestinyTraits.json`): its race council event, what must hold for the event to come, read from its script and put in words with the script's numbers, the event's texts, what each choice gives and costs, and any other event that gives the trait. A condition it has no words for is warned of |
| `python enchantments.py --site PATH [--acp mod.acp \| --no-mod]` | Unit enchantments for the same website: which units each can go on, and what it does to them (stats, resistances, attacks, abilities, the passive it shows; what it does only on some terrains with their names, as Resonant Weapons'), so its unit cards can show an enchanted unit; with the units' and abilities' own critical hit chance, which the dump lacks |
| `python heroskills.py --site PATH [--acp mod.acp \| --no-mod]` | Where a hero skill outside the skill trees comes from, which skills no player can get, and the signature skills' own texts the dump leaves out (it shows them by their passive, which says less: Elder of Shadow's stats, a Giant King rune's Mana upkeep) and what a hero needs before one is offered (an affinity's level, another skill) and which rulers are offered it (the Grand Cascading Rune's four copies are each one Giant King's, the six Primal Dragons each one dragon's), what the Hero Builder goes by (the skill points, and each ruler's, dragon's and clan's starting skills, signature skills by level and breaths), and an ambition's reward that the dump gives only as "Unit has:" with what it gives (Demolitionist's Summon Devastator Sphere), for the same website (run after `ancientwonders.py`, whose wonders it names) |
| `python heroitems.py --site PATH [--acp mod.acp \| --no-mod] [--verbose]` | Where each hero item comes from (loot, a shop, a dwelling, a culture's action, a story, a starting loadout, a culture's default gear, a faction mount, a Pantheon blueprint), and what the Pantheon unlocks in the Item Forge (its infusions, the upgrades locked on its blueprints), for the same website (run after `ancientwonders.py`); `--verbose` lists what holds an item's loot that the tool doesn't know |
| `python statuseffects.py --site PATH [--acp mod.acp \| --no-mod]` | The status effects for the same website: whether the game counts each as negative or positive, how many times it stacks, what it counters, whether a dispel removes it, and the tags the game's texts link it by |
| `python inplay.py --site PATH [--acp mod.acp \| --no-mod] [--verbose]` | The abilities and status effects of the same website no player meets in the game though they are in its files (an old hero skill's ability, a deprecated affinity trait), and why, and what gives those no unit has from the start and the status effects that share a name; `--verbose` also lists what the others come down to (run after `spells.py`, `heroskills.py` and `statuseffects.py`) |
| `python sitedate.py [--site PATH]` | Sets the "Updated:" date at the top of the same website to today |
| `python changes/update.py [--vanilla FOLDER] [--acp mod.acp] [--page-only]` | The same website's page of everything the mod changes, next to the game without it (`HTML/Changes.html`). It needs a second DUMPALL dump, made with the mod switched off: move its files into a folder `Vanilla <date>` in the game's `JSONDump` folder, once per game update. The newest is used, and one older than the game stops it. The rest it reads from the mod as released (Steam's Workshop copy), so run it once a release is out and downloaded |
| `python builderlookup.py --site PATH [--dry-run]` | The lookup lists behind the same website's Faction Creator and Hero Builder share links (a link holds each choice as its place in them): adds at their end what the dump has that they lack, so a new trait, tome, hero skill or ambition can go in a link; nothing already there moves. Reads the site's files only |
| `python ancientwonders.py --site PATH [--out FILE] [--acp mod.acp \| --no-mod]` | Ancient Wonders for the same website: each wonder with its stories, options, combat enchantments and defenders, and the enchantments' icons (see below) |
| `python clbicons.py find PATTERN` / `list LIBRARY [PATTERN]` / `export LIBRARY NAME OUT.png [--crop]` / `export-all LIBRARY FOLDER [PATTERN]` | icons from the game's content libraries (see below) |
| `python hudimages.py find PATTERN` / `export PATTERN FOLDER` | images of the game's interface (HUD buttons, frames) by the names its UI gives them (see below) |

Paths live in `config.json` (game folder, Mods folder, snapshots, reports, and `"site"` for
`alltexts.py`, `spawnsets.py`, `citytree.py`, `magicmaterials.py` and `ancientwonders.py`).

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

## All texts for a website

`alltexts.py` writes the site's `Data/EN/all.json`: every text of the game's EN.MO with the mod's `.po`
on top, filled in with the values of the resources that show it, in the site's markup. A website that
started from upstream's copy keeps its entries and order; texts the game added are appended, and texts
it no longer has are kept, as pages may still look them up.

- Concept links (`{GLOBAL.GoldConcept.Hyperlink}`) are the concept's own Hyperlink text; the names come
  from the game's tooltip libraries (`TEDataStoreResource`, "Tooltip Global Library" and the like).
  `{GLOBAL.PROPERTIES.TAG}`, `UNITS`, `STRUCTURE_UPGRADES`... are the resource with that DataStoreTag,
  by its Screen Name. Of several with the tag, the one the game names: of the library's kind (a property for
  `PROPERTIES`, a unit for `UNITS`: `GROUP_KINDS`), the lowest id. Very Fast Movement, then, not the Athletics
  form trait that shares `VERY_FAST_MOVEMENT`. Checked 2026-12-15 against the names the dump shows: of the 29
  `PROPERTIES` tags several resources share, the lowest id gives the dump's name for 27, the kind for Lightning
  Evocation (the property, not the Lightning Evoker skill), and of Summon Animal's the dump doesn't tell.
- Plurals: the game writes `<<m:...>>` for a plural whatever the number, and one form after a typed-in
  number. A word the game ever asks the plural of (Turn, Hit Point, Unit, City...) takes the form of the
  number before it: "for 1 Turn", "every 2 Turns", "dispel 1 Negative Status Effect". Not after a tier
  ("Tier 1 Units"), nor when it describes the noun after it ("a 3 Turn cooldown", "3 Tentacle units").
  Gold, Fire Damage and the like are never counted.
- Typed-in values come from the text links that show the text; where they differ, the values most of
  them have. A text no resource shows keeps the site's wording.
- `{TAG>Field}` is the field of the resource with that tag: the text's own, else the nearest of those the
  text's resources link to (Chaos Pulse reaches its Insanity four links on). The tag can be on an object
  inside a resource, and a text link can type the path in (`{hex}` = `{CHAOS_PULSE_CIRCLE_TARGETER>AREA>Radius}`).
  Several resources can share a tag (three hold `STUNNED_EFFECT_DESCRIPTION`, one with 6 turns); when nothing
  tells which is meant the text shows the lowest, as the game does until one applies to a unit (a Single Shot attack's enhanced form uses a higher one). A field left
  at its default is not written: its default comes from the schema (`Num Turns` 1). Fields go by another name
  in the editor (`STORED_AS`: `MaxDistance` is Max Jump Distance, `Regen` Hit points regeneration), and
  `Resolved...` is a percentage without its sign, which the text writes: Multiplier 1.1 is 10, 0.75 is 25,
  Critical Chance Bonus 0.2 is 20, a resistance check's Strength 9 is 90. A key the game cut off at 64
  characters (`...>ResolvedMu`) is matched by its start. Anything unfilled stays
  `<eventColor>{key}</eventColor>`, as the site shows placeholders. To check the rules, compare with the game's
  own numbers: a text of `all.json` with the same words as a text of the DUMPALL dump should match it.

It also writes `Data/EN/concept_tooltips.json`: every concept the libraries name, with its Title,
icon, the wording of its Hyperlink and its Description, links kept (with Selectable Tooltips on, the site opens
a tooltip on top of a tooltip, as the game does). Concepts the game no longer has are kept. A link to a
property, structure, special operation... gets the resource's Screen Name and description, and its icon as
`image` (the icon resource's id), exported to `Icons/UnitIcons/<id>.png` as `abilities.py` exports an
ability's: 346 of the 424 have one (a unit's icon is drawn from its model). Of several resources sharing the
tag, the first is taken, unless its description links to the tag itself: the Curse of the Damned spell's "Target
province gains Curse of the Damned" says nothing, so its province property's text is used ("Units in this
province: ..."); Treacherous Reflection's likewise. One that links to itself stays when no other says more (Song of
the Winds).

`--dry-run` reports what would change and writes nothing. It takes about a minute.

## Tooltip links that lead nowhere new (website check)

`python checktooltips.py` serves the website (`site` in `config.json`, or `--site`), opens its Search page in Edge
(Playwright) and runs every text the site holds (the dumps, `all.json`, the concept tooltips and its `Data/GEN` files,
about 46,000) through the site's own link code, following each of the 42,000 links as its tooltip would. It lists the
links whose tooltip is the very thing the text belongs to (`self`), says what the text says (`same text`), or has its
name and nearly its words (`repeats`), with where each is seen; `--json` writes them too. The site's `LinksElsewhere`
(`Data/Builder.js`) sends such a link to another thing of its name or unlinks it, so a finding is one that rule missed.
Run it after `update_site.bat`. It takes about a minute.

## Unit categories for a website

`spawnsets.py` writes the site's `Data/GEN/all_spawnsets.json`: every `TUnitCategory` (CategoryName, its
Sets, repeats kept as they weigh the chances) with the names of each set's units. A category names a
`TUnitSet` by its SetName or a unit by its DataStoreTag. Summon spells such as Call Greater Animal show
their spawn chances from it, so they follow the mod: upstream's copy has the vanilla game's lists.
It also reads every `TUnitPool` (the units an event or a world-map spawner fields) for `ancientwonders.py`'s defenders
(`build_pools`): its units by Screen Name, and the tag filters, unit upgrades and heroes it draws on.
An entry whose own tag filter names a single unit by that unit's own tag (`Contains 'Logic.DLC11.Seamare'`, as the
game adds DLC units to base game pools) counts as that unit; other filters written in an entry are left out.

## Text icons for a website

`tmlicons.py` writes `Style/tmlicons.css` with a rule for each of the game's text icons (`[casusbelli/]`, `[unitHero/]`,
`[badRelation/]`...) the site's own stylesheets don't style (and for a few misspelt tags the texts use, such as
`bindingfragment`), and the pictures of those, and of any the site names by its path, to `Icons/TML/<tag>.png`. Each `TGCNoesisTMLIconTag` names an atlas,
`[<LIBRARY>]TXA\<n>`, and an image id in it; the atlases are BC7 textures in `TML_Icons.clb`, `Diplomacy_Icons.clb`
and `UnitypeIcons.clb`, decoded by `bc7.py` (standard library only).

## Realm traits for a website

`realmtraits.py` writes `Data/GEN/RealmTraits.json`: every realm trait the setup offers
(`TPlayerEmpireWorldTraitR`, not deprecated, not campaign-only) with its texts, category, subcategory, mutually
exclusive traits and DLC, and its icon to `Icons/RealmTraits/` when the gameplay icon libraries have an image named
after it.

## Linked abilities for a website

`abilities.py` writes `Data/GEN/LinkedAbilities.json`: the unit abilities (`TAbilityProperty`) the game's texts link
to (`{GLOBAL.PROPERTIES.<tag>}`) that the DUMPALL dump leaves out, because no unit has them from the start (Paragon of
Strife's Infernal Blaze). Each is written as `Data/EN/Abilities.json` has it (damage, accuracy, range, actions,
requisites, notes, icon), and its icon goes to `Icons/UnitIcons/`. Damage is the ability's own: the dump's includes
the unit's bonuses (Astra's Divine Sundering: Mythic +10%, Zeal +4). `--check` compares every other field with the
dump's abilities of the same name. Run it before `alltexts.py`, which then writes no concept tooltip for them.

It also writes `Data/GEN/AbilityExtras.json`: what an ability costs to use and the medal ranks, in the game's words; which
passives are a unit's class (Fighter, Tower) or type (Animal, Undead) or mark a deprecated unit; and the descriptions the
dump lost words of.

## City tree for a website

`citytree.py` writes `Data/GEN/CityTreeLinks.json` for an aow4db-style website: which city building
follows which, which culture, sub-culture or tome it belongs to, and the Town Hall tier it needs, read
from the live game with the mod on top. It holds only links (resource ids, culture keys and text ids);
the site's own `StructureUpgrades.json`, `Tomes.json` and `all.json` supply names, icons and texts.
Beside it, `StructurePredictions.json` holds what the dump leaves out of structures (Show Prediction off, Help Text)
and the units that structures (`units`, by resid), society traits (`traits`) and hero skills (`skills`) let cities draft,
the unit tiers each town hall lets its city recruit (`town_halls`), whose a city building is, a culture's or a
sub-culture's (`cultures`), and the two structures the dump leaves out, Town Hall I and the Throne, in the dump's own
shape (`starting`), for the site to add to its list.

Run it after copying a new DUMPALL dump into the site. Give the site's folder with `--site`, or set
`"site"` in `config.json`. It reads the mod as released on top of the game (Steam's Workshop copy of the first mod in your Mods folder), as every step of `update_site.bat` does; `--acp`
picks another, `--no-mod` reads the game alone.

## Magic materials for a website

`ancientwonders.py` writes `Data/GEN/AncientWonders.json` and the combat enchantment icons missing from `Icons/CombatEnchantments/`: each wonder's texts, income and rally units, and each of its
stories with the event's texts, options (costs, rewards, the enchantments they add or remove, affinity checks), defenders and aftermath. The texts use the game's variant for when your leader enters;
what only play decides is worded generally ("your Hero", "Hero Item") and marked in the site's event colour.

`magicmaterials.py` writes `Data/GEN/MagicMaterials.json`: each magic material set with its bonus and
how many materials it needs (a field the decoder hides at its default of 3, different ones unless the
set turns that off), and each material's name, global effect, lore, local income and combat
enchantment (its picture's file name in `Icons/CombatEnchantments/`: the site's, by the enchantment's name or
text id, else the game's icon, written there as `ancientwonders.py` does). Texts are the game's or the mod's own, filled in with the values of the resource that
shows them, so they follow game updates and the mod, and written as `alltexts.py` writes `all.json`'s
(concept links in the concept's own words, "1 Turn" and "2 Turns"). Run it with the same `--site`, `--acp`
and `--no-mod` as `citytree.py`.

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

`template.html` is the viewer page from the reports you were sent, with the data swapped in.
