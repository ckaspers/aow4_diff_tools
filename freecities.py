"""The free cities' upgrade sets, for an aow4db-style website's Free Cities page and its units' rally icon, from the
live game with the mod: every set a free city or dwelling can have (THouseUpgradeSetSettings), what it always has and
what it can gain.

    python freecities.py [--site PATH] [--acp MOD.acp | --no-mod]

Writes Data/GEN/FreeCities.json: [{"id": "followers_of_alchemy", "kind": "thematic", "DLC": "EMPIRESANDASHES",
"name": msgid, "description": msgid, "tier": "Follower", "city_tiers": [2, 3], "rally": 3, "affinity": "Materium",
"mandatory": [{"units": "afflictor"}, {"transformations": "steel_skin, goldtouched"}],
"upgrades": [{"units": "afflictor, transmuter"}, {"spells": ...}, {"enchantments": ...}, {"transformations": ...},
{"buildings": ...}, {"heroes": msgid}]}], ids the site's (Units.json, Spells.json, StructureUpgrades.json) joined by
", ", as the site's old hand-made file had them (upstream's, of 37 sets). The site folder is --site, else config.json's
"site"; the mod is --acp, else the first .acp in the Mods folder.

Kind, as the game separates the sets: culture, a set of Type Faction Property (HouseUpgradeSet.CultureHouse), a free
city of that culture's (its Required faction property: a culture, a sub-culture, an Architect's starting affinity);
thematic, a set of Type Thematic with a HouseUpgradeSet tag (AfffinityHouses, InhabitantHouses, ThematicHouses: the
Initiates, Followers and Masters); dwelling, the others (the Crystal, Umbral and Pirate Dwellings, which the game calls a
type of free city). Tier: the set's Tier (House Upgrade Set Tier - Initiate, Follower, Master, Follower or Master), none
for ALL. City tiers: the tiers of free city that can be given a set of that tier (`city_tiers`): those whose House
Tier Setting lists it in its Upgrade Tiers (Tier I: Initiate, Initiate or Follower...). Rally: its Recruitment Points,
none where it has none. Affinity: the affinity a Pirate Dwelling's set gives (its Affinity Side Property, the
affinity's name less " Affinity"), as each personality has two sets of the same name; their ids end with it.

Mandatory: each of the set's Mandatory entries, the upgrades of its Pick One by their kind (the game picks one). Its
affinity points, a Pirate Dwelling's captain, relations, trade options, unit pool and alignment are left out.
Upgrades: the set's Upgrades by kind. A THouseUpgrade's kind is its first field: a unit (TBaseUnitR), a combat spell
(TCombatSpecialOperationR), a unit enchantment (TSustainedSpecialOperationR, or a TUnitUpgrade: the spell that gives
it), a transformation (TRaceTransformationSpecialOperationR), a structure (TStructureUpgradeR) or a hero class
(THeroMainType, its Screen Name). One the site doesn't have, or that names nothing, is reported.
"""
import argparse, json, os, re, sys

import aow4diff, tooltips
from citytree import Game, fields, refs, value, hexid, tags, msgid
from spells import holders
from worldmap import dlc_of

# a THouseUpgrade's kind (its field_1, none for a transformation) -> the field holding its resource, the site's key
KIND = {None: ('field_4', 'transformations'), '2': ('field_2', 'units'), '3': ('field_3', 'enchantments'),
        '4': ('field_5', 'spells'), '5': ('field_6', 'buildings'), '7': ('field_9', 'enchantments'),
        '9': ('field_10', 'heroes')}
# the order of the site's groups
ORDER = ['units', 'spells', 'enchantments', 'transformations', 'buildings', 'heroes']
SECTIONS = ['culture', 'thematic', 'dwelling']


def read(site, name):
    with open(os.path.join(site, 'Data', 'EN', name), encoding='utf-8-sig') as f:
        return json.load(f)


def plain(text):
    return re.sub(r'\[/?hyperlink[^\]]*\]', '', re.sub(r'<[^>]*>|\[[A-Za-z]+/\]', '', text or '')).strip()


def snake(text):
    return re.sub(r'[^a-z0-9]+', '_', plain(text).lower().replace("'", '')).strip('_')


class Resolver:
    """a THouseUpgrade -> (the site's key, the site's id or text id), from the site's dump"""

    def __init__(self, game, site):
        self.game = game
        self.ids = {}
        for name in ('Units.json', 'Spells.json', 'StructureUpgrades.json'):
            for e in read(site, name):
                if e.get('resid') is not None: self.ids.setdefault(hexid(e['resid']), e['id'])
        self.warn, self.set = [], None

    def spell_giving(self, upgrade):
        """the site's spell that gives a TUnitUpgrade: of the nearest holders that are one (up to 5 links), a unit
        enchantment (TSustainedSpecialOperationR) first: Summon Lesser Tide Spirit holds Staves of Mist's too"""
        front, seen = [upgrade], {upgrade}
        for depth in range(5):
            held, nxt, found = holders(self.game, front), [], set()
            for x in front:
                for y in held.get(x, []):
                    if y in self.ids and self.game.cls(y) != 'TBaseUnitR': found.add(y)
                    if y not in seen: seen.add(y); nxt.append(y)
            if found:
                best = sorted(found, key=lambda y: (self.game.cls(y) != 'TSustainedSpecialOperationR', y))
                if len(found) > 1 and self.game.cls(best[1]) == self.game.cls(best[0]):
                    self.warn.append('%s: several spells give %s (%s)' % (self.set, self.game.name(upgrade),
                                     ', '.join(self.ids[y] for y in best)))
                return self.ids[best[0]]
            front = nxt
        return None

    def __call__(self, upgrade):
        if upgrade not in self.game.raw:
            self.warn.append('%s names an upgrade the game lacks (%s)' % (self.set, upgrade))
            return None
        f = fields(self.game.node(upgrade))
        kind = value(f.get('field_1'))
        if kind not in KIND: return None
        field, key = KIND[kind]
        got = None
        for n, i in refs(f.get(field)):
            if i not in self.game.raw:
                self.warn.append('%s names %s, which the game lacks' % (self.game.name(upgrade), n))
            elif kind == '9':
                got = msgid(fields(self.game.node(i)).get('Screen Name'))
            elif kind == '3':
                got = self.spell_giving(i)
                if not got: self.warn.append('%s: no spell gives %s' % (self.game.name(upgrade), n))
            else:
                got = self.ids.get(i)
                if not got: self.warn.append('%s: the site lacks %s (%s)' % (self.game.name(upgrade), n, self.game.cls(i)))
        return (key, got) if got else None


def items(node):
    """the entries of a list node"""
    return node[1] if node and node[0] == 'l' else []


def by_kind(resolved):
    """[(key, id)] -> [{key: "id, id"}] in the site's order, each id once"""
    groups = {}
    for key, got in resolved:
        if got not in groups.setdefault(key, []): groups[key].append(got)
    return [{k: ', '.join(groups[k])} for k in ORDER if k in groups]


def affinity_of(game, upgrade, texts):
    """the affinity an Affinity Side Property upgrade gives: its side properties' affinity's name"""
    # a THouseUpgrade has two fields named Entries: the side properties are the first's
    entries = [i for lab, own, node in game.node(upgrade)[2] if lab == 'Entries' for n, i in refs(node)]
    for i in entries:
        if i not in game.raw or game.cls(i) != 'TSideAffinityGiverProperty': continue
        for attr in items(fields(fields(game.node(i)).get('Affinities')).get('Attributes')):
            for m, a in refs(fields(attr).get('Attribute')):
                name = plain(texts.get(msgid(fields(game.node(a)).get('Screen Name')), '')) if a in game.raw else ''
                if name: return re.sub(r' Affinity$', '', name)
    return None


def city_tiers(game):
    """a set tier's name -> the tiers of free city whose House Tier Setting lists it in its Upgrade Tiers. A dwelling's
    setting is Tier -1 and takes ALL; Random lists none. Tier I's has no Tier, its default: its Screen Name says it
    (TIERS_UNITPROPERTIES@TIER_NAMES@TIER_1)"""
    out = {}
    for rid in game.of_class('THouseTierSetting'):
        f = fields(game.node(rid))
        tier = value(f.get('Tier'))
        if tier is None:
            m = re.search(r'@TIER_(\d+)$', msgid(f.get('Screen Name')) or '')
            tier = m and m.group(1)
        if not tier or int(tier) < 1: continue
        for n, i in refs(f.get('Upgrade Tiers')): out.setdefault(n, set()).add(int(tier))
    return {n: sorted(t) for n, t in out.items()}


def build(game, site, texts):
    resolve = Resolver(game, site)
    tiers = city_tiers(game)
    out = []
    for rid in game.of_class('THouseUpgradeSetSettings'):
        f = fields(game.node(rid))
        resolve.set = game.name(rid)
        name, desc = msgid(f.get('Screen Name')), msgid(f.get('Screen Description'))
        held = set(tags(f.get('Tags')))
        if 'HouseUpgradeSet.CultureHouse' in held: kind = 'culture'
        elif value(f.get('Type')) == 'Thematic' and any(t.startswith('HouseUpgradeSet.') for t in held): kind = 'thematic'
        else: kind = 'dwelling'
        e = {'id': snake(texts.get(name, game.name(rid))), 'kind': kind}
        if dlc_of(game, rid): e['DLC'] = dlc_of(game, rid)
        e['name'], e['description'] = name, desc
        tier = [n for n, i in refs(f.get('Tier'))]
        if tier and not tier[0].endswith(' - ALL'):
            e['tier'] = tier[0].rsplit(' - ', 1)[-1]
            e['city_tiers'] = tiers.get(tier[0], [])
            if not e['city_tiers']: resolve.warn.append('no free city takes %s\'s tier' % game.name(rid))
        points = value(f.get('Recruitment Points'))
        if points and points != '0': e['rally'] = int(points)
        mandatory = []
        entries = fields(f['Mandatory']).get('Entries') if f.get('Mandatory') else None
        for entry in items(entries):
            picks = [i for n, i in refs(fields(entry).get('Pick One'))]
            if kind == 'dwelling' and value(fields(entry).get('Name')) == 'Affinity Side Property':
                for p in picks: e['affinity'] = affinity_of(game, p, texts) or e.get('affinity')
            got = [r for r in (resolve(p) for p in picks) if r]
            if got: mandatory.append(by_kind(got)[0] if len(by_kind(got)) == 1 else dict(kv for d in by_kind(got) for kv in d.items()))
        e['mandatory'] = mandatory
        e['upgrades'] = by_kind([r for r in (resolve(i) for n, i in refs(f.get('Upgrades'))) if r])
        out.append(e)
    # a name two sets share (a Pirate Dwelling personality's two affinities): the id says the affinity
    shared = {i for i in (e['id'] for e in out) if sum(x['id'] == i for x in out) > 1}
    for e in out:
        if e['id'] in shared and e.get('affinity'): e['id'] += '_' + snake(e['affinity'])
    ids = [e['id'] for e in out]
    for i in sorted({i for i in ids if ids.count(i) > 1}): resolve.warn.append('two sets are named %s' % i)
    out.sort(key=lambda e: (SECTIONS.index(e['kind']), plain(texts.get(e['name'], e['id'])).lower(), e['id']))
    return out, resolve.warn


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
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    out, warn = build(Game(cfg, acp), site, texts)
    path = os.path.join(site, 'Data', 'GEN', 'FreeCities.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d sets -> %s' % (len(out), path))
    for k in SECTIONS:
        print('  %s: %s' % (k, ', '.join(e['id'] for e in out if e['kind'] == k)))
    print('  units: %d' % len({u for e in out for part in (e['mandatory'], e['upgrades']) for d in part
                               for u in d.get('units', '').split(', ') if u}))
    for w in warn: print('  ', w)


if __name__ == '__main__':
    main()
