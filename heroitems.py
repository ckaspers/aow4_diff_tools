"""Where a hero item comes from, for an aow4db-style website, read from the live game with a mod on top if one is given.

    python heroitems.py --site PATH [--acp MOD.acp | --no-mod] [--verbose]

Writes Data/GEN/HeroItemSources.json:

    items      {item id: [{kind, name}]}: what gives each item of the dump that has a tier. kind:
               Loot              the item rewards of exploration sites, chests, lairs, resource nodes and quests
               Shop              a world map shop (Beast Wrangler, Training Camp, Mystical Seer)
               Dwelling          a dwelling's trade, or its reward when conquered
               Culture Action    a culture's world map action (the Industrious' Prospect Province)
               Starting Loadout  a ruler's or hero's starting equipment
               Culture Default   a culture's default equipment for its heroes (its Default Equipment)
               Ruler Default     a kind of ruler's (the Wizard King's, the Elder Vampires')
               Faction Mount     the mount a faction's heroes ride: a form's, a form trait's, a Pantheon unlock's
               Blueprint         a Pantheon hero origin's Item Forge blueprint (name: the origin)
               Ancient Wonder, Cosmic Happening, Oceanic Happening, Quest, Event, World Crisis   a story event's reward
    unsourced  [{id, name, tier}]: the items nothing gives
    infusions  {upgrade id: {kind, ...}}: what unlocks each Item Forge upgrade of the dump that the forge doesn't offer by itself
               ("Is Unlockable by default" off). kind:
               Pantheon          a Pantheon unlock adds it to the forge (name: the unlock)
               Blueprint         it comes only locked on a Pantheon blueprint, never on another item (on: [{name, item, type,
                                 origin}]: the blueprint's name, its item in the dump, its Item Forge type, the hero origin)
               None              nothing unlocks it: the forge never offers it
    forge_types     {type id: {category, order}}: an Item Forge type's category in the forge, the game's (forge_kinds)
    infusion_types  {upgrade id: Damage, Ability or Passive}: an Item Forge upgrade's kind, the game's (forge_kinds)

A Pantheon hero origin (a TPlayerEmpireItem) names its Item Forge Template, a TLordPlayerHeroItemForgeTemplateR: the forge
offers it as a blueprint, its Item Forge type and the upgrades on it locked ("Unlocks the X blueprint in the Item Forge", its
text says). The item the origin's loadout gives is that blueprint's, by name. A Pantheon infusion is a TPlayerEmpireItem whose
Equipment Base Upgrade is the upgrade.

The game draws loot from equipment sets: a set (TEquipmentSet, merged with the others of its SetName) lists items and
sub-sets by name; a category (TEquipmentCategory) lists sets by name; a loot group (TLootGroup) links categories; a reward
set (TRewardSet) links loot groups, and a structure, a pickup, a dwelling or an exploration site holds the reward set. A
story event names a category or a set in its script. The sets of the general rewards (their categories SMALL_, MEDIUM_,
LARGE_ and ANY_) are Loot, whatever gives them; the other sets are what gives them. Besides, a ruler's loadout
(TLoadoutLordPerk), a culture (TFactionPropertyGiver), a kind of ruler (THeroMainType), a faction mount (TFactionMount), a
shop item (THeroEquipmentShopItem), a dwelling's trade (THouseTradeHeroEquipmentOptionR) and a story event hold items
themselves. A story realm's events and scripts give nothing on a normal map, and a unit holding an item only rides it.
"""
import argparse, collections, datetime, json, os, re, struct, sys

import aow4diff, alltexts, stale, tooltips
from ancientwonders import text_of
from citytree import Game, fields, refs, value, hexid, msgid
from freecities import dwelling_cores, set_house
from heroskills import Named
from spells import holders

# the general rewards' categories, by their names: no field of a TEquipmentCategory or of what holds it marks them
# (looked for 2026-12-26, when the site's other name rules gave way to the game's fields)
GENERAL = re.compile(r'^(SMALL|MEDIUM|LARGE|ANY)_')
# what holds an id without giving it: an effect, an item's Item Forge type, a unit's look, the AI's random races
NOT_GIVERS = {'TFXResource', 'TEquipmentTypeR', 'TBaseUnitR', 'TRaceGenerateSettingsR', 'TUseableEquipmentResource',
              'TDefaultEquipmentItemResource', 'TEquipmentSet', 'TEquipmentCategory', 'TNameSettings'}
LOOT = {'kind': 'Loot', 'name': 'Loot'}
# what names a category or a set in its script
NAMERS = ('TStoryEventResource', 'TStoryEventAdditionalButtonResource')


def strings(node):
    return [value(v) for v in (node[1] if node and node[0] == 'l' else [])]


class Givers(Named):
    def __init__(self, game, T, site):
        super().__init__(game, T, site)
        # the dwellings, as freecities.py finds them (a map structure definition's city core and house): a dwelling is its
        # city core's Screen Name (the Pirate Dwelling's is the Free Captain); until 2026-12-26 found by the words its
        # resources' names use ("Crystal Dwelling", "Bond of Free Captains Dwelling")
        self.cores = dwelling_cores(game)
        self.city_of_house = {h: c for t, n, h, c in self.cores}
        self.dwelling_cities = set(self.city_of_house.values())
        # a culture's own action: the culture whose giver (a TFactionPropertyGiver of Type Culture) gives a side property
        # the action requires (Prospect Province needs Industrious Culture - Player Property ID); was its Culture_ pack
        self.culture_givers = [r for r in game.of_class('TFactionPropertyGiver') if value(fields(game.node(r)).get('Type')) == 'Culture']

    def dwelling(self, city):
        return {'kind': 'Dwelling', 'name': self.text(city)} if city in self.dwelling_cities else None

    def trade_dwelling(self, option):
        """a House Trade option's dwelling: the house whose House Trade Settings hold it, or the house of the upgrade set
        whose upgrade holds it (a Pirate Dwelling personality's Bottled Ship), as freecities.py reads them"""
        game, cities = self.game, set()
        for u in self.holders([option])[option]:
            for x in [u] + sorted(self.holders([u])[u]):
                if game.cls(x) == 'THouseR': cities.add(self.city_of_house.get(x))
                elif game.cls(x) == 'THouseUpgradeSetSettings': cities.add(self.city_of_house.get(set_house(game, self.cores, x)))
        cities.discard(None)
        return self.dwelling(sorted(cities)[0]) if len(cities) == 1 else None

    def culture_of_action(self, rid):
        """the culture a culture's action is, by the side properties its Requirements name"""
        needs = {i for n, i in alltexts.all_refs(fields(self.game.node(rid)).get('Requirements')) if i in self.game.raw}
        names = sorted({self.text(g) for g in self.culture_givers if needs & {i for n, i in alltexts.all_refs(self.game.node(g))}} - {None})
        return names[0] if len(names) == 1 else None

    def holders(self, ids):
        """what holds each id; a small id can turn up in a resource's numbers, so its decoded links must have it"""
        new = sorted({i for i in ids if i not in self.held})
        found = holders(self.game, new) if new else {}
        for i in new:
            us = found.get(i, set())
            if int(i[8:], 16) < 0x100: us = {u for u in us if i in {r for w, n, r in stale.refs(self.game.node(u))}}
            self.held[i] = {u for u in us if self.game.cls(u) not in NOT_GIVERS}
        return {i: self.held[i] for i in ids}

    def story(self, rid):
        """a story event's reward as a source (a quest's by Named.quest_of, its quest's name; until 2026-12-26 "Quest" in
        the event's name); None for a story realm's"""
        game = self.game
        if self.story_realm(rid): return None
        if game.cls(rid) == 'TStoryEventAdditionalButtonResource':
            return {'kind': 'Event', 'name': 'Event'}
        return super().source(rid)

    def source(self, rid):
        """what a resource giving an item, or the reward set or loot holding it, is, as a source; None for what gives none"""
        game = self.game
        cls, name = game.cls(rid), game.name(rid)
        if cls in NAMERS: return self.story(rid)
        if cls == 'TStructureR':
            # a shop's stock (Named.shop_groups: a structure with a shop part); until 2026-12-26 its name's "Shop_"
            if rid in self.shops: return {'kind': 'Shop', 'name': self.text(rid) or name}
            return LOOT
        if cls == 'TCityR': return self.dwelling(rid)
        if cls == 'TProspectSectorOperationR':
            culture = self.culture_of_action(rid)
            return {'kind': 'Culture Action', 'name': (self.text(rid) or name) + (' (' + culture + ')' if culture else '')}
        if cls == 'TScriptedWorldCrisisResource': return {'kind': 'World Crisis', 'name': self.text(rid) or name}
        if cls in ('TPickupR', 'TSectorBaseR', 'TAdventureSet', 'TSideRewardProperty'): return LOOT
        return None


def build(game, T, site):
    items = [i for i in json.load(open(os.path.join(site, 'Data', 'EN', 'HeroItems.json'), encoding='utf-8-sig')) if i.get('tier_numerals')]
    G = Givers(game, T, site)
    rid_of = {i['id']: hexid(i['resid']) for i in items}

    # the sets, by name: their items, their sub-sets; with the sub-sets' items
    set_items, set_subs = collections.defaultdict(set), collections.defaultdict(set)
    for rid in game.of_class('TEquipmentSet'):
        f = fields(game.node(rid))
        n = value(f.get('SetName'))
        set_items[n] |= {r for w, m, r in stale.refs(f.get('Equipment') or ('l', []))}
        set_subs[n] |= set(strings(f.get('SubSets')))
    def closure(n, seen):
        if n in seen: return set()
        seen.add(n)
        return set_items.get(n, set()).union(*[closure(s, seen) for s in set_subs.get(n, ())])
    in_set = {n: closure(n, set()) for n in set_items}
    cats = {}
    for rid in game.of_class('TEquipmentCategory'):
        f = fields(game.node(rid))
        cats[rid] = (value(f.get('CategoryName')), set().union(*[in_set.get(s, set()) for s in strings(f.get('SetNames'))]))

    # who gives each category: the loot groups linking it, the reward sets holding those, what holds the reward sets; and
    # what holds it itself, or names it
    groups = collections.defaultdict(set)
    for lg in game.of_class('TLootGroup'):
        for w, n, c in stale.refs(game.node(lg)):
            if c in cats: groups[c].add(lg)
    named = collections.defaultdict(set)
    want = {struct.pack('<I', len(n)) + n.encode(): n for n in [c[0] for c in cats.values()] + list(in_set) if n}
    for rid in game.raw:
        if game.cls(rid) in NAMERS:
            for p, n in want.items():
                if p in game.raw[rid]: named[n].add(rid)
    # what holds what, found in one search
    G.holders(list(cats) + list(game.of_class('TLootGroup')) + list(game.of_class('TRewardSet')) + list(rid_of.values()) +
              list(game.of_class('TLoadoutLordPerk')) + list(game.of_class('TFactionMount')) + list(game.of_class('THeroEquipmentShopItem')))
    def givers_of(rid, depth=0):
        """what in the end gives what a loot group, a reward set or a category is linked from"""
        out = set()
        for u in G.holders([rid])[rid]:
            if game.cls(u) in ('TLootGroup', 'TRewardSet') and depth < 3: out |= givers_of(u, depth + 1)
            elif game.cls(u) not in ('TLootGroup', 'TRewardSet'): out.add(u)
        return out

    sources = collections.defaultdict(dict)
    def add(rid_items, src):
        if not src: return
        for i in rid_items: sources[i].setdefault((src['kind'], src['name']), src)
    unknown = collections.Counter()
    for c, (cname, its) in cats.items():
        givers = set().union(*[givers_of(lg) for lg in groups[c]]) | givers_of(c) | named.get(cname, set())
        general = GENERAL.match(cname or '')
        for g in givers:
            if game.cls(g) in NAMERS:
                src = G.story(g)
                if src and general: src = LOOT
            else:
                src = LOOT if general else G.source(g)
                if src is None: unknown['%s | %s (category %s)' % (game.cls(g), game.name(g), cname)] += 1
            add(its, src)
    for n, events in named.items():
        if n in in_set:
            for e in events: add(in_set[n], G.story(e))

    # what holds an item itself
    item_rids = set(rid_of.values())
    for rid, users in G.holders(sorted(item_rids)).items():
        for u in users:
            cls, name = game.cls(u), game.name(u)
            if cls == 'TLoadoutLordPerk':
                # a loadout a ruler type (TLordTypeTemplate, THeroMainType) or a culture's unlocks offer, or a Pantheon unlock;
                # not one a premade ruler alone has (a story realm's too), nor the Free Captain's captains' and pirates' (its
                # house upgrades, its unit pools), nor a Lost Souls hero's
                by = {game.cls(x) for x in G.holders([u])[u]}
                if by & {'TLordTypeTemplate', 'THeroMainType', 'TPropertyUnlockSettings'}: add([rid], {'kind': 'Starting Loadout', 'name': 'Starting loadout'})
                elif 'TPlayerEmpireItem' in by: add([rid], {'kind': 'Starting Loadout', 'name': 'Pantheon'})
            elif cls == 'TFactionPropertyGiver':
                # a culture's giver, by its Type (was "Culture" in its name too, which adds none)
                if value(fields(game.node(u)).get('Type')) == 'Culture':
                    add([rid], {'kind': 'Culture Default', 'name': G.text(u) or name})
            elif cls == 'THeroMainType':
                add([rid], {'kind': 'Ruler Default', 'name': G.text(u) or name})
            elif cls == 'TFactionMount':
                for x in G.holders([u])[u]:
                    xc = game.cls(x)
                    if xc == 'TFactionPropertyGiver': add([rid], {'kind': 'Faction Mount', 'name': (G.text(x) or game.name(x)) + ' form'})
                    elif xc == 'TRaceTrait': add([rid], {'kind': 'Faction Mount', 'name': G.text(x) or game.name(x)})
                    elif xc == 'TPlayerEmpireItem': add([rid], {'kind': 'Faction Mount', 'name': 'Pantheon'})
            elif cls == 'THeroEquipmentShopItem':
                # the shop selling its group (Named.shop); none for the Beast Wrangler's Tier 1 mounts, a group no shop
                # sells. Until 2026-12-26 a shop was what held the item, and else its name's first words ("Beast Wrangler")
                shop = G.shop(u)
                if shop: add([rid], shop)
            elif cls == 'THouseTradeHeroEquipmentOptionR':
                add([rid], G.trade_dwelling(u) or {'kind': 'Dwelling', 'name': 'Dwelling'})
            elif cls in NAMERS or cls == 'TScriptedWorldCrisisResource':
                add([rid], G.source(u))
            elif cls not in ('TTriggerR', 'TLordDefinition'):
                unknown['%s | %s (item)' % (cls, name)] += 1

    infusions, blueprints = forge(game, T, G, site, items, unknown)
    for rid, src in blueprints: add([rid], src)

    out, unsourced = {}, []
    for i in items:
        found = sources.get(rid_of[i['id']])
        if found: out[i['id']] = sorted(found.values(), key=lambda x: (x['kind'], x['name']))
        else: unsourced.append({'id': i['id'], 'name': i['name'], 'tier': i['tier_numerals']})
    return out, unsourced, infusions, unknown


def forge(game, T, G, site, items, unknown):
    """the Pantheon's part in the Item Forge: {upgrade id: what unlocks it} for the upgrades the forge doesn't offer by
    themselves, and [(item resource, source)] for the items of the blueprints"""
    read = lambda name: json.load(open(os.path.join(site, 'Data', 'EN', name), encoding='utf-8-sig'))
    upgrade_of = {hexid(u['resid']): u['id'] for u in read('ItemForgeUpgrades.json')}
    type_of = {hexid(t['resid']): t['id'] for t in read('ItemForgeTypes.json')}
    item_by_name = {}
    for i in items: item_by_name.setdefault(alltexts.plain_name(i['name']).lower(), []).append(i)
    locked = {r for r in upgrade_of if r in game.raw and value(fields(game.node(r)).get('Is Unlockable by default')) == 'false'}
    infusions, on, blueprints = {}, collections.defaultdict(list), []
    for rid in game.of_class('TPlayerEmpireItem'):
        f = fields(game.node(rid))
        for n, u in refs(f.get('Equipment Base Upgrade')):
            if u in upgrade_of: infusions[upgrade_of[u]] = {'kind': 'Pantheon', 'name': G.text(rid) or game.name(rid)}
        for n, t in refs(f.get('Item Forge Template')):
            if t not in game.raw: continue
            origin = G.text(rid) or game.name(rid)
            name = alltexts.plain_name(text_of(T, t, 'Screen Name Link')) or game.name(t)
            ups = [u for n, u in refs(fields(game.node(t)).get('Locked Upgrades'))]
            # the item of the origin's loadout that has the blueprint's name (the Tyrant Knight's is the Tyrant's Shield,
            # not its Feudal Longsword)
            given = {x for n, l in refs(f.get('Loadouts')) if l in game.raw for w, m, x in stale.refs(game.node(l))}
            item = next((i for i in item_by_name.get(name.lower(), []) if hexid(i['resid']) in given), None)
            if item: blueprints.append((hexid(item['resid']), {'kind': 'Blueprint', 'name': origin}))
            else: unknown['%s | %s (blueprint without its item)' % (game.name(t), name)] += 1
            blueprint = {'name': name, 'item': item and item['id'], 'type': next((type_of[u] for u in ups if u in type_of), None),
                         'origin': origin}
            for u in ups:
                if u in locked: on[upgrade_of[u]].append(blueprint)
    for r in sorted(locked):
        u = upgrade_of[r]
        if u in infusions: continue
        if on[u]: infusions[u] = {'kind': 'Blueprint', 'on': sorted(on[u], key=lambda b: b['name'])}
        else: infusions[u] = {'kind': 'None'}
    return dict(sorted(infusions.items())), blueprints


def forge_kinds(game, T, site):
    """(forge_types, infusion_types) of the dump's Item Forge types and upgrades (2026-12-26, the maintainer: "replace
    them all with game data"; the site had the kinds of item typed in, by tag patterns, with names of its own).
    forge_types {type id: {category, order}}: the forge's category of an item type, as the game sorts the forge's items:
    the Sort Category (a TEquipmentSortingCategoryDefinition) of the type's base item (its Base Resource Link), by its
    name (One Handed, Shield, Two Handed, Polearm, Light Ranged, Heavy Ranged, Magical Orb, Grimoire, Staff, Magic Strike
    Weapons, Other Weapons, Dragon Claw, Eldritch Relic, Giant Weapons, Head, Torso, Legs, Ring, Wand, Trinket); the sort
    categories of one name are one (Helmet, Visor and Crown are Head). order: [the category's Display Order, the lowest of
    its name's, and the type's own].
    infusion_types {upgrade id: kind}: an upgrade's Type, the game's three kinds of infusion: Damage (DamageChannel: it
    changes the damage the item deals), Ability, Passive"""
    def read(name): return json.load(open(os.path.join(site, 'Data', 'EN', name), encoding='utf-8-sig'))
    def order(rid): return int(value(fields(game.node(rid)).get('Display Order')) or 0)
    category, lowest = {}, {}
    for rid in game.of_class('TEquipmentSortingCategoryDefinition'):
        mid = msgid(fields(fields(game.node(rid)).get('Name') or ('o', '', [])).get('Localized String'))
        name = plain(T.T.get(mid, '')) if mid else ''
        if not name: continue
        category[rid] = name
        lowest[name] = min(lowest.get(name, order(rid)), order(rid))
    types = {}
    for t in read('ItemForgeTypes.json'):
        rid = hexid(t['resid'])
        if rid not in game.raw: continue
        base = refs(fields(game.node(rid)).get('Base Resource Link'))
        sort = refs(fields(game.node(base[0][1])).get('Sort Category')) if base and base[0][1] in game.raw else []
        name = category.get(sort[0][1]) if sort else None
        if name: types[t['id']] = {'category': name, 'order': [lowest[name], order(rid)]}
        else: print('  Item Forge type %s: no sort category' % t['id'])
    kinds = {'DamageChannel': 'Damage', 'Ability': 'Ability', 'Passive': 'Passive'}
    infusion_types = {}
    for u in read('ItemForgeUpgrades.json'):
        rid = hexid(u['resid'])
        kind = value(fields(game.node(rid)).get('Type')) if rid in game.raw else None
        if kind in kinds: infusion_types[u['id']] = kinds[kind]
        else: print('  Item Forge upgrade %s: a kind the site has no tab for (%s)' % (u['id'], kind))
    return dict(sorted(types.items())), dict(sorted(infusion_types.items()))


def plain(s): return re.sub(r'<[^>]+>', '', s or '').strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    ap.add_argument('--verbose', action='store_true', help='list what holds an item or its loot that the tool doesn\'t know')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    T = alltexts.Texts(game, texts)
    items, unsourced, infusions, unknown = build(game, T, site)
    forge_types, infusion_types = forge_kinds(game, T, site)
    if args.verbose:
        for k, n in sorted(unknown.items()): print('  not a source:', k)
    out = os.path.join(site, 'Data', 'GEN', 'HeroItemSources.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, 'items': items, 'unsourced': unsourced,
                   'infusions': infusions, 'forge_types': forge_types, 'infusion_types': infusion_types}, f, indent=1, ensure_ascii=False)
        f.write('\n')
    kinds = collections.Counter(v['kind'] for v in infusions.values())
    print('%d items with a source, %d with none; infusions: %d Pantheon, %d on a blueprint only, %d never offered -> %s' % (
        len(items), len(unsourced), kinds['Pantheon'], kinds['Blueprint'], kinds['None'], out))


if __name__ == '__main__':
    main()
