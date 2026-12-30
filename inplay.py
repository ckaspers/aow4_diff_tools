"""Which of the website's abilities and status effects no player meets in the game, though they are in its files, read from
the live game with a mod on top if one is given.

    python inplay.py --site PATH [--acp MOD.acp | --no-mod] [--verbose]

Writes Data/GEN/AbilitiesInPlay.json:

    left_out  [{slug, name, kind (Active, Status), why}]: what the Abilities pages leave out, and what it comes down to
    given_by  {slug: [{kind, id} | {kind, name, tab...}]}: of the active abilities in play, and of the status effects in play
              that share their name with another of other words (the four Sharpened Conjure Weapons, two Doomed), what the
              site has that gives them, for their cards to name. {kind, id}: what it judges (kind Spell, Hero Skill, Hero Item, Infusion,
              Unit, Medal, Siege Project, Tome, Structure; id the site's): the Forbidden Tome signature skill that names
              Fire Hex, the unit enchantment Tuning Kits for Overcharge, the Peacebringer that gains Arrow of Harmony as a
              Sworn Paragon, the medal reward that gives Sprint (a unit type's: Medal, by the slug of the reward its
              units have). {kind, name}: the first thing on the way up the site shows as a spell's source (InPlay.source):
              Trait: Herbivore for Consume Flora, Realm Trait: The Ashen War for the Reshaper dragons' gifts, Ancient
              Wonder: Archon Observatory, Ruler: Eldritch Sovereign, Hero Ambition: Conqueror. Not by a script's undecoded
              links (an infusion's names a quest whose event names a ruler's form), but for a story event the site names
              (an ancient wonder's, a happening's), whose script gives what it names (Free Their Souls)

Only what nothing of the dump in play holds is looked at: an active ability the dump's units, hero skills, items and
infusions don't have (the 68 abilities of LinkedAbilities.json, which effects give), and the status effects (which
effects inflict, or halos give: statuseffects.py's halos). Each is traced up what holds its id (`spells.holders`), as the game gives it: a status effect through
its descriptions (TMagicStatusEffectDescription), a description through the effects holding it, an effect through its
targeters, abilities, spells, units... A reference under a filter, an immunity, a requisite, an opposing status effect
or a tooltip names a thing without giving it and is skipped, as are visual effects (TFXResource). Three ways the game
gives a thing without holding its id are followed too: a unit's dynamic property data (TUnitDynamicPropertyGroupData)
names its group and gives its properties to what has that group; an ability plugin shows an ability by its name, turning
another ability into it (the Puppeteer signature skill makes the Eldritch Sovereign's Enthrall Puppeteer's Domination);
and a part nothing holds by id is given if something the site has in play names its whole DataStoreTag (the Forbidden
Tome signature skills' Fire Hex, Mass Plague, Renew...).

It is in play unless every way up ends in something no player meets:
    - a hero skill Data/GEN/HeroSkillSources.json leaves out (the old Dragon Lord Auras, "HS - ... DISABLED")
    - a spell Data/GEN/SpellBook.json leaves out (the Empire Tree's Rites)
    - a deprecated unit (the "DEPRECATED UNIT!" passive), or one nothing in the game fields (Data/GEN/UnitExtras.json's
      unused, unitextras.py: the Siege Trebuchet, the warships)
    - a story realm (its pack is a StoryRealm or Base_<Affinity>Realm one; not the handcrafted regions' TSR_ packs, which
      normal realms have)
    - a resource the game's files name as unused (DISABLED, Invalid, DEPRECATED, Test, Cheat Script...); not "Dummy": a
      property with no mechanics of its own is one, and the game gives it (the Forgotten Temple's souls' Doomed)
    - nothing: a part (an ability, effect, property, targeter, modifier, description, hero skill) nothing holds or names
What else is at the top (a story event, a happening, a map site, a trigger) is a way into the game.
"""
import argparse, collections, datetime, json, os, re, sys

import aow4diff, alltexts, tooltips
from citytree import Game, fields, refs, value, hexid, msgid
from spells import holders

# a reference under these fields names a thing without giving it
NOT_GIVING = re.compile(r'Filter|Forbidden|Immun|Opposing|Type Link|Tooltip|Blocked|Overriding|Instant Expire|Requisite|'
                        r'Condition|Exclu|Incompatib|Dispel|Prerequisite|Required|Unlock Requirement|Supercede|Must|Icon|FX|Visuali|Counter')
NOT_GIVERS = {'TFXResource', 'TGCALayerResource', 'TGameIconR', 'TDefaultGameConceptDescriptionResource', 'TGCNoesisTMLIconTag'}
# not "Dummy": a property with no mechanics of its own is one, and the game gives it (the Forgotten Temple's souls' Doomed)
UNUSED = re.compile(r'DISABLED|\bDisabled\b|Invalid|INVALID|\bUnused\b|UNUSED|DEPRECATED|Deprecated|\bTEST\b|\bTest\b|'
                    r'Cheat Script|SCRAPPED|\bOBSOLETE\b|Never Get|Unreachable')
STORY_PACK = re.compile(r'StoryRealm|/Base_\w+Realm\.rpk')
# a part works only when something holds it, as does a hero skill (heroskills.py: what no tree or source holds is left
# out); anything else at the top is a way into the game
PART = re.compile(r'(Effect|Targeter|Property|PropertyGroup|Modifier|Upgrade|Description|AbilityProperty|Ability|HeroSkill)$')


def deprecated_passives(site):
    """the "DEPRECATED UNIT!" passives' slugs (abilities.py's AbilityExtras.json)"""
    return {e['slug'] for e in json.load(open(os.path.join(site, 'Data', 'GEN', 'AbilityExtras.json'), encoding='utf-8'))['deprecated']}


def paths(node, target, path=()):
    """the field paths under which a decoded resource refers to target"""
    if not node: return
    if node[0] == 'r':
        if len(node) > 2 and node[2] == target: yield path
    elif node[0] == 'o':
        for label, owner, sub in node[2]: yield from paths(sub, target, path + (label,))
    elif node[0] == 'l':
        for sub in node[1]: yield from paths(sub, target, path)


class InPlay:
    def __init__(self, game, site, T=None):
        self.game = game
        read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
        # what the website already judges: (in play, what it is); and of what is in play, its kind and the site's id
        self.judged, self.site = {}, {}
        unused, deprecated = {r for r, e in read('Data', 'GEN', 'UnitExtras.json').items() if e.get('unused')}, deprecated_passives(site)
        for u in read('Data', 'EN', 'Units.json'):
            dead = any(x['slug'] in deprecated for x in u['primary_passives'])
            what = 'Deprecated unit: ' if dead else 'Unused unit: ' if str(u['resid']) in unused else 'Unit: '
            self.judged[hexid(u['resid'])] = (what == 'Unit: ', what + (u['name'] or u['id']))
            self.site[hexid(u['resid'])] = ('Unit', u['id'])
        out = {s['id'] for s in read('Data', 'GEN', 'HeroSkillSources.json')['left_out']}
        for s in read('Data', 'EN', 'HeroSkills.json'):
            if s.get('resid'):
                alive = bool(s.get('name')) and s['id'] not in out
                self.judged[hexid(s['resid'])] = (alive, ('Hero skill: ' if alive else 'Hero skill no one can get: ') + str(s.get('name')))
                self.site[hexid(s['resid'])] = ('Hero Skill', s['id'])
        bases = {str(t['base_hero_item_resid']) for t in read('Data', 'EN', 'ItemForgeTypes.json') if t.get('base_hero_item_resid')}
        for i in read('Data', 'EN', 'HeroItems.json'):
            if i.get('tier_numerals') or str(i['resid']) in bases:
                self.judged[hexid(i['resid'])] = (True, 'Hero item: ' + i['name']); self.site[hexid(i['resid'])] = ('Hero Item', i['id'])
        for i in read('Data', 'EN', 'ItemForgeUpgrades.json'):
            self.judged[hexid(i['resid'])] = (True, 'Infusion: ' + i['name']); self.site[hexid(i['resid'])] = ('Infusion', i['id'])
        book = read('Data', 'GEN', 'SpellBook.json')
        in_book, out_book = {s['id'] for s in book['spells']}, {s['name'] for s in book['left_out']}
        for s in read('Data', 'EN', 'Spells.json'):
            if s['id'] in in_book: self.judged[hexid(s['resid'])] = (True, 'Spell: ' + s['name']); self.site[hexid(s['resid'])] = ('Spell', s['id'])
            elif s['name'] in out_book: self.judged[hexid(s['resid'])] = (False, 'Spell no one can get: ' + s['name'])
        for kind, file in (('Siege Project', 'SiegeProjects'), ('Tome', 'Tomes'), ('Structure', 'StructureUpgrades')):
            for s in read('Data', 'EN', file + '.json'):
                self.judged[hexid(s['resid'])] = (True, kind.capitalize() + ': ' + s['name'].replace('<br>', ' '))
                self.site[hexid(s['resid'])] = (kind, s['id'])
        # what the site shows as a source that it doesn't judge, for given_by (with the game's texts, T): spells.Sources'
        # kinds (an ancient wonder by its event, a trait, a ruler, a happening, a culture), a realm trait by its pack (the
        # Ashen War's Reshaper dragons' gifts), a hero destiny by its name (Conqueror, whose ambition rewards the
        # Demolitionist trait); a ruler only one a player can pick (the Faction Creator's), a lord type template no ruler
        # type names by the ruler whose template has its unit (the Eldritch Sovereign's equipment backgrounds)
        self.sources = None
        if T is not None:
            from spells import Sources
            from worldmap import realm_trait_packs
            self.sources = Sources(game, T, site, [])
            self.trait_packs = realm_trait_packs(game)
            self.realm_traits = {hexid(t['resid']): t['name'] for t in read('Data', 'GEN', 'RealmTraits.json')['traits']}
            self.rulers = {x['name'] for x in read('Data', 'GEN', 'FactionCreation.json') if x.get('type') in ('Ruler Origin', 'SubType')}
            self.ruler_by_unit = {self.unit_of(t): n for t, n in self.sources.ruler.items() if t in game.raw and self.unit_of(t)}
        # a status effect's descriptions, by the property they apply
        self.descriptions = collections.defaultdict(set)
        for d in game.of_class('TMagicStatusEffectDescription'):
            for label, owner, sub in game.node(d)[2]:
                if label == 'Property Link' and sub and sub[0] == 'r' and len(sub) > 2: self.descriptions[sub[2]].add(d)
        # an ability plugin that shows an ability by its name: it turns another ability into that one, which no one
        # holds by id (the Puppeteer signature skill's makes the Eldritch Sovereign's Enthrall Puppeteer's Domination)
        self.plugins = collections.defaultdict(set)
        for p in game.of_class('TAbilityPluginProperty'):
            name = msgid(fields(game.node(p)).get('ScreenNameOverride'))
            if name: self.plugins[name].add(p)

    def unit_of(self, rid):
        return next((i for n, i in refs(fields(self.game.node(rid)).get('Unit Link'))), None)

    def source(self, rid):
        """what the site shows as giving what rid holds, for a resource it doesn't judge: [{kind, name, tab...}] or []. Not
        a hero skill: the site judges those a player can get, spells.Sources would name the others (HS - Fire Bomb)"""
        game = self.game
        if not self.sources or rid in self.judged or game.cls(rid) == 'THeroSkill': return []
        trait = self.trait_packs.get(os.path.basename(game.pack.get(rid, '')).lower())
        if trait: return [{'kind': 'Realm Trait', 'name': self.realm_traits[trait]}] if trait in self.realm_traits else []
        if game.cls(rid) == 'THeroDestinyR': return [{'kind': 'Hero Ambition', 'name': self.sources.named(rid)}]
        if game.cls(rid) == 'TLordTypeTemplate':
            name = self.sources.ruler.get(rid) or self.ruler_by_unit.get(self.unit_of(rid))
            return [{'kind': 'Ruler', 'name': name}] if name in self.rulers else []
        return self.sources.one(rid)

    def shown_by(self, rid):
        """the ability plugins that show an ability by its name"""
        if self.game.cls(rid) != 'TAbilityProperty': return set()
        return self.plugins.get(msgid(fields(self.game.node(rid)).get('Screen Name')), set())

    def dead_end(self, rid, own=False):
        """why no player meets this resource, or None. Its own name (own: what is traced) says nothing: a holder's does"""
        game = self.game
        if rid in self.judged: return None if self.judged[rid][0] else self.judged[rid][1]
        if STORY_PACK.search(game.pack.get(rid, '')): return "A story realm's: " + game.name(rid)
        if not own and UNUSED.search(game.name(rid)): return 'Unused: ' + game.name(rid)
        return None

    def descendants(self, rid, depth=4):
        """what a resource holds, a few steps down: its own parts, whose texts name its tag"""
        out, frontier = set(), {rid}
        for _ in range(depth):
            nxt = set()
            for r in frontier:
                if r not in self.game.raw: continue
                for i in self._refs(self.game.node(r)):
                    if i not in out and i in self.game.raw: out.add(i); nxt.add(i)
            frontier = nxt
        return out

    def _refs(self, node):
        if not node: return
        if node[0] == 'r':
            if len(node) > 2 and node[2]: yield node[2]
        elif node[0] == 'o':
            for label, owner, sub in node[2]: yield from self._refs(sub)
        elif node[0] == 'l':
            for sub in node[1]: yield from self._refs(sub)

    def namers(self, rid):
        """what the website has in play that names a resource's DataStoreTag, the whole tag, in its data (but its own
        parts): a way the game gives it that isn't by id (a Forbidden Tome signature skill's abilities). Not what has the
        same tag itself: the Ritualist's Reclaiming Attacks took the place and the tag of the old Overflowing Restoration
        (HS_OVERFLOWING_RESTORATION), which no tree holds, and doesn't give its Restore (Overflowing) (the maintainer,
        2026-12-29: "It most definitely doesn't come from Reclaiming Attacks...")"""
        tag = value(fields(self.game.node(rid)).get('DataStoreTag'))
        if not tag: return []
        word, own = re.compile(rb'(?<![A-Za-z0-9_])' + re.escape(tag.encode()) + rb'(?![A-Za-z0-9_])'), self.descendants(rid) | {rid}
        return [r for r, (ok, _) in self.judged.items() if ok and r in self.game.raw and r not in own and word.search(self.game.raw[r])
                and value(fields(self.game.node(r)).get('DataStoreTag')) != tag]

    def above(self, rid):
        """what a resource names that holds it: a unit's dynamic property data names its group, and gives its properties
        to what has that group"""
        if self.game.cls(rid) != 'TUnitDynamicPropertyGroupData': return set()
        return {i for n, i in refs(fields(self.game.node(rid)).get('Dynamic Group Link')) if i in self.game.raw}

    def gives(self, holder, target):
        """the field under which holder gives target; None where it only names it"""
        game = self.game
        if game.cls(holder) in NOT_GIVERS: return None
        if holder in self.descriptions.get(target, ()): return 'Property Link'
        if holder in self.shown_by(target): return 'ScreenNameOverride'
        if holder in self.above(target): return 'Dynamic Group Link'
        if game.cls(holder) == 'TMagicStatusEffectDescription': return None    # an opposing or overriding description
        found = ['/'.join(p) for p in paths(game.node(holder), target)]
        if not found: return 'raw'          # a script's links aren't decoded: an AddProperty, an event's reward
        giving = [p for p in found if not NOT_GIVING.search(p)]
        return giving[0] if giving else None

    def trace(self, targets, depth=16):
        """{target: (in play, [what it comes down to])}; and self.givers: {target: {(kind, site id)}}, what the site has in
        play that gives it, a unit type's medal reward as ('Medal', its slug)"""
        game = self.game
        parents = collections.defaultdict(dict)
        frontier, seen = set(targets), set(targets)
        for _ in range(depth):
            if not frontier: break
            h = holders(game, list(frontier))
            nxt = set()
            for child in frontier:
                for p in set(h.get(child, ())) | self.descriptions.get(child, set()) | self.shown_by(child) | self.above(child):
                    field = self.gives(p, child)
                    if field is None: continue
                    parents[child][p] = field
                    if p not in seen and p not in self.judged and not self.dead_end(p):
                        seen.add(p)
                        nxt.add(p)
            frontier = nxt
        # the top: judged, a dead end, or with nothing above. A part nothing holds works only if something in play
        # names its DataStoreTag
        alive = {}
        tops = {}
        named = {}
        targets = set(targets)
        for r in seen | {p for ps in parents.values() for p in ps}:
            dead = self.dead_end(r, own=r in targets)
            if dead: alive[r] = False; tops[r] = dead
            elif r in self.judged: alive[r] = True; tops[r] = self.judged[r][1]
            elif not parents.get(r):
                if PART.search(game.cls(r)):
                    alive[r] = None; tops[r] = 'Nothing gives it: %s [%s]' % (game.name(r), game.cls(r))
                else:
                    alive[r] = True; tops[r] = '%s [%s]' % (game.name(r), game.cls(r))
        # a part nothing holds by id is given if something in play names its tag
        for r in [r for r, a in alive.items() if a is None]:
            by = self.namers(r)
            alive[r] = bool(by)
            if by: tops[r] = 'Named by ' + self.judged[by[0]][1]; named[r] = by
        changed = True
        while changed:
            changed = False
            for r, ps in parents.items():
                if alive.get(r) or self.dead_end(r, own=r in targets): continue
                if any(alive.get(p) for p in ps):
                    alive[r] = True
                    changed = True
        out = {}
        self.givers = {}
        for t in targets:
            reasons = set()
            self._tops(t, parents, tops, reasons, set())
            out[t] = (bool(alive.get(t)), sorted(reasons))
            if alive.get(t):
                self.givers[t] = set()
                self._givers(t, parents, tops, named, self.givers[t], set(), target=True)
        return out

    def _givers(self, r, parents, tops, named, acc, seen, target=False):
        """what the site has in play at the top of a way up from r; a medal reward (a unit type's: Champion Medal -
        Sprint Property) by its id, the dump's slug of the reward its units have; and on the way, the first thing the site
        shows as a source that it doesn't judge (source: the Herbivore form trait, The Ashen War), as ('Source', its json)"""
        if r in seen: return
        seen.add(r)
        if not target and not self.dead_end(r):
            found = self.source(r)
            if found:
                for s in found: acc.add(('Source', json.dumps(s, sort_keys=True)))
                return
        if r in tops:
            for g in named.get(r, [r]):
                if self.judged.get(g, (False,))[0] and g in self.site: acc.add(self.site[g])
            return
        for p, field in parents.get(r, {}).items():
            if 'Medal Rewards' in field: acc.add(('Medal', r.lower()))
            # not by a script's undecoded links (an infusion's names a quest whose event names a ruler's form), but for
            # an event the site names (an ancient wonder's, a happening's), whose script gives what it names: Free Their
            # Souls, the Archon Observatory's
            elif field != 'raw' or (self.game.cls(p) == 'TStoryEventResource' and self.source(p)):
                self._givers(p, parents, tops, named, acc, seen)

    def _tops(self, r, parents, tops, acc, seen):
        if r in seen: return
        seen.add(r)
        if r in tops: acc.add(tops[r]); return
        for p in parents.get(r, ()): self._tops(p, parents, tops, acc, seen)


def at_risk(site):
    """the abilities and status effects nothing of the dump in play holds: {id: (kind, slug, name)}"""
    read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
    abilities = read('Data', 'EN', 'Abilities.json') + read('Data', 'GEN', 'LinkedAbilities.json')
    status = {e['slug'] for e in read('Data', 'EN', 'StatusEffects.json')}
    halos = read('Data', 'GEN', 'StatusEffects.json')['halos']
    held, deprecated = set(), deprecated_passives(site)
    unused = {r for r, e in read('Data', 'GEN', 'UnitExtras.json').items() if e.get('unused')}
    for u in read('Data', 'EN', 'Units.json'):
        if str(u['resid']) in unused or any(x['slug'] in deprecated for x in u['primary_passives']): continue
        for k in ('abilities', 'primary_passives', 'secondary_passives') + tuple('medal_rewards_%d' % n for n in range(2, 7)):
            held |= {x['slug'] for x in u.get(k) or []}
    out = {s['id'] for s in read('Data', 'GEN', 'HeroSkillSources.json')['left_out']}
    for s in read('Data', 'EN', 'HeroSkills.json'):
        if s.get('resid') and s.get('name') and s['id'] not in out: held |= {x['slug'] for x in s.get('abilities') or []}
    bases = {str(t['base_hero_item_resid']) for t in read('Data', 'EN', 'ItemForgeTypes.json') if t.get('base_hero_item_resid')}
    for i in read('Data', 'EN', 'HeroItems.json'):
        if i.get('tier_numerals') or str(i['resid']) in bases: held |= {x['slug'] for x in i['ability_slugs']}
    for i in read('Data', 'EN', 'ItemForgeUpgrades.json'): held |= {x['slug'] for x in i.get('abilities') or []}
    targets = {}
    for a in abilities:
        if a['slug'] in held or not a.get('name'): continue
        kind = 'Status' if a['slug'] in status else 'Active' if 'actionPoints' in a else None
        if kind and re.fullmatch(r'[0-9A-Fa-f]{16}', a['slug']): targets[a['slug'].upper()] = (kind, a['slug'], a['name'])
    for e in halos: targets[e['slug'].upper()] = ('Status', e['slug'], e['name'])
    return targets


def namesakes(site, dead):
    """the status effects, but for the dead ones, that share their name with another whose text is not theirs: also with one a
    unit has (Holy Aura, and what its halo gives the units beside it)"""
    texts = collections.defaultdict(lambda: collections.defaultdict(set))
    read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
    status = read('Data', 'GEN', 'StatusEffects.json')
    slugs = {e['slug'] for e in status['effects'] + status['halos']} - dead
    for a in read('Data', 'EN', 'Abilities.json') + status['halos']:
        if a['slug'] in slugs: texts[a['name']][a.get('description')].add(a['slug'])
    return {s for t in texts.values() if len(t) > 1 for copies in t.values() for s in copies}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    ap.add_argument('--verbose', action='store_true', help='also list what is in play and what it comes down to')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    game.cfg = cfg
    targets = {t: v for t, v in at_risk(site).items() if t in game.raw}
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    play = InPlay(game, site, alltexts.Texts(game, texts))
    result = play.trace(list(targets))
    left_out, given_by, twins = [], {}, namesakes(site, {targets[t][1] for t, (alive, why) in result.items() if not alive})
    order = ('Spell', 'Hero Skill', 'Hero Item', 'Infusion', 'Unit', 'Medal', 'Siege Project', 'Tome', 'Structure')
    for t, (alive, why) in sorted(result.items(), key=lambda x: (targets[x[0]][0], targets[x[0]][2], x[0])):
        kind, slug, name = targets[t]
        if args.verbose and alive: print('  in play  %-7s %-32s %s' % (kind, name[:32], '; '.join(why)[:150]))
        if not alive:
            left_out.append({'slug': slug, 'name': name, 'kind': kind, 'why': '; '.join(why[:4]) or 'Nothing gives it'})
        elif (kind == 'Active' or slug in twins) and play.givers.get(t):
            judged = sorted((g for g in play.givers[t] if g[0] != 'Source'), key=lambda g: (order.index(g[0]), g[1]))
            named = sorted((json.loads(g[1]) for g in play.givers[t] if g[0] == 'Source'), key=lambda s: (s['kind'], s['name']))
            given_by[slug] = [{'kind': k, 'id': i} for k, i in judged] + named
    out = os.path.join(site, 'Data', 'GEN', 'AbilitiesInPlay.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, 'left_out': left_out, 'given_by': given_by},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')
    c = collections.Counter(e['kind'] for e in left_out)
    print('%d abilities and status effects nothing of the dump holds; left out: %d active, %d status; %d with what gives them -> %s'
          % (len(targets), c['Active'], c['Status'], len(given_by), out))
    for e in left_out: print('  out  %-7s %-32s %s' % (e['kind'], e['name'][:32], e['why'][:160]))


if __name__ == '__main__':
    main()
