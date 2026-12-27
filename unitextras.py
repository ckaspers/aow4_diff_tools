"""What the dump leaves out of each unit, for an aow4db-style website, from the live game with the mod: how many
figures (models) it has, its link tag, its upkeep (its own and when summoned), the experience of its medals, what it
evolves into, its unit groups, whether it takes the faction's form, whether it is a tome unit, whether an exotic mount
mounts it, whether its sub-cultures are no more than a starting affinity, which Military Aid gives it, whether no
player meets it, and the icons of its abilities the dump has none for. Also each culture's sub-cultures.

    python unitextras.py [--site PATH] [--acp MOD.acp | --no-mod]

Writes Data/GEN/UnitExtras.json: {resid: {"figures": n, "tag": "ARCHON_ASTRA", "upkeep": "6<gold></gold> ",
"summoned_upkeep": "30<mana></mana> 5<influence></influence> ", "medal_xp": [40, 120, 240, 400, 800],
"evolves_into": [unit ids], "groups": ["RacialUnit", "DemiGiant", ...], "player_race": true, "tome_unit": true,
"exotic_mount": true, "no_subculture": true, "military_aid": [name ids], "unused": true, "ability_icons": {slug: icon
id}}} for every unit of the site's Data/EN/Units.json (resid in decimal, as the dump writes it; an upkeep in the dump's
way of writing its "upkeep"; "upkeep" only where it is not the dump's, the last eight only where there are any, or
true), and Data/GEN/Cultures.json (see Cultures). The site folder is --site, else config.json's "site"; the mod is
--acp, else the first .acp in the Mods folder.

Figures: the positions of the formation the unit's Figure Settings name (Formation Link, a TFormationResource's
Positions); a unit without one is a single figure. In play a faction mount's figure override (cavalry, and with an
exotic mount the culture units that can be cavalry) and a transformation that switches to the formation's Positions
(Small) or (Big) (Angelize, Spider's Embrace, Supergrowth, Spawnkin...) can change it: those are left out, as the unit
card shows the unit as it is drafted. The game's own DUMPALL may write a "figure" field: it gave 4 for the seven units
on the 7-position "Special 4 3 staggered" formation (MinionsArt's dump of 2026-11-19, which she corrected by hand).

Tag: the unit's DataStoreTag, which the game's texts link a unit by ([hyperlink,GLOBAL.UNITS.ARCHON_ASTRA]). A few
units share one (Champion and Raider RAIDER, Monk and Shade MONK, Houndmaster and War Hound WAR_HOUND_UNIT, Lightseeker
and Surveyor, the four skeletons).

Upkeep: the Upkeep Cost of the unit's tier (Tier Resource Link, a TTierResource), which the dump's "upkeep" is, as the
unit's own upkeep modifiers change it (TUpkeepModifierProperty, in its Properties or its Requisites' Property Link, and
the property groups there): Low Maintenance -20% (the Animal requisite gives it), High Maintenance +40% or +2 Gold,
Faithful -10%, a Flat Upkeep (the Militia's -4 Gold), Soul Maintenance (the Reaper's and Fallen Angel's: -50% and
5 Souls), Make Upkeep Free (the City Barge). Each resource's fractions add up; the amount is rounded half up, as the
site did. Summoned upkeep: the tier's Upkeep Cost (Summoned), changed the same way. The site had the game's numbers by hand (Tier IV 3 Imperium, Tier V 7), which the mod
makes 5 and 10, and multiplied by its own figures (0.75, 1.5, 0.9) where a passive's name said so, which the dump's
hex slugs never did.

Medal XP: the experience the unit needs, in all, for each of its five medals: the tier's Medal Experience (the medals'
FExperience). An evolving tier (Evolve - Tier 1...) has a smaller fifth step, as the unit evolves there; Tier 5 needs
120 for the first, not 100.

Evolves into: the units of the category its evolve property names (a TEvolveUnitProperty in its Properties, or in a
property group there: the Aspirant Knight's promotion is in Horseman - Property Group), one category per option
(Evolution Target Options; every unit has one). The game draws one of the category's units, which no condition narrows:
the Wyvern Fledgling becomes a Fire, Frost, Gold or Obsidian Wyvern, the Morning Sprite a Spring or Summer Fairy, the
Evening Sprite an Autumn or Winter Fairy. The dump's "evolve_target" names only the first.

Groups: X of each Logic.RequisiteLogic.UnitType.Group.X tag the unit holds, in its own Tags, its Unit Type Provider's
or a requisite's of its Requisites (a TUnitRequisite's Tags), all of which the game's tag filters read. Giant and
DemiGiant are the game's giants (Fire, Frost, Rock, Storm) and demigiants (the ogres, trolls, Karagh), its tag filter
"All Giants and Demigiants Units", which the Giant Kings' menhirs use. A unit type the unit card shows (Fey, Plant,
Undead...) is a group too, by its requisite. RacialUnit is not the units that take the faction's form: the Magewright
and the Decaying Zombie lack it, though they take the form and its traits in play (the maintainer, 2026-12-15).

Player race: the unit's Is Player Race Unit, the game's flag for a unit of the faction's people, which takes its form
and form traits: the culture units but the Observer and Magelock Cannon, and the tome units of the faction's people
(the Evoker, both zombies, the skeletons, the Great Bombard...), also the Trade Route (the supply routes' caravan) and
an unused Siege Trebuchet.

Tome unit: the unit holds a TomeOfWonders.Units tag (TomeUnitAstral..., which the game's "All Racial Tome Units" filter
reads), as the base game's tome units and most of the DLCs' do (the Wavemaster too, of the Pirate Dwelling and the
Barony); the thorned skeletons have none.

Exotic mount: the unit is one a faction mount (TFactionMount, a race trait's mount) can mount, by its Requisite
Filter: one of its Required Requisites, all its Must Have and none of its Forbidden. The exotic mounts (Pegasus,
Griffon, Chariot...) take Cavalry Requisite or Can Be Cavalry Requisite units, not a Has Flying Mount one: the
cavalry and the units that become cavalry with one (most culture units, the Evoker...). The others (Giant Beetle,
Camel...) take cavalry alone.

No sub-culture: the dump writes a culture unit once per sub-culture of its culture ("sub_culture_name"), and the
Architect's are its six starting affinities ("Architects of Order"...), sub-cultures (TFactionPropertyGiver, Type
SubCulture) that give units no requisite, nor an appearance (Provider) or research (Skill Groups), as every other
sub-culture does. A unit all of whose sub-cultures (by their Screen Name) give no Unit Requisites is marked.

Military aid: the Name (its msgid without @NAME) of each Military Aid (TSideMilitaryAidBonusProperty) whose Unit Set
Name List draws the unit: the Visions of Destiny's marks (DLC@ARCHONPROPHECY@...@MARK_OF_ORDER), the wonders', the
menhirs'...

Unused: nothing in the game fields the unit, no resource holds its id and none but a unit names its DataStoreTag (a
unit category names units by it), or it is one of citytree.py's UNUSED_UNITS (the maintainer's: the Ram Warship and
Ballista Warship, which the Shipyard and the Grand Wharf would unlock). Nothing holds the Siege Trebuchet (its figure
is the Ballista; the Onager, Siege Catapult, has the Trebuchet's and is what Construct Onagers fields) or the Siege
Vehicle Ballista, nor the class base units, the old Naga units and the formation tests, which the site's own lists
hide too (the "DEPRECATED UNIT!" passive).

Ability icons: an ability of the unit (of any of its dump entries, one per sub-culture) that the dump gives no icon has
the IconOverrideLink of the ability plugin (TAbilityPluginProperty) whose ScreenNameOverride is the ability's name,
where one icon goes by that name: the Sealbearer's seal, which its sub-culture's plugin makes a Transference, Resonance
or Fire Seal (the dump's magic_seal_ability_<unit>_<sub-culture>, one per sub-culture). The City Barge's Moving City
and Palisade Walls have none in the game either. An icon is written to the site's Icons/UnitIcons/<id>.png, where the
dump's are, if it isn't there.

Cultures: Data/GEN/Cultures.json, {culture: {"heading": "Authority", "subcultures": [{"name": "Monarchy", "icon":
"0000048D000011E3", "msgid": "CULTURE_FEUDAL@SUBCULTURE@MONARCHY@NAME"}, ...]}}: the heading is the culture's word for its
sub-cultures, its SubCulture Name (School, Oath, Leading Cult, Starting Affinity, Primal Animal), over the faction
creation's list of them and on the Faction Traits page's culture card; and each culture's
sub-cultures (TFactionPropertyGiver, Type SubCulture), those the culture's Unlock Settings list (TPropertyUnlockSettings,
Sub Cultures), highest Display Order first, as the game's faction creation shows them (the maintainer's screenshots,
2026-12-17: Cult of Tyranny before Cult of Death, Righteousness before Harmony, Scavengers, Cartel, Mire Crocodile
first; the list's own order differs for Dark, Oathsworn, Nomad and Mercantile), by their Screen Names, which are the
dump's culture_name and sub_culture_name; their icons (Icon) written as the abilities' are; msgid is the Screen Name's,
by which the site finds the Faction Creator's entry (FactionCreation.json's extraLookup, without @NAME). A culture with
no sub-cultures (High, Barbarian, Industrious) is left out. The site's culture pages have a tab for each, and the Faction
Creator and the Faction Traits page's culture cards take their names and order.
"""
import argparse, json, os, re, sys

import aow4diff, tooltips
from citytree import Game, fields, refs, value, hexid, tags, msgid, UNUSED_UNITS
from spawnsets import category_sets
from spells import holders

# the dump's tags for the resources an upkeep names
TAGS = {'Gold': 'gold', 'Mana': 'mana', 'Imperium': 'influence', 'Souls': 'souls'}
GROUP = 'Logic.RequisiteLogic.UnitType.Group.'


def unit_tags(game, f):
    """the tags the unit (its fields f) holds: its Tags, its Unit Type Provider's and its requisites'"""
    held = set(tags(f.get('Tags')))
    for n, i in refs(f.get('Unit Type Provider')) + refs(f.get('Requisites')):
        if i in game.raw: held |= set(tags(fields(game.node(i)).get('Tags')))
    return held


def mount_filters(game):
    """each faction mount's Requisite Filter: (any of, all of, none of), sets of requisite ids"""
    out = set()
    for r in game.of_class('TFactionMount'):
        f = fields(fields(game.node(r)).get('Requisite Filter'))
        out.add(tuple(frozenset(i for n, i in refs(f.get(k))) for k in ('Required Requisites', 'Must Have Requisites', 'Forbidden Requisites')))
    return out


def screen_text(game, texts, rid, field='Screen Name'):
    """the resource's text of that field, without a grammar form's ^ marks"""
    return re.sub(r'\^\w*', '', texts.get(msgid(fields(game.node(rid)).get(field)) or '') or '').strip()


def affinity_subcultures(game, texts):
    """a sub-culture's Screen Name -> whether it gives units nothing (no Unit Requisites): the Architect's starting
    affinities"""
    out = {}
    for r in game.of_class('TFactionPropertyGiver'):
        f = fields(game.node(r))
        if value(f.get('Type')) != 'SubCulture': continue
        name = screen_text(game, texts, r)
        if name: out[name] = not refs(f.get('Unit Requisites'))
    return out


def display_order(game, rid):
    f = fields(game.node(rid))
    try: return int(value(f.get('Display Order')) or 0)
    except ValueError: return 0


def subculture_givers(game):
    """[(a culture's TFactionPropertyGiver, its sub-cultures' givers)], those the culture's Unlock Settings list (Sub
    Cultures), highest Display Order first as the faction creation shows them"""
    culture_of = {}
    for r in game.of_class('TFactionPropertyGiver'):
        f = fields(game.node(r))
        if value(f.get('Type')) == 'Culture':
            for n, p in refs(f.get('Unlock Property')): culture_of[p] = r
    out = []
    for r in game.of_class('TPropertyUnlockSettings'):
        f = fields(game.node(r))
        culture = [culture_of[i] for n, i in refs(f.get('Property')) if i in culture_of]
        subs = sorted([i for n, i in refs(f.get('Sub Cultures')) if i in game.raw], key=lambda i: -display_order(game, i))
        if culture and subs: out.append((culture[0], subs))
    return out


def cultures(game, texts):
    """each culture's word for its sub-cultures (SubCulture Name) and its sub-cultures, those its Unlock Settings list,
    highest Display Order first as the faction creation shows them: {culture: (heading, [(name, icon link, the name's
    msgid)])}, by Screen Names"""
    return {screen_text(game, texts, culture): (screen_text(game, texts, culture, 'SubCulture Name'),
                                                [(screen_text(game, texts, s), refs(fields(game.node(s)).get('Icon')),
                                                  msgid(fields(game.node(s)).get('Screen Name'))) for s in subs])
            for culture, subs in subculture_givers(game)}


def plugin_icons(game, texts):
    """an ability's name -> {icon id: link} of the ability plugins that make an ability it (TAbilityPluginProperty:
    ScreenNameOverride, IconOverrideLink)"""
    out = {}
    for r in game.of_class('TAbilityPluginProperty'):
        icon = refs(fields(game.node(r)).get('IconOverrideLink'))
        name = screen_text(game, texts, r, 'ScreenNameOverride')
        if name and icon: out.setdefault(name, {})[icon[0][1]] = icon
    return out


def unfielded(game, rids):
    """the units of rids nothing in the game fields: no resource holds the id (a unit set, a culture's unlocks, a spell's
    summon...) and none but a unit names its DataStoreTag (a unit category names a unit by it, spawnsets.category_sets;
    a unit's own is the tag of its definition, and the Miniature Ship has the Ram Warship's)"""
    held = holders(game, rids)
    lone = [r for r in rids if not held.get(r)]
    tag_of = {r: value(fields(game.node(r)).get('DataStoreTag')) for r in lone}
    if not lone: return set()
    data = b'\0'.join(raw for r, raw in game.raw.items() if game.cls(r) != 'TBaseUnitR')
    return {r for r in lone if not (tag_of[r] and re.search(re.escape(tag_of[r].encode()) + rb'(?![A-Za-z0-9_])', data))}


def positions(game, rid):
    e = fields(fields(game.node(rid)).get('Positions')).get('Entries')
    return len(e[1]) if e and e[0] == 'l' else 0


def income(node):
    """[(resource id, value)] of an income block (TIncomeResourceDataBlock, or its Float kind)"""
    e = fields(node).get('Entries')
    out = []
    for it in (e[1] if e and e[0] == 'l' else []):
        f = fields(it)
        r = refs(f.get('Resource'))
        out.append((r[0][1] if r else value(f.get('Resource')), float(value(f.get('Value')) or 0)))
    return out


def upkeep(game, entries, warn):
    """an upkeep as the dump writes one: "30<mana></mana> 5<influence></influence> " """
    out = ''
    for rid, v in entries:
        name = game.name(rid) if rid in game.raw else rid
        tag = TAGS.get(name)
        if not tag:
            warn.append('upkeep resource with no tag: %s' % name); tag = str(name).lower()
        out += '%d<%s></%s> ' % (v, tag, tag)
    return out


def own_properties(game, rid):
    """the properties the unit has of its own: its Properties, its Requisites' (a TUnitRequisite's Property Link: the
    Animal requisite gives Low Maintenance), and the lists of the property groups there"""
    f = fields(game.node(rid))
    todo, seen, out = [i for n, i in refs(f.get('Properties'))], set(), []
    for n, i in refs(f.get('Requisites')):
        if i in game.raw: todo += [j for m, j in refs(fields(game.node(i)).get('Property Link'))]
    while todo:
        i = todo.pop(0)
        if i in seen or i not in game.raw: continue
        seen.add(i)
        out.append(i)
        if game.cls(i) == 'TUnitPropertyGroup': todo += [j for n, j in refs(fields(game.node(i)).get('List'))]
    return out


def upkeep_modifiers(game, rid):
    """what the unit's own upkeep modifiers (TUpkeepModifierProperty: Low and High Maintenance, Faithful...) do to its
    upkeep: ({resource id: summed fraction}, {resource id: flat amount}, free). A property counts once, however often
    the unit has it"""
    share, flat, free = {}, {}, False
    for p in own_properties(game, rid):
        if game.cls(p) != 'TUpkeepModifierProperty': continue
        f = fields(game.node(p))
        for res, v in income(f.get('Upkeep Modifiers')): share[res] = share.get(res, 0) + v
        for res, v in income(f.get('Flat Upkeep')): flat[res] = flat.get(res, 0) + v
        free = free or value(f.get('Make Upkeep Free')) == 'true'
    return share, flat, free


def modified(entries, mods):
    """an upkeep's entries with the unit's own modifiers: each resource times one plus its fractions, rounded to the
    nearest, plus its flat amount; a flat amount for a resource the upkeep lacks is added to it"""
    share, flat, free = mods
    if free: return []
    out = [(res, int(v * (1 + share.get(res, 0)) + 0.5) + int(flat.get(res, 0))) for res, v in entries]
    out += [(res, int(v)) for res, v in flat.items() if v and res not in dict(entries)]
    return [(res, v) for res, v in out if v > 0]


def medal_xp(game, tier):
    """the experience a unit of the tier needs for each medal, Soldier to Legend, all told: its Medal Experience"""
    f = fields(fields(game.node(tier)).get('Medal Experience'))
    return [int(float(value(f.get(k)) or 0)) for k in ('Experience', 'field_2', 'field_3', 'field_4', 'field_5')]


def military_aid(game, set_units):
    """unit id -> the Military Aid each TSideMilitaryAidBonusProperty with a name offers it in (by that name's text id
    in all.json, its msgid without "@NAME": a Vision of Destiny mark's, which the site's prophecy readings name as
    their reward)"""
    out = {}
    for r in game.of_class('TSideMilitaryAidBonusProperty'):
        f = fields(game.node(r))
        name = msgid(f.get('Name'))
        if not name: continue
        for s in (f.get('UnitSetNameList') or ('l', []))[1]:
            for u in set_units.get(value(s), []): out.setdefault(u, []).append(name.rsplit('@', 1)[0])
    return out


def evolve_properties(game, rid):
    """the unit's TEvolveUnitProperty: in its Properties, or in a property group there"""
    todo, seen, out = [i for n, i in refs(fields(game.node(rid)).get('Properties'))], set(), []
    while todo:
        i = todo.pop(0)
        if i in seen or i not in game.raw: continue
        seen.add(i)
        if game.cls(i) == 'TEvolveUnitProperty': out.append(i)
        elif game.cls(i) == 'TUnitPropertyGroup': todo += [j for n, j in refs(fields(game.node(i)).get('List'))]
    return out


def build(game, site, texts, write_icon=lambda link: link[0][1]):
    """UnitExtras.json's entries and the warnings; write_icon(link) puts an icon on the site, its id, None if it can't"""
    units = json.load(open(os.path.join(site, 'Data', 'EN', 'Units.json'), encoding='utf-8-sig'))
    abilities = {a['slug']: a for a in json.load(open(os.path.join(site, 'Data', 'EN', 'Abilities.json'), encoding='utf-8-sig'))}
    by_plugin = plugin_icons(game, texts)
    out, warn = {}, []
    mounts = mount_filters(game)
    bare = affinity_subcultures(game, texts)
    subs = {}   # resid -> the dump's sub-cultures of it
    slugs = {}  # resid -> the abilities of its dump entries (one per sub-culture: the Sealbearer's seals differ)
    for u in units:
        if 'sub_culture_name' in u: subs.setdefault(str(u['resid']), set()).add(u['sub_culture_name'])
        for k in ('abilities', 'primary_passives', 'secondary_passives'):
            for p in u.get(k) or []: slugs.setdefault(str(u['resid']), {})[p['slug']] = None
    for s in sorted({s for v in subs.values() for s in v} - set(bare)): warn.append('sub-culture not in the game: %s' % s)
    # a category's units: those of its sets (a TUnitSet by SetName, or a unit by its DataStoreTag), spawnsets.category_sets
    set_units = {}
    for r in game.of_class('TBaseUnitR'):
        tag = value(fields(game.node(r)).get('DataStoreTag'))
        if tag: set_units.setdefault(tag, [r])
    for r in game.of_class('TUnitSet'):
        f = fields(game.node(r))
        us = [i for n, i in refs(f.get('Units')) if i in game.raw]
        if value(f.get('SetName')) and us: set_units[value(f.get('SetName'))] = us
    sets_of = category_sets(game)
    id_of = {hexid(u['resid']): u['id'] for u in units}
    lone = unfielded(game, [r for r in id_of if r in game.raw and game.cls(r) == 'TBaseUnitR'])
    aid = military_aid(game, set_units)
    for u in units:
        resid = str(u['resid'])
        if resid in out: continue
        rid = hexid(resid)
        if rid not in game.raw or game.cls(rid) != 'TBaseUnitR':
            warn.append('not a unit in the game or the mod: %s (%s)' % (u['id'], resid)); continue
        f = fields(game.node(rid))
        e = {}
        if value(f.get('DataStoreTag')): e['tag'] = value(f.get('DataStoreTag'))
        link = refs(fields(f.get('Figure Settings')).get('Formation Link'))
        if not link:
            e['figures'] = 1
        elif link[0][1] in game.raw:
            e['figures'] = positions(game, link[0][1])
        else:
            warn.append('formation %s of %s not found' % (link[0][0], u['id']))
        tier = refs(f.get('Tier Resource Link'))
        if tier and tier[0][1] in game.raw:
            tf = fields(game.node(tier[0][1]))
            mods = upkeep_modifiers(game, rid)
            own = upkeep(game, modified(income(tf.get('Upkeep Cost')), mods), warn)
            if own != upkeep(game, income(tf.get('Upkeep Cost')), warn): e['upkeep'] = own
            e['summoned_upkeep'] = upkeep(game, modified(income(tf.get('Upkeep Cost (Summoned)')), mods), warn)
            e['medal_xp'] = medal_xp(game, tier[0][1])
        else:
            warn.append('no tier for %s (%s)' % (u['id'] or u['name'] or '(nameless)', resid))
        into = []
        for prop in evolve_properties(game, rid):
            options = fields(fields(game.node(prop)).get('Evolution Target Options')).get('Entries')
            for option in (options[1] if options and options[0] == 'l' else []):
                for n, cat in refs(fields(option).get('Target Category')):
                    name = value(fields(game.node(cat)).get('CategoryName')) if cat in game.raw else None
                    for x in sets_of.get(name, []):
                        for t in set_units.get(x, []):
                            if t not in id_of: warn.append('%s evolves into %s, not in Units.json' % (u['id'], game.name(t)))
                            elif id_of[t] not in into: into.append(id_of[t])
        if into: e['evolves_into'] = into
        if into[:1] != ([u['evolve_target']] if u.get('evolve_target') else []):
            warn.append('%s: evolves into %s, the dump says %s' % (u['id'], into, u.get('evolve_target')))
        held = unit_tags(game, f)
        g = sorted(t[len(GROUP):] for t in held if t.startswith(GROUP))
        if g: e['groups'] = g
        if value(f.get('Is Player Race Unit')) == 'true': e['player_race'] = True
        if any(t.startswith('TomeOfWonders.Units.') for t in held): e['tome_unit'] = True
        req = {i for n, i in refs(f.get('Requisites'))}
        if any((not anyof or req & anyof) and allof <= req and not req & noneof for anyof, allof, noneof in mounts):
            e['exotic_mount'] = True
        if resid in subs and all(bare.get(s) for s in subs[resid]): e['no_subculture'] = True
        if rid in lone or u['id'] in UNUSED_UNITS: e['unused'] = True
        if rid in aid: e['military_aid'] = sorted(set(aid[rid]))
        icons = {}
        for slug in slugs.get(resid, {}):
            a = abilities.get(slug)
            if not a or a.get('icon'): continue
            found = by_plugin.get(a['name'], {})
            icon = write_icon(next(iter(found.values()))) if len(found) == 1 else None
            if icon: icons[slug] = icon
            else: warn.append('no icon for %s\'s %s (%d plugins of its name)' % (u['name'] or u['id'], a['name'], len(found)))
        if icons: e['ability_icons'] = icons
        out[resid] = e
    return out, warn


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game, texts = Game(cfg, acp), tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    game.cfg = cfg
    from ancientwonders import GameIcons
    images, folder = GameIcons(game), os.path.join(site, 'Icons', 'UnitIcons')
    def write_icon(link):
        return link[0][1] if link and images.write(link, folder, link[0][1]) else None
    out, warn = build(game, site, texts, write_icon)
    path = os.path.join(site, 'Data', 'GEN', 'UnitExtras.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1)
        f.write('\n')
    subs, written = {}, {}
    for culture, (heading, entries) in sorted(cultures(game, texts).items()):
        if not heading: warn.append('no word for the sub-cultures of %s (SubCulture Name)' % culture)
        subs[culture] = []
        for name, link, text in entries:
            icon = write_icon(link)
            if not icon: warn.append('no icon for the sub-culture %s (%s)' % (name, culture))
            subs[culture].append({'name': name, **({'icon': icon} if icon else {}), 'msgid': text})
        written[culture] = {**({'heading': heading} if heading else {}), 'subcultures': subs[culture]}
    dumped = {}
    for u in json.load(open(os.path.join(site, 'Data', 'EN', 'Units.json'), encoding='utf-8-sig')):
        if u.get('sub_culture_name'): dumped.setdefault(u.get('culture_name'), set()).add(u['sub_culture_name'])
    for culture, names in sorted(dumped.items()):
        for name in sorted(names - {e['name'] for e in subs.get(culture, [])}):
            warn.append('the dump\'s sub-culture %s of %s is no sub-culture of the game\'s' % (name, culture))
    cpath = os.path.join(site, 'Data', 'GEN', 'Cultures.json')
    with open(cpath, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(written, f, indent=1, ensure_ascii=False)
        f.write('\n')
    figs, ups = {}, {}
    for e in out.values():
        figs[e.get('figures')] = figs.get(e.get('figures'), 0) + 1
        ups[e.get('summoned_upkeep')] = ups.get(e.get('summoned_upkeep'), 0) + 1
    print('%d units -> %s' % (len(out), path))
    print('  by figures:', ', '.join('%s: %d' % kv for kv in sorted(figs.items(), key=lambda kv: kv[0] or 0)))
    print('  summoned upkeep:', '; '.join('%s(%d)' % kv for kv in sorted(ups.items(), key=lambda kv: -kv[1])))
    id_of = {str(u['resid']): u['id'] for u in json.load(open(os.path.join(site, 'Data', 'EN', 'Units.json'), encoding='utf-8-sig'))}
    several = ['%s (%d)' % (id_of[r], len(e['evolves_into'])) for r, e in out.items() if len(e.get('evolves_into', [])) > 1]
    print('  evolve: %d units, into more than one: %s' % (sum('evolves_into' in e for e in out.values()), ', '.join(several)))
    count = {}
    for e in out.values():
        for x in e.get('groups', []): count[x] = count.get(x, 0) + 1
    print('  groups:', ', '.join('%s %d' % kv for kv in sorted(count.items())))
    print('  player race: %d units; tome unit: %d' % (sum('player_race' in e for e in out.values()), sum('tome_unit' in e for e in out.values())))
    print('  exotic mount: %d units; no sub-culture: %s' % (sum('exotic_mount' in e for e in out.values()),
                                                           ', '.join(sorted({id_of[r] for r, e in out.items() if 'no_subculture' in e}))))
    print('  unused: %s' % ', '.join(sorted(id_of[r] or '(%s)' % r for r, e in out.items() if 'unused' in e)))
    changed = {}
    for r, e in out.items():
        if 'upkeep' in e: changed.setdefault(e['upkeep'], []).append(id_of[r])
    print('  own upkeep modifiers: %d units:' % sum(len(v) for v in changed.values()),
          '; '.join('%s(%d)' % (k, len(v)) for k, v in sorted(changed.items(), key=lambda kv: -len(kv[1]))))
    xp = {}
    for e in out.values():
        if 'medal_xp' in e: xp[tuple(e['medal_xp'])] = xp.get(tuple(e['medal_xp']), 0) + 1
    print('  medal xp:', '; '.join('%s(%d)' % (list(k), n) for k, n in sorted(xp.items())))
    aid = {}
    for r, e in out.items():
        for a in e.get('military_aid', []): aid.setdefault(a, []).append(id_of[r])
    print('  military aid: %d names, %d units' % (len(aid), sum('military_aid' in e for e in out.values())))
    by_tag = {}
    for r, e in out.items():
        if 'tag' in e and not e.get('unused'): by_tag.setdefault(e['tag'], set()).add(id_of[r])
    shared = {t: sorted(v) for t, v in by_tag.items() if len(v) > 1}
    if shared: print('  a tag several units share:', shared)
    print('  ability icons: %s' % (', '.join('%s (%d)' % (id_of[r], len(e['ability_icons'])) for r, e in out.items()
                                             if 'ability_icons' in e) or '-'))
    print('  %d cultures with sub-cultures -> %s: %s' % (len(subs), cpath, '; '.join(
        '%s: %s' % (c, ', '.join(e['name'] for e in v)) for c, v in subs.items())))
    for w in warn: print('  ', w)


if __name__ == '__main__':
    main()
