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
affinity points, a Pirate Dwelling's captain, relations, unit pool and alignment are left out; its trade options are its
trades.
Upgrades: the set's Upgrades by kind. A THouseUpgrade's kind is its first field: a unit (TBaseUnitR), a combat spell
(TCombatSpecialOperationR), a unit enchantment (TSustainedSpecialOperationR, or a TUnitUpgrade: the spell that gives
it), a transformation (TRaceTransformationSpecialOperationR), a structure (TStructureUpgradeR) or a hero class
(THeroMainType, its Screen Name). One the site doesn't have, or that names nothing, is reported.

Trades, a dwelling's House Trades (`Trades`): [{"bond": the Minimum Diplomatic State's Hyperlink text, none for the
Umbral Dwelling's, "offers": [...]}] in the bonds' order (their Next Diplomatic State chain), each bond's offers in the
game's. They are what the dwelling's house (THouseR) offers, its House Trade Settings' Required and Optional trade options,
and what the set adds, a trade option its Mandatory upgrade holds (a Pirate Dwelling personality's seven). The house is
the one a map structure definition (TRMGStructureDefinition) names with a city core whose tag the set's City Tag Filter
names (Crystal, Pirate), else whose Screen Name the set has (Umbral). An offer is {"tome", "skill"} (a TGridSkill by its
Group Link, Tomes.json's tome, and its name), {"spell"} (a skill outside a tome, by the site's spell its sub-skills
unlock: a Pirate Dwelling's captain), {"random": {"affinity", "skills": [[tome, name]]}} (a random skill, the skills its
filter and tier range let in), {"item"} (HeroItems.json's id), {"artifact"} (Relics.json's id, artifacts.py's) or {"unit"},
with "cost" ([[amount, icon]], the icon the resource's Hyperlink text shows: [influence/] Imperium) and "once" (Buy
Once). Free cities have no trades: Free City - Random House's are empty.
"""
import argparse, collections, json, os, re, sys

import aow4diff, tooltips
from citytree import Game, fields, refs, value, hexid, tags, msgid
from spells import holders, resources as spells_resources, OUT_OF_REACH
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


TRADE_OPTIONS = ('THouseTradeSkillOptionR', 'THouseTradeHeroEquipmentOptionR', 'THouseTradeInstantTokenOptionR',
                 'THouseTradeUnitOptionR')


def link_text(game, texts, rid, field):
    """the text of a resource's text link, a custom link's Localized String's"""
    node = fields(game.node(rid)).get(field)
    if node and not msgid(node): node = fields(node).get('Localized String')
    return texts.get(msgid(node) or '', '') if node else ''


def dwelling_cores(game):
    """[(tags, Screen Name msgid, house, city)] of the dwellings: a map structure definition (TRMGStructureDefinition) names
    a city core (TCityR) and a house (THouseR) with House Trade Settings. Shared with heroitems.py (2026-12-26), which
    found a dwelling by its resources' names until then"""
    from alltexts import all_refs
    out = []
    for r in game.of_class('TRMGStructureDefinition'):
        linked = [(game.cls(i), i) for n, i in all_refs(game.node(r)) if i in game.raw]
        city = next((i for c, i in linked if c == 'TCityR'), None)
        house = next((i for c, i in linked if c == 'THouseR'), None)
        if city and house and refs(fields(game.node(house)).get('House Trade Settings')):
            f = fields(game.node(city))
            out.append((set(tags(f.get('Tags'))), msgid(f.get('Screen Name')), house, city))
    return out


def set_house(game, cores, set_rid):
    """a house upgrade set's house: the set's City Tag Filter names the core's tag (the Crystal and Pirate Dwellings'), else
    the set has the core's Screen Name (the Umbral Dwelling's); None when that tells no one house"""
    f = fields(game.node(set_rid))
    wanted = set(re.findall(r"Contains '([^']+)'", str(f.get('City Tag Filter'))))
    name = msgid(f.get('Screen Name'))
    found = [h for t, n, h, c in cores if wanted & t] or [h for t, n, h, c in cores if not wanted and n == name]
    return found[0] if len(set(found)) == 1 else None


def set_ids(game, texts):
    """{house upgrade set: its id in FreeCities.json}: its name's, with its affinity's where sets share a name (a Pirate
    Dwelling personality's two). Shared with spells.py and artifacts.py (2026-12-28)"""
    ids = {r: snake(texts.get(msgid(fields(game.node(r)).get('Screen Name')), game.name(r))) for r in game.of_class('THouseUpgradeSetSettings')}
    count = collections.Counter(ids.values())
    for r, i in ids.items():
        if count[i] < 2: continue
        entries = fields(game.node(r)).get('Mandatory')
        for entry in items(fields(entries).get('Entries')) if entries else []:
            if value(fields(entry).get('Name')) != 'Affinity Side Property': continue
            affinity = next((a for n, p in refs(fields(entry).get('Pick One')) for a in [affinity_of(game, p, texts)] if a), None)
            if affinity: ids[r] = i + '_' + snake(affinity)
    return ids


class Trades:
    """a dwelling's House Trades: what its house (THouseR) offers, through its House Trade Settings' Required and Optional
    trade options, and what the set adds (a Pirate Dwelling personality's, its Mandatory upgrade holding trade options)"""

    def __init__(self, game, site, texts, warn):
        import alltexts
        from alltexts import all_refs
        self.game, self.texts, self.warn, self.markup, self.all_refs = game, texts, warn, alltexts.site_markup, all_refs
        self.cores = dwelling_cores(game)
        # a bond's place: how many states lead to it (War, Truce, Salt Bond...)
        prev = {}
        for s in game.of_class('THouseDiplomaticStateDefinition'):
            for n, i in refs(fields(game.node(s)).get('Next Diplomatic State')): prev[i] = s
        def rank(s, seen=()):
            return 0 if s not in prev or s in seen else 1 + rank(prev[s], seen + (s,))
        self.rank = rank
        read_json = lambda *p: json.load(open(os.path.join(site, 'Data', *p), encoding='utf-8-sig'))
        self.tomes = {hexid(t['resid']): t for t in read_json('EN', 'Tomes.json')}
        self.items = {hexid(e['resid']): e['id'] for e in read_json('EN', 'HeroItems.json')}
        self.units = {hexid(e['resid']): e['id'] for e in read_json('EN', 'Units.json')}
        self.spells = {hexid(e['resid']): e['id'] for e in read_json('EN', 'Spells.json')}
        self.relics = {hexid(r['resid']): r['id'] for r in read_json('GEN', 'Relics.json')}
        # every skill a random trade can draw: its tier, requisites and tome
        self.skills = []
        for g in game.of_class('TGridSkill'):
            f = fields(game.node(g))
            group = refs(f.get('Group Link'))
            self.skills.append((g, int(value(f.get('Tier')) or 0), {i for n, i in refs(f.get('Requisite List'))},
                                self.tomes.get(group[0][1]) if group else None))
        # a spell by the properties that unlock it: a skill outside a tome (a Pirate Dwelling's captain)
        self.unlocking = {}
        for rid in self.spells:
            if rid in game.raw:
                for n, p in refs(fields(game.node(rid)).get('Required Unlock Side Properties')): self.unlocking.setdefault(p, []).append(rid)

    def house(self, set_rid):
        return set_house(self.game, self.cores, set_rid)

    def __call__(self, set_rid, kind):
        """[{bond, offers}] in the bonds' order, each bond's offers in the game's; [] for a set with no house"""
        game, f = self.game, fields(self.game.node(set_rid))
        house = self.house(set_rid) if kind == 'dwelling' else None
        if not house:
            if kind == 'dwelling': self.warn.append('%s: no house with trades is its' % game.name(set_rid))
            return []
        settings = fields(game.node(refs(fields(game.node(house)).get('House Trade Settings'))[0][1]))
        options = [i for n, i in refs(settings.get('Trade Options - Required'))]
        optional = [i for n, i in refs(settings.get('Trade Options - Optional'))]
        most = int(value(settings.get('Max Optional Items')) or 0)
        if len(optional) > most:
            self.warn.append('%s: %d of its %d optional trades are offered, which the site does not say' % (game.name(house), most, len(optional)))
        options += optional
        entries = fields(f['Mandatory']).get('Entries') if f.get('Mandatory') else None
        for entry in items(entries):
            picks = [i for n, i in refs(fields(entry).get('Pick One')) if i in game.raw]
            held = [[i for n, i in self.all_refs(game.node(p)) if i in game.raw and game.cls(i) in TRADE_OPTIONS] for p in picks]
            if sum(bool(h) for h in held) > 1: self.warn.append('%s: the game picks one of several trade upgrades' % game.name(set_rid))
            options += [i for h in held for i in h]
        for n, u in refs(f.get('Upgrades')):
            if u in game.raw and any(game.cls(i) in TRADE_OPTIONS for m, i in self.all_refs(game.node(u)) if i in game.raw):
                self.warn.append('%s: its upgrade %s holds trades, which are left out' % (game.name(set_rid), n))
        groups = {}
        for o in dict.fromkeys(options):
            state = refs(fields(game.node(o)).get('Minimum Diplomatic State Requirement'))
            state = state[0][1] if state and state[0][1] in game.raw else None
            offer = self.offer(o)
            if offer: groups.setdefault(state, []).append(offer)
        out = []
        for state in sorted(groups, key=lambda s: self.rank(s) if s else -1):
            out.append({'bond': self.markup(link_text(game, self.texts, state, 'Hyperlink')) if state else None, 'offers': groups[state]})
        return out

    def offer(self, o):
        game, f = self.game, fields(self.game.node(o))
        cls, e = game.cls(o), {}
        target = lambda field: next((i for n, i in refs(f.get(field)) if i in game.raw), None)
        if cls == 'THouseTradeSkillOptionR':
            grid = target('Unlocked Grid Skill')
            e.update(self.skill(o, grid) if grid else self.random(o, f))
        elif cls == 'THouseTradeHeroEquipmentOptionR':
            e['item'] = self.items.get(target('Equipment Resource Link'))
        elif cls == 'THouseTradeInstantTokenOptionR':
            e['artifact'] = self.relics.get(target('Token Definition'))
        elif cls == 'THouseTradeUnitOptionR':
            e['unit'] = self.units.get(target('Unit'))
        if not e: return None    # skill and random have said why
        if not all(e.values()):
            self.warn.append('%s: the site lacks what it gives' % game.name(o))
            return None
        e['cost'] = self.cost(o)
        if value(f.get('Buy Once')) == 'true': e['once'] = True
        return e

    def cost(self, o):
        """a trade's cost: [[amount, icon]], the icon its resource's Hyperlink text shows"""
        game, out = self.game, []
        for resource, amount in spells_resources(fields(game.node(o)).get('Trade Cost')):
            icon = re.search(r'\[(\w+)/\]', link_text(game, self.texts, resource, 'Hyperlink')) if resource in game.raw else None
            if not icon: self.warn.append('%s: its cost in %s has no icon' % (game.name(o), game.name(resource) if resource in game.raw else resource))
            out.append([amount, icon.group(1) if icon else 'gold'])
        return out

    def skill(self, o, grid):
        """a tome's skill by its tome and name (Tomes.json), else the site's spells its sub-skills unlock"""
        gf = fields(self.game.node(grid))
        group = refs(gf.get('Group Link'))
        tome = self.tomes.get(group[0][1]) if group else None
        name = self.markup(self.texts.get(msgid(gf.get('Screen Name')) or '', ''))
        if tome:
            if any(s['name'] == name for s in tome['skills']): return {'tome': tome['id'], 'skill': name}
            self.warn.append('%s: %s has no skill %s' % (self.game.name(o), tome['name'], name))
            return {}
        props = {i for n, s in refs(gf.get('Sub Skills')) if s in self.game.raw
                 for m, i in refs(fields(self.game.node(s)).get('Side Properties'))}
        found = sorted({self.spells[r] for p in props for r in self.unlocking.get(p, ())})
        if len(found) != 1: self.warn.append('%s: its skill %s unlocks %s' % (self.game.name(o), name, found or 'no spell'))
        return {'spell': found[0]} if found else {}

    def random(self, o, f):
        """a random skill of those the filter lets in (Required and Forbidden requisites: the set's affinity, no unit,
        structure or world summon, no other affinity) with a Tier in the range: the skills it can be, each by tome and
        name, and the affinity the filter requires (its Research Affinity requisite's name). A skill its tome doesn't list
        is none: (Unused) Skill 2 - Raise Zombies, whose Group Link is the Tome of Souls. The range is the skills' Tier, not
        their tomes': Tier 1-2 is Tier I tomes' skills and some of Tier II and of the Pacts (the Eldritch Pact's, Oathsworn
        Righteousness'). A skill is in the pool of the affinity it requires, its tome's or not: the game's own slip,
        Nature's Wrath's Frenzying Focus requires Astral, so the Astral pirates' Life Bond trade can give it"""
        flt = fields(f.get('Random Grid Skill Filter'))
        need, forbid, must = ({i for n, i in refs(flt.get(k))} for k in ('field_3', 'field_4', 'field_5'))
        if must: self.warn.append('%s: a random skill with Must Have requisites, which are left out' % self.game.name(o))
        tier = fields(f.get('Random Grid Skill Tier'))
        low, high = int(value(tier.get('Min')) or 0), int(value(tier.get('Max')) or 0)
        pool = []
        for g, t, reqs, tome in self.skills:
            if low <= t <= high and need <= reqs and not forbid & reqs:
                name = self.markup(self.texts.get(msgid(fields(self.game.node(g)).get('Screen Name')) or '', ''))
                if tome and any(s['name'] == name for s in tome['skills']): pool.append([tome['id'], name])
                elif not OUT_OF_REACH.search(self.game.name(g)):
                    self.warn.append('%s: the site lacks %s, which it can give' % (self.game.name(o), name or self.game.name(g)))
        if not pool: return {}
        affinity = [m.group(1) for m in (re.match(r'Research Affinity: (\w+)$', n) for n, i in refs(flt.get('field_3'))) if m]
        if len(affinity) != 1: self.warn.append('%s: a random skill of %s' % (self.game.name(o), affinity or 'no affinity'))
        return {'random': {'affinity': affinity[0], 'skills': pool} if len(affinity) == 1 else {'skills': pool}}


def build(game, site, texts):
    resolve = Resolver(game, site)
    trades = Trades(game, site, texts, resolve.warn)
    tiers = city_tiers(game)
    out, set_id = [], set_ids(game, texts)
    for rid in game.of_class('THouseUpgradeSetSettings'):
        f = fields(game.node(rid))
        resolve.set = game.name(rid)
        name, desc = msgid(f.get('Screen Name')), msgid(f.get('Screen Description'))
        held = set(tags(f.get('Tags')))
        if 'HouseUpgradeSet.CultureHouse' in held: kind = 'culture'
        elif value(f.get('Type')) == 'Thematic' and any(t.startswith('HouseUpgradeSet.') for t in held): kind = 'thematic'
        else: kind = 'dwelling'
        e = {'id': set_id[rid], 'kind': kind}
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
        found = trades(rid, kind)
        if found: e['trades'] = found
        out.append(e)
    ids = [e['id'] for e in out]
    for i in sorted({i for i in ids if ids.count(i) > 1}): resolve.warn.append('two sets are named %s' % i)
    out.sort(key=lambda e: (SECTIONS.index(e['kind']), plain(texts.get(e['name'], e['id'])).lower(), e['id']))
    return out, resolve.warn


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
