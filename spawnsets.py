"""Unit categories and unit pools for an aow4db-style website (Data/GEN/all_spawnsets.json, and the world map's
unit pools in Data/GEN/all_spawnsets_strategic.json, see build_pools): which unit sets a summon spell, an
event or a spawner can pick from, read from the live game with a mod on top if one is given.

    python spawnsets.py --site PATH [--out PATH] [--acp MOD.acp | --no-mod]

Each TUnitCategory becomes {"category": its CategoryName, "items": its Sets, then its Sub Categories' (category_sets),
"names": the units of each set}. A set
that appears more than once in a category is that much likelier, so items keep their repeats; the site works out the
chances from them (Data/src/lookuputils.js, ConvertSpawnTable). Several resources can share a category name (Call
Wild Animal's water animals are two); the site adds them up. names are the units' Screen Names, " / " between the
units of a set that holds more than one; a set the game has no units for keeps its own name.

Why not upstream's file: it holds the vanilla game's categories at the time it was made, so a mod's changes are
missing (Evolved's Call Greater Animal offers three animals in cold lands, not eight).
"""
import argparse, collections, json, os, re, sys

import aow4diff, tooltips
from citytree import Game, fields, refs, value, msgid, tags


def own_sets(f):
    """a category's own Sets, repeats kept"""
    sets = f.get('Sets')
    return [value(x) for x in sets[1]] if sets and sets[0] == 'l' else []


def sub_categories(game, f):
    """the CategoryNames of a category's Sub Categories"""
    return [n for n in (value(fields(game.node(i)).get('CategoryName')) for m, i in refs(f.get('Sub Categories')) if i in game.raw) if n]


def category_sets(game):
    """{CategoryName: the sets a summon from it draws from}: those of every category of that name, as the game adds them up,
    each with its Sub Categories' sets after its own, by their names too. The game draws from them all, which a summon's
    requisite filter can narrow: Reincarnate's categories of T1 to T4 animals are one category's Sub Categories, each tier's
    effect taking its tier by a Tier N Requisite; Totem of the Wild draws from its four animals and Call Wild Animal's lists
    of every land, its effect having no filter"""
    own, subs = {}, {}
    for r in game.of_class('TUnitCategory'):
        f = fields(game.node(r))
        name = value(f.get('CategoryName'))
        if not name: continue
        own.setdefault(name, []).extend(own_sets(f))
        subs.setdefault(name, []).extend(sub_categories(game, f))

    def drawn(name, seen):
        return own.get(name, []) + [x for sub in subs.get(name, []) if sub not in seen for x in drawn(sub, seen | {sub})]
    return {name: drawn(name, {name}) for name in own}


def build(game, texts):
    def name(rid):
        t = texts.get(msgid(fields(game.node(rid)).get('Screen Name')) or '')
        return re.sub(r'\^\w*', '', t).strip() if t else None

    units_of = {}
    # a category names a TUnitSet by its SetName, or a unit itself by its DataStoreTag (GRIMBEAK_CROW)
    for rid in game.of_class('TBaseUnitR'):
        tag = value(fields(game.node(rid)).get('DataStoreTag'))
        un = name(rid) if tag else None
        if un: units_of.setdefault(tag, [un])
    for rid in game.of_class('TUnitSet'):
        f = fields(game.node(rid))
        set_name = value(f.get('SetName'))
        if not set_name: continue
        units = [u for u in (name(i) for n, i in refs(f.get('Units')) if i in game.raw) if u]
        if units: units_of[set_name] = list(dict.fromkeys(units))    # a set wins over a unit's own tag
    out = []
    by_name = category_sets(game)
    for rid in sorted(game.of_class('TUnitCategory')):
        f = fields(game.node(rid))
        category = value(f.get('CategoryName'))
        if not category: continue
        items = own_sets(f) + [x for sub in sub_categories(game, f) if sub != category for x in by_name.get(sub, [])]
        out.append({'category': category, 'items': items,
                    'names': [' / '.join(units_of.get(i) or []) or i.replace('_', ' ').title() for i in items]})
    out.sort(key=lambda e: e['category'])
    unknown = sorted({i for e in out for i in e['items'] if i not in units_of})
    return out, unknown


UNIT_TAG = re.compile(r"Contains '(.+)'   \[Unit Logic Tag Book\]$")


def unit_tags(game, unit_names):
    """a unit tag -> the (unit, its Screen Name) holding it: in the unit's own Tags or its Unit Type Provider's (the
    modularity provider gives the combat roles: Scout, Ranged...)"""
    carriers = collections.defaultdict(set)
    for rid, un in unit_names.items():
        f = fields(game.node(rid))
        held = set(tags(f.get('Tags')))
        for n, p in refs(f.get('Unit Type Provider')):
            if p in game.raw: held |= set(tags(fields(game.node(p)).get('Tags')))
        for t in held: carriers[t].add((rid, un))
    return carriers


def unit_of_filter(lines, carriers):
    """the unit an inline tag filter names, or None. The filter must be only 'Contains' a Unit Logic Tag Book tag (with
    its Always / All group lines), the units holding all its tags (unit_tags) must share one name, and one of its tags
    must be held by those units alone: a unit's own tag (Logic.DLC2Wildlife.HeraldOfWar, Logic.DLC11.Seamare), so that
    a tag many units have can't make the answer. A unit holding a tag under the filter's counts as holding it
    (Logic.DLC10Wildlife.Sprites.EveningSprite for Sprites), whether or not the game's Contains reads tags so. The game
    names units so where a pool's pack may not hold them (DLC units in base game pools; on 2026-12-10 eleven more
    entries); a filter of other shapes or tag books (Modularity, NOT, One or More) is left out, as before: a unit's
    Tags and provider are not all the tags the game matches."""
    want = []
    for line in lines:
        if line in ('Always', 'All'): continue
        m = UNIT_TAG.match(line)
        if not m: return None
        want.append(m.group(1))
    if not want: return None
    under = {t: set().union(*(v for k, v in carriers.items() if k == t or k.startswith(t + '.'))) for t in want}
    held = set.intersection(*under.values())
    names = {n for r, n in held}
    if len(names) != 1 or not any(under[t] == held for t in want): return None
    return names.pop()


def build_pools(game, texts):
    """all_spawnsets_strategic.json: every TUnitPool (the units an event or a spawner on the world map fields) as
    {"pool": its name, "units": the units' Screen Names, "others": what else it draws from}. units are those the pool
    names, then those an inline tag filter names by a unit's own tag (unit_of_filter): mostly DLC units added to a base
    game pool, so the first unit, which ancientwonders.py's event texts call the enemy, stays one the pool names
    (Secret Temple: the Sun Priest, not the Golden Dragon its tag filter adds). others are the tag filter resources'
    names ("All Fiends (Accursed + Infernal) Units"), unit upgrades and "Hero" for a generated hero; a race
    transformation changes units and is no part of who is fielded."""
    def name(rid):
        t = texts.get(msgid(fields(game.node(rid)).get('Screen Name')) or '')
        return re.sub(r'\^\w*', '', t).strip() if t else None
    carriers = unit_tags(game, {rid: un for rid in game.of_class('TBaseUnitR') for un in [name(rid)] if un})
    out = []
    for rid in game.of_class('TUnitPool'):
        listed = fields(fields(game.node(rid)).get('Entries')).get('Entries')
        units, others, tagged = [], [], []
        for it in (listed[1] if listed and listed[0] == 'l' else []):
            f = fields(it)
            kind = value(f.get('Entry Type')) or ''
            if kind == 'Unit':
                r = refs(f.get('Unit Resource'))
                u = (name(r[0][1]) if r and r[0][1] in game.raw else None) or value(f.get('Name'))
                if u and u not in units: units.append(u)
            elif 'TagFilter' in kind and not kind.startswith('Race'):
                tf = f.get('Tag Filter')
                lines = tf[1] if tf and tf[0] == 'f' else ()
                for t in lines:
                    m = re.match(r"uses '(.*?)(?: - TagFilter)?'$", t)
                    if m and m.group(1) not in others: others.append(m.group(1))
                u = None if any(t.startswith('uses ') for t in lines) else unit_of_filter(lines, carriers)
                if u and u not in tagged: tagged.append(u)
            elif kind == 'Unit Upgrade':
                r = refs(f.get('Unit Upgrade'))
                o = value(f.get('Name')) or (r[0][0] if r else None)
                if o and o not in others: others.append(o)
            elif kind == 'Hero Desc' and 'Hero' not in others:
                others.append('Hero')
        out.append({'pool': game.name(rid), 'units': units + [u for u in tagged if u not in units], 'others': others})
    out.sort(key=lambda e: e['pool'])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--out', help='output file (default: <site>/Data/GEN/all_spawnsets.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    data, unknown = build(game, texts)
    pools = build_pools(game, texts)
    ppath = os.path.join(site, 'Data', 'GEN', 'all_spawnsets_strategic.json')
    with open(ppath, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(pools, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d unit pools -> %s' % (len(pools), ppath))
    out = args.out or os.path.join(site, 'Data', 'GEN', 'all_spawnsets.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d unit categories -> %s' % (len(data), out))
    if unknown: print('  %d set names with no units in the game, shown as they are: %s' % (len(unknown), ', '.join(unknown[:12])))


if __name__ == '__main__':
    main()
