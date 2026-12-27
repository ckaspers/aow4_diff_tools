"""The spells and siege projects for an aow4db-style website, read from the live game, with a mod on top if one is given.

    python spells.py --site PATH [--acp MOD.acp | --no-mod]

Writes Data/GEN/SpellBook.json and Relics.json, and the icons of what the dump leaves out to Icons/SpellIcons/ and Icons/SiegeProjectIcons/.
The site folder is --site, else config.json's "site"; the mod is --acp, else the first .acp in the Mods folder.

Costs, categories, where a spell comes from and DLCs are the live game's. Texts are the dump's (Data/EN/Spells.json): the
game fills in its own values there, where alltexts.Texts can only give the lowest a shared tag holds; only what the
dump leaves out, or a value it lost ("a -hex radius"), is filled here.

    spells   key, id, name, variant (of spells sharing an id, what tells them apart), page, tabs, type, tactical, cost and
             upkeep [[amount, icon]] (its Cost Data Link's), unit_upkeep [[amount, icon]] (a unit enchantment's, added to
             the upkeep of each unit it is on: the Upkeep Link of the unit upgrades it gives, TUnitUpgradeUpkeep; its own
             upkeep is none), op (casting points), description, requisites, units, spawns (of a spell that summons
             a unit at random, the unit categories it draws from: spawn_categories), offers (of those a recruit draws
             from: {category: {options, weights}}), sources, tier, affinities, dlc, icon (the dump's, or the game's for
             what it leaves out, in Icons/SpellIcons; a hand capture in Icons/SummonIcons/<id>.png of the unit the game
             draws in its place when the spell has none, or summons one unit and its icon isn't art made for it:
             draws_unit, art_for; a warning names one without its capture); trade and captain, of a spell a
             dwelling's House Trade unlocks (Pirate Bond's six captains, with the tome's Conjure Pirate Captain):
             trade {dwelling: FreeCities.json's id, state: the bond it takes, cost [[amount, icon]]}, captain {traits
             [{name, text}], classes: the hero classes the captain can be, the game's names} (house_trade); requires,
             of one needing several properties, those its sources don't all give: [{name, icon (of the resource the
             property shows, Souls; else None), sources (what gives it, one of; a tome by its Initial Side Properties)}]
    siege    key, id, name, tab, cost, damage, description, sources, tier, affinities, dlc, icon, requires
    sources  kind (Tome, Magic Victory, Hero Skill, Artifact, Secret Spell, Ancient Wonder, Landmark, Cosmic Happening, Oceanic
             Happening, City Structure, Culture, Trait, Ruler), name (the game's: a sub-culture's "<culture>: <sub-culture>",
             a ruler's its main type's, Storm Giant King), of a tome its id, tier, icon, affinities, of a wonder or a
             happening its tab on its page (a wonder's tier, a happening's tab on the Happenings page: happening_tab).
             A happening's are its events (an Oceanic one's prizes too) and what a pack holding it alone holds (the Fey
             Invasion's scripts: Toll of Seasons)
    sites    id, name, type, link, image, units: the wonders, landmarks and Oceanic happenings that give units, for a unit's page
    left_out name, why: spells the game has and no one can get, which the old pages listed
    unit_classes  tag, name: the unit classes in the game's army order (Stack Order Priority, highest first), for the
             Enchantments page's class buttons (unit_classes)

A spell is unlocked by a player property (Required Unlock Side Properties); the resources that hold the property's id are
where it comes from. Several spells sharing an id and a text are one card with all their sources (a Counter Stance for each
oath); with different texts each has its own, under its variant's name (an Ancestral Harmony for each animal).
"""
import argparse, bisect, collections, datetime, json, os, re, struct, sys

import aow4diff, alltexts, stale, tooltips
from ancientwonders import GameIcons, text_of
from spawnsets import category_sets
from citytree import Game, fields, refs, names, tags, value, msgid, hexid, units_needing, units_of
from enchantments import unit_upgrades
from worldmap import dlc_of, key_of, happening_tab, schedule, story_events, text_of as wm_text

SPELL_CLASSES = ('TCombatSpecialOperationR', 'TSustainedSpecialOperationR', 'TInstantSpecialOperationR',
                 'TRaceTransformationSpecialOperationR', 'TDoomsdaySpecialOperationR', 'TMapSpecialOperationR',
                 'TBoostHouseSpecialOperationR', 'TShareResourcesSpecialOperationR',
                 'TStrategicPositionInstantSpecialOperationR', 'TBoostDiplomaticTokenSpecialOperationR')
# a property nothing gives: how the game switches a spell off, or casts it from elsewhere (the Empire Tree's Rites)
OUT_OF_REACH = re.compile(r'Dummy|DUMMY|Unreachable|Inaccessible|Unobtainable|\(Unused\)|Block Test|Never Get')
STORY = re.compile(r'Realm_Scripts')
# what the data doesn't tell, from the maintainer: spell resources that are no spell a player has
NOT_SPELLS = {'construct_population': 'Not in use', 'signet_of_loyalty': 'Not in use', 'move_portal': 'Not a spell: the button that moves a Shrouded Isles portal',
              'bone_horror_ritual': 'An old mod spell, not in use', 'astral_wisp_ritual': "Replaced by Astral Keeper Ritual in the mod"}
STRATEGIC = {'Summon Spell': 'Summon', 'Terraforming Spell': 'Terraforming', 'Enemy Army Spell': 'EnemyArmy',
             'Friendly Army Spell': 'FriendlyArmy', 'World Spell': 'World', 'Sustained World Spell': 'World', 'City Spell': 'City',
             'Sustained City Spell': 'City', 'Spell Victory': 'Victory'}
TRANSFORMATION = {'Minor Race Transformation': 'Minor', 'Major Race Transformation': 'Major'}
AFFINITIES = {'empireorder': 'Order', 'empirechaos': 'Chaos', 'empirenature': 'Nature', 'empirematter': 'Materium',
              'empirearcana': 'Astral', 'empireshadow': 'Shadow'}
# a count the dump writes in one form for any number ("3 Turn", "15 Temporary Hit Point"); not "a 3 Turn cooldown"
COUNTED = re.compile(r'(?<![\w./-])(\d+)(\s*(?:<\w+></\w+>\s*)?(?:<hyperlink>)?\s*(?:<\w+></\w+>\s*)?(?:Temporary )?)'
                     r'(Hit Point|Turn|Thrall|Soul|Transformation)\b(?!s\b)(?!(?:</hyperlink>)?\s*(?:cooldown|duration|limit))', re.I)
LOST_VALUE = re.compile(r'(?<![\d%])-hex\b')


def plain(s): return re.sub(r'<[^>]+>', '', s or '').strip()


def draws_unit(f, units):
    """whether the game draws the unit a spell summons in place of its icon, in its tome and spell book: a summon spell
    with one unit (the maintainer, 2026-12-19, in game: Summon Zealot, Balor, Banshee and Lesser Tide Spirit show their
    unit; Summon Flame Incarnate and Summon Sprite, a choice of two, their icons). The site has the unit as the game draws
    it, from its model (no game file holds that picture), only by hand, in Icons/SummonIcons"""
    return len(units) == 1 and any('Unit Summon' in n for n in names(f.get('ScreenTypeLink')))


def name_words(s): return re.sub(r'^(summon|conjure|call)', '', re.sub(r'[^a-z]', '', s.lower()))


def art_for(image, name):
    """whether an icon's image is art made for the spell of that name, its art named for it: Summon Lesser Tide Spirit's
    TomeIcon_StrategicSpell_SummonLesserTideSpirit, which the site shows though the game draws the unit (the maintainer
    prefers the art); not Summon Balor's TomeIcon_StrategicSpell_SummonIrregulars, Summon Banshee's ..._RaiseZombie, nor
    Summon Zealot's Pantheon_BerserkersGreataxe, no spell's art, which the game leaves in icons it draws the unit over"""
    return bool(image and re.match(r'(TomeIcon|SpellIcon)_', image)) and name_words(image.split('_')[-1]) == name_words(name)


GENERAL_TRAIT_TEXT = 'HERO_TRAIT@COMBAT_GENERAL@DESCRIPTION'


def unit_has(game, T, rid, missing):
    """what a hero trait (THeroTraitProperty) whose text is the game's general "Unit has:" gives, which that text leaves
    out: a bullet for each of its Unit Properties, linked by its DataStoreTag as the game's texts link it (Intimidating:
    Intimidating Aura, Vicious Killer), '' where it has none. missing: the names of properties with no tag to link"""
    links = []
    for n, p in refs(fields(game.node(rid)).get('Unit Properties')):
        tag = value(fields(game.node(p)).get('DataStoreTag')) if p in game.raw else None
        if tag: links.append(T.grouped('PROPERTIES', tag, 'Hyperlink'))
        else: missing.append(n)
    return '<bulletlist>' + ''.join('<bullet>%s</bullet>' % l for l in links) + '</bulletlist>' if links else ''


def trait_text(game, T, rid, missing):
    """a hero trait's text, the game's, with what it gives where that is its general "Unit has:" (unit_has)"""
    text = text_of(T, rid, 'Screen Description')
    if msgid(fields(game.node(rid)).get('Screen Description')) == GENERAL_TRAIT_TEXT: text += unit_has(game, T, rid, missing)
    return text


def object_fields(node, wanted):
    """the fields of each object in a resource that has all the wanted fields, in order"""
    out = []
    def walk(n):
        if isinstance(n, tuple) and n and n[0] == 'o':
            f = {k: v for k, t, v in n[2]}
            if all(w in f for w in wanted): out.append(f)
            for k, t, v in n[2]: walk(v)
        elif isinstance(n, tuple) and n and n[0] == 'l':
            for x in n[1]: walk(x)
    walk(node)
    return out


def hero_alias(game, rid):
    """the alias of the hero a spell brings into combat (a TTacticalPositionSummonHeroEffect's Hero Alias, reached through
    its targeters and effects), None for other spells"""
    seen, todo = set(), [(rid, 0)]
    while todo:
        r, depth = todo.pop(0)
        if r in seen or r not in game.raw: continue
        seen.add(r)
        found = value(fields(game.node(r)).get('Hero Alias'))
        if found: return found
        for n, i in alltexts.all_refs(game.node(r)):
            if depth < 4 and i in game.raw and re.search(r'Targeter|Effect', game.cls(i)): todo.append((i, depth + 1))
    return None


def dump_text(s):
    """a dump's text with what it does differently from the site: numbers run into a link's icon, one form for any count"""
    t = re.sub(r'(\d)(<hyperlink>)(<\w+></\w+>)\s*', r'\1 \2\3 ', s or '')
    return COUNTED.sub(lambda m: m.group(0) if m.group(1) == '1' else m.group(1) + m.group(2) + m.group(3) + 's', t)


def resources(node):
    block = fields(node).get('Entries') if node else None
    return [((refs(fields(e).get('Resource')) or [(value(fields(e).get('Resource')),)])[0][0], int(float(value(fields(e).get('Value')) or 0)))
            for e in (block[1] if block and block[0] == 'l' else [])]


def spawn_categories(game, rid, sets_of, weight_of, units_of_set=None):
    """(categories, offers) of a spell that summons a unit at random, ([], {}) for the others. categories: the unit
    categories its summon effects name (their CategoryName, all_spawnsets.json's category), reached through its targeters
    and effects. A category the game still has but no effect names is no part of it: Evolved's Raise Undead Army summons
    from its T3 category alone, while the game keeps its Low and Mid ones.
    At random is a summon from a category of more than one unit, or a recruit offering fewer of them to choose from than it
    has (Call Wild Animal: 4 of the 14 of its default animals). One that offers them all is the player's choice (Call Young
    Dragon, Summon Sprite), and a category of one unit is that unit (Crystallize Essence's Lithorine of each tier). A spell
    that is random anywhere keeps all its categories: Summon Elemental's single spirits tell what each land gives.
    A unit it summons that spawns units by itself, by an auto spell, gives its spell those spawns: Totem of the Wild spawns
    a random animal as it is summoned and at the start of its next turns (units_of_set: {set: its units}). The summoned
    unit's own category is then no part of them, only the units it spawns.
    offers: {category: {"options": how many a recruit offers, "weights": {set: its pick weight where not 100}}}, from the
    recruit's Recruitment Settings (weight_of)
    sets_of: {CategoryName: its units' sets}, of every category of that name, as the game adds them up, with their Sub
    Categories' (spawnsets.category_sets)"""
    out, offers, random, seen, todo, spawners = [], {}, False, set(), [(rid, 0)], []
    while todo:
        r, depth = todo.pop(0)
        if r in seen or r not in game.raw: continue
        seen.add(r)
        for n, i in alltexts.all_refs(game.node(r)):
            if i not in game.raw: continue
            if game.cls(i) == 'TUnitCategory':
                category = value(fields(game.node(i)).get('CategoryName'))
                if not category: continue
                if category not in out: out.append(category)
                units = len(set(sets_of.get(category, [])))
                if 'Recruit' in game.cls(r):
                    f = fields(game.node(r))
                    # FNumRecruitmentOptions' default in the schema is 3
                    offered = int(value(f.get('Num Recruit Options')) or 3)
                    weights = {x: w for x in dict.fromkeys(sets_of.get(category, [])) for w in [weight_of(x, f.get('Recruitment Settings'))] if w != 100}
                    offers[category] = {'options': offered, 'weights': weights}
                    if units > offered: random = True
                elif units > 1: random = True
                elif units == 1 and 'Summon' in game.cls(r) and units_of_set:
                    spawners += [u for u in units_of_set.get(sets_of[category][0], []) if u not in spawners]
            elif depth < 5 and re.search(r'Targeter|Effect|Event', game.cls(i)): todo.append((i, depth + 1))
    out, offers = (out, offers) if random else ([], {})
    for u in spawners:
        for n, p in refs(fields(game.node(u)).get('Properties')):
            if p in game.raw and game.cls(p) == 'TUnitAutoSpellProperty' and p != rid:
                more, more_offers = spawn_categories(game, p, sets_of, weight_of)
                out += [c for c in more if c not in out]
                offers.update(more_offers)
    return out, offers


def pick_weights(game, warn):
    """weight_of(set, settings): a set's pick weight in a recruit's Recruitment Settings, 100 unless an entry's filter takes
    its unit, the first that does (Call Wild Animal: Tier II animals that Evolve 40, other Tier II ones 75). A filter's
    requisites are a tier's ("Tier 2 Requisite") and Evolve's, which the unit's tier resource tells ("Evolve - Tier 2"): the
    game gives units those properties itself, out of the data"""
    unit_of = {}
    for r in game.of_class('TBaseUnitR'):
        tag = value(fields(game.node(r)).get('DataStoreTag'))
        if tag: unit_of.setdefault(tag, r)
    for r in game.of_class('TUnitSet'):
        f = fields(game.node(r))
        units = [i for n, i in refs(f.get('Units')) if i in game.raw]
        if value(f.get('SetName')) and units: unit_of[value(f.get('SetName'))] = units[0]

    def meets(unit, req):
        tier = refs(fields(game.node(unit)).get('Tier Resource Link'))
        m = re.match(r'(Evolve - )?Tier (\d+)$', tier[0][0].strip()) if tier else None
        f = fields(game.node(req)) if req in game.raw else {}
        level = [t.rsplit('.Tier', 1)[1] for t in tags(f.get('Tags')) if t.startswith('Logic.RequisiteLogic.Tier.Tier')]
        if level: return bool(m) and m.group(2) == level[0]
        if value(f.get('DataStoreTag')) == 'EVOLVE_REQUISITE': return bool(m and m.group(1))
        warn.append("a recruit's pick weight asks %s, which spells.py cannot tell of a unit" % game.name(req))
        return False

    def weight_of(set_name, settings):
        unit = unit_of.get(set_name)
        for e in (fields(settings).get('Entries') or ('l', []))[1]:
            f = fields(e)
            filt = fields(f.get('Requisite Filter'))
            need = lambda *labels: [i for l in labels for n, i in refs(filt.get(l))]
            must, any_of, never = need('Must Have Requisites', 'field_5'), need('Required Requisites', 'field_3'), need('Forbidden Requisites', 'field_4')
            if unit and all(meets(unit, q) for q in must) and (not any_of or any(meets(unit, q) for q in any_of)) and not any(meets(unit, q) for q in never):
                return int(value(f.get('Pick Weight')) or 100)
        return 100
    return weight_of


def amounts(text):
    """[[amount, icon]] of a dump's cost ("150<gold></gold> 150<mana></mana> ")"""
    return [[int(n), tag] for n, tag in re.findall(r'(\d+)<(\w+)></\w+>', text or '')]


def holders(game, ids):
    """for each id, the resources holding it, found in their raw data: all of it in one buffer, searched for each id's
    high half (few differ) with the low half checked, as an id's two halves are written low first"""
    rids = list(game.raw)
    starts, at = [], 0
    for rid in rids:
        starts.append(at)
        at += len(game.raw[rid])
    data = b''.join(game.raw[rid] for rid in rids)
    by_high = collections.defaultdict(dict)
    for i in ids: by_high[struct.pack('<I', int(i[:8], 16))][struct.pack('<I', int(i[8:], 16))] = i
    out = collections.defaultdict(set)
    for high, lows in by_high.items():
        at = data.find(high, 4)
        while at != -1:
            i = lows.get(data[at - 4:at])
            if i:
                rid = rids[bisect.bisect_right(starts, at - 4) - 1]
                if rid != i: out[i].add(rid)
            at = data.find(high, at + 1)
    return out


def happening_events(game, T, site):
    """(happening_of, happening_of_pack): a happening's events are its (story_events: an Oceanic one's prizes too, The Great
    Flood's "The Great Flooding" events), and so is what a pack holding one happening alone holds (the Fey Invasion's
    scripts, Toll of Seasons'): {event: happening} and {pack: happening}, Happenings.json's happenings, found by the
    happening's Name (a copy the site doesn't list is its card's too: Toll of Seasons' manager, the Fey Invasion's pack).
    Shared with heroskills.py and heroitems.py (2026-12-26), which named a happening by its events' names until then"""
    happenings = {plain(h['name']).lower(): h for h in json.load(open(os.path.join(site, 'Data', 'GEN', 'Happenings.json'), encoding='utf-8-sig'))['happenings']}
    happening_of, keys_of_pack = {}, collections.defaultdict(set)
    for rid in game.of_class('TScriptedWorldCrisisResource'):
        h = happenings.get(plain(wm_text(T, rid, 'Name')).lower())
        if not h: continue
        keys_of_pack[game.pack[rid]].add(h['key'])
        for ev in story_events(game, rid, schedule(game, rid), follow=h['group'] == 'Oceanic'): happening_of.setdefault(ev, h)
    keyed = {h['key']: h for h in happenings.values()}
    return happening_of, {p: keyed[next(iter(ks))] for p, ks in keys_of_pack.items() if len(ks) == 1}


class Sources:
    """who gives a player property"""
    def __init__(self, game, T, site, props):
        self.game, self.T = game, T
        read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
        self.tomes = {hexid(t['resid']): t for t in read('Data', 'EN', 'Tomes.json')}
        self.wonders = {w['name'].lower(): w for w in read('Data', 'GEN', 'AncientWonders.json')['wonders']}
        self.happening_of, self.happening_of_pack = happening_events(game, T, site)
        # a tome's kind by its Tags (tomes.tome_kind): Pact, General, Culture
        from tomes import tome_kind    # here: it imports this module
        self.tome_kind = {t['id']: tome_kind(set(tags(fields(game.node(rid)).get('Tags')))) for rid, t in self.tomes.items() if rid in game.raw}
        # a sub-culture's culture, for its name ("Primal: Mire Crocodile")
        from unitextras import subculture_givers    # here: it imports this module
        self.culture_of = {sub: culture for culture, subs in subculture_givers(game) for sub in subs}
        # what a tome gives when it is researched, its Initial Side Properties (Tome of Souls: Soul Unlock), and the resource
        # a property shows (a TIncomeResourceDefinition's Display Requirements: Soul Unlock, Souls): for what else a spell
        # needs (also)
        self.tome_gives = collections.defaultdict(list)
        for rid, t in self.tomes.items():
            if rid in game.raw and t['id']:
                for n, p in refs(fields(game.node(rid)).get('Initial Side Properties')): self.tome_gives[p].append(t)
        self.resource_of = {p: r for r in game.of_class('TIncomeResourceDefinition') for n, p in refs(fields(game.node(r)).get('Display Requirements'))}
        # a ruler type's name, its THeroMainType's (Storm Giant King), by the Lord Type Template it names
        self.ruler = {t: self.named(r) for r in game.of_class('THeroMainType') for n, t in refs(fields(game.node(r)).get('Lord Type Template'))}
        # a small id can turn up in a resource's numbers: its decoded links say whether it really holds one. Not for the
        # others, as a script's links aren't decoded (a story event's AddProperty)
        self.users = {p: {u for u in us if int(p[8:], 16) >= 0x100 or p in {r for w, n, r in stale.refs(game.node(u))}} for p, us in holders(game, props).items()}
        # a tome's skill lists its sub-skills, which give the properties, and names its tome; a skill of no tome names
        # itself (the Magic Victory research's Age of Affinity and Bind Gold Ancient Wonder)
        self.tome_of_sub = collections.defaultdict(list)
        self.skill_of_sub = {sub: rid for rid in game.of_class('TGridSkill') for m, sub in refs(fields(game.node(rid)).get('Sub Skills'))}
        for rid in game.of_class('TGridSkill'):
            f = fields(game.node(rid))
            for n, group in refs(f.get('Group Link')):
                if group in self.tomes:
                    for m, sub in refs(f.get('Sub Skills')): self.tome_of_sub[sub].append(self.tomes[group])
        # a skill outside the tome's grid that needs a property one of its skills gives is the tome's too: Pirate Bond's
        # six captains, each unlocked by the tome's Conjure Pirate Captain and a House Trade with that captain
        tome_of_prop = {p: tomes for sub, tomes in self.tome_of_sub.items()
                        for n, p in refs(fields(game.node(sub)).get('Side Properties'))}
        for rid in game.of_class('TGridSkill'):
            f = fields(game.node(rid))
            if any(group in self.tomes for n, group in refs(f.get('Group Link'))): continue
            for n, p in refs(f.get('Required Side Properties')):
                for m, sub in refs(f.get('Sub Skills')): self.tome_of_sub[sub].extend(tome_of_prop.get(p, []))
        # a skill a dwelling's House Trade unlocks (a THouseTradeSkillOptionR's Unlocked Grid Skill), by its sub-skills:
        # (the dwelling's upgrade set, whose Mandatory entries hold the trade, the trade). Pirate Bond's six captains,
        # each traded for with the Pirate Dwelling whose captain it conjures
        self.trade_of_sub = {}
        for rid in game.of_class('THouseUpgradeSetSettings'):
            f = fields(game.node(rid))
            entries = fields(f['Mandatory']).get('Entries') if f.get('Mandatory') else None
            for entry in (entries[1] if entries and entries[0] == 'l' else []):
                for n, upgrade in refs(fields(entry).get('Pick One')):
                    if upgrade not in game.raw: continue
                    for w, m, t in stale.refs(game.node(upgrade)):
                        if t not in game.raw or game.cls(t) != 'THouseTradeSkillOptionR': continue
                        for k, grid in refs(fields(game.node(t)).get('Unlocked Grid Skill')):
                            for j, sub in refs(fields(game.node(grid)).get('Sub Skills')): self.trade_of_sub[sub] = (rid, t)
        # the structure whose threshold bonus it is
        self.landmark = {}
        for rid in game.of_class('TStructureR'):
            if not game.name(rid).endswith('- Landmark'): continue
            giver = next((fields(e) for e in (fields(game.node(rid)).get('Entries') or ('l', []))[1] if value(fields(e).get('List')) == 'STRUCTUREPROPERTYGIVER'), {})
            for n, i in refs(giver.get('Sector Properties')) + refs(giver.get('Adjacent Sector Properties')):
                self.landmark[i] = alltexts.plain_name(text_of(T, rid, 'Screen Name'))

    def named(self, rid, *fallback):
        for field in ('Screen Name', 'Name', 'Hero Skill Name', 'NameLink', 'Title'):
            node = fields(self.game.node(rid)).get(field)
            if node and node[0] == 'o' and msgid(node):
                t = alltexts.plain_name(text_of(self.T, rid, field))
                if t: return t
        return fallback[0] if fallback else self.game.name(rid)

    def one(self, u):
        """what a resource holding the property is, as a source"""
        game, cls, name = self.game, self.game.cls(u), self.game.name(u)
        if 'cheat' in name.lower(): return []
        if cls == 'TGridSubSkill':
            if self.tome_of_sub.get(u): return [self.tome(t) for t in self.tome_of_sub[u]]
            skill = self.skill_of_sub.get(u)
            if 'MagicVictory' in game.pack[u] and skill: return [{'kind': 'Magic Victory', 'name': self.named(skill)}]
            return []
        if cls == 'THeroSkill':
            if 'Secret Spell' in name: return [{'kind': 'Secret Spell', 'name': 'Secret Spell'}]
            return [{'kind': 'Hero Skill', 'name': self.named(u, re.sub(r'^HS |\s*- Hero Skill Normal$', '', name))}]
        if cls == 'TTokenDefinition':
            if 'Secret Scroll' in name: return [{'kind': 'Secret Spell', 'name': 'Secret Spell'}]
            return [{'kind': 'Artifact', 'name': self.named(u, name.split(' - ')[0].strip())}]
        if cls == 'TStoryEventResource':
            if 'Arcanum Adventure' in name: return [{'kind': 'Secret Spell', 'name': 'Secret Spell'}]
            m = re.match(r'Exploration Site Event - T\d - \s*(.+?):', name)
            if m: return [self.wonder(m.group(1))]
            if u in self.happening_of: return [self.happening(self.happening_of[u])]
        if cls in ('TStoryEventResource', 'TTriggerR', 'TTriggerMacroAction') and game.pack[u] in self.happening_of_pack:
            return [self.happening(self.happening_of_pack[game.pack[u]])]
        if cls == 'TStoryEventResource': return []
        if cls == 'TSectorBaseR': return [self.wonder(self.named(u, re.sub(r'\s*Structure$', '', name)))]
        if cls == 'TSectorThresholdColonyProperty': return [{'kind': 'Landmark', 'name': self.landmark.get(u) or re.sub(r' Landmark - .*$', '', name)}]
        if cls == 'TStructureUpgradeR': return [] if self.switched_off(u) else [{'kind': 'City Structure', 'name': self.named(u)}]
        if cls == 'TFactionPropertyGiver':
            culture = self.culture_of.get(u)
            return [{'kind': 'Culture', 'name': (self.named(culture) + ': ' if culture else '') + self.named(u)}]
        if cls == 'TRaceTrait': return [{'kind': 'Trait', 'name': self.named(u, name.split(' - ')[0])}]
        if cls == 'TLordTypeTemplate': return [{'kind': 'Ruler', 'name': self.ruler.get(u) or name.replace('Lord Type Template - ', '').replace(' - ', ': ')}]
        return []

    def switched_off(self, u):
        """a building the game switches off, by a property nothing gives in its MustHave or Required Structure Properties,
        as citytree.py leaves it out of the City Tree: the Rooms of Recall (Wizard Tower - Unreachable Player Property)"""
        if self.game.cls(u) != 'TStructureUpgradeR': return False
        f = fields(self.game.node(u))
        return any(OUT_OF_REACH.search(n) for n in names(f.get('MustHaveStructureProperties')) + names(f.get('RequiredStructureProperties')))

    def only_switched_off(self, props, own):
        """the switched-off buildings that alone hold one of a spell's properties, which it needs all of: no one can get it
        (the maintainer, 2026-12-21: Evolved switches the Rooms of Recall off, so Recall Ruler is vanilla's only)"""
        for n, p in props:
            held = [u for u in self.users.get(p, ()) if u != own]
            if held and all(self.switched_off(u) for u in held): return sorted(self.named(u) for u in held)    # the same each run
        return []

    def given_by_none(self, props, own):
        """the first of a spell's properties, which it needs all of, that nothing gives: held by nothing but the spells and
        projects needing it (2026-12-21, the maintainer: Bind Leviathan Landmark and Cosmic Wake are no player's, the
        Leviathan Happening's, whose own script casts Cosmic Wake), whatever its name says (OUT_OF_REACH)"""
        for n, p in props:
            if not any(u != own and p not in self.needed_by(u) for u in self.users.get(p, ())): return n.strip()
        return None

    def needed_by(self, u):
        f = fields(self.game.node(u))
        return {i for k in ('Required Unlock Side Properties', 'Required Side Properties') for n, i in refs(f.get(k))}

    def wonder(self, name):
        w = self.wonders.get(name.strip().lower())
        return {'kind': 'Ancient Wonder', 'name': w['name'] if w else name.strip(), 'tab': w['tier'] if w else None}

    def happening(self, h):
        """a Happenings.json happening as a source, with its tab on the Happenings page (happening_tab)"""
        kind = 'Oceanic Happening' if h['group'] == 'Oceanic' else 'Cosmic Happening'
        return {'kind': kind, 'name': plain(h['name']), 'tab': happening_tab(h)}

    def tome(self, t):
        return {'kind': 'Tome', 'name': t['name'], 'id': t['id'], 'tier': t.get('tier'), 'icon': t.get('icon'),
                'affinities': sorted({AFFINITIES[a] for a in re.findall(r'<(\w+)></', t.get('affinities') or '') if a in AFFINITIES})}

    def trade(self, props):
        """(dwelling set, House Trade) of a spell a dwelling's House Trade unlocks, None for the others"""
        for n, p in props:
            for u in self.users.get(p, ()):
                if u in self.trade_of_sub: return self.trade_of_sub[u]
        return None

    def of(self, props, own):
        """what gives a spell or siege project its properties. One needing several needs them all (Conjure Elemental: its
        tome's skill and that affinity dominant; an Age of: its unlock and a Tier V tome; Soul Drain Ritual: Thrall Unlock,
        Soul Unlock and Thrall Conversion Unlock): its sources are those giving the most of them (the maintainer,
        2026-12-20: Soul Drain Ritual and Thrall Effigy are only the Eldritch Sovereign's and the Elder Vampire's, whose
        Enthralling Presence and Vampire Castle give two; Heart of the Maer, which gives Soul Unlock alone, is none)"""
        out, gives = {}, collections.defaultdict(set)
        for n, p in props:
            for u in self.users.get(p, ()):
                if u == own: continue
                for s in self.one(u):
                    out.setdefault((s['kind'], s['name']), s)
                    gives[(s['kind'], s['name'])].add(p)
        if len(props) > 1 and out:
            most = max(len(g) for g in gives.values())
            out = {k: s for k, s in out.items() if len(gives[k]) == most}
        return self.ordered(out.values())

    ORDER = ('Tome', 'Magic Victory', 'Hero Skill', 'Secret Spell', 'Artifact', 'Ancient Wonder', 'Landmark', 'Cosmic Happening', 'Oceanic Happening',
             'City Structure', 'Culture', 'Trait', 'Ruler')

    def ordered(self, sources):
        return sorted(sources, key=lambda s: (self.ORDER.index(s['kind']), s['name']))

    def also(self, props, own, came):
        """what else a spell needing several properties needs: each of them its sources don't all give, as (the resource
        it shows or None, what gives it: one of). Soul Drain Ritual and Thrall Effigy need Souls (Soul Unlock, which a Souls
        tome gives when researched, or Heart of the Maer; the maintainer, 2026-12-20: an Eldritch Sovereign has them only
        with a Souls tome), an Age of a Tier V tome of its affinity. Not a property nothing names as a source gives
        (Conjure Elemental's dominant affinity)"""
        if len(props) < 2: return []
        mine, out = {(s['kind'], s['name']) for s in came}, []
        for n, p in props:
            givers = {}
            for t in self.tome_gives.get(p, []): givers.setdefault(('Tome', t['name']), self.tome(t))
            for u in self.users.get(p, ()):
                if u != own:
                    for s in self.one(u): givers.setdefault((s['kind'], s['name']), s)
            if givers and not mine <= set(givers): out.append((self.resource_of.get(p), self.ordered(givers.values())))
        return out


def spell_tabs(kind, sources, tome_kind):
    """the page and tabs a spell is on, by its kind ("Damage/Debuff Spell" on both) and, of an enchantment, where it comes
    from: Tomes (General Research, an affinity's tome, and anything else anyone may find), Cultures, Dwellings (a dwelling's
    pact, a Pact by its tome's Tags as tome_kind has them: Pirate Bond is a Free Captain's) and Happenings. Its affinities
    are the page's filter"""
    if kind in STRATEGIC: return 'Strategic', [STRATEGIC[kind]]
    if kind in TRANSFORMATION: return 'Transformation', [TRANSFORMATION[kind]]
    if kind == 'Combat Enchantment': return 'Tactical', ['Enchantment']
    if kind == 'Combat Summon Spell': return 'Tactical', ['Summon']
    if kind == 'Unit Enchantment':
        tabs = []
        for s in sources:
            if s['kind'] in ('Cosmic Happening', 'Oceanic Happening'): tabs.append('Happenings')
            elif s['kind'] != 'Tome': continue
            elif tome_kind.get(s['id']) == 'Pact': tabs.append('Dwellings')
            elif tome_kind.get(s['id']) == 'General' or s['affinities']: tabs.append('Tomes')
            else: tabs.append('Cultures')
        return 'Enchantment', list(dict.fromkeys(tabs)) or ['Tomes']
    parts = re.sub(r' Spell$', '', kind).split('/')
    if all(p in ('Healing', 'Buff', 'Damage', 'Debuff') for p in parts): return 'Tactical', parts
    return None, []


def spell_affinities(sources, f):
    out = {a for s in sources for a in s.get('affinities', [])}
    if not out and not any(s['kind'] == 'Tome' for s in sources):
        found = {m.group(1) for n in names(f.get('Requisites')) for m in [re.match(r'(\w+) Affinity Content', n)] if m}
        if len(found) < 6: out = found    # all six: of no one
    return sorted(out)


def tier_of(sources):
    tiers = [s['tier'] for s in sources if s['kind'] == 'Tome' and s.get('tier')]
    return min(tiers) if tiers else None


def learn_icons(game, dump, cost_of):
    """a resource's icon on the site, from the dump's costs"""
    out = {}
    for s in dump:
        rid = hexid(s['resid'])
        if rid not in game.raw: continue
        written = amounts(s.get('casting_cost') or s.get('cost'))
        for resource, amount in cost_of(rid)[0]:
            same = [tag for n, tag in written if n == amount]
            if len(same) == 1: out.setdefault(resource, same[0])
    return out


def build(game, T, site, icons, warn):
    read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
    dump = {hexid(s['resid']): s for s in read('Data', 'EN', 'Spells.json')}
    siege_dump = {hexid(s['resid']): s for s in read('Data', 'EN', 'SiegeProjects.json')}
    live = [r for c in SPELL_CLASSES for r in game.of_class(c)]
    projects = game.of_class('TSiegeProjectR')
    missing = [r for r in dump if r not in game.raw]
    if missing: warn.append('in the dump, not in the game: ' + ', '.join(dump[r]['name'] for r in missing))

    props = {i for r in live for n, i in refs(fields(game.node(r)).get('Required Unlock Side Properties'))}
    props |= {i for r in projects for n, i in refs(fields(game.node(r)).get('Required Side Properties'))}
    sources = Sources(game, T, site, props)

    def spell_cost(rid):
        link = refs(fields(game.node(rid)).get('Cost Data Link'))
        c = fields(game.node(link[0][1])) if link and link[0][1] in game.raw else {}
        return resources(c.get('Cost')), resources(c.get('Upkeep')), int(float(value(c.get('Operation Point Cost')) or 0))

    def unit_upkeep(rid, name):
        """a unit enchantment's upkeep for each unit it is on, that of the unit upgrades it gives"""
        if value(fields(game.node(rid)).get('Is Unit Enchantment')) != 'true': return []
        found = {tuple(resources(fields(game.node(i)).get('Upkeep'))) for u in unit_upgrades(game, rid)
                 for n, i in refs(fields(game.node(u)).get('Upkeep Link')) if i in game.raw}
        if len(found) > 1: warn.append('%s: its unit upgrades differ in upkeep, %s; the first is written' % (name, sorted(found)))
        if not found: warn.append('%s: a unit enchantment with no upkeep' % name)
        return list(sorted(found)[0]) if found else []

    def siege_cost(rid):
        return resources(fields(game.node(rid)).get('Cost')), [], 0

    weight_of = pick_weights(game, warn)
    sets_of = category_sets(game)
    units_of_set = {}    # a set's units, a unit's DataStoreTag naming it alone
    for r in game.of_class('TBaseUnitR'):
        tag = value(fields(game.node(r)).get('DataStoreTag'))
        if tag: units_of_set.setdefault(tag, [r])
    for r in game.of_class('TUnitSet'):
        f = fields(game.node(r))
        us = [i for n, i in refs(f.get('Units')) if i in game.raw]
        if value(f.get('SetName')) and us: units_of_set[value(f.get('SetName'))] = us

    icon_of = learn_icons(game, dump.values(), spell_cost)
    icon_of.update({k: v for k, v in learn_icons(game, siege_dump.values(), siege_cost).items() if k not in icon_of})
    def worded(rows, name):
        for resource, amount in rows:
            if resource not in icon_of: warn.append('%s: a cost in a resource with no known icon, %s' % (name, resource))
        return [[amount, icon_of.get(resource, 'mana')] for resource, amount in rows]

    def also(props, rid, came):
        """what else it needs (Sources.also): [{name, icon, sources}], name and icon those of the resource the property
        shows (Souls), else None (an Age of's Tier V tome)"""
        return [{'name': sources.named(r) if r else None, 'icon': icon_of.get(r) if r else None, 'sources': given}
                for r, given in sources.also(props, rid, came)]

    import freecities    # here: it imports this module
    set_name = lambda r: freecities.snake(T.T.get(msgid(fields(game.node(r)).get('Screen Name')), game.name(r)))
    set_names = collections.Counter(set_name(r) for r in game.of_class('THouseUpgradeSetSettings'))

    def dwelling_id(set_rid):
        """a dwelling's upgrade set's id in FreeCities.json, made as freecities.py makes it (which runs after this): its
        name, with its affinity where two sets have the name (a Pirate Dwelling personality's)"""
        base = set_name(set_rid)
        if set_names[base] < 2: return base
        for entry in (fields(fields(game.node(set_rid)).get('Mandatory')).get('Entries') or ('l', []))[1]:
            if value(fields(entry).get('Name')) == 'Affinity Side Property':
                for n, p in refs(fields(entry).get('Pick One')):
                    affinity = freecities.affinity_of(game, p, T.T)
                    if affinity: return base + '_' + freecities.snake(affinity)
        warn.append('%s: two sets have its name and it has no affinity' % game.name(set_rid))
        return base

    def house_trade(rid, unlock, name):
        """(trade, captain) of a spell a dwelling's House Trade unlocks, (None, None) for the others. trade: the dwelling
        (FreeCities.json's id), the bond it takes (its Minimum Diplomatic State's link, as the game writes it) and its cost.
        captain: of a Pirate Dwelling's captain spell, the captain its set defines (its Mandatory entry whose upgrade holds
        hero definitions, each with the Alias the spell's summon effect names): the trait they have, the game's text
        (none for the Gold-Cursed), and the hero classes they can be (each definition's archetype, in the game's order)"""
        found = sources.trade(unlock)
        if not found: return None, None
        set_rid, t = found
        f = fields(game.node(t))
        state = refs(f.get('Minimum Diplomatic State Requirement'))
        trade = {'dwelling': dwelling_id(set_rid), 'state': text_of(T, state[0][1], 'Hyperlink') if state else None,
                 'cost': worded(resources(f.get('Trade Cost')), name)}
        alias = hero_alias(game, rid)
        if not alias: return trade, None
        heroes = []
        for entry in (fields(fields(game.node(set_rid)).get('Mandatory')).get('Entries') or ('l', []))[1]:
            for n, upgrade in refs(fields(entry).get('Pick One')):
                if upgrade in game.raw: heroes += [h for h in object_fields(game.node(upgrade), ('Alias', 'HeroArchetypeLink')) if value(h['Alias']) == alias]
        if not heroes:
            warn.append('%s: its dwelling defines no hero %s' % (name, alias))
            return trade, None
        traits = list(dict.fromkeys(i for h in heroes for n, i in refs(h.get('Traits')) if i in game.raw))
        missing = []
        captain = {'traits': [{'name': alltexts.plain_name(text_of(T, i, 'Screen Name')), 'text': trait_text(game, T, i, missing)} for i in traits]}
        for n in missing: warn.append('%s: its captain\'s trait gives %s, which has no tag to link' % (name, n))
        archetypes = list(dict.fromkeys(i for h in heroes for n, i in refs(h.get('HeroArchetypeLink')) if i in game.raw))
        archetypes.sort(key=lambda i: int(value(fields(game.node(i)).get('Display Order')) or 0))
        captain['classes'] = [text_of(T, i, 'Screen Name') for i in archetypes]
        return trade, captain

    # what the dump calls a kind of spell, by the game's screen type
    kind_of_screen = {}
    for rid, s in dump.items():
        if rid in game.raw:
            for n in names(fields(game.node(rid)).get('ScreenTypeLink')): kind_of_screen.setdefault(n, s['spellType'])

    made, left_out = [], []
    spell_dir, capture_dir = os.path.join(site, 'Icons', 'SpellIcons'), os.path.join(site, 'Icons', 'SummonIcons')
    for rid in live:
        f = fields(game.node(rid))
        link = refs(f.get('Large Icon Link'))
        s = dump.get(rid)
        name = s['name'] if s else alltexts.plain_name(text_of(T, rid, 'Screen Name'))
        unlock = refs(f.get('Required Unlock Side Properties'))
        if s and s['id'] in NOT_SPELLS:
            left_out.append({'name': name, 'why': NOT_SPELLS[s['id']]})
            continue
        if any(OUT_OF_REACH.search(n) for n, i in unlock):
            left_out.append({'name': name, 'why': 'Nothing gives %s' % unlock[0][0].strip()})
            continue
        if not s and STORY.search(game.pack[rid]):
            left_out.append({'name': name, 'why': 'A story realm\'s'})
            continue
        off = sources.only_switched_off(unlock, rid)
        if off:
            left_out.append({'name': name, 'why': 'Only %s give%s it, which the game switches off' % (' and '.join(off), '' if len(off) > 1 else 's')})
            continue
        none = sources.given_by_none(unlock, rid)
        if none:
            left_out.append({'name': name, 'why': 'Nothing gives %s' % none})
            continue
        cost, upkeep, op = spell_cost(rid)
        if s:
            kind_html = s['spellType']
            description = dump_text(s.get('description'))
            if LOST_VALUE.search(description):
                filled = text_of(T, rid, 'Screen Description')
                if not LOST_VALUE.search(filled): description = filled
            written = amounts(s.get('casting_cost'))
            if sorted(a for a, t in written) != sorted(a for r, a in cost):
                warn.append('%s: the dump costs %s, the game %s; is the dump older?' % (name, s.get('casting_cost'), [a for r, a in cost]))
            icon = 'SpellIcons/' + s['icon'] + '.png' if s.get('icon') and os.path.exists(os.path.join(spell_dir, s['icon'] + '.png')) else None
        else:
            kind_html = next((kind_of_screen[n] for n in names(f.get('ScreenTypeLink')) if n in kind_of_screen), '')
            description = text_of(T, rid, 'Screen Description')
            written = icons.write(link, spell_dir, key_of(name))
            icon = 'SpellIcons/' + written if written else None
        sid = s['id'] if s else key_of(name)
        units = [u['slug'] for u in (s or {}).get('summoned_units', [])]
        if not icon or draws_unit(f, units) and not art_for(icons.name(link), name):
            if os.path.exists(os.path.join(capture_dir, sid + '.png')): icon = 'SummonIcons/%s.png' % sid
            else: warn.append('%s: %s; no Icons/SummonIcons/%s.png, the unit as the game draws it' % (
                name, 'no icon' if not icon else 'the game draws the unit it summons, its icon is not its own (%s)' % icons.name(link), sid))
        came = sources.of(unlock, rid)
        requires = also(unlock, rid, came)
        spawns, offers = spawn_categories(game, rid, sets_of, weight_of, units_of_set)
        page, tabs = spell_tabs(plain(kind_html), came, sources.tome_kind)
        if not page:
            warn.append('%s: no page for the kind "%s"' % (name, plain(kind_html)))
            continue
        trade, captain = house_trade(rid, unlock, name)
        made.append({'key': sid, 'id': sid, 'name': name, 'variant': None, 'page': page, 'tabs': tabs,
                     'type': kind_html, 'tactical': game.cls(rid) == 'TCombatSpecialOperationR', 'cost': worded(cost, name), 'op': op,
                     'upkeep': worded(upkeep, name), 'unit_upkeep': worded(unit_upkeep(rid, name), name), 'description': description,
                     'requisites': [e['requisite'] for e in (s or {}).get('enchantment_requisites', [])],
                     'units': units, 'spawns': spawns, 'offers': offers,
                     'sources': came, 'tier': tier_of(came),
                     'affinities': spell_affinities(came, f), 'dlc': dlc_of(game, rid), 'icon': icon, '_label': game.name(rid),
                     **({'trade': trade} if trade else {}), **({'captain': captain} if captain else {}), **({'requires': requires} if requires else {})})

    # the same spell given by several tomes is one card; different texts under one id tell what they're for
    together = {}
    for e in made:
        same = together.get((e['id'], e['description'], str(e['cost'])))
        if same:
            for x in e['sources']:
                if x not in same['sources']: same['sources'].append(x)
            same['sources'].sort(key=lambda x: x['name'])
            same['tabs'] = list(dict.fromkeys(same['tabs'] + e['tabs']))
            same['affinities'] = sorted(set(same['affinities']) | set(e['affinities']))
            same['tier'] = tier_of(same['sources'])
        else: together[(e['id'], e['description'], str(e['cost']))] = e
    spells = list(together.values())
    by_id = collections.Counter(e['id'] for e in spells)
    for e in spells:
        if by_id[e['id']] > 1:
            part = re.sub(r'\s*\(.*?\)', '', e['_label']).split(' - ')
            e['variant'] = part[1].strip() if len(part) > 2 else None
            e['key'] = e['id'] + '_' + key_of(e['variant'] or e['_label'])
    for e in spells: del e['_label']
    doubled = [k for k, n in collections.Counter(e['key'] for e in spells).items() if n > 1]
    if doubled: warn.append('keys used twice: ' + ', '.join(doubled))
    spells.sort(key=lambda e: (e['name'].lower(), e['key']))

    siege = []
    siege_dir = os.path.join(site, 'Icons', 'SiegeProjectIcons')
    for rid in projects:
        f = fields(game.node(rid))
        s = siege_dump.get(rid)
        name = s['name'] if s else alltexts.plain_name(text_of(T, rid, 'Screen Name'))
        need = refs(f.get('Required Side Properties'))
        if any(OUT_OF_REACH.search(n) for n, i in need):
            left_out.append({'name': name, 'why': 'Nothing gives %s' % need[0][0].strip()})
            continue
        off = sources.only_switched_off(need, rid)
        if off:
            left_out.append({'name': name, 'why': 'Only %s give%s it, which the game switches off' % (' and '.join(off), '' if len(off) > 1 else 's')})
            continue
        none = sources.given_by_none(need, rid)
        if none:
            left_out.append({'name': name, 'why': 'Nothing gives %s' % none})
            continue
        cost = resources(f.get('Cost'))
        if s:
            description = dump_text(s.get('description'))
            icon = s.get('icon') + '.png' if s.get('icon') else None
            if sorted(a for a, t in amounts(s.get('cost'))) != sorted(a for r, a in cost):
                warn.append('%s: the dump costs %s, the game %s; is the dump older?' % (name, s.get('cost'), [a for r, a in cost]))
        else:
            description = text_of(T, rid, 'Screen Description')
            icon = icons.write(refs(f.get('Large Icon Link')), siege_dir, key_of(name))
        if not icon: warn.append('%s: no icon' % name)
        came = sources.of(need, rid)
        requires = also(need, rid, came)
        if not need: tab = 'Generic'
        elif any(x['kind'] == 'Tome' for x in came): tab = 'Tomes'
        else: tab = 'Other'
        siege.append({'key': s['id'] if s else key_of(name), 'id': s['id'] if s else key_of(name), 'name': name, 'tab': tab, 'cost': worded(cost, name),
                      'damage': int(float(value(f.get('SiegeHealthDamage')) or 0)), 'description': description, 'sources': came, 'tier': tier_of(came),
                      'affinities': sorted({a for x in came for a in x.get('affinities', [])}), 'dlc': dlc_of(game, rid), 'icon': icon,
                      **({'requires': requires} if requires else {})})
    siege.sort(key=lambda e: plain(e['name']).lower())
    left_out.sort(key=lambda e: e['name'])
    return spells, siege, left_out


def unit_classes(game, texts):
    """the unit classes in the game's army order, as it sorts the units of an army (Stack Order Priority, highest first):
    [{tag, name}], tag the icon tag its Screen Name starts with ("[unitShield/] Shield Unit"), the first of a tag (Shock
    Unit and Shock Unit (Cavalry) share one). Not a class with no order or no icon tag (Tower, Civilian, Don't Spawn)"""
    found = {}
    for r in game.of_class('TUnitType'):
        f = fields(game.node(r))
        order = value(f.get('Stack Order Priority'))
        m = re.match(r'\[(unit\w+)/\]\s*(.+)$', (texts.get(msgid(f.get('Screen Name'))) or '').strip())
        if order and m and m.group(1) not in found: found[m.group(1)] = (int(order), m.group(2))
    return [{'tag': tag, 'name': name} for tag, (order, name) in sorted(found.items(), key=lambda e: (-e[1][0], e[1][1]))]


def unit_sites(site):
    """the wonders and landmarks that give units, for a unit's page, and Lava Prison's Primordials, its adventures' defenders,
    which are to be had nowhere else; and the Oceanic happenings whose choices unlock units (Mating Season's Seamare)"""
    read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
    ids_of = collections.defaultdict(list)
    for u in read('Data', 'EN', 'Units.json'):
        if u['id'] not in ids_of[u['name']]: ids_of[u['name']].append(u['id'])
    out = []
    for w in read('Data', 'GEN', 'AncientWonders.json')['wonders']:
        names_ = w['units'] or (sorted({n for s in w['stories'] for n in s.get('mandatory', [])}) if w['key'] == 'lava_prison' else [])
        units = [i for n in names_ for i in ids_of.get(n, [])]
        if units:
            e = {'id': w['key'], 'name': w['name'], 'type': '<%swonder></%swonder> %s Ancient Wonder' % (w['tier'].lower(), w['tier'].lower(), w['tier']),
                 'link': 'AncientWonders.html?type=%s&' % w['tier'], 'image': 'StructurePics/%s.png' % w['key'], 'units': units}
            if not w['units']: e['other_unlock'] = True
            out.append(e)
    for l in read('Data', 'GEN', 'Landmarks.json')['landmarks']:
        if l['units']:
            # the Leviathan's parts have neither
            image = 'StructurePics/%s.png' % l['picture'] if l['picture'] else 'WorldStructures/%s' % l['icon'] if l['icon'] else None
            out.append({'id': l['key'], 'name': l['name'], 'type': 'Landmark', 'link': 'Landmarks.html', 'image': image, 'units': l['units']})
    for h in read('Data', 'GEN', 'Happenings.json')['happenings']:
        if h.get('units'):
            # its tab on the Happenings page (the Realm Traits tab's The Last Legion and Thagnokar's Heir, whose opening
            # choices let cities draft the Legion's and the Giant kin)
            kind = 'Oceanic' if h['group'] == 'Oceanic' else 'Cosmic'
            out.append({'id': h['key'], 'name': h['name'], 'type': kind + ' Happening', 'link': 'CosmicHappenings.html?type=%s&' % happening_tab(h),
                        'image': 'CosmicHappenings/%s' % h['icon'], 'units': h['units']})
    return out


def artifacts(game, T, site, dump, warn):
    """Data/GEN/Relics.json as the site reads it, with the game's names, the spells each unlocks and the units it lets cities
    draft (unit_unlock: Heart of the Maer's Ghost Ship, Nimue's Secret Scroll's Direcaster); the ids and pictures stay
    upstream's, found by text id"""
    needed_by = units_needing(game, site)
    old = {e['extraLookup']: e for e in json.load(open(os.path.join(site, 'Data', 'GEN', 'Relics.json'), encoding='utf-8-sig'))}
    # a spell needs all its unlock properties: an artifact unlocks it if it gives them all (Heart of the Maer gives Soul
    # Drain Ritual's and Thrall Effigy's Soul Unlock, not their Thrall Unlock or Thrall Conversion Unlock)
    spells_of, needs = collections.defaultdict(list), {}
    for rid, s in dump.items():
        if rid in game.raw and s['id'] not in NOT_SPELLS:
            need = [p for n, p in refs(fields(game.node(rid)).get('Required Unlock Side Properties'))]
            for p in need: spells_of[p].append(s['id'])
            needs.setdefault(s['id'], []).append(set(need))    # spells sharing an id: each its own
    out = {}
    for rid in game.of_class('TTokenDefinition'):
        name = game.name(rid)
        if ' - Artifact' not in name: continue
        f = fields(game.node(rid))
        text = re.sub(r'@NAME$', '', msgid(f.get('Screen Name')) or '')
        e = old.get(text)
        if not e:
            warn.append('%s: an artifact the site has no picture for' % name)
            continue
        props = [p for n, p in refs(f.get('Properties'))]
        spells = [i for i in dict.fromkeys(i for p in props for i in spells_of.get(p, [])) if any(n <= set(props) for n in needs[i])]
        units = units_of([p for n, p in refs(f.get('Properties'))], needed_by)
        out[text] = {**e, 'name': alltexts.plain_name(text_of(T, rid, 'Screen Name')), **({'spell': [{'id': i} for i in spells]} if spells else {}),
                     **({'unit_unlock': [{'id': i} for i in units]} if units else {})}
        if not spells: out[text].pop('spell', None)
        if not units: out[text].pop('unit_unlock', None)
    for text, e in old.items():
        if text not in out: warn.append('%s: in the list, not in the game' % e['name'])
    return [out[t] for t in old if t in out]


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
    game = Game(cfg, acp)
    game.cfg = cfg
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    T = alltexts.Texts(game, texts)
    warn = []
    spells, siege, left_out = build(game, T, site, GameIcons(game), warn)
    dump = {hexid(s['resid']): s for s in json.load(open(os.path.join(site, 'Data', 'EN', 'Spells.json'), encoding='utf-8-sig'))}
    relics = artifacts(game, T, site, dump, warn)
    with open(os.path.join(site, 'Data', 'GEN', 'Relics.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(relics, f, indent=1, ensure_ascii=False)
        f.write('\n')
    out = os.path.join(site, 'Data', 'GEN', 'SpellBook.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, 'spells': spells, 'siege': siege, 'sites': unit_sites(site), 'left_out': left_out,
                   'unit_classes': unit_classes(game, texts)},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d spells, %d siege projects, %d left out -> %s' % (len(spells), len(siege), len(left_out), out))
    for w in dict.fromkeys(warn): print('  warning:', w)


if __name__ == '__main__':
    main()
