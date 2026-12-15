"""What the dump leaves out of each unit, for an aow4db-style website, from the live game with the mod: how many
figures (models) it has, its upkeep when summoned, what it evolves into, its unit groups, whether it takes the
faction's form, whether it is a tome unit, whether an exotic mount mounts it, whether its sub-cultures are no more
than a starting affinity, and whether no player meets it.

    python unitextras.py [--site PATH] [--acp MOD.acp | --no-mod]

Writes Data/GEN/UnitExtras.json: {resid: {"figures": n, "summoned_upkeep": "30<mana></mana> 5<influence></influence> ",
"evolves_into": [unit ids], "groups": ["RacialUnit", "DemiGiant", ...], "player_race": true, "tome_unit": true,
"exotic_mount": true, "no_subculture": true, "unused": true}}
for every unit of the site's Data/EN/Units.json (resid in decimal, as the dump writes it; the upkeep in the dump's way
of writing its "upkeep"; the last six only where there are any, or true). The site folder is --site, else
config.json's "site"; the mod is --acp, else the first .acp in the Mods folder.

Figures: the positions of the formation the unit's Figure Settings name (Formation Link, a TFormationResource's
Positions); a unit without one is a single figure. In play a faction mount's figure override (cavalry, and with an
exotic mount the culture units that can be cavalry) and a transformation that switches to the formation's Positions
(Small) or (Big) (Angelize, Spider's Embrace, Supergrowth, Spawnkin...) can change it: those are left out, as the unit
card shows the unit as it is drafted. The game's own DUMPALL may write a "figure" field: it gave 4 for the seven units
on the 7-position "Special 4 3 staggered" formation (MinionsArt's dump of 2026-11-19, which she corrected by hand).

Summoned upkeep: the Upkeep Cost (Summoned) of the unit's tier (Tier Resource Link, a TTierResource; the dump's
"upkeep" is the same tier's Upkeep Cost). The site had the game's numbers by hand (Tier IV 3 Imperium, Tier V 7), which
the mod makes 5 and 10.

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

Unused: nothing in the game fields the unit, no resource holds its id and none but a unit names its DataStoreTag (a
unit category names units by it), or it is one of citytree.py's UNUSED_UNITS (the maintainer's: the Ram Warship and
Ballista Warship, which the Shipyard and the Grand Wharf would unlock). Nothing holds the Siege Trebuchet (its figure
is the Ballista; the Onager, Siege Catapult, has the Trebuchet's and is what Construct Onagers fields) or the Siege
Vehicle Ballista, nor the class base units, the old Naga units and the formation tests, which the site's own lists
hide too (the "DEPRECATED UNIT!" passive).
"""
import argparse, json, os, re, sys

import aow4diff, tooltips
from citytree import Game, fields, refs, value, hexid, tags, msgid, UNUSED_UNITS
from spawnsets import category_sets
from spells import holders

# the dump's tags for the resources an upkeep names
TAGS = {'Gold': 'gold', 'Mana': 'mana', 'Imperium': 'influence'}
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


def affinity_subcultures(game, texts):
    """a sub-culture's Screen Name -> whether it gives units nothing (no Unit Requisites): the Architect's starting
    affinities"""
    out = {}
    for r in game.of_class('TFactionPropertyGiver'):
        f = fields(game.node(r))
        if value(f.get('Type')) != 'SubCulture': continue
        name = re.sub(r'\^\w*', '', texts.get(msgid(f.get('Screen Name')) or '') or '').strip()
        if name: out[name] = not refs(f.get('Unit Requisites'))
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


def upkeep(game, node, warn):
    """an income block as the dump writes an upkeep: "30<mana></mana> 5<influence></influence> " """
    e = fields(node).get('Entries')
    out = ''
    for it in (e[1] if e and e[0] == 'l' else []):
        f = fields(it)
        r = refs(f.get('Resource'))
        rid = r[0][1] if r else value(f.get('Resource'))
        name = game.name(rid) if rid in game.raw else rid
        tag = TAGS.get(name)
        if not tag:
            warn.append('upkeep resource with no tag: %s' % name); tag = str(name).lower()
        out += '%d<%s></%s> ' % (int(float(value(f.get('Value')))), tag, tag)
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


def build(game, site, texts):
    units = json.load(open(os.path.join(site, 'Data', 'EN', 'Units.json'), encoding='utf-8-sig'))
    out, warn = {}, []
    mounts = mount_filters(game)
    bare = affinity_subcultures(game, texts)
    subs = {}   # resid -> the dump's sub-cultures of it
    for u in units:
        if 'sub_culture_name' in u: subs.setdefault(str(u['resid']), set()).add(u['sub_culture_name'])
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
    for u in units:
        resid = str(u['resid'])
        if resid in out: continue
        rid = hexid(resid)
        if rid not in game.raw or game.cls(rid) != 'TBaseUnitR':
            warn.append('not a unit in the game or the mod: %s (%s)' % (u['id'], resid)); continue
        f = fields(game.node(rid))
        e = {}
        link = refs(fields(f.get('Figure Settings')).get('Formation Link'))
        if not link:
            e['figures'] = 1
        elif link[0][1] in game.raw:
            e['figures'] = positions(game, link[0][1])
        else:
            warn.append('formation %s of %s not found' % (link[0][0], u['id']))
        tier = refs(f.get('Tier Resource Link'))
        if tier and tier[0][1] in game.raw:
            e['summoned_upkeep'] = upkeep(game, fields(game.node(tier[0][1])).get('Upkeep Cost (Summoned)'), warn)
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
        out[resid] = e
    return out, warn


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: the first .acp in the Mods folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or (aow4diff.mod_acps(cfg) or [None])[0]
    out, warn = build(Game(cfg, acp), site, tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else ''))
    path = os.path.join(site, 'Data', 'GEN', 'UnitExtras.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1)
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
    for w in warn: print('  ', w)


if __name__ == '__main__':
    main()
