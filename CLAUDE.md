# AoW4 diff tools: notes for Claude

Tools that read Age of Wonders 4 game data (`.rpk` packs) and a mod's override file (`.acp`). They write interactive HTML
reports, and the data files of the maintainer's website (the `evolved` repository, `"site"` in `config.json`; its notes are
its `EVOLVED.md`). `README.md` has the usage. This file holds what isn't obvious from the code.

Each script's docstring has its output's format and how the game links what it reads, and comments beside the code say
why a rule is as it is: read them before changing one. Until 2026-12-29 this file repeated them, with the history of each
rule and the maintainer's words: `git show 4834fbc:CLAUDE.md`.

## Users and paths

- Modders edit their mod in Paradox's **ResourceED** editor. Explain findings in editor terms (field names as ResourceED
  shows them, "unmod / mod again", "Localized String Dialog"), without code knowledge.
- Folder paths are in `config.json` (not in Git). Notes about the maintainer's own mod are in `CLAUDE.local.md`
  (git-ignored): keep mod names and personal details out of committed files.
- After every game update the maintainer runs `after_update.bat`: schema rebuild if ResourceED.exe changed, update report
  (latest snapshot vs live), mod report, new snapshot. Keep at least the two newest snapshots: the previous one is the
  only way to rebuild the last update report.
- `update_site.bat` rewrites the website's data after a new DUMPALL dump is copied into it. The order of its steps matters:
  a script reads the files of those before it.

## Rules

- **Never commit game data.** `snapshots/`, `reports/`, `cache/` are git-ignored. `schema_db.json` (field names read out of
  ResourceED.exe) is committed, as the web version serves the committed copy: commit it when `after_update.bat` rebuilt it.
- **The website shows the released mod.** Every website step reads Steam's Workshop copy (`aow4diff.live_mod`) and stops
  without it; `--acp` reads another, only to preview. The mod reports read the Mods folder's copy, the one worked on.
- **No hand-kept lists.** What the website shows comes from the game with the mod, or the dump. The maintainer's own
  overrides stay: `UNUSED_UNITS`, `UNOBTAINABLE` (citytree.py), `NOT_SPELLS` (spells.py), `SITE_LINKS` (alltexts.py). Ask
  before removing any list. EVOLVED.md's "What is still typed by hand" names the rest.
- **Go by ids, links and tags, not by names.** Editor names aren't unique, end in spaces, and are renamed; a link keeps the
  name it was made with, so its name is no proof the target exists. A name rule is the last resort: say so beside it.
- List what a player can meet in play. A story realm's content (`inplay.STORY_PACK`) and what nothing gives are left out.
- Game bugs and typos stay on the site as the game has them; tell the maintainer, who reports them.
- Standard library only (Playwright and PIL for checks). LF line endings, `*.bat` CRLF; write files with `newline=''`.
- After running a website script, revert the files whose only change is their `generated` time.

## Game versions

- A build is labelled `build 127936 (exe of 2026-12-10)` (`build_label`): the number AOW4.exe stores before `AOW4_STEAM`,
  the last part of the version in the patch notes (1.017.005.127936), and the day Steam wrote the exe on this machine.
  Snapshot folders and report names are made of it.
- Official releases are Steam news posts ("Age of Wonders 4: Manta 1.2.1 Update", with a "Game Version:" line), also at
  `https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=1669000&count=40&maxlength=0&format=json`. Open Beta
  updates are threads in `https://steamcommunity.com/app/1669000/discussions/2/`. The maintainer plays the Open Beta, so
  most snapshots are betas, and an update report can span several.
- The mod report reads every update report directly in `reports/` as its history ("Not merged"). A report across several
  builds goes in `reports/releases/`, which it doesn't read.

## File formats

- **Record**: `[count byte][(fid, off) pairs][bodies]`. High bit in count: a u32 count of (u32 fid, u32 off) pairs follows.
  A body of one `\0` byte is an empty record/list. Polymorphic object = `[u32 class id][record]`. Class scopes are nested
  records keyed by class id (fid > 0xffff). **Fields at their default value are not written at all.**
- **.rpk**: header 0xb0; top record field 13 = categories `[cid]{50: FID, 51: lib}`; lib field 21 → `{1: {i: item}}`.
  Resource head fields: 20 FName, 21 FUserName, 24 FID (lo, hi → id hex `hi8 + lo8`). Strings are u32 length + UTF-8.
- **.acp**: `CPR\0` + 12 bytes; TOP at 0x24; TOP field 38 = pack blocks (cid 0x401204) each `{1: pack name, 2: {1:
  overrides}}`; override (cid 0x401206) `{1: raw copy, 2: category, 3: '[#ID]cat\row'}`. **No base copy and no timestamp**:
  nothing says when or from which build an override was copied. An override is a whole copy of its resource.
- **Text**: game `Language/EN/EN.MO`; mod `.po` (read the .po, it is what the user edits). A `.po` named after a game
  language (`EN.po`) is a modder's own copy of the game's text: `tooltips.load_texts` skips it.
- **.clb** (content library, ContentEd; `clbicons.py`): `CRL\0`, header u32 [3] string table size, [4] records size. Strings
  start at 0x20, records follow, the data area starts at the next 16-byte boundary. A string is referenced as (u32 length,
  u32 offset from 0x20). A texture is a record with byte (fid, off) pairs: 0x14 width, 0x15 height, 0x19 depth, 0x17
  format, 0x18 flags, 0x16 data (u32 offset in the data area, u32 storage 2 = LZ4 block / 0 = raw, u32 size, u32 stored
  size). An image's own texture is nested after its name; its smaller copies follow (class id 0x410024 before each).
  Formats: 83 8-bit RGBA (all icons), 191 BC7 sRGB, 151 BC3, 131 BC1, 172 normal maps. An icon atlas is assembled at load
  time from its images; the interface's atlases (INTERFACEASSETS*, TML_ICONS...) are stored whole, BC7.
- The interface's BC7 atlases hold colour multiplied by alpha: `tmlicons.cut` divides it out. The icon libraries' RGBA
  images don't: leave those as they are.

## The schema (`extract_schema.py` → `schema_db.json`)

Read from ResourceED.exe via RTTI vtables: vt[2] save, vt[4] editor props, vt[6] cid, vt[7] parent, vt[12] name. Props give
display names, offsets, enum ids; constructors give member classes; the trigger registry gives script function names;
enum tables give enum value names. Per class: `f` {fid: [name, kind, off, default?]}, `d` {off: [display, type, enum?]},
`m` member types, `e` enums. Fields the scan cannot name show as `field_N`; `decode.FIELD_LABELS` names a few by hand
(confirmed from editor screenshots). These are read by size: `guess` takes a stored 1 for a list with one empty entry.

- A field id the class no longer declares falls through to an ancestor's field of the same id (the decoder looks a field up
  the class chain, which live data needs). So the schema keeps the fields earlier builds declared (`_gone`, carried into
  every rebuild by `decode.carry_gone`), and reports pass older schemas (`older`). Such a field is named as it was, its
  owner a `decode.Gone`, and `compare` lists it as layout, since the game can't read it.
- What a script function does is described there too: a registry entry (`trigger_registry`, 48 bytes) holds category, name,
  a description (+16) and the parameters' table (+40). Its code is a case of the type's switch, by function id.

## Editor and game semantics (confirmed by the maintainer)

- A missing field means its **default**, which is not always 0: compare against the schema default (shown as "(default)").
- **-1 is not "empty"** in general: Armor/Resistance -1 subtracts; only some fields (Mind Control duration) use it for
  infinite.
- **Tooltips** (`TELocalizedStringLink`: msgid + key/value list). A `{placeholder}` is filled from a typed-in value, else
  from a **data store**: the DataStoreTag of the resource or of resources it links to (`{TAG>Field}`). Keys should only be
  typed in when a value can't be resolved or is a manual one (`{amount}`, `{tier}`). `{GLOBAL.…}`/`{LOC.…}` always resolve.
  The Localized String Dialog rebuilds the key list from the text: **clicking Ok + save drops leftover keys**, which it
  doesn't show; they are harmless. Text inside trigger scripts is filled by the script's own Text Variables: skip it.
- **Unmod, mod again, re-apply edits** refreshes an override to the current game: the fix for stale copies.
- Removing the last entry of a list saves it as an empty list (`\0` body), not as a missing field.
- In a tag filter, Contains is the exact tag; Contains inherited is a mode of its own. Groups can hold groups: read the
  tree (`decode.FilterLines.tree`, `factions.passes`), not the printed lines.
- Damage bonuses add up and the result is rounded up, a unit's own included. The dump's damage has the unit's own.
- The same DataStoreTag can be on several resources. A `{GLOBAL.<GROUP>.<TAG>}` link is the one of the library's kind with
  the lowest id (`GROUP_KINDS`, `Texts.in_group`). Sharing a tag doesn't make one the source of the other.
- Grammar in event texts: `<<p:X>>` he/she, `<<o:X>>` his/her, `<<P:X>>` him/her, `<<r:X>>` himself, `<<C..>>` capitalised,
  `<<m:X>>` plural, `<<a:X>>` a/an, `<<G:noun,X>>` X's noun, `<<X{a/b}>>` by gender. `<<m:...>>` is a plural whatever the
  number; `alltexts.many`, `agree` make a counted word (`COUNTED`) follow the number before it.

## How the game says who gets what

- **Unlocks.** A resource asks for a property (Required Structure/Side Properties, Required Unlock Side Properties); its
  source is whatever grants that property. `spells.holders` finds the resources holding an id in the raw data (a script's
  links aren't decoded). A very small id can match by chance: check it against the decoded links, as `spells.Sources`
  does. A holder can also only require, forbid or name it: that isn't giving (`NOT_GIVING` in inplay.py and tomeunits.py).
- **Switched off**: needing a property nothing gives ("Wizard Tower - Unreachable Player Property"; mods use it too).
  `citytree.unobtainable` and `Sources.given_by_none` find these.
- A `TGridSkill` names its tome, a `TGridSkillGroup` (Group Link), and gives properties through its Sub Skills.
- Cultures, sub-cultures and forms are `TFactionPropertyGiver`s by Type; a culture's sub-cultures are its Unlock Settings'
  (`unitextras.subculture_givers`, in the game's order). A ruler type is a `THeroMainType`, its unit and loadouts in its
  `TLordTypeTemplate`.
- Units cities can draft: any one of a unit's Required Structure Properties (`citytree.units_needing`), given by structures,
  society traits, hero skills, artifacts, events. What a Town Hall or the Throne grants is every city's (`every_city`).
  The unit's tier asks for a Town Hall tier too (`TTierResource`'s Required City Tier).
- City buildings: a `TStructureUpgradeR` upgrades from whatever grants its `RequiredStructureProperties`;
  `MustHaveStructureProperties` are further conditions (mostly a Town Hall tier). A culture swaps generic buildings for its
  own (`StructureUpgradeReplacementList` in its City Settings, or its sub-culture's). `TPropertyUnlockSettings` unlocks
  buildings for a player property. City Core lists what every city can build: what no list offers isn't on the City Tree.
  Special Province Improvements aren't either (the maintainer's rule).
- Town Hall I and the Throne are not in the dump: `citytree.starting` writes them in its shape.
- Events: a quest is any resource class with an Intro event, named by that event's Text [Title]
  (`heroskills.Named.quest_of`). A happening is a `TScriptedWorldCrisisResource`; its events are its schedule's
  (`worldmap.story_events`, `spells.happening_events`). `Realm_Scripts/TSR_*` packs are the handcrafted regions, in normal
  realms, not story realms.

## Code map

Core:

- `aow4lib.py` record parsing, `Schema`. `decode.py` `Decoder` → nodes: `('o', cls, [(label, owner, node)])`, `('l', items)`,
  `('v', text[, default])`, `('r', name, id)`, `('t', tags)`, `('f', tagfilter)`, `('x', bytes)`; `render()` prints one.
- `differ.py` compares node trees (keyed list matching, defaults, cosmetic labels). `script.py` renders trigger scripts as
  pseudo-code and diffs them. `acpread.py` reads overrides.
- `aow4diff.py` commands, `Model`, `cmd_mod`, `cmd_update`, `mark_unmerged` (mod differences that undo a change an update
  report lists). The update report's Re-apply list is by id only and does not read copies.
- `tooltips.py` tooltip key checks. `stale.py` dead links + "entries only your copy has". `template.html` the viewer; the
  data is injected at `__DATA__`.
- `modcompare.py`, `compare_template.html`: two mods, each diffed against the live game.
- `web/`: the browser version of the mod report (GitHub Pages). `worker.js` runs Pyodide and calls `cmd_mod` unchanged; its
  `APP` list is what gets served (`build_site.py` reads it). Folders come through `<input webkitdirectory>`, as
  `showDirectoryPicker` is Chromium-only and refuses Program Files and %APPDATA%. They are mounted read-only: code that
  runs there must not write next to its inputs (pass `out`), and files get their dates from `File.lastModified`.

Shared by the website scripts: `citytree.Game` (game + mod packs + overrides: `node`, `raw`, `of_class`, `pack`),
`alltexts.Texts` (texts filled with values), `ancientwonders.GameIcons` (writes an icon from any library), `Effects` (an
event option's costs and rewards), `spells.holders`/`Sources`, `heroskills.Named`, `prophecies.predictions`. Some import each
other: import inside a function where they would go round.

Website scripts (each writes `Data/GEN/<file>` unless said):

- `abilities.py` → `LinkedAbilities.json` (abilities the texts link that the dump lacks), `AbilityExtras.json` (action costs,
  classes and types among passives, repaired descriptions). `--check` compares it with the dump. "Held" means the dump has
  that resource, not one of its name. Linked abilities are matched by name: by resource, about 70 the dump has under other
  slugs came in too.
- `alltexts.py` → `Data/EN/all.json`, `concept_tooltips.json`. When nothing tells which of several resources a value is from,
  the lowest shows (`nearest`), and a text marked `guessed` takes the dump's number where it has the same words. An item's
  name is its Screen Name Link (`NAME_FIELDS`). `ALLTEXTS_NO_DUMP=1` judges a rule without the dump's numbers.
- `spawnsets.py` → `all_spawnsets.json`; `build_pools` reads unit pools. A pool entry's inline tag filter counts only when it
  names one unit by the unit's own tag; the rest stay dropped (the maintainer's decision, 2026-11-16).
- `tmlicons.py` → `Style/tmlicons.css`, `Icons/TML`. A tag's image id is the atlas record's id + 2 in TML_ICONS, + 1 elsewhere.
  `bc7.py` decodes BC7, BC3 and BC1. `clbicons.py` finds and exports library images; `hudimages.py` the interface's, by
  their names in `Content/Title/UI/Resources/Atlas/*.xaml` (the id is the record's own, no shift).
- `realmtraits.py` → `RealmTraits.json`. Left out: deprecated, campaign-only, a story realm's, and a same-named copy only
  story worlds hold; `RETIRED` ("OLD" in the name) as no field tells it.
- `citytree.py` → `CityTreeLinks.json` (what follows what, by row, culture, ruler and tome), `StructurePredictions.json` (what the
  dump leaves out of structures, `unobtainable`, `improvements`, draftable units). It reads no property's or pack's name: a
  town hall is a City Tier Upgrade, a row the resource its chain yields, in the game's order. The dump's structure `id` is
  not unique: key by `resid`. A need only an improvement grants gives no parent (`improvement_gives`).
- `magicmaterials.py` → `MagicMaterials.json`, sets in the game files' order.
- `ancientwonders.py` → `AncientWonders.json`. A wonder's stories are its AdventureCategory's `TAdventureSet`s; a set's tag is
  what its Exposition event checks, and the Aftermath names the Exposition. An option's enchantments are its script's
  `AddProperty` calls; a property with no Description goes to a unit ("gains").
- `worldmap.py` → `Infestations.json`, `Landmarks.json`, `Happenings.json`. The card is the den the map generator places; other
  dens of its name are pools named by what places them (`placer`). Happenings are grouped by the game's tags
  (`happening_group`); a Region Happening and one nothing starts outside a story realm are left out. Values an event's
  script sets are filled in (`event_words`, `event_numbers`), what play decides is worded in general (`PLAY`). Pictures: the
  scene its events' Story tags name; `UNLINKED_PICTURES`, `INTRO_EVENTS`, `CHOSEN_PICTURES`, `STAND_IN_PICTURES` are the
  maintainer's picks where the game links none (a set's first texture is often a disabled default: `scene_picture`).
- `modelpic.py`: an infestation's picture rendered from its 3D model, by worldmap.py; re-rendered only when it or a file the
  den was read from is newer. The framing took several rounds with the maintainer: after a change to `frame()`, `strewn()`
  or `fallen()` look at all the dens. `--structure NAME` renders one by hand.
- `spells.py` → `SpellBook.json` (spells, siege projects, sources, spawn chances). Costs and kinds are the live game's, texts
  the dump's. A spell needing several unlock properties needs them all: `Sources.of` keeps the sources giving most, the
  rest is its `requires`. Spells sharing an id and a text are one card. `art_for` picks the icon or the unit's capture
  (`Icons/SummonIcons`, by hand: no file holds the game's drawn unit); one missing is warned of.
- `artifacts.py` → `Relics.json`. Ids are kept from the file by resid.
- `tomeunits.py` → `TomeUnits.json`, by the maintainer's rules (docstring): what a tome lets cities recruit, what its combat
  spells, siege projects and bonuses summon, what its World Map spells summon outright; not a city's towers, nor what a
  summoned unit summons; a province improvement's only for a DLC's tome, of that DLC. Wider rules were tried and dropped.
- `tomes.py` → `TomeExtras.json` (casting points, kind, culture, Ascensions, what a tome asks for).
- `affinityattacks.py` → `AffinityAttacks.json`: the Architect's abilities, which the dump writes with the default attack.
- `unitextras.py` → `UnitExtras.json`, `Cultures.json` (figures, tag, upkeep, medals, evolutions, groups, `player_race`...). Not
  settled: whether a mount's figure count or the unit's own formation wins.
- `freecities.py` → `FreeCities.json`, with the dwellings' House Trades. It reports two dead links of the game's own (Astral's
  Static Shield, Oathsworn Righteousness' Inquisitor): expected.
- `prophecies.py` → `Prophecies.json`. A line with values must be rendered from the event's, not read from all.json, which has
  one rendering of a shared text.
- `factions.py` → `FactionCreation.json`, `TraitExtras.json`. Ids are the site's own (share links, pictures), kept by `resid`
  from the file it overwrites: **never delete that file**. What can't go together is told two ways: Incompatible Race
  Traits, which is all the dump has, and the Incompatible TagFilter.
- `empiretree.py` → `EmpireTree.json`; skills match the dump by their icon's id. The dump's Advanced Seafaring and Wizard King
  are in no tree.
- `pantheon.py` → `PantheonTree.json`. Nothing in the data names a tree or its page: `DLC_PAGE` is from the game's screen.
- `destinytraits.py` → `DestinyTraits.json`. `NEEDS` words a condition by its form and warns of one it doesn't know: add its words
  there. Primal Bond's share of animals is left out, as the game divides it the wrong way round (always true).
- `enchantments.py` → `UnitEnchantments.json`: only what applies whatever the hit; the rest is left to the passive's text.
- `heroskills.py` → `HeroSkillSources.json`: sources of skills outside the trees, `left_out`, classes, rulers, trees, signature
  skills by ruler and level, `builder` (the Hero Builder's). A signature skill's text is filled only from what the skill
  reaches (`reach_only`), as the game does.
- `heroitems.py` → `HeroItemSources.json`: loot runs set → category → loot group → reward set → what holds it. No source is
  right for NPC gear, old copies and the Tier 1 mounts no shop sells (Crocodile, Sabertooth, Skeleton Horse).
- `statuseffects.py` → `StatusEffects.json`. Polarity is the game's flag even where it reads wrong. `emblem` tells a bare emblem
  from a status's badge by its colours, as nothing in the game does. `halos`: what a halo gives, where its icon is of the game's
  status effect atlas or the halo is negative; run it before `inplay.py`, which judges them too.
- `inplay.py` → `AbilitiesInPlay.json`: what no player meets, and what gives an ability no unit starts with. It follows what
  gives, not a script's raw link except to a story event the site names.
- `builderlookup.py`: appends to the share links' lookup lists; nothing already in them may move. `sitedate.py`: the site's date.
- `changes/` → `HTML/Changes.html`, everything the mod changes. `update.py` needs a dump made without the mod
  (`JSONDump/Vanilla*`, one per game update) and runs `game_extras.py` (85 s) and `build.py` (5 s). Section and row order are in
  the website's `Server/changes_order.json`. To check an update, compare `changes/cache/built.json` before and after.
- `checktooltips.py`: links whose tooltip says nothing new, on the website in Edge. Run it after `update_site.bat`; 0 expected.

## Working on it

- Check a resource with `python aow4diff.py dump "<name>" [--acp "<mod.acp>"]`; diff the two dumps.
- A website script takes 5-85 s. Run it, then read the `git diff` of its output in the website: only what you meant to change.
  Compare with `--no-mod` when a rule could depend on the mod.
- After a change to the reports, run `python aow4diff.py mod` (~30-45 s), open the report and check the browser console.
- Web version: `python web/build_site.py`, then `python -m http.server -d _site` and open http://localhost:8000 with Ctrl+F5.
  Its report should match `aow4diff.py mod` apart from "Not merged".
- `_dev/` is git-ignored scratch (test scripts, backups).

## Decided against

- Old builds via Steam depot downloads: too much disk space. History is built going forward from snapshots.
- Update reports in the web version: they would put decoded game data in a public repo. It stays a plain mod-vs-live
  comparison.
