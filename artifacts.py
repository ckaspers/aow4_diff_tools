"""The website's artifacts (Data/GEN/Relics.json), read from the live game with a mod on top if one is given.

    python artifacts.py --site PATH [--acp MOD.acp | --no-mod] [--verbose]

An artifact is a TTokenDefinition of Type 1 (the other types are what a player collects without having it: a story's
counters, casting points). Each has:

    id, resid    its key on the site, kept from the file as it is by the resid (cards' addresses: #ar-<id>), a new one's
                 made of its name
    name, description, lore
                 its Screen Name, Screen Description and Screen Lore Description, filled in as the game shows them
    icon         its picture in Icons/RelicIcons, kept likewise; a new one's is written from its Icon Link
    DLC          by its pack
    spell        [{id}]: the spells it unlocks. A spell needs all its unlock properties: Heart of the Maer gives Soul Drain
                 Ritual's and Thrall Effigy's Soul Unlock, not their Thrall Unlock or Thrall Conversion Unlock
    unit_unlock  [{id}]: the units it lets cities draft (Heart of the Maer's Ghost Ship, Nimue's scroll's Direcaster)
    properties   [{name, text}]: what it gives its owner's units that nothing else in the game gives, the menhirs'
                 Blessings. What a unit has too (the Accursed Lamenter's Damned Conduit) the site has an ability card for
    sources      where it comes from (Origins)

A source is {kind, name} and what its kind has:

    Fated Region       the region's name, realm_trait: the realm trait that puts it in a realm
    House Trade        the dwelling's name, dwelling: its id in FreeCities.json, bond and cost of the trade
    Quest              the quest's name, its Intro event's title ('' where the game fills in part of it), dwelling: the
                       Free Captain's who asks for it, bond: the one that starts it (Blood Bond)
    Ancient Wonder     the wonder, tab: its tier, story: the title of its story that ends with the artifact
    Cosmic Happening, Oceanic Happening    the happening, tab: its tab on the Happenings page
    Story Realm        the story realm, dlc: only for an artifact no other realm has: Ysariel's and Thulyana's scrolls and
                       the Horn of Mercy, each one of the Secrets of the Archmages' three
"""
import argparse, collections, json, os, re, struct, sys

import aow4diff, alltexts, tooltips
from citytree import Game, fields, refs, tags, value, msgid, hexid, units_needing, units_of
from worldmap import text_of, key_of, dlc_of, happening_tab, ids_in, realm_trait_packs
from ancientwonders import GameIcons, adventure_categories, adventure_category, site_events

ARTIFACT = '1'    # a TTokenDefinition's Type
ORDER = ('Fated Region', 'House Trade', 'Quest', 'Ancient Wonder', 'Oceanic Happening', 'Cosmic Happening', 'Story Realm')
# a script's own name for something (GRAVEGOLD_ISLAND_STRUCTURE); not a text's id, which has an @ on either side
VARIABLE = re.compile(rb'(?<![\w@])[A-Z][A-Z0-9]*(?:_[A-Z0-9]+){2,}(?![\w@])')


def held_string(s):
    """a string as raw data holds it, its length first: PD_FAMILY_CAPTAIN, not a longer name it starts"""
    return struct.pack('<I', len(s)) + s.encode()


class Origins:
    """where an artifact comes from, by what holds its id: a story event, a region's happening, a House Trade. What else
    names one gives none: a cheat, the Devouring Winds' "Relic Lost", an artifact's own triggers (the Hoarfrozen Paw's
    storm), an event that names several, which asks for them (the Giant Kings' finishers, Thagnokar's Heir and the like,
    and the Devouring Winds' end), a wonder's opening event, which asks whether you have it (the Vaultsphere's Touch of
    My'dhas)"""
    def __init__(self, game, T, site, artifacts, warn):
        from inplay import STORY_PACK
        from freecities import Trades, set_ids
        from heroskills import event_title
        from spells import holders, happening_events, object_fields
        self.game, self.T, self.warn, self.holders, self.story_pack = game, T, warn, holders, STORY_PACK
        self.title = lambda ev: event_title(T, game, ev)
        read = lambda *p: json.load(open(os.path.join(site, 'Data', *p), encoding='utf-8-sig'))
        self.held = holders(game, artifacts)
        self.asks = {u for u, n in collections.Counter(u for us in self.held.values() for u in us).items() if n > 1}
        pack = lambda r: os.path.basename(game.pack[r]).lower()

        # a fated region: a region definition in a realm trait's pack names the region's own pack (its Resource Pack),
        # which has the region's happening. Its name is the happening's: Core of Contamination is the files' Splitting of
        # Essence
        traits, packs = {hexid(t['resid']): t['name'] for t in read('GEN', 'RealmTraits.json')['traits']}, realm_trait_packs(game)
        trait_of = {}
        for r in game.of_class('TRMGRegionDefinition'):
            region = value(fields(game.node(r)).get('Resource Pack'))
            if region and packs.get(pack(r)) in traits: trait_of[region.lower()] = traits[packs[pack(r)]]
        self.regions = {pack(r): {'kind': 'Fated Region', 'name': alltexts.plain_name(text_of(T, r, 'Name')), 'realm_trait': trait_of[pack(r)]}
                        for r in game.of_class('TScriptedWorldCrisisResource') if pack(r) in trait_of}

        # a happening's events, by its schedule; an event no schedule shows by a name of its script's that it shares with
        # one happening of its pack (the Gravegold island's, whose events a structure starts)
        self.happening_of, self.happening_of_pack = happening_events(game, T, site)
        self.happenings = {alltexts.plain_name(h['name']).lower(): h for h in read('GEN', 'Happenings.json')['happenings']}
        self.crises = collections.defaultdict(dict)
        for r in game.of_class('TScriptedWorldCrisisResource'): self.crises[game.pack[r]][r] = set(VARIABLE.findall(game.raw[r]))

        # a dwelling's trades, and its captain: a hero its set defines, by the Alias the captain's quest names it with
        self.trades, self.set_ids = Trades(game, site, T.T, warn), set_ids(game, T.T)
        self.option_of, self.captains = {}, {}
        for s in game.of_class('THouseUpgradeSetSettings'):
            f = fields(game.node(s))
            house = self.trades.house(s)
            if not house: continue
            settings = fields(game.node(refs(fields(game.node(house)).get('House Trade Settings'))[0][1]))
            for field in ('Trade Options - Required', 'Trade Options - Optional'):
                for n, o in refs(settings.get(field)): self.option_of.setdefault(o, s)
            for entry in (fields(f.get('Mandatory') or ('o', '', [])).get('Entries') or ('l', []))[1]:
                for n, u in refs(fields(entry).get('Pick One')):
                    if u not in game.raw: continue
                    for h in object_fields(game.node(u), ('Alias', 'HeroArchetypeLink')): self.captains[held_string(value(h['Alias']))] = s
        self.quests = game.of_class('THouseQuestResource')
        # the bond that starts a captain's quest: the one the trigger that names them does
        self.bonds, states = collections.defaultdict(set), set(game.of_class('THouseDiplomaticStateDefinition'))
        for r in game.of_class('TTriggerR'):
            for a in self.captains:
                if a in game.raw[r]: self.bonds[a] |= ids_in(game.raw[r], states)

        # a wonder's story is an adventure set: the wonder names a category, which lists its sets, a story realm's script
        # names a set itself
        self.wonders = {w['name'].lower(): w for w in read('GEN', 'AncientWonders.json')['wonders']}
        cats, self.wonder_of = adventure_categories(game), {}
        for r in game.of_class('TSectorBaseR'):
            w = self.wonders.get(alltexts.plain_name(text_of(T, r, 'Screen Name')).lower())
            if w and adventure_category(game, r) in cats: self.wonder_of[cats[adventure_category(game, r)]] = w
        # An event that ends a story names its opening event, whose tag is the set's (its own can be another's: Belbedor's
        # has Zaethyl's)
        events = site_events(game)
        set_tags = {s: tags(fields(game.node(s)).get('Tags')) for s in game.of_class('TAdventureSet')}
        self.stories = {}    # an event -> [(the set of the story it ends, the story's opening event)]
        for e in {e for hs in self.held.values() for e in hs if e in events}:
            self.stories[e] = [(s, x) for x in events if x != e and x in events[e] for s, ts in set_tags.items() if any(t in events[x] for t in ts)]
        self.set_holders = holders(game, {s for ss in self.stories.values() for s, first in ss})

        # a story realm, by the pack its world loads
        self.realms = {}
        for r in game.of_class('TPlayerEmpireWorldTemplate'):
            f = fields(game.node(r))
            name = next((T.T.get(msgid(n)) for n in (f.get('World Names') or ('l', []))[1] if msgid(n)), None)
            if value(f.get('Resource Pack File')) and name:
                self.realms[value(f.get('Resource Pack File')).lower()] = {'kind': 'Story Realm', 'name': alltexts.plain_name(name), 'dlc': dlc_of(game, r)}

    def happening(self, ev):
        h = self.happening_of.get(ev) or self.happening_of_pack.get(self.game.pack[ev])
        if not h:
            mine = set(VARIABLE.findall(self.game.raw[ev]))
            crises = self.crises.get(self.game.pack[ev], {})
            found = [r for r, names in crises.items() if any(n in names and sum(n in o for o in crises.values()) == 1 for n in mine)]
            if len(found) == 1: h = self.happenings.get(alltexts.plain_name(text_of(self.T, found[0], 'Name')).lower())
        if not h: return None
        return {'kind': 'Oceanic Happening' if h['group'] == 'Oceanic' else 'Cosmic Happening', 'name': alltexts.plain_name(h['name']), 'tab': happening_tab(h)}

    def quest(self, ev):
        """a Free Captain's quest: the house quest that links the event, or that names the captain the event names"""
        raw = self.game.raw
        captains = [a for a in self.captains if a in raw[ev]]
        quests = [q for q in self.quests if any(a in raw[q] for a in captains) or ev in {i for n, i in alltexts.all_refs(self.game.node(q))}]
        captains = [a for a in self.captains if any(a in raw[q] for q in quests)]
        if len(quests) != 1 or len(captains) != 1: return None
        intro = refs(fields(self.game.node(quests[0])).get('Intro event'))
        name = self.title(intro[0][1]) if intro else ''
        # no name where the game fills one in: "Curse of the {TreasureName}", which each captain draws from a list
        return {'kind': 'Quest', 'name': '' if re.search(r'[{<]', name) else name, 'dwelling': self.set_ids[self.captains[captains[0]]],
                'bond': self.bond(self.bonds[captains[0]])}

    def bond(self, states):
        return text_of(self.T, next(iter(states)), 'Hyperlink') if len(states) == 1 else None

    def story(self, ev):
        """the stories an event ends, a wonder's or a story realm's"""
        for s, first in self.stories.get(ev, ()):
            for h in sorted(self.set_holders.get(s, ())):
                realm = self.realms.get(os.path.basename(self.game.pack[h]).lower())
                if h in self.wonder_of:
                    w = self.wonder_of[h]
                    yield {'kind': 'Ancient Wonder', 'name': w['name'], 'tab': w['tier'], 'story': self.title(first)}
                elif realm and self.story_pack.search(self.game.pack[h]): yield realm

    def one(self, u):
        if u in self.asks: return []
        game, cls, pack = self.game, self.game.cls(u), os.path.basename(self.game.pack[u]).lower()
        if pack in self.regions: return [self.regions[pack]]
        if cls == 'THouseTradeInstantTokenOptionR':
            s = self.option_of.get(u)
            if not s: return []
            needs = {i for n, i in refs(fields(game.node(u)).get('Minimum Diplomatic State Requirement'))}
            return [{'kind': 'House Trade', 'name': alltexts.plain_name(text_of(self.T, s, 'Screen Name')), 'dwelling': self.set_ids[s],
                     'bond': self.bond(needs), 'cost': self.trades.cost(u)}]
        if cls != 'TStoryEventResource': return []
        if self.story_pack.search(game.pack[u]): return [self.realms[pack]] if pack in self.realms else []
        return [s for s in (self.quest(u), self.happening(u), *self.story(u)) if s]

    def of(self, token):
        found = {}
        for u in sorted(self.held.get(token, ())):
            for s in self.one(u): found.setdefault((s['kind'], s['name'], s.get('story')), s)
        out = sorted(found.values(), key=lambda s: (ORDER.index(s['kind']), s['name']))
        return [s for s in out if s['kind'] != 'Story Realm'] or out


def build(game, T, site, warn):
    from spells import NOT_SPELLS, holders
    path = os.path.join(site, 'Data', 'GEN', 'Relics.json')
    old = {hexid(e['resid']): e for e in json.load(open(path, encoding='utf-8-sig')) if e.get('resid')}
    found = [r for r in game.of_class('TTokenDefinition') if value(fields(game.node(r)).get('Type')) == ARTIFACT]
    origins, icons, needed_by = Origins(game, T, site, found, warn), GameIcons(game), units_needing(game, site)

    spells_of, needs = collections.defaultdict(list), {}
    for s in json.load(open(os.path.join(site, 'Data', 'EN', 'Spells.json'), encoding='utf-8-sig')):
        rid = hexid(s['resid'])
        if rid in game.raw and s['id'] not in NOT_SPELLS:
            need = [p for n, p in refs(fields(game.node(rid)).get('Required Unlock Side Properties'))]
            for p in need: spells_of[p].append(s['id'])
            needs.setdefault(s['id'], []).append(set(need))    # spells sharing an id: each its own

    # what an artifact gives its owner's units: its TSideUnitProperty's Unit Property Link
    gives = {r: [(p, u) for n, p in refs(fields(game.node(r)).get('Properties')) if p in game.raw and game.cls(p) == 'TSideUnitProperty'
                 for m, u in refs(fields(game.node(p)).get('Unit Property Link')) if u in game.raw] for r in found}
    given_by = holders(game, {u for pu in gives.values() for p, u in pu})

    out = []
    for rid in found:
        f, e = fields(game.node(rid)), old.get(rid, {})
        name = alltexts.plain_name(text_of(T, rid, 'Screen Name'))
        props = [p for n, p in refs(f.get('Properties'))]
        spells = [i for i in dict.fromkeys(i for p in props for i in spells_of.get(p, [])) if any(n <= set(props) for n in needs[i])]
        units = units_of(props, needed_by)
        own = [u for p, u in gives[rid] if given_by[u] <= {p} and text_of(T, u, 'Screen Name')]
        icon = e.get('icon') or (icons.write(refs(f.get('Icon Link')), os.path.join(site, 'Icons', 'RelicIcons'), key_of(name)) or '')[:-4]
        sources, lore = origins.of(rid), text_of(T, rid, 'Screen Lore Description')
        if not icon: warn.append('%s: no picture' % name)
        if not sources: warn.append('%s: nothing the site knows gives it' % name)
        out.append({'id': e.get('id') or key_of(name), 'resid': str(int(rid, 16)), 'name': name, 'icon': icon, 'DLC': dlc_of(game, rid),
                    'description': text_of(T, rid, 'Screen Description'), **({'lore': lore} if lore else {}),
                    **({'spell': [{'id': i} for i in spells]} if spells else {}), **({'unit_unlock': [{'id': i} for i in units]} if units else {}),
                    **({'properties': [{'name': text_of(T, u, 'Screen Name'), 'text': text_of(T, u, 'Screen Description')} for u in own]} if own else {}),
                    'sources': sources})
    # as the file has them, the new ones after
    place = {r: i for i, r in enumerate(old)}
    out.sort(key=lambda e: (place.get(hexid(e['resid']), len(place)), e['DLC'] or '', e['name']))
    for r, e in old.items():
        if r not in found: warn.append('%s: in the list, not in the game' % e['name'])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    ap.add_argument('--verbose', action='store_true', help='also print each artifact\'s sources')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    game.cfg = cfg
    T = alltexts.Texts(game, tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else ''))
    warn = []
    out = build(game, T, site, warn)
    path = os.path.join(site, 'Data', 'GEN', 'Relics.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d artifacts -> %s' % (len(out), path))
    if args.verbose:
        for e in out: print('  %s: %s' % (e['name'], '; '.join(' | '.join(str(v) for v in s.values()) for s in e['sources'])))
    for w in dict.fromkeys(warn): print('  warning:', w)


if __name__ == '__main__':
    main()
