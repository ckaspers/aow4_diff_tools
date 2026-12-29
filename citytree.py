"""City tree links for an aow4db-style website: which city building follows which, and which culture,
sub-culture or tome it belongs to, read from the live game, with a mod on top if one is given.

    python citytree.py --site PATH [--out PATH] [--acp MOD.acp | --no-mod]

Run it after copying a new DUMPALL dump into the website: it reads the site's
Data/EN/StructureUpgrades.json and Data/EN/Tomes.json, and writes Data/GEN/CityTreeLinks.json, and beside
it StructurePredictions.json: the resids of every structure whose Show Prediction is off, each one's Help Text, the
units each structure unlocks, and those each society trait (traits, by the dump's trait id) and hero skill (skills) unlocks,
the structures no player can get (unobtainable, {resid: why}), the province improvements by the game's kinds and the
lines an income picker starts (improvements: the Province Improvements page's tabs, see improvements()), the unit
tiers each town hall lets its city recruit (town_halls, see unit_tiers()), whose each culture's building is (cultures),
and the two structures the dump leaves out, Town Hall I and the Throne, written as the dump writes the others (starting,
see starting()), which the site adds to its list: Search finds them and the tree draws them as any building.
The site folder is --site, else config.json's "site". The mod is --acp, else the first .acp in the
Mods folder; --no-mod (or no mod installed) reads the game alone.

The output holds links and keys only; names, icons, costs and descriptions stay in the dump and are
looked up by resid (the resource id in decimal; the dump's "id" is not unique):

    roots       Town Hall I and the Throne, the two things a city starts with (roots()): key (its resid) and section (city /
                throne); what they are is StructurePredictions.json's starting
    lines       the city section's rows, the game's upgrade chains (see build's row groups), in the game's order: key,
                resource (the text icon tag of what the chain's every building yields, null when none is: Ocean, Lava,
                Trade) and name (that resource's Name, a text id)
    affinities  the tome groups' affinities (affinities()): key, empire (the tomes' tag), name (text id)
    cultures    key (its giver's telemetry name), name (text id), parent culture key for a sub-culture, icon (the giver's
                Icon: Icons/UnitIcons/<icon>.png); a culture, then its sub-cultures in the game's Display Order
    structures  resid, section (city / fortification / throne / tome), line (row group), th (Town Hall
                tier it needs), parents (resids or root keys of what is on the tree, any of which may be present;
                a province improvement is never one: the Affinity Effigies, needing a Monument IV, have Town Hall I),
                cultures (keys that get it; empty for everyone), replaces (generic resids it takes
                the place of), variant (vampire: a ruler type's own, the Vampire Castle; wizard: what that
                swaps, the Wizard's Tower), tome (resid of the tome)

How the game links buildings (checked against the editor's data):
- RequiredStructureProperties / MustHaveStructureProperties on a structure upgrade name properties
  that other buildings grant in their Structure Properties: those buildings are its parents.
- Each culture and sub-culture has a City Settings resource (TCityCultureSettingsR) whose
  StructureUpgradeReplacementList swaps a generic building for its own.
- TPropertyUnlockSettings unlock buildings for a player property: a culture's or sub-culture's (its giver's Unlock
  Property), a tome skill's, a ruler's. A tome building needs (Required Side Properties) or is unlocked by a property a
  tome's skill's sub-skill gives (Side Properties); by id, as each tome has its own "Skill 6 - Player Property".
- City Core (TCityR) lists the generic buildings a city can build and starts with Town Hall I (Starting Upgrades); a
  generic one missing there is abandoned, or no city's (an outpost's, a dwelling's). The Global Settings name the Throne.
- A town hall is a City Tier Upgrade (IsCityTierUpgrade) of a Worldmap.Tier; what only town halls give marks a Town
  Hall tier. A fortification has the Defense tag (Economy.ResourceType.Defense). Upgrade chains are found by these
  links too; no property's name is read.
- What no player can get (unobtainable()) is left out.
"""
import argparse, datetime, json, os, re, sys
from collections import Counter

import aow4diff, acpread, tooltips
from decode import Decoder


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
        self.file = {}      # the file a resource was read from (a pack, the mod's .acp): what a picture drawn from it is older than
        self._node, self._cls, self._of_class = {}, {}, None
        for rel, full in aow4diff.scan_game(aow4diff.content_dir(cfg['game'])).items():
            if os.path.getsize(full) > 8_000_000: continue
            self._add(open(full, 'rb').read(), rel, full)
        if not acp: return
        packs = os.path.join(os.path.dirname(acp), 'Packs')
        if os.path.isdir(packs):
            for f in os.listdir(packs):
                if f.lower().endswith('.rpk'): self._add(open(os.path.join(packs, f), 'rb').read(), 'MOD/' + f, os.path.join(packs, f))
        for o in acpread.mod_overrides(open(acp, 'rb').read())[1]:
            if not o['id']: continue
            if o['raw']: self.raw[o['id']], self.file[o['id']] = o['raw'], acp
            else: self.raw.pop(o['id'], None)

    def _add(self, b, rel, full):
        for raw in aow4diff.pack_items(b)[0]:
            cid, rid, name = aow4diff.res_head(raw)
            if rid: self.raw[rid] = raw; self.pack[rid] = rel; self.file[rid] = full

    def cls(self, rid):
        if rid not in self._cls: self._cls[rid] = self.S.name(aow4diff.res_head(self.raw[rid])[0])
        return self._cls[rid]

    def name(self, rid): return aow4diff.res_head(self.raw[rid])[2] or ''

    def node(self, rid):
        if rid not in self._node: self._node[rid] = self.D.resource(self.raw[rid])[1]
        return self._node[rid]

    def of_class(self, cls):
        """the resources of a class, in the order they were read; sorted out once, the first time any is asked for"""
        if self._of_class is None:
            self._of_class = {}
            for r in self.raw: self._of_class.setdefault(self.cls(r), []).append(r)
        return list(self._of_class.get(cls, ()))


def income(game, rid, ids=False):
    """[[resource, value]] of an income property, values that are not 0; the resource by its id when ids"""
    out = []
    def walk(n):
        if not n: return
        if n[0] == 'o':
            f = {l: v for (l, o, v) in n[2]}
            if 'Resource' in f and 'Value' in f and value(f['Value']) not in (None, '0', '0.0'):
                r = refs(f['Resource'])
                res = ((r[0][1] if ids else game.name(r[0][1])) if r and r[0][1] in game.raw
                       else (r[0][0] if r else value(f['Resource'])))
                out.append([res, int(float(value(f['Value'])))])
            for (l, o, v) in n[2]: walk(v)
        elif n[0] == 'l':
            for x in n[1]: walk(x)
    walk(game.node(rid))
    return out


def hexid(resid): return '%016X' % (int(resid) & 0xFFFFFFFFFFFFFFFF)


def roots(game):
    """the two things a city starts with, the tree's roots: [{key (its resid), section, rid, props}]. Town Hall I is the
    Starting Upgrades of the city type that lists the buildings a city can build (City Core; a dwelling's City Core lists
    none, and starts with its own: the Umbral Dwelling's Rift Towers); the Throne the Global Settings' Throne City Upgrade
    (Throne Settings), which the throne city has. Its props are what it gives (Structure and Colony Properties) that no
    other structure does, which a building needing one hangs from: Town Hall Tier 1 - Base City Level - ID; Throne City ID,
    Transfer With Throne ID Property (not Defense - Walls - Enable Siege, which the walls give too)"""
    found = {}
    for r in game.of_class('TCityR'):
        f = fields(fields(fields(game.node(r)).get('field_8')).get('field_2'))
        if not refs(f.get('Upgrades')): continue
        for n, i in refs(f.get('Starting Upgrades')):
            if i in game.raw: found.setdefault(i, 'city')
    for r in game.of_class('TGameGlobalSettings'):
        for n, i in refs(fields(fields(game.node(r)).get('Throne Settings')).get('Throne City Upgrade')):
            if i in game.raw: found.setdefault(i, 'throne')
    def given(rid):
        f = fields(game.node(rid))
        return names(f.get('Structure Properties')) + names(f.get('Colony Properties'))
    elsewhere = {p for r in game.of_class('TStructureUpgradeR') if r not in found for p in given(r)}
    return [{'key': str(int(rid, 16)), 'section': section, 'rid': rid, 'props': {p for p in given(rid) if p not in elsewhere}}
            for rid, section in found.items()]


# the class (as decoded) of the property that gives a city Fortification Health, its field_1 ("Throne City -  Fortification
# Health": 10; 372 of the dump's 375 structures say "+10 Fortification Health" as theirs does, 2026-12-29)
FORTIFICATION_HEALTH = 'TBaseEmpireObjectiveEList'

# the order Town Hall I's tooltip has its income in, from the maintainer's screenshot (2026-12-29), by the resources'
# names in the files: not the Display Order, which 53 of the dump's 56 structures with several incomes in one property
# follow, and no other rule tried fits both
TOWN_HALL_INCOME = ['Unit Production', 'Happiness', 'Food', 'Structure Production']


def starting(game, mod):
    """Town Hall I and the Throne (roots()) as the dump writes the other structures, which it leaves out: id, resid, name,
    icon (its Icon Link, which main() writes to Icons/UpgradeIcons as <icon>.png), description, what it gives a city
    (prediction_description: Fortification Health, then the income in the resources' Display Order, as the dump lists a
    building's, Town Hall I's as TOWN_HALL_INCOME), no cost and nothing it needs. In the game's texts (income: "+120 Gold income", the resource's Hyperlink).
    The Throne has an owner, the Throne City: the Global Settings give it to that city alone (2026-12-29, the maintainer:
    "It's a real structure, but only one City (the Throne City) gets it. It should at least show up in Search.")"""
    from alltexts import Texts, plain_name, site_markup
    from ancientwonders import text_of
    texts = tooltips.load_texts(game.cfg['game'], mod)
    T = Texts(game, texts)
    hyperlink = lambda i: site_markup(texts.get(i) or '')
    out = []
    for r in roots(game):
        f = fields(game.node(r['rid']))
        props = [i for p in ('Structure Properties', 'Colony Properties', 'Sector Properties') for n, i in refs(f.get(p)) if i in game.raw]
        health = sum(int(value(fields(game.node(i)).get('field_1')) or 0) for i in props if game.cls(i) == FORTIFICATION_HEALTH)
        lines = ['+%d %s' % (health, hyperlink('INTERFACE@CITY@FORTIFICATION_HEALTH_HYPERLINK'))] if health else []
        resource = lambda i: fields(game.node(i))
        first = TOWN_HALL_INCOME if r['section'] == 'city' else []
        place = lambda i: (first.index(game.name(i)) if game.name(i) in first else len(first), int(value(resource(i).get('Display Order')) or 0))
        given = sorted((x for i in props for x in income(game, i, ids=True)), key=lambda x: place(x[0]))
        lines += ['+%d %s income' % (n, hyperlink(msgid(fields(resource(i).get('Hyperlink')).get('Localized String')))) for i, n in given]
        name = plain_name(text_of(T, r['rid'], 'Screen Name'))
        o = {'id': snake(name), 'resid': int(r['key']), 'name': name, 'icon': (refs(f.get('Icon Link')) or [(None, None)])[0][1],
             'description': text_of(T, r['rid'], 'Screen Description'),
             'prediction_description': '<bulletlist>%s</bulletlist>' % ''.join('<bullet>%s</bullet>' % l for l in lines) if lines else '',
             'requirement_description': '', 'cost': '', 'is_sector_upgrade': False}
        if r['section'] == 'throne':
            o['owner'] = plain_name(re.sub(r'\[/?hyperlink[^\]]*\]', '', hyperlink('INTERFACE@TEXT@THRONE_CITY_HYPERLINK')))
        out.append(o)
    return out


def affinities(game):
    """the affinities, for the tome buildings' groups, in their Display Order (Order, Chaos, Astral, Nature, Materium,
    Shadow): [{key (its text icon tag: arcana), empire (the empire one a tome's affinities are written with:
    empirearcana), name (its Hyperlink - Short text id: "<arcana></arcana> [hyperlink,GLOBAL.AstralConcept]Astral...")}].
    An affinity is a THeroAttributeDefinition whose Requisites hold Affinity Requisite"""
    out = []
    for r in game.of_class('THeroAttributeDefinition'):
        f = fields(game.node(r))
        if 'Affinity Requisite' not in names(f.get('Requisites')): continue
        tag = lambda k: next((value(fields(game.node(i)).get('field_3')) for n, i in refs(f.get(k)) if i in game.raw), None)
        out.append((float(value(f.get('Display Order')) or 0), {'key': tag('Regular TML Icon Link'), 'empire': tag('Empire TML Icon Link'),
                                                                'name': msgid(f.get('Hyperlink - Short'))}))
    return [a for o, a in sorted(out, key=lambda x: x[0])]


def build(game, site, off):
    """the tree; off is unobtainable(): the structures no player can get, which it leaves out"""
    warn = []
    R = roots(game)
    ROOT_OF = {p: r['key'] for r in R for p in r['props']}
    root = {r['section']: r['key'] for r in R}
    if sorted(r['section'] for r in R) != ['city', 'throne']: warn.append('roots found: %s' % [(r['section'], r['key']) for r in R])
    dump = json.load(open(os.path.join(site, 'Data', 'EN', 'StructureUpgrades.json'), encoding='utf-8-sig'))
    tomes = {hexid(t['resid']) for t in json.load(open(os.path.join(site, 'Data', 'EN', 'Tomes.json'), encoding='utf-8-sig'))}

    # ---- the city buildings the website shows ----
    B = {}
    for e in dump:
        if e.get('is_sector_upgrade') or not e.get('icon'): continue
        rid = hexid(e['resid'])
        if rid not in game.raw or game.cls(rid) != 'TStructureUpgradeR':
            warn.append('not in the game or the mod: %s (%s)' % (e['id'], e['resid'])); continue
        # what no player can get (unobtainable): one needing a property nothing gives (the Hero Cap buildings; what the game
        # and the mod switch off with an Unreachable property: the Focus Crystals, the Rooms of Recall, the Wood Conjurer) or
        # nothing builds (the Hut's Forager's Market, the "(Unused)" Hero's Quarters, the Outpost Teleporter); an outpost's
        # Watch Tower, which an operation builds, and the dwellings' own (Lithorite Walls, Sanctuary Expansions), which
        # theirs do, no city list offers (City Core, below)
        if str(e['resid']) in off: continue
        f = fields(game.node(rid))
        B[rid] = {'resid': str(e['resid']), 'id': e['id'],
                  'req': names(f.get('RequiredStructureProperties')),
                  'must': names(f.get('MustHaveStructureProperties')),
                  # "<building> - ID" properties are granted as colony properties
                  'gives': names(f.get('Structure Properties')) + names(f.get('Colony Properties')),
                  'side': names(f.get('RequiredSideProperties')),
                  # by id, as each tome has its own "Skill 6 - Player Property"
                  'side_ids': [i for n, i in refs(f.get('RequiredSideProperties'))],
                  'requisites': names(f.get('Requisites')),
                  'city_tier': value(f.get('IsCityTierUpgrade')) == 'true',
                  # it needs an Affinity (a hero attribute whose Requisites hold Affinity Requisite): the Wizard's Tower's
                  # Bolstering Matrices and Amplifier Lenses, the Focus Crystals
                  'affinity': any('Affinity Requisite' in names(fields(game.node(i)).get('Requisites'))
                                  for n, i in refs(f.get('RequiredHeroAttributeDefinitionLink')) if i in game.raw),
                  'tags': tags(f.get('Tags')), 'cultures': [], 'replaces': []}

    # ---- unlocks by player property (cultures, sub-cultures, a tome's skills, a ruler's), by the property's id ----
    unlocked_by = {}
    for r in game.of_class('TPropertyUnlockSettings'):
        f = fields(game.node(r))
        prop = ([i for n, i in refs(f.get('Property'))] or [None])[0]
        for n, i in refs(f.get('Structure Upgrades')):
            if i in B: unlocked_by.setdefault(i, []).append(prop)
    # a tome's skills (TGridSkill, whose Group Link is the tome) list sub-skills, whose Side Properties a city building needs
    # (Required Side Properties: the Convent, Tome of Faith's Skill 6) or is unlocked by
    tome_of_prop = {}
    for r in game.of_class('TGridSkill'):
        f = fields(game.node(r))
        for n, group in refs(f.get('Group Link')):
            if group not in game.raw or game.cls(group) != 'TGridSkillGroup': continue
            for m, sub in refs(f.get('Sub Skills')):
                if sub not in game.raw: continue
                for k, p in refs(fields(game.node(sub)).get('Side Properties')): tome_of_prop.setdefault(p, set()).add(group)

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
    # the player property a culture or sub-culture gives (its giver's Unlock Property), which its own buildings outside its
    # City Settings are unlocked by (Primal's animal temples, Oathsworn's Paragon Quarters, the Architects' Affinity
    # Obelisks, the Mercantile Fortified Harbor) or need (Required Side Properties: Cult of Death's Soulvault)
    giver_of_prop = {i: r for r in game.of_class('TFactionPropertyGiver')
                     if value(fields(game.node(r)).get('Type')) in ('Culture', 'SubCulture')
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
    lord_props = {i for r in game.of_class('TLordTypeTemplate') for n, i in refs(fields(game.node(r)).get('Side Properties'))}
    ruler_own.update(rid for rid in B if any(p in lord_props for p in unlocked_by.get(rid, [])))

    # ---- what each building belongs to ----
    # a tome's: one whose skill gives a property it needs or is unlocked by; a culture's or sub-culture's: on its City
    # Settings (above), else unlocked by what its giver gives
    for rid, b in B.items():
        props = unlocked_by.get(rid, []) + b['side_ids']
        of = sorted({g for p in props for g in tome_of_prop.get(p, ())})
        if of:
            b['section'] = 'tome'
            b['tome'] = str(int(of[0], 16))
            if len(of) > 1: warn.append('a building of more than one tome: %s %s' % (b['id'], of))
            if of[0] not in tomes: warn.append('tome building whose tome is not in Tomes.json: ' + b['id'])
            continue
        if not b['cultures']: b['cultures'] = sorted({culture(giver_of_prop[p]) for p in props if p in giver_of_prop})
    # else a culture's when what it needs only that culture's buildings give: Shrine of the Wargod, Bastion's Barricade and
    # Solar Nexus, on City Core's list, need their culture's Town Hall III
    gives = {}
    for rid, b in B.items():
        for p in b['gives']: gives.setdefault(p, []).append(rid)
    main = lambda k: cultures[k]['parent'] or k
    for rid, b in B.items():
        if b.get('section') == 'tome' or b['cultures']: continue
        for p in b['req'] + b['must']:
            them = [g for g in gives.get(p, []) if g != rid]
            got = {k for g in them for k in B[g]['cultures']}
            if them and all(B[g]['cultures'] for g in them) and len({main(k) for k in got}) == 1:
                b['cultures'] = sorted(got)
                break
    # ---- town halls ----
    # a town hall is a City Tier Upgrade (IsCityTierUpgrade: Town Hall I, the root, and each culture's Town Hall II to IV),
    # its tier its Worldmap.Tier tag. A property only town halls give marks the town hall tier a building needs, the lowest
    # of theirs (th_of): Tier 2 - Town Hall, Town Hall Tier 3 - Base City Level - ID, a culture's own City Tier 3 - Feudal
    # Base City Level - Citadel - ID
    def tier_tag(ts): return min((int(m.group(1)) for t in ts for m in [re.match(r'Worldmap\.Tier\.T(\d+)$', t)] if m), default=None)
    halls = {rid: tier_tag(b['tags']) for rid, b in B.items() if b['city_tier']}
    for r in R:
        f = fields(game.node(r['rid']))
        if value(f.get('IsCityTierUpgrade')) == 'true': halls[r['rid']] = tier_tag(tags(f.get('Tags')))
    for rid, t in halls.items():
        if t is None: warn.append('a town hall without a Worldmap.Tier tag: %s' % game.name(rid))
    hall_gives = {}
    for rid in halls:
        f = fields(game.node(rid))
        for p in names(f.get('Structure Properties')) + names(f.get('Colony Properties')): hall_gives.setdefault(p, set()).add(rid)
    hall_tier = {p: min(halls[g] for g in gs) for p, gs in hall_gives.items()
                 if all(halls[g] for g in gs) and all(g in halls for g in gives.get(p, ()))}
    th_of = hall_tier.get
    mine = lambda b: {main(k) for k in b['cultures']}
    def own_hall(p, b):
        """p marks a town hall only b's culture builds (City Tier 3 - Barbarian Base City Level - Halls of War - ID)"""
        return th_of(p) is not None and all(g in B and B[g]['cultures'] and mine(B[g]) <= mine(b) for g in hall_gives[p])

    for rid, b in B.items():
        if b.get('section') == 'tome': continue
        allreq = b['req'] + b['must']
        if any(ROOT_OF.get(p) == root.get('throne') for p in allreq if p in ROOT_OF) or rid in ruler_own:
            b['section'] = 'throne'
            b['variant'] = 'vampire' if rid in ruler_own else 'wizard' if rid in swapped else None
        elif b['cultures'] and not b['replaces'] and any(own_hall(p, b) for p in allreq):
            # a culture's own building on its town hall (Shrine of the Wargod), even when it defends
            b['section'] = 'city'
        elif any(t.startswith('Economy.ResourceType.Defense') for t in b['tags']):
            # the game's Defense tag: the walls, towers and nests (each also needs Fortification Building Requisite)
            b['section'] = 'fortification'
        else:
            b['section'] = 'city'
    # a city type (TCityR) lists the buildings every city of it can build: City Core does, the dwellings' City Cores list
    # none (their own buildings come by their operations). One that is on no culture's or unlock's list and not there
    # either is abandoned but still in the game (Woodworker, Forester's Guild), or no city's: an outpost's Watch Tower, a
    # dwelling's Lithorite Walls, Vision of Promise's shrines, which an event builds. A ruler type brings its own in its
    # own way (the Vampire Castle)
    listed = [i for r in game.of_class('TCityR') for n, i in refs(fields(fields(fields(game.node(r)).get('field_8')).get('field_2')).get('Upgrades'))]
    offered, core_at = set(listed), {}
    for n, i in enumerate(listed): core_at.setdefault(i, n)
    if not offered: warn.append('no city type lists buildings: abandoned ones are not left out')
    for rid, b in B.items():
        if (offered and rid not in offered and rid not in unlocked_by and not b['cultures']
                and b.get('section') != 'tome' and rid not in ruler_own):
            b['skip'] = True
    B = {r: b for r, b in B.items() if not b.get('skip')}

    # ---- parents: who grants the properties a building needs ----
    gives = {}
    for rid, b in B.items():
        for p in b['gives']: gives.setdefault(p, []).append(rid)
    # province improvements (the Monuments are special province improvements) are not on the tree, so a need only one of
    # them grants gives no parent and no warning: the Affinity Effigies need a Monument IV (Architect Monument - Stage 4 -
    # Colony Property: Income) and stand under Town Hall I
    improvement_gives = set()
    for e in dump:
        rid = hexid(e['resid'])
        if not e.get('is_sector_upgrade') or str(e['resid']) in off or rid not in game.raw or game.cls(rid) != 'TStructureUpgradeR': continue
        f = fields(game.node(rid))
        improvement_gives.update(names(f.get('Structure Properties')) + names(f.get('Colony Properties')))
    brought = {}
    def brings(q):
        """the properties every building giving q needs, directly or through what those bring in turn"""
        if q not in brought:
            brought[q] = set()      # a loop brings nothing more
            sets = []
            for g in gives.get(q, ()):
                need = set(B[g]['req'] + B[g]['must'])
                for p in list(need): need |= brings(p)
                sets.append(need)
            brought[q] = set.intersection(*sets) if sets else set()
        return brought[q]
    for rid, b in B.items():
        tiers = [th_of(p) for p in b['req'] + b['must'] if th_of(p)]
        if halls.get(rid): tiers.append(halls[rid])
        b['th'] = max(tiers) if tiers else None
        if b['section'] == 'tome': b['parents'] = []; continue
        def providers(props, townhall):
            out = []
            for p in props:
                if p in ROOT_OF or (th_of(p) is not None) != townhall: continue
                them = [g for g in gives.get(p, []) if g != rid]
                out += them
                if not them and not townhall and p not in improvement_gives:
                    warn.append('%s needs %r, which no building or province improvement grants' % (b['id'], p))
            return out
        # a requirement another one brings counts not: a mod can raise MustHave to Tier 2 - X while Required still says
        # Tier 1 - X (Soul Forge), and every building giving Tier 2 - X needs Tier 1 - X, so Tier 2 is the real gate
        both = b['req'] + b['must']
        def gate(props): return [p for p in props if not any(q != p and p in brings(q) for q in both)]
        req, must = gate(b['req']), gate(b['must'])
        # the building it upgrades from, else what it needs besides; town halls only when that is all
        par = (providers(req, False) or providers(must, False)
               or providers(req, True) or providers(must, True)
               or [ROOT_OF[p] for p in b['req'] + b['must'] if p in ROOT_OF]
               or [root['throne' if b['section'] == 'throne' else 'city']])
        b['parents'] = list(dict.fromkeys(B[p]['resid'] if p in B else p for p in par))

    # ---- row groups ----
    # a city building's row is the upgrade chain it is on, found by the game's links, not by names: a step of a chain is a
    # property a city building (no town hall) gives that another building needs, and two steps are one chain when a
    # building giving the one needs the other (the Market gives Tier 1 - Gold, which the Bank needs, giving Tier 2 - Gold;
    # the Tavern gives City Stability - Tavern - ID, which the Bathhouse needs). A building's chain is that of a step it
    # gives, else of one it needs (the last of a chain, whose own property nothing needs: the Mages' Guild); the Town Hall
    # chain is the Town Hall tier it needs (th). A building starting two chains (the Workshop: Tier 1 - Structure Production
    # and Tier 1 - Unit Production) is in the one whose resource it yields most. A chain's key is the resource every
    # building of it yields, by that resource's text icon tag (gold, structureprod, unitprod, happiness), else
    # the structure type tag they all have that the fewest buildings have (Coastal, Lava, TradeRouteUpgrade: coastal,
    # lava, trade_route_upgrade); lines lists them in the resources' Display Order, then the others where City Core lists
    # their first building (Ocean, Lava, Trade)
    makes = lambda g: g in B and B[g]['section'] == 'city' and not B[g]['city_tier']
    steps = {p for b in B.values() for p in b['req'] + b['must'] if any(makes(g) for g in gives.get(p, ()))}
    joined = {p: p for p in steps}
    def chain(p):
        while joined[p] != p: p = joined[p]
        return p
    for q in sorted(steps):
        for g in gives[q]:
            if not makes(g): continue
            for p in B[g]['req'] + B[g]['must']:
                if p in steps and chain(p) != chain(q): joined[chain(p)] = chain(q)
    def chains(props): return list(dict.fromkeys(chain(p) for p in props if p in steps))
    yields = {}
    def yield_of(rid):
        """{resource id: income} of a building"""
        if rid not in yields:
            f, got = fields(game.node(rid)), {}
            for k in ('Structure Properties', 'Colony Properties', 'Sector Properties'):
                for n, i in refs(f.get(k)):
                    if i not in game.raw: continue
                    for res, v in income(game, i, ids=True):
                        if v > 0: got[res] = got.get(res, 0) + v
            yields[rid] = got
        return yields[rid]
    # a chain's buildings: those giving a step of it, and those needing one that give none (the Mages' Guild, the Trade
    # Post's Diplomatic Embassy)
    members = {}
    for rid, b in B.items():
        if makes(rid):
            for c in chains(b['gives']) or chains(b['req'] + b['must']): members.setdefault(c, []).append(rid)
    chain_res = {}
    for c, rids in members.items():
        common = set.intersection(*(set(yield_of(r)) for r in rids))
        chain_res[c] = common.pop() if len(common) == 1 else None
    def resource(res):
        """(text icon tag, Display Order, name: its Name's text id) of an income resource"""
        f = fields(game.node(res))
        tag = next((value(fields(game.node(i)).get('field_3')) for n, i in refs(f.get('TML Icon Link')) if i in game.raw), None)
        return tag, float(value(f.get('Display Order')) or 0), msgid(fields(f.get('Name')).get('Localized String'))
    many = Counter(t for b in B.values() for t in b['tags'])
    def kind(c):
        """the structure type tag every building of the chain has that the fewest buildings have, as a key"""
        common = set.intersection(*({t for t in B[r]['tags'] if t.startswith('Economy.StructureType.')} for r in members[c]))
        t = min(common, key=lambda t: (many[t], t), default=None)
        return t and re.sub(r'(?<=[a-z])(?=[A-Z])', '_', t.rsplit('.', 1)[1]).lower()
    key_of = {}
    for c, r in chain_res.items():
        key_of[c] = (resource(r)[0] if r else None) or kind(c)
        if not key_of[c]:
            key_of[c] = 'row_' + B[members[c][0]]['id']
            warn.append('a row with no resource or structure type of its own: %s' % [B[m]['id'] for m in members[c]])
    for k in {k for k in key_of.values() if list(key_of.values()).count(k) > 1}:
        warn.append('two rows would be %s: %s' % (k, [c for c in key_of if key_of[c] == k]))
    first = lambda c: min((core_at[r] for r in members[c] if r in core_at), default=len(core_at))
    order = sorted(members, key=lambda c: (0, resource(chain_res[c])[1], first(c)) if chain_res[c] else (1, first(c)))
    lines = [{'key': key_of[c], 'resource': resource(chain_res[c])[0] if chain_res[c] else None,
              'name': resource(chain_res[c])[2] if chain_res[c] else None} for c in order]
    def line_of(rid, b):
        if b['city_tier']: return 'townhall'
        if b['section'] == 'throne':
            return 'affinity' if b['affinity'] else 'tower'
        if b['section'] != 'city': return b['section']
        own = [c for c in chains(b['gives']) or chains(b['req'] + b['must']) if c in key_of]
        if not own: return None
        return key_of[max(own, key=lambda c: yield_of(rid).get(chain_res[c], 0))]
    for rid, b in B.items(): b['line'] = line_of(rid, b)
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
    # a culture, then its sub-cultures in the game's order
    ordered = sorted(cultures.values(), key=lambda c: (c['parent'] or c['key'], c['parent'] is not None, c['rank'], c['key']))
    return {'roots': [{k: r[k] for k in ('key', 'section')} for r in R], 'lines': lines, 'affinities': affinities(game), 'cultures': [{k: v for k, v in c.items() if k != 'rank'} for c in ordered], 'structures': out}, warn, B


# what the data doesn't tell: units no player can get, though a structure still unlocks them (from the maintainer), and two that
# are no units to a player (typed in the site's Search.js until 2026-12-29): the Townsman, whom story events only show and talk
# about, and the Fracture, the rift itself on the Crackling Mesa (Rise from Ruin): a marker standing on the region's map, which
# sets off its events as an army comes near. What one fights there is the Unmaker and the fractured beasts
UNUSED_UNITS = {'ram_warship': 'Not in use (the Shipyard unlocks it)', 'ballista_warship': 'Not in use (the Grand Wharf unlocks it)',
                'townsman': 'Only the face of story events', 'fracture': 'The rift on the Crackling Mesa\'s map, a marker for its events'}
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
    """the properties every city has from its town halls (City Tier Upgrades, IsCityTierUpgrade: Town Hall I to IV and the
    cultures' own) or the Throne (roots()): Tier 1 - Unit Production (the culture's units) and the walls' siege towers, no
    unlock"""
    halls = [r for r in game.of_class('TStructureUpgradeR') if value(fields(game.node(r)).get('IsCityTierUpgrade')) == 'true']
    return {i for r in halls + [r['rid'] for r in roots(game)]
            for k in ('Colony Properties', 'Structure Properties') for n, i in refs(fields(game.node(r)).get(k))}


def unit_tiers(game, site):
    """{town hall tier: [unit tiers]}: the units a city can recruit from that Town Hall on. A unit's tier (its Tier Resource
    Link) has a Required City Tier, "Recruitable in cities with Town Hall {RequiredCityTier}" on the unit in the game (tier 5
    needs Town Hall IV too); tier 1 has none. Of the units that cost draft, which a city recruits"""
    out = {}
    for u in json.load(open(os.path.join(site, 'Data', 'EN', 'Units.json'), encoding='utf-8-sig')):
        if 'unitprod' not in (u.get('cost') or '') or hexid(u['resid']) not in game.raw: continue
        for n, i in refs(fields(game.node(hexid(u['resid']))).get('Tier Resource Link')):
            f = fields(game.node(i))
            hall, tier = int(value(f.get('Required City Tier')) or -1), int(value(f.get('Tier Level')) or 1)
            if hall > 0: out.setdefault(hall, set()).add(tier)
    return {hall: sorted(tiers) for hall, tiers in out.items()}


def town_halls(game, site):
    """{resid: [unit tiers]} of the town halls (City Tier Upgrades), by their Worldmap.Tier tag: what each lets its city recruit"""
    tiers, out = unit_tiers(game, site), {}
    for r in game.of_class('TStructureUpgradeR'):
        f = fields(game.node(r))
        if value(f.get('IsCityTierUpgrade')) != 'true': continue
        hall = next((int(t.rsplit('.T', 1)[1]) for t in tags(f.get('Tags')) if re.match(r'Worldmap\.Tier\.T\d+$', t)), None)
        if tiers.get(hall): out[str(int(r, 16))] = tiers[hall]
    return dict(sorted(out.items(), key=lambda x: int(x[0])))


def structure_cultures(data):
    """{resid: [[a culture's name, its sub-culture's], ...]} (msgids): whose a city building is, from the tree's cultures. The
    culture alone where all its sub-cultures have the building (Feudal's Castle), else each that has it (Feudal, Monarchy)"""
    by_key = {c['key']: c for c in data['cultures']}
    subs = {}
    for c in data['cultures']:
        if c['parent']: subs.setdefault(c['parent'], set()).add(c['key'])
    out = {}
    for s in data['structures']:
        keys, named = set(s.get('cultures') or ()), []
        for k in s.get('cultures') or ():
            parent = by_key[k]['parent']
            who = [by_key[k]['name']] if not parent or subs[parent] <= keys else [by_key[parent]['name'], by_key[k]['name']]
            if parent and len(who) == 1: who = [by_key[parent]['name']]
            if who not in named: named.append(who)
        if named: out[s['resid']] = named
    return dict(sorted(out.items(), key=lambda x: int(x[0])))


def only_replaced(data):
    """the resids of the generic buildings a culture has its own in place of that are not on the tree themselves, as no city
    type lists them and nothing unlocks them: no city builds them. The plain Town Hall II, III and IV, named as Feudal's,
    with an income no player's has; every culture has its own (Search showed one card of an id until 2026-12-29, Feudal's,
    so they never came up)"""
    on_tree = {s['resid'] for s in data['structures']}
    return list(dict.fromkeys(r for s in data['structures'] for r in s.get('replaces') or () if r not in on_tree))


def structure_extras(game, site, starts):
    """what the dump leaves out of every structure (sector upgrades too; starts, starting()'s, as well):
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
    for e in dump + starts:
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
      structures needing or forbidding it hold ("Hero Cap Structure Unlock - Player Property": the Hero Cap buildings;
      "Wizard Tower - Unreachable Player Property", how the game and the mod switch a building off: the Focus Crystals,
      the Rooms of Recall, the Wood Conjurer, which the "(Unused)" Hero's Quarters forbids). The property's name is not
      read
    - a structure nothing names: the game offers city buildings by lists (City Core, a culture's City Settings, an unlock,
      a dwelling's City Core, an operation, an event) and province improvements by an unlock (TPropertyUnlockSettings),
      so one on none is no longer built (Woodworker, Forester's Guild, the Outpost Teleporter, whose operation builds the
      Teleporter improvement; the Magic Victory structures, its Seeds, Roots and Hearts, 2026-12-23 the maintainer:
      "Seeds/Roots/Hearts are all old mechanics", a Magic Victory now being won by binding Gold Ancient Wonders and casting
      an Age spell)
    - a generic building cultures have their own in place of and no city can build itself (only_replaced, added by main())
    - one of UNOBTAINABLE, the maintainer's, which the data can't tell: Magic Ruins, what pillaging a Magic Victory structure
      leaves, as its operation says what it pillages in a script
    The ids are found in the resources' raw data (spells.holders), as a script's links aren't decoded."""
    from spells import holders
    dump = json.load(open(os.path.join(site, 'Data', 'EN', 'StructureUpgrades.json'), encoding='utf-8-sig'))
    S = {hexid(e['resid']): e for e in dump if hexid(e['resid']) in game.raw and game.cls(hexid(e['resid'])) == 'TStructureUpgradeR'}
    props = lambda rid, ks: [(n.strip(), i) for k in ks for n, i in refs(fields(game.node(rid)).get(k)) if i in game.raw]
    needs = {rid: props(rid, ('MustHaveStructureProperties', 'RequiredStructureProperties', 'RequiredSideProperties')) for rid in S}
    reads = {rid: needs[rid] + props(rid, ('ForbiddenStructureProperties',)) for rid in S}
    held = holders(game, list(S) + list({i for ps in needs.values() for n, i in ps}))
    out = {}
    for rid, e in S.items():
        for n, i in needs[rid]:
            if all(h in reads and (n, i) in reads[h] for h in held.get(i, ())):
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
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    off = unobtainable(game, site)
    data, warn, B = build(game, site, off)
    # a culture's icon is the game's, its giver's Icon, in the site's Icons/UnitIcons/<id>.png as the Units menu's
    # sub-culture icons (unitextras.py), written there if it isn't
    game.cfg = cfg
    from ancientwonders import GameIcons
    icons, folder = GameIcons(game), os.path.join(site, 'Icons', 'UnitIcons')
    for c in data['cultures']:
        if not (c['icon'] and icons.write([(None, c['icon'])], folder, c['icon'])):
            warn.append('no icon for the culture %s' % c['key'])
            c['icon'] = None
    # Town Hall I's and the Throne's, out of the city structures' library (CITYUPGRADES_ICONS), as
    # Icons/UpgradeIcons/<icon id>.png, the dump's name for the others'
    starts = starting(game, os.path.dirname(acp) if acp else '')
    folder = os.path.join(site, 'Icons', 'UpgradeIcons')
    for s in starts:
        if not (s['icon'] and icons.write([(None, s['icon'])], folder, s['icon'])): warn.append('no icon for %s' % s['name'])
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

    hidden, help_texts, unlocks = structure_extras(game, site, starts)
    traits, skills = trait_units(game, site), skill_units(game, site)
    kinds, halls = improvements(game, site, off), town_halls(game, site)
    dumped = {str(e['resid']) for e in json.load(open(os.path.join(site, 'Data', 'EN', 'StructureUpgrades.json'), encoding='utf-8-sig'))}
    off.update({r: 'Every culture builds its own' for r in only_replaced(data) if r in dumped})
    off = dict(sorted(off.items(), key=lambda x: int(x[0])))
    pred = os.path.join(os.path.dirname(out), 'StructurePredictions.json')
    with open(pred, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({k: data[k] for k in ('generated', 'build', 'mod')} | {'hidden': hidden, 'help': help_texts, 'units': unlocks,
                                                                       'traits': traits, 'skills': skills, 'unobtainable': off,
                                                                       'improvements': kinds, 'town_halls': halls,
                                                                       'cultures': structure_cultures(data), 'starting': starts},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d structures with Show Prediction off, %d with a help text; units unlocked by %d structures, %d society traits, %d hero skills;'
          ' %d no player can get -> %s' % (len(hidden), len(help_texts), len(unlocks), len(traits), len(skills), len(off), pred))
    print('  province improvements:', ', '.join('%s %d' % (k['key'], len(k['resids'])) for k in kinds['kinds']),
          '| lines:', ', '.join(str(len(l['resids'])) for l in kinds['lines']), '| town halls:', len(halls))


if __name__ == '__main__':
    main()
