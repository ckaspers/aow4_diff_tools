"""City tree links for an aow4db-style website: which city building follows which, and which culture,
sub-culture or tome it belongs to, read from the live game, with a mod on top if one is given.

    python citytree.py --site PATH [--out PATH] [--acp MOD.acp | --no-mod]

Run it after copying a new DUMPALL dump into the website: it reads the site's
Data/EN/StructureUpgrades.json and Data/EN/Tomes.json, and writes Data/GEN/CityTreeLinks.json, and beside
it StructurePredictions.json: the resids of every structure whose Show Prediction is off, each one's Help Text, the
units each structure unlocks, and those each society trait (traits, by the dump's trait id) and hero skill (skills) unlocks,
the structures no player can get (unobtainable, {resid: why}), and the province improvements by the game's kinds and the
lines an income picker starts (improvements: the Province Improvements page's tabs, see improvements()).
The site folder is --site, else config.json's "site". The mod is --acp, else the first .acp in the
Mods folder; --no-mod (or no mod installed) reads the game alone.

The output holds links and keys only; names, icons, costs and descriptions stay in the dump and are
looked up by resid (the resource id in decimal; the dump's "id" is not unique):

    roots       Town Hall I and Throne: the two things a city starts with. name = text id in all.json
    cultures    key (its giver's telemetry name), name (text id), parent culture key for a sub-culture, icon (the giver's
                Icon: Icons/UnitIcons/<icon>.png); a culture, then its sub-cultures in the game's Display Order
    structures  resid, section (city / fortification / throne / tome), line (row group), th (Town Hall
                tier it needs), parents (resids or root keys, any of which may be present),
                cultures (keys that get it; empty for everyone), replaces (generic resids it takes
                the place of), variant (vampire: a ruler type's own, the Vampire Castle; wizard: what that
                swaps, the Wizard's Tower), tome (resid of the tome)

How the game links buildings (checked against the editor's data):
- RequiredStructureProperties / MustHaveStructureProperties on a structure upgrade name properties
  that other buildings grant in their Structure Properties: those buildings are its parents.
- Each culture and sub-culture has a City Settings resource (TCityCultureSettingsR) whose
  StructureUpgradeReplacementList swaps a generic building for its own.
- TPropertyUnlockSettings unlock buildings for a player property: a tome skill, a sub-culture, ...
- City Core (TCityR) lists the generic buildings a city can build; a generic one missing there is
  abandoned.
"""
import argparse, datetime, json, os, re, sys

import aow4diff, acpread, tooltips
from decode import Decoder

# properties a city has from the start: the two roots of the tree
ROOTS = {
    'town_hall_i_town_center': {'props': {'Tier 1 - Town Hall', 'Town Hall Tier 1 - Base City Level - ID'},
                                'name': 'CITYUPGRADES_STRATEGIC@CITY_PROVINCE_BASE_1@NAME',
                                'icon': 'ExtraIcons/town_hall_i_town_center'},
    'throne': {'props': {'Throne City ID', 'Transfer With Throne ID Property'},
               'name': 'COLONYUPGRADES_STRATEGIC@HQ@NAME', 'icon': 'Text/throne'},
}
ROOT_OF = {p: k for k, r in ROOTS.items() for p in r['props']}

# "Tier N - <family>" properties: the row a building sits in
LINES = [('Gold', 'gold'), ('Mana', 'mana'), ('Research', 'knowledge'), ('Food', 'food'),
         ('Structure Production', 'production'), ('Unit Production', 'draft'), ('Ocean', 'fish'),
         ('Lava', 'lava'), ('City Stability', 'stability'), ('Trade Structure', 'trade')]
# special city types and one-off sources the tree leaves out
SKIP_PACKS = re.compile(r'CityDefinition_Strategic_|CityUpgrades_Definitions_(EldritchRealms|ArchonProphecy)|RaceTraits_')


def fields(node):
    return {l: n for (l, owner, n) in node[2]} if node and node[0] == 'o' else {}

def refs(node):
    """[(name, id)] of the references in a list or single reference node"""
    if not node: return []
    if node[0] == 'r': return [(node[1], node[2])]
    if node[0] == 'l': return [(x[1], x[2]) for x in node[1] if x[0] == 'r']
    return []

def names(node): return [n.strip() for n, i in refs(node)]    # some property names end in a space

def value(node): return tooltips.unq(node) if node and node[0] == 'v' else None

def tags(node): return list(node[1]) if node and node[0] == 't' else []

def msgid(node): return value(fields(node).get('msgid')) or None

def snake(s): return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


class Game:
    """the game's resources, with a mod's packs and overrides on top when one is given"""
    def __init__(self, cfg, acp=None):
        self.dir = cfg['game']
        self.S = aow4diff.load_schema()
        self.D = Decoder(self.S)
        self.raw, self.pack = {}, {}
        self._node = {}
        for rel, full in aow4diff.scan_game(aow4diff.content_dir(cfg['game'])).items():
            if os.path.getsize(full) > 8_000_000: continue
            self._add(open(full, 'rb').read(), rel)
        if not acp: return
        packs = os.path.join(os.path.dirname(acp), 'Packs')
        if os.path.isdir(packs):
            for f in os.listdir(packs):
                if f.lower().endswith('.rpk'): self._add(open(os.path.join(packs, f), 'rb').read(), 'MOD/' + f)
        for o in acpread.mod_overrides(open(acp, 'rb').read())[1]:
            if not o['id']: continue
            if o['raw']: self.raw[o['id']] = o['raw']
            else: self.raw.pop(o['id'], None)

    def _add(self, b, rel):
        for raw in aow4diff.pack_items(b)[0]:
            cid, rid, name = aow4diff.res_head(raw)
            if rid: self.raw[rid] = raw; self.pack[rid] = rel

    def cls(self, rid): return self.S.name(aow4diff.res_head(self.raw[rid])[0])

    def name(self, rid): return aow4diff.res_head(self.raw[rid])[2] or ''

    def node(self, rid):
        if rid not in self._node: self._node[rid] = self.D.resource(self.raw[rid])[1]
        return self._node[rid]

    def of_class(self, cls):
        return [r for r in self.raw if self.cls(r) == cls]


def income(game, rid):
    """[[resource, value]] of an income property, values that are not 0"""
    out = []
    def walk(n):
        if not n: return
        if n[0] == 'o':
            f = {l: v for (l, o, v) in n[2]}
            if 'Resource' in f and 'Value' in f and value(f['Value']) not in (None, '0', '0.0'):
                r = refs(f['Resource'])
                res = game.name(r[0][1]) if r and r[0][1] in game.raw else (r[0][0] if r else value(f['Resource']))
                out.append([res, int(float(value(f['Value'])))])
            for (l, o, v) in n[2]: walk(v)
        elif n[0] == 'l':
            for x in n[1]: walk(x)
    walk(game.node(rid))
    return out


def hexid(resid): return '%016X' % (int(resid) & 0xFFFFFFFFFFFFFFFF)


def build(game, site):
    warn = []
    dump = json.load(open(os.path.join(site, 'Data', 'EN', 'StructureUpgrades.json'), encoding='utf-8-sig'))
    tomes = json.load(open(os.path.join(site, 'Data', 'EN', 'Tomes.json'), encoding='utf-8-sig'))
    tome_of = {s['upgrade_slug']: str(t['resid']) for t in tomes for s in t.get('skills', []) if s.get('upgrade_slug')}

    # ---- the city buildings the website shows ----
    B = {}
    for e in dump:
        if e.get('is_sector_upgrade') or not e.get('icon'): continue
        rid = hexid(e['resid'])
        if rid not in game.raw or game.cls(rid) != 'TStructureUpgradeR':
            warn.append('not in the game or the mod: %s (%s)' % (e['id'], e['resid'])); continue
        f = fields(game.node(rid))
        uname = game.name(rid)
        # outposts aren't cities; the Hero Cap buildings and the Hut's Forager's Market are abandoned
        # but still in the game
        if uname.startswith(('Outpost -', '(Unused)', 'Hero Cap -', 'Hut -')) or SKIP_PACKS.search(game.pack[rid]): continue
        # a property nothing grants: how the game (and the mod) switches a building off
        if any('Unreachable' in p for p in names(f.get('MustHaveStructureProperties')) + names(f.get('RequiredStructureProperties'))):
            continue
        B[rid] = {'resid': str(e['resid']), 'id': e['id'], 'uname': uname, 'pack': game.pack[rid],
                  'req': names(f.get('RequiredStructureProperties')),
                  'must': names(f.get('MustHaveStructureProperties')),
                  # "<building> - ID" properties are granted as colony properties
                  'gives': names(f.get('Structure Properties')) + names(f.get('Colony Properties')),
                  'side': names(f.get('RequiredSideProperties')),
                  'requisites': names(f.get('Requisites')),
                  'city_tier': value(f.get('IsCityTierUpgrade')) == 'true',
                  # it needs an Affinity (a hero attribute whose Requisites hold Affinity Requisite): the Wizard's Tower's
                  # Bolstering Matrices and Amplifier Lenses, the Focus Crystals
                  'affinity': any('Affinity Requisite' in names(fields(game.node(i)).get('Requisites'))
                                  for n, i in refs(f.get('RequiredHeroAttributeDefinitionLink')) if i in game.raw),
                  'tags': tags(f.get('Tags')), 'cultures': [], 'replaces': []}

    # ---- unlocks by player property (tome skills, sub-cultures) ----
    unlocked_by = {}
    for r in game.of_class('TPropertyUnlockSettings'):
        f = fields(game.node(r))
        prop = (names(f.get('Property')) or [None])[0]
        for n, i in refs(f.get('Structure Upgrades')):
            if i in B: unlocked_by.setdefault(i, []).append((prop, game.pack[r]))

    # ---- cultures ----
    # a culture's and a sub-culture's giver (TFactionPropertyGiver): its key, the telemetry name (the culture's name
    # when that is at its default), its name and icon; a sub-culture's parent, and its place among its culture's in the
    # game's Display Order, as the faction creation shows them (unitextras.subculture_givers)
    from unitextras import subculture_givers
    parent_of, sub_rank = {}, {}
    for culture, subs in subculture_givers(game):
        for n, sub in enumerate(subs): parent_of[sub], sub_rank[sub] = culture, n
    cultures = {}
    def giver(rid):
        f = fields(game.node(rid))
        tele = value(f.get('TelemetryName')) or re.sub(r' Culture - Faction Property Giver$', '', game.name(rid))
        return snake(tele), msgid(f.get('Screen Name')), (refs(f.get('Icon')) or [(None, None)])[0][1]
    def culture(rid):
        """the key of a culture or sub-culture by its giver, made an entry of cultures"""
        key, name, icon = giver(rid)
        parent = giver(parent_of[rid])[0] if rid in parent_of else None
        if parent: culture(parent_of[rid])
        cultures.setdefault(key, {'key': key, 'name': name, 'parent': parent, 'icon': icon, 'rank': sub_rank.get(rid, 0)})
        return key
    # the player property a sub-culture gives (its Unlock Property), which its own buildings are unlocked by (Primal's
    # animal temples, which have no City Settings)
    sub_of_prop = {n.strip(): r for r in game.of_class('TFactionPropertyGiver') if value(fields(game.node(r)).get('Type')) == 'SubCulture'
                   for n, i in refs(fields(game.node(r)).get('Unlock Property'))}
    for r in game.of_class('TCityCultureSettingsR'):
        s = fields(fields(game.node(r)).get('Settings'))
        c = refs(s.get('Culture Link'))
        if not c or not c[0][1] or c[0][1] not in game.raw: warn.append('culture settings without a culture: ' + game.name(r)); continue
        key = culture(c[0][1])
        sub = refs(s.get('Sub Culture Link'))
        if sub and sub[0][1] in game.raw: key = culture(sub[0][1])
        rl = fields(s.get('StructureUpgradeReplacementList'))
        ups = rl.get('Upgrades')
        for it in (ups[1] if ups and ups[0] == 'l' else []):
            g = fields(it)
            generic = refs(g.get('UpgradeLink'))
            for k, v in g.items():
                if not k.startswith('Replace'): continue
                for n, target in refs(v):
                    if target not in B: continue
                    if key not in B[target]['cultures']: B[target]['cultures'].append(key)
                    for gn, gi in generic:
                        if gi and str(int(gi, 16)) not in B[target]['replaces']: B[target]['replaces'].append(str(int(gi, 16)))

    # ---- a ruler type's own throne buildings ----
    # a ruler type (THeroMainType) swaps throne buildings for its own (StructureUpgradeReplacementList: the Elder Vampire's
    # and the Vampire Hybrid's Vampire Castle for the Wizard's Tower); a ruler template (TLordTypeTemplate) gives Side
    # Properties that unlock more of its own (Vampire Castle - Side Unlock: Desecration Chambers, Laboratory). The page's
    # variants: 'vampire' those, 'wizard' what they swap, shown when the ruler isn't one
    swapped, ruler_own = set(), set()
    for r in game.of_class('THeroMainType'):
        rl = fields(game.node(r)).get('StructureUpgradeReplacementList')
        for it in (rl[1] if rl and rl[0] == 'l' else []):
            g = fields(it)
            swapped.update(i for n, i in refs(g.get('UpgradeLink')))
            ruler_own.update(i for k, v in g.items() if k.startswith('Replace') for n, i in refs(v))
    lord_props = {n.strip() for r in game.of_class('TLordTypeTemplate') for n, i in refs(fields(game.node(r)).get('Side Properties'))}
    ruler_own.update(rid for rid in B if any(p in lord_props for p, pk in unlocked_by.get(rid, [])))

    # ---- what each building belongs to ----
    for rid, b in B.items():
        props = [p for p, pk in unlocked_by.get(rid, [])] + b['side']
        tome_pack = re.search(r'/Tome_', b['pack']) or any(re.search(r'/Tome_', pk) for p, pk in unlocked_by.get(rid, []))
        if tome_pack:
            b['section'] = 'tome'
            b['tome'] = tome_of.get(b['id'])
            if not b['tome']: warn.append('tome building without a tome in Tomes.json: ' + b['id'])
            continue
        subs = [culture(sub_of_prop[p]) for p in props if p in sub_of_prop]
        if subs and not b['cultures']: b['cultures'] = sorted(set(subs))
        m = re.search(r'/Culture_(\w+)\.rpk', b['pack'])
        if m and not b['cultures']:
            if b['city_tier'] and not b['req']: b['skip'] = True; continue    # tier-1 keeps of free cities
            b['cultures'] = [m.group(1).lower()]
        allreq = b['req'] + b['must']
        if any(p in ROOT_OF and ROOT_OF[p] == 'throne' for p in allreq) or rid in ruler_own:
            b['section'] = 'throne'
            b['variant'] = 'vampire' if rid in ruler_own else 'wizard' if rid in swapped else None
        elif b['cultures'] and not b['replaces'] and any(re.match(r'^City Tier \d - .* - ID$', p) for p in allreq):
            # a culture's own building on its town hall (Shrine of the Wargod), even when it defends
            b['section'] = 'city'
        elif ('Defense Structure' in b['gives'] or 'Fortification Building Requisite' in b['requisites']
              or any(t.startswith('Economy.ResourceType.Defense') for t in b['tags'])):
            b['section'] = 'fortification'
        else:
            b['section'] = 'city'
    # City Core lists the buildings every city can build; one that is on no culture's or unlock's list
    # and not there either is abandoned but still in the game (Woodworker, Forester's Guild).
    # A ruler type brings its own in its own way (the Vampire Castle)
    core = [r for r in game.of_class('TCityR') if game.name(r) == 'City Core']
    offered = {i for r in core for n, i in refs(fields(fields(fields(game.node(r)).get('field_8')).get('field_2')).get('Upgrades'))}
    if not offered: warn.append('City Core lists no buildings: abandoned ones are not left out')
    for rid, b in B.items():
        if (offered and rid not in offered and rid not in unlocked_by and not b['cultures']
                and b.get('section') != 'tome' and rid not in ruler_own):
            b['skip'] = True
    B = {r: b for r, b in B.items() if not b.get('skip')}

    # ---- parents: who grants the properties a building needs ----
    gives = {}
    for rid, b in B.items():
        for p in b['gives']: gives.setdefault(p, []).append(rid)
    def tier_of(p):
        """(N, family) of a "Tier N - <family>" property, else None"""
        m = re.match(r'^"?Tier (\d) - (.+?)"?$', p)
        return (int(m.group(1)), m.group(2)) if m else None
    def th_of(p):
        m = (re.match(r'^Tier (\d) - Town Hall$', p) or re.match(r'^Town Hall Tier (\d) - Base City Level - ID$', p)
             or re.match(r'^City Tier (\d) - .* - ID$', p))
        return int(m.group(1)) if m else None
    for rid, b in B.items():
        tiers = [th_of(p) for p in b['req'] + b['must'] if th_of(p)]
        if b['city_tier']:
            t = [int(x[-1]) for x in b['tags'] if re.match(r'Worldmap\.Tier\.T\d$', x)]
            tiers += t
        b['th'] = max(tiers) if tiers else None
        if b['section'] == 'tome': b['parents'] = []; continue
        def providers(props, townhall):
            out = []
            for p in props:
                if p in ROOT_OF or (th_of(p) is not None) != townhall: continue
                out += [g for g in gives.get(p, []) if g != rid]
                if not gives.get(p) and not townhall and not p.endswith('Player Property'):
                    warn.append('%s needs %r, which no building grants' % (b['id'], p))
            return out
        # of "Tier N - <family>" requirements only the highest N counts: a mod can raise MustHave to
        # tier 2 while Required still says tier 1 (Soul Forge), and then tier 2 is the real gate
        top = {}
        for p in b['req'] + b['must']:
            t = tier_of(p)
            if t: top[t[1]] = max(top.get(t[1], 0), t[0])
        def gate(props): return [p for p in props if not tier_of(p) or tier_of(p)[0] == top[tier_of(p)[1]]]
        req, must = gate(b['req']), gate(b['must'])
        # the building it upgrades from, else what it needs besides; town halls only when that is all
        par = (providers(req, False) or providers(must, False)
               or providers(req, True) or providers(must, True)
               or [ROOT_OF[p] for p in b['req'] + b['must'] if p in ROOT_OF]
               or ['throne' if b['section'] == 'throne' else 'town_hall_i_town_center'])
        b['parents'] = list(dict.fromkeys(B[p]['resid'] if p in B else p for p in par))

    # ---- row groups ----
    def line_of(b):
        if b['city_tier']: return 'townhall'
        if b['section'] == 'throne':
            return 'affinity' if b['affinity'] else 'tower'
        if b['section'] != 'city': return b['section']
        fam = [m.group(1) for p in b['gives'] + b['req'] for m in [re.match(r'^Tier \d - (.+)$', p)] if m]
        for f, l in LINES:
            if f in fam: return l
        return None
    for b in B.values(): b['line'] = line_of(b)
    by_resid = {b['resid']: b for b in B.values()}
    for _ in range(4):
        for b in B.values():
            if b['line'] is None:
                # a culture's special building hangs off a town hall but is no town hall itself
                b['line'] = next((by_resid[p]['line'] for p in b['parents'] if p in by_resid
                                  and by_resid[p]['line'] not in (None, 'townhall')), None)
    for b in B.values():
        if b['line'] is None: b['line'] = 'special'

    out = []
    for b in sorted(B.values(), key=lambda b: (b['section'], b['line'], b['th'] or 0, b['id'])):
        o = {k: b[k] for k in ('resid', 'section', 'line', 'th', 'parents')}
        for k in ('cultures', 'replaces', 'variant', 'tome'):
            if b.get(k): o[k] = b[k]
        out.append(o)
    # a root is a structure too ("Town Hall Tier 1 - Base City Level", "Throne City Upgrade"): its income, description and
    # help text, which the dump leaves out for Town Hall I
    by_name = {}
    for rid in game.of_class('TStructureUpgradeR'):
        f = fields(game.node(rid))
        by_name.setdefault(msgid(f.get('Screen Name')), (rid, f))
    roots = []
    for k, r in ROOTS.items():
        root = {'key': k, 'name': r['name'], 'icon': r['icon']}
        if r['name'] in by_name:
            rid, f = by_name[r['name']]
            root['income'] = [x for p in ('Structure Properties', 'Colony Properties', 'Sector Properties')
                              for n, i in refs(f.get(p)) if i in game.raw for x in income(game, i)]
            for field, key in (('Screen Description', 'description'), ('Help Text', 'help')):
                if msgid(f.get(field)): root[key] = msgid(f.get(field))
        roots.append(root)
    # a culture, then its sub-cultures in the game's order
    ordered = sorted(cultures.values(), key=lambda c: (c['parent'] or c['key'], c['parent'] is not None, c['rank'], c['key']))
    return {'roots': roots, 'cultures': [{k: v for k, v in c.items() if k != 'rank'} for c in ordered], 'structures': out}, warn, B


# what the data doesn't tell, from the maintainer: units no player can get, though a structure still unlocks them
UNUSED_UNITS = {'ram_warship': 'Not in use (the Shipyard unlocks it)', 'ballista_warship': 'Not in use (the Grand Wharf unlocks it)'}
# structures no player can get, by the dump's id, though the data can't tell it (2026-12-23, the maintainer: "leave Magic Ruins
# out of Search"): Magic Ruins is what pillaging a Magic Victory structure leaves, which no player can build, but its operation
# (Operation: Pillage Magic Victory Structure) says what it pillages in a script
UNOBTAINABLE = {'magic_ruins': 'Left by pillaging a Magic Victory structure, which no player can build'}


def units_needing(game, site):
    """{property id: [units]}: a unit's Required Structure Properties names the properties that let a city draft it, any one
    of them, which a structure, a society trait or an artifact grants (Clay Forge grants "Clay Arbalest - Structure Property").
    UNUSED_UNITS are left out"""
    unit_of = {hexid(u['resid']): u for u in json.load(open(os.path.join(site, 'Data', 'EN', 'Units.json'), encoding='utf-8-sig'))
               if u['id'] not in UNUSED_UNITS}
    needed_by = {}
    for r in game.of_class('TBaseUnitR'):
        if r not in unit_of: continue
        for n, i in refs(fields(game.node(r)).get('Required Structure Properties')): needed_by.setdefault(i, []).append(unit_of[r])
    return needed_by


def units_of(props, needed_by):
    """the ids of the units the properties unlock, by tier"""
    us = {u['id']: u for i in props for u in needed_by.get(i, [])}
    return [u['id'] for u in sorted(us.values(), key=lambda u: int(u['tier']))]


def every_city(game):
    """the properties every city has from its Town Hall or Throne: Tier 1 - Unit Production (the culture's units) and the
    walls' siege towers, no unlock"""
    return {i for r in game.of_class('TStructureUpgradeR') if re.match(r'Town Hall|Throne City', game.name(r))
            for k in ('Colony Properties', 'Structure Properties') for n, i in refs(fields(game.node(r)).get(k))}


def structure_extras(game, site):
    """what the dump leaves out of every structure (sector upgrades too):
    hidden  resids of those whose Show Prediction is off: the game shows their description alone, without the
            effects it predicts (Merchants' Guild)
    help    {resid: msgid} of their Help Text, the yellow line at the foot of the tooltip ("Use mana to cast Spells")
    units   {resid: [unit ids]} of the structures that unlock units (units_needing): province improvements in their Colony
            Properties, city structures too (Vampire Castle: Soul Forge's bats). What every city gets from its Town Hall or Throne is
            no unlock: Tier 1 - Unit Production (the culture's units) and the walls' siege towers"""
    dump = json.load(open(os.path.join(site, 'Data', 'EN', 'StructureUpgrades.json'), encoding='utf-8-sig'))
    needed_by = units_needing(game, site)
    granted = lambda f: [i for n, i in refs(f.get('Colony Properties')) + refs(f.get('Structure Properties'))]
    city = every_city(game)
    hidden, help_texts, unlocks = set(), {}, {}
    for e in dump:
        rid = hexid(e['resid'])
        if rid not in game.raw or game.cls(rid) != 'TStructureUpgradeR': continue
        f = fields(game.node(rid))
        if value(f.get('Show Prediction')) == 'false': hidden.add(str(e['resid']))
        if msgid(f.get('Help Text')): help_texts[str(e['resid'])] = msgid(f.get('Help Text'))
        us = units_of([i for i in granted(f) if i not in city], needed_by)
        if us: unlocks[str(e['resid'])] = us
    return (sorted(hidden, key=int), dict(sorted(help_texts.items(), key=lambda x: int(x[0]))),
            dict(sorted(unlocks.items(), key=lambda x: int(x[0]))))


def unobtainable(game, site):
    """{resid: why} of the dump's structures no player can get (2026-12-21, the maintainer: "All unobtainable structures
    should be excluded"), which the site's Search leaves out:
    - one needing a property nothing gives, in its MustHave, Required or Required Side Properties: what only the
      structures needing it hold ("Hero Cap Structure Unlock - Player Property": the Hero Cap buildings), or one named so
      (`Wizard Tower - Unreachable Player Property`, how the game and the mod switch a building off: the Focus Crystals, the
      Rooms of Recall, the Wood Conjurer)
    - a structure nothing names: the game offers city buildings by lists (City Core, a culture's City Settings, an unlock,
      a dwelling's City Core, an operation, an event) and province improvements by an unlock (TPropertyUnlockSettings),
      so one on none is no longer built (Woodworker, Forester's Guild, the Outpost Teleporter, whose operation builds the
      Teleporter improvement; the Magic Victory structures, its Seeds, Roots and Hearts, 2026-12-23 the maintainer:
      "Seeds/Roots/Hearts are all old mechanics", a Magic Victory now being won by binding Gold Ancient Wonders and casting
      an Age spell)
    - one of UNOBTAINABLE, the maintainer's, which the data can't tell: Magic Ruins, what pillaging a Magic Victory structure
      leaves, as its operation says what it pillages in a script
    The ids are found in the resources' raw data (spells.holders), as a script's links aren't decoded."""
    from spells import holders, OUT_OF_REACH
    dump = json.load(open(os.path.join(site, 'Data', 'EN', 'StructureUpgrades.json'), encoding='utf-8-sig'))
    S = {hexid(e['resid']): e for e in dump if hexid(e['resid']) in game.raw and game.cls(hexid(e['resid'])) == 'TStructureUpgradeR'}
    needs = {rid: [(n.strip(), i) for k in ('MustHaveStructureProperties', 'RequiredStructureProperties', 'RequiredSideProperties')
                   for n, i in refs(fields(game.node(rid)).get(k)) if i in game.raw] for rid in S}
    held = holders(game, list(S) + list({i for ps in needs.values() for n, i in ps}))
    out = {}
    for rid, e in S.items():
        for n, i in needs[rid]:
            if OUT_OF_REACH.search(n) or all(h in needs and (n, i) in needs[h] for h in held.get(i, ())):
                out[str(e['resid'])] = 'Needs %s, which nothing gives' % n
                break
        else:
            if not held.get(rid):
                out[str(e['resid'])] = 'Nothing builds it'
    for e in dump:
        if e['id'] in UNOBTAINABLE: out[str(e['resid'])] = UNOBTAINABLE[e['id']]
    return dict(sorted(out.items(), key=lambda x: int(x[0])))


def improvements(game, site, off):
    """the Province Improvements page's tabs and the lines in them (2026-12-23, the maintainer: "add Beacon of Unity and the
    Monuments"):
    kinds   the kinds the game sorts its province improvements in, the TStructureSpecializationProperty in their Structure
            Properties (Specialization Property: Farm Base, Monument Base, Victory Structure), in the order the game made
            them (by id). Each has key (its name less "Specialization Property: " and " Base"), name (its Screen Name, a
            msgid: "<farms></farms> Farm"; Victory Structure has none) and resids: the dump's improvements of that kind a
            player can build, so none in unobtainable (off: the Magic Victory structures). Ruins have no kind
    lines   the choices an income picker offers (TStructureUpgradeIncomePickerData: Monument I: Foundation's "Dedicate to
            Shadow Affinity", needing 3 Shadow), in their Sorting Priority. Each has name (its Screen Name, a msgid) and
            resids: the improvements that follow it, those needing a property it gives, then those needing what they give
            (that affinity's Monument II, III and IV)"""
    dump = json.load(open(os.path.join(site, 'Data', 'EN', 'StructureUpgrades.json'), encoding='utf-8-sig'))
    S = {hexid(e['resid']): str(e['resid']) for e in dump
         if e.get('is_sector_upgrade') and hexid(e['resid']) in game.raw and str(e['resid']) not in off}
    is_kind = lambda i: i in game.raw and game.cls(i) == 'TStructureSpecializationProperty'
    props = lambda rid, k: [i for n, i in refs(fields(game.node(rid)).get(k))]
    kinds = {}
    for rid in S:
        kind = next((i for i in props(rid, 'Structure Properties') if is_kind(i)), None)
        if kind: kinds.setdefault(kind, []).append(S[rid])
    out = {'kinds': [{'key': re.sub(r'^Specialization Property: | Base$', '', game.name(i).strip()),
                      'name': msgid(fields(game.node(i)).get('Screen Name')), 'resids': sorted(rs, key=int)}
                     for i, rs in sorted(kinds.items())], 'lines': []}
    # a kind is no step of a line: what needs one is no upgrade of what has it
    needs = {rid: set(props(rid, 'RequiredStructureProperties')) for rid in S}
    gives = {rid: {i for i in props(rid, 'Structure Properties') if not is_kind(i)} for rid in S}
    lines = []
    for c in game.of_class('TStructureUpgradeIncomePickerData'):
        f = fields(game.node(c))
        have, line = set(props(c, 'Structure Properties')), []
        while True:
            step = [rid for rid in S if rid not in line and needs[rid] & have]
            if not step: break
            line += step
            have = set().union(*(gives[rid] for rid in step))
        if line: lines.append((int(value(f.get('Sorting Priority')) or 0), {'name': msgid(f.get('Screen Name')), 'resids': [S[r] for r in line]}))
    out['lines'] = [l for p, l in sorted(lines, key=lambda x: x[0])]
    return out


def trait_units(game, site):
    """{trait id: [unit ids]} of the society traits that unlock units, by their Side and Colony Properties (Tidecallers:
    "Structure Prop - Tidecallers", which water units need). The dump's trait is found by its icon"""
    needed_by = units_needing(game, site)
    by_icon = {t['icon']: t['id'] for t in json.load(open(os.path.join(site, 'Data', 'EN', 'Traits.json'), encoding='utf-8-sig'))}
    out = {}
    for r in game.of_class('TRaceTrait'):
        f = fields(game.node(r))
        icon = (refs(f.get('Icon Link')) or [(None, None)])[0][1]
        us = units_of([i for k in ('Side Properties', 'Colony Properties', 'RaceProperties') for n, i in refs(f.get(k))], needed_by)
        if us and icon in by_icon: out[by_icon[icon]] = us
    return dict(sorted(out.items()))


def skill_units(game, site):
    """{hero skill id: [unit ids]} of the hero skills whose Side Properties let the empire's cities draft units (Ascension:
    Living Spider Nest's five spiders, Rosebound Noble's Rose Knight), found in the dump by resid"""
    needed_by = units_needing(game, site)
    out = {}
    for s in json.load(open(os.path.join(site, 'Data', 'EN', 'HeroSkills.json'), encoding='utf-8-sig')):
        rid = hexid(s['resid'])
        if rid not in game.raw: continue
        us = units_of([i for n, i in refs(fields(game.node(rid)).get('Side Properties'))], needed_by)
        if us: out[s['id']] = us
    return dict(sorted(out.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--out', help='output file (default: <site>/Data/GEN/CityTreeLinks.json)')
    ap.add_argument('--acp', help='the mod (default: the first .acp in the Mods folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or (aow4diff.mod_acps(cfg) or [None])[0]
    game = Game(cfg, acp)
    data, warn, B = build(game, site)
    # a culture's icon is the game's, its giver's Icon, in the site's Icons/UnitIcons/<id>.png as the Units menu's
    # sub-culture icons (unitextras.py), written there if it isn't
    game.cfg = cfg
    from ancientwonders import GameIcons
    icons, folder = GameIcons(game), os.path.join(site, 'Icons', 'UnitIcons')
    for c in data['cultures']:
        if not (c['icon'] and icons.write([(None, c['icon'])], folder, c['icon'])):
            warn.append('no icon for the culture %s' % c['key'])
            c['icon'] = None
    data = {'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
            'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, **data}
    out = args.out or os.path.join(site, 'Data', 'GEN', 'CityTreeLinks.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write('\n')
    from collections import Counter
    print('%d buildings, %d cultures -> %s' % (len(data['structures']), len(data['cultures']), out))
    print('  by section:', dict(Counter(s['section'] for s in data['structures'])))
    print('  city rows:', dict(Counter(s['line'] for s in data['structures'] if s['section'] == 'city')))
    for w in dict.fromkeys(warn): print('  warning:', w)

    hidden, help_texts, unlocks = structure_extras(game, site)
    traits, skills = trait_units(game, site), skill_units(game, site)
    off = unobtainable(game, site)
    kinds = improvements(game, site, off)
    pred = os.path.join(os.path.dirname(out), 'StructurePredictions.json')
    with open(pred, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({k: data[k] for k in ('generated', 'build', 'mod')} | {'hidden': hidden, 'help': help_texts, 'units': unlocks,
                                                                       'traits': traits, 'skills': skills, 'unobtainable': off,
                                                                       'improvements': kinds},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d structures with Show Prediction off, %d with a help text; units unlocked by %d structures, %d society traits, %d hero skills;'
          ' %d no player can get -> %s' % (len(hidden), len(help_texts), len(unlocks), len(traits), len(skills), len(off), pred))
    print('  province improvements:', ', '.join('%s %d' % (k['key'], len(k['resids'])) for k in kinds['kinds']),
          '| lines:', ', '.join(str(len(l['resids'])) for l in kinds['lines']))


if __name__ == '__main__':
    main()
