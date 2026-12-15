# AoW4 diff tools: notes for Claude

Tools that read Age of Wonders 4 game data (`.rpk` packs) and a mod's override file (`.acp`) and
write interactive HTML reports. Read `README.md` for usage. This file holds what is not obvious
from the code: the file formats, the editor's meaning of things, and decisions already made.

## Users and paths

- Modders edit their mod in Paradox's **ResourceED** editor. Explain findings in editor terms
  (field names as ResourceED shows them, "unmod / mod again", "Localized String Dialog").
- Folder paths are in `config.json` (not in Git). Notes about the maintainer's own mod are in
  `CLAUDE.local.md` (git-ignored): keep mod names and personal details out of committed files.
- After every game update, `after_update.bat`: schema rebuild if ResourceED.exe changed, update
  report (latest snapshot vs live), mod report, new snapshot. Keep at least the two newest
  snapshots: the previous one is the only way to rebuild the last update report.

## Game versions

- A build is labelled `build 127936 (exe of 2026-12-10)` (`build_label`): the build number AOW4.exe stores as text
  before `AOW4_STEAM` (`exe_build`), the last part of the version patch notes give (1.017.005.127936; the rest is
  not in the exe), and the exe's date, which is when Steam wrote it on this machine, not the release date. A snapshot
  folder is the label made safe (`snapshots/build_127936_exe_of_2026-12-10`), reports are named after both labels.
  Until 2026-12-10 labels were the date alone (`exe of 2026-12-10`, `mark_unmerged` could not order updates by
  build span); the maintainer's snapshots and reports were then relabelled with their builds, matched to the patch
  notes by date and content.
- What a build is: official releases are Steam news posts (Community Announcements) titled "Age of Wonders 4:
  Manta 1.2.1 Update - 10/12/2026" with a "Game Version: 1.017.005.127936" line: the game's news page on Steam, or
  the feed `https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=1669000&count=40&maxlength=0&format=json`.
  Open Beta updates are threads in the Steam Community forum's Open Beta section
  (`https://steamcommunity.com/app/1669000/discussions/2/`), titled "[Manta 1.2.1] Open Beta Update -
  V1.017.005.127888 - 04/12/2026" (the newest pinned first). The maintainer plays the Open Beta branch, so most
  snapshots are betas, and an update report can span several betas that were never snapshotted.
- The mod report reads every update report directly in `reports/` as its history ("Not merged"). A report across
  several builds (release to release: `update --old snapshots/<a> --game snapshots/<b> --out reports/releases/...`)
  goes in `reports/releases/`, which it doesn't read, or it would overlap the step reports.

## Never commit game data

`snapshots/`, `reports/`, `cache/` hold or are built from Paradox's files and are git-ignored.
`schema_db.json` is committed and published by the web version (field names read out of
ResourceED.exe, needed to run; the maintainer decided that is fine). The web version serves the
committed copy, so a rebuilt schema reaches it only once it is committed and pushed.

## Hand-kept lists

What the website shows comes from the game with the mod (these tools, or the dump), not from lists kept by hand. The
only hand-kept lists are the maintainer's overrides: `UNUSED_UNITS` (citytree.py), `NOT_SPELLS` (spells.py) and
`SITE_LINKS` (alltexts.py). Any other is to be replaced by game data; ask the maintainer before removing one.

## File formats

- **Record**: `[count byte][(fid, off) pairs][bodies]`. High bit in count: a u32 count of
  (u32 fid, u32 off) pairs follows. A body of one `\0` byte is an empty record/list.
  Polymorphic object = `[u32 class id][record]`. Class scopes are nested records keyed by class id
  (fid > 0xffff). **Fields at their default value are not written at all.**
- **.rpk**: header 0xb0; top record field 13 = categories `[cid]{50: FID, 51: lib}`; lib field 21 →
  `{1: {i: item}}`. Resource head fields: 20 FName, 21 FUserName, 24 FID (lo, hi → id hex
  `hi8 + lo8`). Strings are u32 length + UTF-8.
- **.acp**: `CPR\0` + 12 bytes; TOP at 0x24; TOP field 38 = pack blocks (cid 0x401204) each
  `{1: pack name, 2: {1: overrides}}`; override (cid 0x401206) `{1: raw copy, 2: category,
  3: '[#ID]cat\row'}`. **No base copy and no timestamp**: nothing says when or from which build an
  override was copied.
- **Text**: game `Language/EN/EN.MO`; mod `.po` (read the .po, it is what the user edits).
  A mod may hold a `.po` named after a game language (`EN.po`): a modder's own copy of the game's
  EN.MO for viewing and copying strings. The game does not load it and it goes stale after an
  update, so `tooltips.load_texts` skips any .po named after a game language folder.
- **.clb** (content library, ContentEd; `clbicons.py`): `CRL\0`, header u32 [3] string table size,
  [4] records size. Strings start at 0x20, records follow, the data area starts at the next 16-byte
  boundary. A string is referenced as (u32 length, u32 offset from 0x20). A texture is a record with
  byte (fid, off) pairs: 0x14 width, 0x15 height, 0x19 depth, 0x17 format, 0x18 flags, 0x16 data
  (u32 offset in the data area, u32 storage 2 = LZ4 block / 0 = raw, u32 size, u32 stored size).
  An image's own texture is nested after its name; its smaller copies follow as a list (class id
  0x410024 before each). Icon images are format 83, 8-bit RGBA (all 6587 in the game's Icons
  libraries); copies and other textures are block-compressed (191 is BC7 sRGB per ContentEd).
  An atlas is assembled at load time; its only data of its own is a 1-bit mask.

## The schema (`extract_schema.py` → `schema_db.json`)

Read from ResourceED.exe via RTTI vtables: vt[2] save, vt[4] editor props, vt[6] cid, vt[7] parent,
vt[12] name. Props give display names, offsets, enum ids; constructors give member classes; the
trigger registry gives script function names; enum tables give enum value names. Per class:
`f` {fid: [name, kind, off, default?]}, `d` {off: [display, type, enum?]}, `m` member types,
`e` enums. Fields the scan cannot name show as `field_N`; `decode.FIELD_LABELS` names a few by hand
(confirmed with the user from editor screenshots: TCombatDefenseBlock 1 Armor 2 Resistance;
TCombatDamageBlock 1..6 Physical, Blight, Shock, Fire, Spirit, Frost; TCombatDefenseBlockMultiplier the
same two as floats). These are read by size: `guess` takes a stored 1 for a list with one empty entry.

A field id the class no longer declares falls through to an ancestor's field of the same id (the decoder looks
a field up the class chain, which live data needs: THeroInventoryResourceData's block holds TEObject's 21 and 22).
So the Decoder knows the fields earlier builds declared and this one does not: the schema's own `_gone`
(class -> fid -> name then), which `decode.carry_gone` carries into every rebuild (`ensure_schema`,
`extract_schema.py`) from the file it replaces, so the web version has it without snapshots; and the schemas
passed as `older` (the update report: the snapshot's own; the mod report: every snapshot's). Such a field is
named as it was, its owner a `decode.Gone`, and `compare` lists it as layout (`m`) whatever it holds, since the
game cannot read it. Without this the Dec 2 update's dropped TGridSkill Voice Over (23) read as TEResource's
LockedID ("LockedID#2") and put every skill under Re-apply. `_gone` was seeded from every schema in Git and
the snapshots: seven fields, dropped on Nov 13 and Dec 2.

## Editor and game semantics (confirmed by the user)

- A missing field means its **default**, which is not always 0: compare against the schema default
  (shown as "(default)"). This bit us once.
- **-1 is not "empty"** in general: Armor/Resistance -1 subtracts; only some fields (e.g. Mind
  Control duration) use -1 for infinite.
- **Tooltips** (`TELocalizedStringLink`: msgid + key/value list). A `{placeholder}` is filled from a
  typed-in value, else from a **data store**: the DataStoreTag of the resource or of resources it
  links to (`{TAG>Field}`). Keys should only be typed in when a value can't be resolved or is a
  manual one (`{amount}`, `{tier}`). `{GLOBAL.…}`/`{LOC.…}` always resolve. The Localized String
  Dialog rebuilds the key list from the text: **clicking Ok + save drops leftover keys**, and it
  does not show leftover keys at all. Text inside trigger scripts (predictions etc.) is filled by
  the script's own Text Variables: skip it.
- Keys left over in the list are harmless (the game ships 170+ itself).
- **Unmod, mod again, re-apply edits** refreshes an override to the current game. It is the fix for
  stale copies (e.g. a Lost Tomb event copy still carried a prediction the game had removed).
- Removing the last entry of a list saves it as an empty list (`\0` body), not as a missing field.

## City buildings (`citytree.py`)

- A `TStructureUpgradeR` upgrades from whatever grants its `RequiredStructureProperties`; its
  `MustHaveStructureProperties` are further conditions (mostly a Town Hall tier). Buildings grant
  "Tier N - Gold"-style properties in `Structure Properties`, and "<building> - ID" ones in
  `Colony Properties`. Some property names end in a space: strip them.
- "Tier 1 - Town Hall" / "Town Hall Tier 1 - …" and "Throne City ID" / "Transfer With Throne ID
  Property" are granted by no building: they are the two roots (Town Hall I, the Throne).
- A property nothing grants ("Wizard Tower - Unreachable Player Property") is how a building is
  switched off; mods use it too.
- Culture swaps: each `TCityCultureSettingsR` (City Settings) has `StructureUpgradeReplacementList`
  (generic → culture building). Cultures with sub-cultures keep the swaps on the sub-culture's
  settings; Mystic keeps them on the culture's. Culture keys come from the faction property giver's
  `TelemetryName` (left out at its default: Industrious), which matches the site's icon names.
- `TPropertyUnlockSettings` unlocks buildings for a player property: tome skills, sub-cultures
  (Mystic schools, Oathsworn oaths). Primal's animal sub-cultures have no City Settings, only these.
- The dump's structure `id` is not unique (Keep, Castle and Commune share one): key by `resid`.
- What lets cities draft a unit: its `Required Structure Properties`, any one of them (`units_needing`). Structures
  grant them in Colony/Structure Properties, a society trait (`TRaceTrait`, Tidecallers) and a hero skill (Living
  Spider Nest, Rosebound Noble) in Side Properties, an artifact (`TTokenDefinition`) in Properties. What a Town Hall or
  the Throne grants is every city's: Tier 1 - Unit Production (the culture's units) and the walls' siege towers.
  Checked against all 171 such properties (raw search): the rest come from tomes, landmarks and wonders, which the site
  already lists; the Silver Seas' Oceanic happenings' outro events (Mating Season: Seamare, Nimu, Kraken...); story
  realm scripts; or nothing. Beast Trainer and Friend of Ogres (`THeroTraitProperty`) grant some but nothing gives them.
  `UNUSED_UNITS` (from the maintainer): units a structure unlocks that no player can get (the Shipyard's Ram Warship).
- Culture, sub-culture and Throne icons are not in the DUMPALL export. `TGameIconR` points into a
  texture atlas in `Content/Title/Libraries/Icons/*.clb` (KTX/BC7 entries named after the source
  .png); nothing reads those yet.

## Code map

- `aow4lib.py` record parsing, `Schema`. `decode.py` `Decoder` → nodes: `('o', cls, [(label,
  owner, node)])`, `('l', items)`, `('v', text[, default])`, `('r', name, id)`, `('t', tags)`,
  `('f', tagfilter)`, `('x', bytes)`. `render()` prints a node tree.
- `differ.py` compares node trees (keyed list matching, defaults, cosmetic labels). `script.py`
  renders trigger scripts as pseudo-code and diffs them.
- `acpread.py` reads overrides. `aow4diff.py` commands, `Model`, `cmd_mod`, `cmd_update`,
  `mark_unmerged` (labels mod differences that undo a change listed in an update report in
  `reports/`: an entry added or removed, a value changed, or a change told in +/- lines under a head, "changed" or
  "tag filter changed", that the copy holds with + and - swapped. A tag list stored empty that gains a tag is such a
  "changed" (Herald of War's and Pyremoth's Tags, Dec 10), as was Runesmiths' Incompatible TagFilter on Nov 13: both
  went unmarked until 2026-12-10). The update report's Re-apply list is by id only and does not read copies.
- `tooltips.py` tooltip key checks. `stale.py` dead links + "entries only your copy has".
- `modcompare.py` standalone: two mods, each diffed against the live game with `Model.diff_record`, then lined up
  per change (`slots`: the path, plus the head for a list item added or removed); a script section counts as the
  same only when the two copies' scripts match (a diff of copy against copy). `mark_unmerged` runs on each
  side. Viewer: `compare_template.html` (its own page, not `template.html`).
- `citytree.py` standalone: city tree links for the website (`Game` = game + mod packs +
  overrides, `build` → roots, cultures, structures; `structure_extras`, `trait_units`, `skill_units` → StructurePredictions.json).
  Imports the modules above, changes none.
- A pickup (`TPickupR`) names itself in `ScreenName`, without the space other resources have: `alltexts` reads it for a
  `GLOBAL.PICKUPS.<tag>` link ("Abandoned Egg Cluster", not the tag's "Water egg pickup guarded").
- `alltexts.py` standalone: the website's `Data/EN/all.json` and `concept_tooltips.json` from the live game with the mod (`Texts`: GLOBAL
  names from the tooltip libraries, typed values from the links that show a text, `{TAG>Field}` as the game
  shows it, the lowest of those the text's own resources link to (`Texts.nearest`), else of all, when nothing tells which of several resources is meant. A value guessed so, or by links rather than as the text's own (`tagged` at a depth, up to `NEAREST_DEPTH` 9: an enchantment spell's text reaches its Chilled check 8 links away), or the most common of differing typed-in values (`typed_differ`), marks the text `guessed`; build then takes the numbers the dump's own rendering of the same words shows (`as_rendered`: the one, else the lowest), where it has them. A typed-in or single value stays the live game's (the dump can be older than the mod). Checked 2026-11-24 with a script comparing all.json with the dump by words: 135 of 2697 texts differed, now 43, the chance texts left being other texts with the same words ("+N% Critical Hit Chance") or of another shape. Looking one link further everywhere for the lowest version was tried and dropped: 3 better, 1 worse. `ALLTEXTS_NO_DUMP=1` runs it without the dump's numbers, to judge a rule alone, as the game does until one applies to a unit). `update_site.bat` runs it, then `spawnsets.py`, `citytree.py`, `magicmaterials.py`, `ancientwonders.py`, `worldmap.py`, `spells.py`, `tomeunits.py`, `affinityattacks.py`, `unitextras.py`, `enchantments.py`, `heroskills.py`, `heroitems.py`, `statuseffects.py` and `inplay.py`.
- `checktooltips.py` standalone: a website check in Edge (Playwright, own http server on a free port). Runs every text the site's data holds through `AddTagIconsForStatusEffects` and follows each link as `HandleExtraTooltips` would (concept, ability by slug or name as `lookupStatusEffect`, unit); reports links whose tooltip is the text's own thing, its words, or its name with nearly its words (bag of words, 75%: looser than the site's `LinksElsewhere`, which keeps word order). 0 findings on 2026-11-04.
- `spawnsets.py` standalone: the website's `Data/GEN/all_spawnsets.json`, every `TUnitCategory` with its sets'
  unit names (a set is a `TUnitSet` by SetName, or a unit by its DataStoreTag), and its Sub Categories' (`category_sets`,
  every category of a name summed, sub-categories' in turn; 2026-12-14): the game draws from them all, and only Totem of the
  Wild's, Conjure Animal's and Reincarnate's categories have any (the totem's pool is its 4 animals and every land's Summon
  Wild Animal list; Reincarnate's effects narrow theirs by a tier requisite). `build_pools` (all_spawnsets_strategic.json,
  also ancientwonders.py's defenders) reads a pool entry's inline tag filter only when it names one unit by the unit's
  own tag (`unit_of_filter`: only Unit Logic Tag Book Contains, the units holding them in their Tags or their Unit Type
  Provider's, which gives the combat roles, share one name, one tag theirs alone, a tag's children counted). The game
  names DLC units in base game pools so (Logic.DLC11.Seamare), and on 2026-12-10 switched 11 more entries from Unit to
  this: 76 entries resolve, all to the unit the entry is named for. The rest stay dropped (the 2026-11-16 decision):
  role and group tags (Scout + CultureBaseUnit matched the Surveyor alone in Tags), Modularity tags, NOT and One or More.
  Tag-found units come after the ones a pool names, so an event text's enemy stays a pool's own unit.
- `tmlicons.py` standalone: the game's text icons for the website (`Icons/TML`, `Style/tmlicons.css`); `bc7.py`
  decodes their BC7 atlases. A tag's image id is the atlas record's id + 2 in TML_ICONS, + 1 elsewhere (checked
  against the images' names; the reason is not known). A record's fields 14 and 15 are the image's empty margins
  (left/top, right/bottom, each minus twice its fraction of the box): `clear_margins` clears them, and a small piece
  apart from the image lying against them, as an atlas packed by outline puts neighbours' edges in a box. Only
  `[warningPositive/]` and `[warningNegative/]` (the unit banner's arrows, INTERFACEASSETS atlas 24) have margins as
  of 2026-11-18; TML_ICONS records leave them at 0. `hudimages.py export` doesn't clear them yet.
- `abilities.py` standalone: the abilities the game's texts link to that the dump leaves out
  (`Data/GEN/LinkedAbilities.json`), in Abilities.json's format. Worked out against the dump (`--check`): AbilityType
  0-5 = repeating, single use, full, full continue, free, leave one; a Can't Miss or missing accuracy setting is Always
  Hits; Accuracy left out is 0.9; Line of Sight notes only for abilities that can miss; once per battle hides the
  cooldown; AllowZeroCooldowns shows "Cooldown: 0"; Starting Cooldown shows its turns only when they differ.
- `realmtraits.py` standalone: the website's realm traits (`Data/GEN/RealmTraits.json`). The schema names the
  trait's fields though the decoder shows numbers: field_0 Name, 1 Description, 2 Icon, 6 Category (default 4
  Misc), 12 Sub-Category; Entries = mutually exclusive. Icons by atlas and id (`atlas_names`:
  name, fields table, body found by its values; id + 1); by image name where an atlas's records aren't found.
- `clbicons.py` standalone: list, find and export images of the game's `.clb` content libraries
  (standard library only: its own LZ4 block decoder and PNG writer).
- `hudimages.py` standalone: the interface's images by the names the UI gives them
  (`Content/Title/UI/Resources/Atlas/*.xaml`: `x:Key` → `[LIBRARY]TXA\<atlas>?<id>`, all 2214 in that one form).
  Atlases read with `tmlicons.atlases`; the id is the image record's own, no shift (checked against the records'
  names). The website's menu medallions are built from these (`ResearchButton_Frame`, `*_Gem_DEFAULT`, `*_Icon`).
- `magicmaterials.py` standalone: magic material sets and materials for the website (texts filled by
  `alltexts.Texts`, as all.json's are; references are followed by id, as a renamed resource keeps its
  old name in links). A combat enchantment's `icon` is the site's picture by its name or text id, else the
  game's icon written by `ancientwonders.GameIcons`.
- `affinityattacks.py` standalone: the Architect units' attacks by affinity (`Data/GEN/AffinityAttacks.json`, ability slug -> damage and name), which the dump writes as the ability's default attack for all six versions. A version's affinity is its ability slugs' suffix (that affinity's Starting Affinity Faction Property Giver); a `TUnitDynamicPropertyGroupData` naming the affinity and requiring one of the unit's requisites holds ability plugins; a plugin replaces the default of the ability whose PluginLabel is its Label. Damage = the plugin's unit damage effects + its unconditional `TExtraDamageAbilityModifier`s + the unit's own damage modifier properties whose requisites the ability has (the dump counts those for other units). Name = the plugin's ScreenNameOverride ("Spirit Bolts"). Checked against the maintainer's sheet: Surveyor 6, Cultivator 14 (16 - 2), Architect 20 (16 + 4), Shademaker 7 + 7.
- `unitextras.py` standalone: what the dump leaves out of each unit (`Data/GEN/UnitExtras.json`, resid -> `figures`, `summoned_upkeep`, `evolves_into`, `groups`, `player_race`, `tome_unit`, `exotic_mount`, `no_subculture`, `unused`). Summoned upkeep: the Upkeep Cost (Summoned) of its Tier Resource Link (`TTierResource`; the dump's `upkeep` is the same tier's Upkeep Cost), written as the dump writes an upkeep (Gold `gold`, Mana `mana`, Imperium `influence`). The site's hand-made table had the game's Tier IV 3 and Tier V 7 Imperium; the mod makes them 5 and 10 on all its tiers (Evolve, Expendable Summon, Special too). As of 2026-11-24 every tier's is its Upkeep Cost with Mana for Gold. Figures: the Positions of the `TFormationResource` its Figure Settings' Formation Link names, 1 without one. Checked 2026-11-24 against MinionsArt's hand-corrected vanilla `figure` field: the same for all 538 units but a nameless template. What changes it in play is left out: a `TFactionMount`'s upgrade gives a `TFigureOverrideProperty` with its own formation (horse-type mounts "Special 3 B", 3; Pegasus, Griffons, Wyverns, Mammoth... 2; Chariot 1) to Cavalry Requisite units, and an exotic mount's also to Can Be Cavalry Requisite units (most culture units); a `TFormationLayoutUnitProperty` (Figure Formation Type: Small or Big, default Big) switches to the formation's Positions (Small)/(Big) (Angelize, Spider's Embrace, Supergrowth, Empowered Beasts, Ysariel's Fallen Form Small; Spawnkin Big). Which wins, a mount's override or the unit's own formation, is not settled (the scouts' 2 would be 3 with a horse). Evolves into (2026-12-14): the units of the `TUnitCategory` each Evolution Target Options entry of the unit's `TEvolveUnitProperty` names (in its Properties, or a `TUnitPropertyGroup` there: the Aspirant Knight's promotion in Horseman - Property Group), by `spawnsets.category_sets`; every evolve property has one option, and no condition narrows a category, so the game draws one of its units: the Wyvern Fledgling a Fire, Frost, Gold or Obsidian Wyvern (the maintainer: a random choice), the Morning Sprite a Spring or Summer Fairy, the Evening Sprite an Autumn or Winter Fairy. The dump's `evolve_target` is the first of these, for all 32 (warned if not). The Astral Wisp has no evolve property, though `MANA_WISP_EVOLVE` names the Astral Siphoner. Groups, exotic mount, no sub-culture (2026-12-15, the site's Demi-Giant and Tome Form pages, Form Unit badge, mount marker and Architect cards, in place of hand lists): `groups` is X of every `Logic.RequisiteLogic.UnitType.Group.X` tag in the unit's Tags, its Unit Type Provider's or a `TUnitRequisite`'s of its Requisites (the game's unit types and families are requisites: Giant - Requisite, DemiGiant - Requisite, Fey - Requisite; `spawnsets.unit_tags` reads only the first two, so it missed these). Giant (4) and DemiGiant (9: the ogres, trolls, Troll King, Karagh) are the game's "All Giants and Demigiants Units" (the Accursed Ogre is an Accursed Fiend). `player_race`: the unit's Is Player Race Unit (a `TBaseUnitR` flag the decoder shows only when true; Is Cultural Unit beside it is not culture membership: both zombies have it), the units that take the faction's form and form traits: the culture units but the Observer and Magelock Cannon, the faction's tome units, and the Trade Route (Supply Route Global Settings' caravan) and an unused Siege Trebuchet. The RacialUnit group tag is not it: the Magewright and the Decaying Zombie lack it, and the maintainer confirmed both take the form and its traits in play (2026-12-15); the figures ("Human Infantry1"...) and Gender Provider don't tell either (golems, ships have genders). `tome_unit`: a `TomeOfWonders.Units.*` tag (the game's "All Racial Tome Units" filter reads them), on the base game's tome units and most DLCs' (the Wavemaster, a Pirate Dwelling and Barony unit, too), not the thorned skeletons; the site's Tome Form page takes a player-race unit of no culture that a tome gives (TomeUnits.json) or that has one. `exotic_mount`: a `TFactionMount`'s Requisite Filter takes it (one of Required, all of Must Have, none of Forbidden); the 29 exotic mounts take Cavalry Requisite or Can Be Cavalry Requisite, not Has Flying Mount, the 27 others Cavalry alone (65 units). `no_subculture`: every sub-culture the dump writes the unit under (`sub_culture_name`, a `TFactionPropertyGiver` of Type SubCulture by its Screen Name) gives no Unit Requisites: the Architect's six starting affinities ("Architects of Order"...), which also have no Provider or Skill Groups, unlike the other 23. The unit link data (`TCultureUnitLinkData`'s Sub Culture Link) doesn't tell them apart: the culture-wide units of every culture (Feudal's Knight) are in none of a sub-culture's either. `unused` (2026-12-16, the maintainer: "If it is unused, it shouldn't be shown at all"): nothing fields the unit, no resource holds its id (`spells.holders`) and nothing but a unit names its DataStoreTag (categories name units by it; a unit's own field is its definition, and the Miniature Ship carries the Ram Warship's), or its id is in `citytree.UNUSED_UNITS`. It flags the Siege Trebuchet (figure Ballista; the Onager is Siege Catapult, figure Trebuchet, fielded by Construct Onagers' unit sets), the Siege Vehicle Ballista, both `ram_warship` entries and the Ballista Warship, besides the class base units, old Naga units and formation tests the site already hid by their DEPRECATED UNIT! passive. The site's `depCheckResID` hides them everywhere, and `inplay.py` judges them as no player meets.
- `enchantments.py` standalone: unit enchantments for the website (`Data/GEN/UnitEnchantments.json`; its docstring has the format and how the game links them). A spell with Is Unit Enchantment reaches its `TUnitUpgrade`s through targeters, effects and a `TSideUnitUpgradeProperty`; the upgrade's Requisite Filter is Required any, Forbidden none, Must Have all. A unit's requisites: its own, its tier's and its Type's (the class), and any whose `TUnitRequisite` Property Link is among its properties (Properties, Upgrades, groups' List); checked against the site's class pages, which match exactly. A `TUnitAbilityModifierProperty` applies by its Requisite Filter to the ability's Requisites; the dump's ability slug is the id, or the name lower-cased with " - " and spaces as "_", without ":" and "'", plus id suffixes (975 of 988 matched before handling those two). Only what applies whatever the hit is counted: a modifier with a target filter or a `TTargetedUnitAbilityModifier` condition set (Criticals Only: Savage Strike) is left to the passive's text, as is what a conditional or dynamic property group holds. A passive's text is filled with all its upgrade reaches as its own (`own_resources`), so its several versions are the text's own and the lowest shows, the repeating attack's, as the game's (52 of 52 with a % agree with the spell's text in the dump). A `TUnitAbilityModifierProperty`'s Ability Type Filter (Any, Repeating, Single Action) limits it to attacks of that action, besides its requisites (Frenzying Imbuement's Life Steal: Repeating 5, Single Action 10): written as `ability_type`. A modifier's line in the game's ability tooltip is its Effect Name and Effect Description, unless Display In Ability Tooltips is false, whatever its conditions; written filled in with that modifier's own values (`alltexts.Texts.link_text`), as the Single Shot and repeating versions share a text with different numbers (Dissonant: a stack, 2). `TCountingExtraDamageAbilityModifier` Counting Mode Caster Tier (Skip First) is damage per tier of the unit: only on some abilities (Ice Nova, Fire Bomb, Draconic Focus' breath, Enfeebling Howl, Web), none on every unit. In the game damage bonuses add up and the result is rounded up, a unit's own included (the maintainer's Kraken, 2026-11-24: Mythic +10% and Empowered Beasts +20% make 20 x 1.3 = 26, Force of Nature's +4 Blight 5.2, 6, Tentacle Vortex 26 x 1.3 = 33.8, 34); the dump's damage has the unit's own (22 = 20 x 1.1), so `multipliers` lists them per unit (Mythic Unit - Group's x1.1 to weapon attacks, reached only through the class group the dump lists as a passive). `TExtraDamageAbilityModifier` Adding Mode (unnamed in the schema): 1 a random channel (left out), 2 only the channels the attack has. Abilities it gives that the site lacks (Awaken, Mending Touch, Assign Bounty, Overcharge as of 2026-11-24) are reported. It replaced upstream's hand-made `EnchantmentTables.json`, vanilla numbers the site no longer read.
- `heroskills.py` standalone: where the website's hero skills outside the skill trees come from, and which no player can get (`Data/GEN/HeroSkillSources.json`). A tree skill is held by a `THeroSkillTreeR`; signature skills (offered by the hero's property) and the Affinity Hero Skill Group (offered by the empire's affinity) are held by nothing and always in. Any other skill is given by what holds its id (`spells.holders`): a `TPlayerEmpireHeroBonusTrait` (the Ascensions and Secret Spells), the Training Camp's `THeroSkillShopItem`, a `TStoryEventResource` (a quest's or adventure's reward), a ruler background's `TLoadoutLordPerk`. Held only by other `THeroSkill`s (an old tree's prerequisites: the Ritualist's Protector's Fury chain, Wizard King I-III), by an effect, a story realm's script, or nothing, it is `left_out`, as are nameless ones (Dragon Base Skills) and the game's own Invalid Hero Skills group but for what an event gives (Inspiring Presence: Cinren's Arcanum, a hero quest). 13 Pantheon Hero Skills no one gives (Demonslayer, Umbral Wake...) are the Pantheon weapons' infusions now, which the site lists as infusions. A story realm's event is one in a story realm's pack (`*StoryRealm*`, `Realm_Scripts`, the base game's `Base_<Affinity>Realm`; not the Eldritch Realms DLC's `*_EldritchRealms` packs) or named for one (`Named.story_realm`); an exploration site's event names the site as the files do (Broken Tower, Enchanted Cave), so `Named.wonder` finds the wonder by its stories' titles in AncientWonders.json (Fractured Tower or Lost Wizard Tower). Its `texts` (2026-12-15) are the signature skills' own Screen Descriptions where the dump gives none and shows the skill by its passive, which says less (Elder of Shadow's +20 Hit Points, +1 Defense, +1 Resistance; a Giant King rune's Mana upkeep): `text_of` with the skill as the context, as the runes' two slots share a text and differ in upkeep (10, 20). The game shows that text when a signature skill is offered (the maintainer checked the Dragon Lord's and Giant King's), wrong links included: Paragon of Materium's is the Materium Dedication's. They are filled `reach_only` (`Texts.stored`): a value only from a resource the skill's own reach, else none, as the game fills it: Paragon of Materium's "+ Defense" (the Dedication's property, which the skill doesn't link; the maintainer's screenshot 2026-12-15); it changes no other signature text. Its `unlocked_by` (2026-12-15): each signature skill's Unlock Requirements, its `TUnlockSettings` entries, as the game's tooltip ends "Unlocked by:". An Affinity entry is "<Required Value> " and the affinity definition's own Hyperlink text ("8 [matter/] Materium Affinity": the Initiate, Adept, Master and Paragon skills ask 1, 3, 6, 8); a Base Hero Skill entry is the skill's resid (Cosmic Caster's Madcaster, which the dump's required_skills also has); another entry type is printed, none yet.
- `heroitems.py` standalone: where each of the website's hero items comes from (`Data/GEN/HeroItemSources.json`, `--verbose` for what holds loot it doesn't know). Loot: a `TEquipmentSet` lists items and sub-sets by name (all sets of one SetName are one: Main Equipment Set is five), a `TEquipmentCategory` lists set names, a `TLootGroup` links categories, a `TRewardSet` links loot groups, and a structure, pickup, dwelling (`TCityR`), exploration site, adventure set or society trait holds the reward set; a story event names a category or set in its script (length-prefixed string). The SMALL_/MEDIUM_/LARGE_/ANY_ categories are the general rewards, Loot whatever gives them; the others are their giver's (`Shop_*` structures: Beast Wrangler, Training Camp, Mystical Seer; Crystal Dwelling's Eternal items; the Industrious' Prospect Province). Held by the item itself: a `TLoadoutLordPerk` that a `TLordTypeTemplate`, `THeroMainType` or a culture's `TPropertyUnlockSettings` offers (Starting Loadout; a `TPlayerEmpireItem`'s is a Pantheon unlock; one only premade rulers, the Free Captain's captains and pirates or a Lost Souls hero have is no source), a culture's `TFactionPropertyGiver` Default Equipment, a `THeroMainType`'s DefaultEquipmentLinkList, a `TFactionMount`'s Mount Hero Item Link (by a form, a form trait or the Pantheon), a `THeroEquipmentShopItem`, a dwelling's `THouseTradeHeroEquipmentOptionR`, a story event, a world crisis. Not: a unit holding its mount's item, an Item Forge type, the AI's race settings, the T1 Unobtainable Items set (whose category nothing uses), the Faction Raid weapons (`TFactionRaidGlobalSettings`, unknown in play). A small id is checked against the holder's decoded links, as `spells.Sources` does (Cestus, Sand Scorpion Mount). 36 dump items nothing gives: NPC-only gear, class defaults, old copies. The Item Forge (`forge`, 2026-12-07): a Pantheon hero origin (`TPlayerEmpireItem`) names its Item Forge Template (`TLordPlayerHeroItemForgeTemplateR`), a blueprint the forge offers with its type and Locked Upgrades (the game's Blueprints list has the 23 under Pantheon, the maintainer checked); the blueprint's item is the origin's loadout item of the same name (the Tyrant Knight's loadout has a Feudal Longsword too). Of the upgrades with "Is Unlockable by default" off: a `TPlayerEmpireItem` whose Equipment Base Upgrade is one makes it a Pantheon infusion; else one locked on a Pantheon blueprint comes only on that item; else nothing offers it. "Script - Unlock Pantheon Templates" names only the 13 templates older than Giant Kings: not what unlocks them. DataStoreTag doesn't tell the kinds apart (some PANTHEON_..., most not), nor does a Pantheon item's Equipment Base Upgrade alone: it also names item types (Ring of Vampirism, Garlic), which the dump's upgrades don't hold.
- `statuseffects.py` standalone: the website's status effects (`Data/GEN/StatusEffects.json`: the dump's list, `Data/EN/StatusEffects.json`, each with `kinds` Negative/Positive, `stacks`, `counters`, `dispellable`). Read from the property's status effect descriptions (`TMagicStatusEffectDescription`, by Property Link; several per property, one per duration): AI Is Positive (default true; the dispels' Positive Filter "Negative Only"/"Positive Only" reads it), Allow Stacking and Max Stacks, Opposing Status Effect Descriptions ("counters"), and Type Link List, whose "Status Effect - Dispelable" is what the general dispels and cleanses remove (the other dispels name a type of their own: Fervor, Gorged...). A property described both ways is both (Refuged, Gilded). The mind control statuses (Dominated, Possessed, Final Ultimatum) have no description: negative. The flag sits at its default on a few that read as negative (Yearning for the Song, the story events' Decreased Defense): the game's word is kept.
- `inplay.py` standalone: which of the website's abilities and status effects no player meets (`Data/GEN/AbilitiesInPlay.json`, `left_out` with why). Only what nothing of the dump in play holds is traced: LinkedAbilities' abilities and the status effects. Up what holds the id (`spells.holders`), with three ways the game gives without holding an id: a status effect's descriptions (Property Link), a `TUnitDynamicPropertyGroupData`'s Dynamic Group Link (the data names its group and gives its Properties to what has it), and a `TAbilityPluginProperty` whose ScreenNameOverride is an ability's Screen Name (it turns another ability into that one: Puppeteer's Domination). A part nothing holds (an ability, effect, property, targeter, modifier, hero skill) is given if a thing the site judges in play names its whole DataStoreTag (the Forbidden Tome signature skills' abilities). References under filter, immunity, requisite, opposing and tooltip fields, and FX resources, don't give. Judged by the site's own lists (units not deprecated, HeroSkillSources, SpellBook, items with a tier or an Item Forge base, infusions, tomes, structures); dead ends: those lists' outs, story realm packs (`StoryRealm`, `Base_<Affinity>Realm`; `Realm_Scripts/TSR_*` are the handcrafted regions, in normal realms), names with DISABLED/Invalid/DEPRECATED/Test/Cheat Script. "Dummy" is no dead end (a Dummy Property is a marker the game gives). Any other top (event, happening, map site, trigger) is a way in. Note: `spells.STORY` and `heroskills` match `Realm_Scripts` as a story realm, which takes in the TSR packs too; no spell or skill is left out for it as of 2026-11-18.
- `tomeunits.py` standalone: the units of each tome for the website's 17 tome unit pages (`Data/GEN/TomeUnits.json`, tome id -> unit ids by tier; the site's `TomeUnitsOf` picks a page's tomes, a DLC's or the base game's of one affinity; a DLC's unit goes on its DLC's page only, whichever tome gives it; a unit two tomes give is listed once, under the page's own tome, else the lower tier; the order of the cards is the page's, an order hint each page passes `TomeUnitsOf`, as the game has none). Replaced the pages' hand-kept lists on 2026-12-14, by the maintainer's rules ("units that can be summoned, drafted, or are summoned during combat"): a tome's units are those it lets cities recruit, those its combat spells, siege projects and empire bonuses (reanimation) summon, raise or reanimate, a random draw counting when it draws from 5 units or fewer all told (`MAX_RANDOM`: Explosive Manifestation's 2), and those its World Map spells summon outright (`segment(direct=True)`: only `DIRECT` classes, a strategic targeter and a summon or summon-recruit effect; one unit a cast, each time a `DIRECT_SUMMON` effect is named counting as one: a unit, a recruit offering a category's all, or one at random of `MAX_RANDOM` or fewer, Summon Flame Incarnate's Fire Dragon or Herald of War, which the maintainer kept on 2026-12-14; Awaken the Forest and Raise Undead Army name their summon 6 times, an army, Summon Elemental one per land, Demonic Summoning a T3 and a T4: none of theirs, nor Celestial Guardians' or Fortress of Vines', whose units come in combat through a status or bonus; their spell cards list them, `spells.py`'s spawns or the text). Nothing a unit summons in turn (the walk stops at a unit: Totem of the Wild's animals, Summon Balor's Inferno Puppies, the Titan's light spirits); a start that is a unit gives itself only. Starts: the tome's sub-skills (`TGridSkill` Group Link -> Sub Skills) and the holders of their properties, and the holders of the tome's own Initial Side Properties, those no other `TGridSkillGroup` holds (its SPI's "Structure ID": the structure, its `TPropertyUnlockSettings`, its `THouseUpgrade`); a holder that names the property only to forbid it, or a story realm's or the AI's (`STORY`: Thrones of Blood's Emperor starts with Necrotic Spires), is no start. Units naming a tome's property name it in Required Structure Properties or Required Side Property Link (Floral Stinger: Fertility). From a start the walk goes through effect, targeter, property, ability, spell, siege, recruit, summon and upgrade classes (`WALKED`) up to 12 links, not through filters, requisites, looks, counters or `ReplacesUpgradeLink` (`NOT_GIVING`: Healing Spires replace the Ballista Tower) nor an evolution (`TEvolveUnitProperty`); a `TStructureUpgradeR` on the way gives the units its granted properties unlock (`citytree.units_needing`, less `every_city`). A draw is counted per start (`segment`): random if a category of more than one unit is summoned from, a recruit offers fewer than its category has, or a randomizer effect is above it; then all its categories' units are the draw. A transform under a resistance check is a curse, not a unit (Devolve's piglet). A category's units are those of its sets and its Sub Categories' (`spawnsets.category_sets`), of every category of its name, each set once: Necromancy's reanimation lists the Skeleton Archer's set 3 times and the Rose-Choked (thorned) one once, a draw of 2. Anything a province improvement gives (a `TStructureUpgradeR` with `is_sector_upgrade` in the dump's StructureUpgrades.json: the units it lets cities recruit and those it summons) counts for a DLC's tome only, and only the units of the same DLC (the maintainer's rule, as the hand lists had it: Titan, Undead Titan, Prosperity's, Calamity's and the Clay units, Wyvern Eyrie's Gold and Obsidian Wyverns, Spider's Nest's Weaver Spider Matriarch): `segment` marks them, `walk` drops the others. All of them, base units too, was tried on 2026-12-14 for Wyvern Eyrie's Fire and Frost Wyverns and dropped by the maintainer: it put the Spider's Nest's base spiders and matriarchs on Secrets of the Archmages' page and the Necropolis' skeletons and Corrupt Soul on Archon Prophecy's. A city structure's recruits count. Towers don't (the maintainer, 2026-12-14): the walk goes through a `TStructureTacticalDefenseProperty` (`DEFENSE`) only from a siege project (`TSiegeProjectR`), so a city's towers are out (Healing Spires, Necrotic Spires, Artisan Fortification's Bolt Repeater Tower) and a siege project's siegecraft in (Construct Bolt Repeaters, Devastator Spheres, Earthshatter Engines, Great Bombard; leaving them out too was tried on 2026-12-14 and dropped the next day: the Great Bombard was on the hand-kept Empires & Ashes list); a siege project's combat summon stays (Unleash the War Hounds' auto spell). The base game's SPIs recruit the same units with the mod as without (Demon Gate 11, Frostspire 10, Wildlife Sanctuary 6), none listed: their own cards show them. On 2026-12-14 the generated pages held 139 units against the hand lists' 127: in Decaying Zombie for the Zombie (Necrotize raises it; the plain Zombie is The Collector's), the Gold and Obsidian Wyverns and the Weaver Spider Matriarch, Abyssal Flames' Magma Spirit (as Earth Shatter's Stone Spirit was listed), Explosive Manifestation's Astral Siphoner, the thorned skeletons on Thrones of Blood, and the siegecraft the hand lists lacked (Bolt Repeater, Earthshatter Engine, Devastator Sphere); Herald of War, an Empires & Ashes unit, moved from the Chaos page to Empires & Ashes'.
- `spells.py` standalone: the website's spells, siege projects and which wonders and landmarks give units (`Data/GEN/SpellBook.json`), and its artifacts (`Data/GEN/Relics.json`, upstream's ids and pictures by text id; `unit_unlock` the units their Properties let cities draft, by `citytree.units_needing`). `NOT_SPELLS` holds what the data can't tell, from the maintainer: spell resources no player has. Costs, upkeep, casting points (`Cost Data Link` -> `TSpecialOperationCostData`), kinds and DLCs are the live game's; texts are the dump's, as the game fills in its own values there where `alltexts.Texts` can only give the lowest a shared tag holds (it also picks wrong words: "an vigil"). A spell's `Required Unlock Side Properties` say where it comes from: the resources holding that id, found in the raw data as a script's links aren't decoded (`holders`; a very small id can be chance, so those are checked against decoded links). A `TGridSkill` names its tome (`Group Link`) and lists its `Sub Skills`, and the sub-skill gives the property; a skill or tome merely holding the property requires it. A `TGridSkill` with no tome of its own that requires a property a tome's sub-skill gives is that tome's too (Pirate Bond's six captain skills, each unlocked by the tome's Conjure Pirate Captain and a House Trade). A property nothing gives ("Dummy Property You Never Get") means no one can get the spell: `left_out`. Spells sharing an id and a text are one card with all their sources; with different texts each is its own, named by its resource's name (`variant`). A random summon's pool is the card's Spawn chances (`spawns`, the categories `spawn_categories` finds: a category of more than one unit, a recruit offering fewer than its category has, or under a randomizer); a fixed summon has none. A unit the spell summons that summons in turn on its own (a `TUnitAutoSpellProperty`) gives the card its draw too (2026-12-14): Totem of the Wild's animals.
- `worldmap.py` standalone: the website's Infestations, Landmarks and Cosmic Happenings (`Data/GEN/Infestations.json`, `Landmarks.json`, `Happenings.json`, icons in `Icons/WorldStructures/`, `Icons/CombatEnchantments/`, `Icons/CosmicHappenings/`). An infestation is a `TStructureR` with the Infestation Spawner Requisite (tier from its Type Descriptor; a story realm's or tome's copy is left out by name); a landmark's name ends in `- Landmark`, and one a story realm's script names is left out (`STORY_SCRIPT`, a `/Realm_Scripts/` pack: the Leviathan's Eyes, Tail and Tentacles, which only Secrets of the Archmages' first story realm wakes, through its Leviathan Happening; 2026-12-14, the maintainer's call; every landmark has a random map definition, so that tells nothing), its units are those whose Required Structure Properties its Threshold Bonus grants; a happening is a `TScriptedWorldCrisisResource` grouped by its EventTypeLink. The Silver Seas' Oceanic ones (group `Oceanic`) are Minor or Major by their tags (`HappeningScopeType.Happening.MajorHappening`): The Nevermoor's type link and icon are the Minor ones'. A happening's story (`happening_events`, all but the intrigues, whose one opening event is `story`): the scheduled events' story events, each once, labelled by the end of their name (Intro/Triggering Beginning, Outro/Aftermath End, Foreshadow(ing)); an Oceanic one's also the events of the same pack those or the happening hold the id of (a contest's prizes; the Cosmic ones share a pack, where a chance match would bring in another's); an option's costs, rewards and added properties are `ancientwonders.Effects`, and an added property a unit needs (`citytree.units_needing`) is a unit the option unlocks. Pictures aren't in the readable icon libraries: an infestation's or landmark's is found through upstream's lists by text id. A happening's is the game's own (`Pictures`; upstream's only where the game links none: Toll of Seasons; the intrigues and the Visions of Ruin's ages have none at all): a scene modifier set (`TGCMModifierSet`, Title/Packs/Events/Events_Scenes.rpk) whose Tag Filter names the events' Story tags gives the event's background, a texture of an interface library named by the file it was made from (`[INTERFACEASSETS_SILVERSEAS]TX1\5`, `Happening_Oceanic_MatingSeason_[DIFF_DXT1].png`; `clbicons.Library.texture_from`). The events' Story tags are tried, then the happening's own Tags (Blood Moon's CH_BloodMoon). They are BC1 (DXT1, format 131, `bc7.decode_bc1`), 1024px, written at 512. `UNLINKED_PICTURES`: a happening's picture the game has but links nowhere (Warped Seasons').
- `ancientwonders.py` standalone: the website's Ancient Wonders (`Data/GEN/AncientWonders.json`, icons in `Icons/CombatEnchantments/`). A wonder (`TSectorBaseR`) names an
  AdventureCategory; its `TAdventureSet`s are the stories; a set's tag is what its Exposition event checks on entering, and the Aftermath event names the Exposition. An option's enchantments are
  the `AddProperty` calls in its script, macros followed; a property with no Description is given to a unit ("gains"), not an enchantment. Texts use the event's HERO_IS_PLAYE* variant. Grammar:
  `<<p:X>>` he/she, `<<o:X>>` his/her, `<<P:X>>` him/her, `<<r:X>>` himself, `<<C..>>` capitalised, `<<m:X>>` plural, `<<a:X>>` a/an, `<<G:noun,X>>` X's noun, `<<X{a/b}>>` by gender.
- Plurals (`alltexts.many`, `agree`): the game writes `<<m:...>>` for a plural whatever the number and one form
  after `{amount}`. A link the game ever asks the plural of (`COUNTED`: Turn, Hit Point, Unit...) takes the form
  of the number before it ("1 Turn", "3 Turns"); not after a tier ("Tier 1 Units") nor when it describes the noun
  after it ("a 3 Turn cooldown", "3 Tentacle units"). Gold, Fire Damage and the like are never counted.
- `template.html` the viewer; the report data is injected as JSON at `__DATA__`. Mod-report
  sections: Not merged, Tooltip keys, Possibly old content, Deleted, No target, Layout-only,
  Repeated, Overrides.
- `web/` the browser version of the mod report (GitHub Pages). `index.html` takes the folders
  through `<input webkitdirectory>`. `worker.js` runs Pyodide, mounts them with WORKERFS (lazy
  reads, read-only) at `/game` and `/mod`, and calls `cmd_mod` unchanged with no history; the caches live
  in IDBFS at `/app/cache`. The worker's `APP` list is what gets served (`build_site.py` reads it).
  Why not `showDirectoryPicker`: it is Chromium-only and is expected to refuse Program Files and
  %APPDATA% (Steam's default and the Mods folder). WORKERFS gives blobs "now" as their date, so the
  worker sets `node.timestamp` from `File.lastModified` (build label and cache keys need it).
  Python code that runs there must not write next to its inputs (pass `out`).

## Working on it

- Check a resource with `python aow4diff.py dump "<name>" [--acp "<mod.acp>"]`; diff the two dumps.
- After a change, regenerate with `python aow4diff.py mod` and open the report; check the browser
  console for errors. A whole mod report takes ~30-45 s.
- Web version: `python web/build_site.py`, then `python -m http.server -d _site` and open
  http://localhost:8000 with Ctrl+F5 (the browser caches the worker). Rebuild after changing `web/`
  or any file the worker loads. Its report should match `aow4diff.py mod` apart from "Not merged".
- An older copy of a mod's `.acp` is a useful regression input (`--acp ... --out _dev/bak.html`).
- `_dev/` is git-ignored scratch (test scripts, backups).
- Reports must make sense to the user without code knowledge: plain section text, editor names.

## Decided against

- Old builds via Steam depot downloads (to date each override and list game additions a copy
  lacks): too much disk space, not needed. History is built going forward from the user's own
  snapshots; they prune old ones by hand when space runs short. Don't suggest it again.
- Update reports in the web version (a drop-in box, or publishing the update data with the site):
  only the maintainer can make them, and publishing them means decoded game data in a public repo.
  The web version stays a plain mod-vs-live comparison; "Not merged" is desktop only.
