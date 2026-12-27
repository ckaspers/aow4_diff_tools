"""The units of each tome, for the tome unit pages of an aow4db-style website (Astral Tomes Units, Shadow Tomes Units...),
read from the live game with a mod on top if one is given.

    python tomeunits.py --site PATH [--acp MOD.acp | --no-mod] [--why]

Writes Data/GEN/TomeUnits.json: {"tomes": {tome id: [unit ids, by tier]}}, the dump's tomes (Data/EN/Tomes.json, those whose
id starts with "tome_": its cultures, pacts and primal lines are no tomes). --why prints the way to each unit.

A tome gives a unit when, from the tome or one of its skills (the maintainer's rule: the units a player can recruit,
summon, or have summoned in combat):
- a city can recruit it: the unit's Required Structure Properties (or Required Side Property Link) names a property the
  tome grants (citytree.units_needing), or one a structure the tome unlocks grants
- a combat spell, siege project, city structure or empire bonus the tome unlocks summons, raises, recruits or reanimates
  it, on down its effects and the status effects they give: Necrotize gives a status whose death raises a Decaying Zombie,
  Unleash the War Hounds' siege brings War Hounds into the fight, Construct Bolt Repeaters its siegecraft, Necromancy
  reanimates the thorned skeletons. Not a city's defense tower (Healing Spires' Healing Spire, Artisan Fortification's
  Bolt Repeater Tower): the maintainer's call, 2026-12-14
- a World Map spell the tome unlocks summons it outright, one unit a cast: a unit, the player's pick of a category, or
  one at random of 5 or fewer (Summon Phase Beast, Abyssal Flames' Magma Spirit, Summon Young Dragon, Summon Flame
  Incarnate's Fire Dragon or Herald of War); not an army (Awaken the Forest and Raise Undead Army summon 6 a cast), one
  by the land (Summon Elemental, a summon effect for each), nor what it summons in combat through a status or bonus
  (Celestial Guardians, Fortress of Vines): the spell's card lists those (spells.py's spawns, or its text)
The walk stops at a unit: what a unit summons is its own, not its tome's (Totem of the Wild's animals, Summon Balor's
Inferno Puppies). A province improvement's units, those it lets cities recruit and those it summons, count for a DLC's
tome only, and only those of the same DLC (the maintainer's rule, as the site's pages had it; listing the base game's
too was tried on 2026-12-14 and dropped, as it put the base spiders on Secrets of the Archmages' page and the skeletons on
Archon Prophecy's): Tome of Prosperity's Shrine of Prosperity gives its Blessed Dragon, Radiant Guardian and Righteous
Judge, Wyvern Eyrie its Gold and Obsidian Wyverns but not the base game's Fire and Frost ones; the base game's (Demon
Gate, Frostspire, Wildlife Sanctuary...) give none, their own cards listing them.
A random draw counts when it draws from 5 units or fewer, all told (the maintainer's rule): Explosive Manifestation's
Astral Serpent or Astral Siphoner. Random is a draw from a category of more than one unit, a recruit offering fewer units
to choose from than its category has (Summon Young Dragon offers them all: the player's choice), and anything under a
randomizer effect (Fight for Power).
An evolution is not the tome's (Slither's Inquisitor), nor a property shared by tomes (Has Dual Order Tome), nor what a
structure takes the place of (Healing Spires' Ballista Tower).
"""
import argparse, collections, datetime, json, os, re, sys

import aow4diff, stale
from citytree import Game, fields, refs, value, hexid, units_needing, every_city
from spells import holders, SPELL_CLASSES
from spawnsets import category_sets

# links that don't give what they name: filters, conditions, looks, what a status counters, AI hints
NOT_GIVING = re.compile(r'Filter|Forbidden|Immun|Opposing|Type Link|Tooltip|Blocked|Overriding|Instant Expire|Requisite|'
                        r'Condition|Exclu|Dispel|Prerequisite|Required|Must|Icon|FX|Visuali|Counter|Checker|Evolve|'
                        r'Upgrade Target|Model|Look|ReplacesUpgradeLink')
# what the walk goes through on its way to units
WALKED = re.compile(r'Effect|Targeter|Property|Ability|Spell|Siege|Event|Recruit|Summon|Plugin|Conjur|Operation|Upgrade|'
                    r'Trigger|Spawn')
NOT_WALKED = {'TEvolveUnitProperty', 'TGridSkillGroup', 'TGridSkill', 'TGridSubSkill'}
# what puts units in a city's defenses: a city structure's towers (Healing Spires' Healing Spire), which the maintainer
# left off the pages (2026-12-14), and a siege project's siegecraft (Construct Bolt Repeaters' Bolt Repeater), which stays
DEFENSE = 'TStructureTacticalDefenseProperty'
# a holder that names a property this way doesn't need it, it forbids it
FORBIDS = re.compile(r'Forbidden|Blocked|Exclu|Opposing')
# a story realm's or the AI's use of a tome's property gives the player nothing: Thrones of Blood's Emperor, who has the Tome
# of the Crimson Reign, starts with Necrotic Spires
STORY = re.compile(r'Story|Trigger|Adventure|Realm|World|Inhabitant|Tutorial|Quest|^TAI')
# a World Map spell's way to a unit it summons straight away; and the World Map spells
DIRECT_SUMMON = re.compile(r'^TStrategicPosition(Summon|SummonRecruit)Effect$')
DIRECT = re.compile(r'^TStrategic\w*Targeter$|' + DIRECT_SUMMON.pattern)
WORLD_MAP = set(SPELL_CLASSES) - {'TCombatSpecialOperationR'}
MAX_RANDOM = 5
DEPTH = 12


def build(game, site):
    read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
    tomes = {hexid(t['resid']): t for t in read('Data', 'EN', 'Tomes.json') if t['id'].startswith('tome_')}
    units = {hexid(u['resid']): u for u in read('Data', 'EN', 'Units.json')}
    dlc = lambda x: (x.get('DLC') or '').strip()
    # a category's units: its sets' units, a unit's DataStoreTag counting as a set of it, of every category of that name
    set_units = {}
    for r in game.of_class('TBaseUnitR'):
        tag = value(fields(game.node(r)).get('DataStoreTag'))
        if tag: set_units.setdefault(tag, [r])
    for r in game.of_class('TUnitSet'):
        f = fields(game.node(r))
        us = [i for n, i in refs(f.get('Units')) if i in game.raw]
        if value(f.get('SetName')) and us: set_units[value(f.get('SetName'))] = us
    # with its Sub Categories' (spawnsets.category_sets): Totem of the Wild's draw is its four animals and every land's
    cat_units = {name: [u for x in sets for u in set_units.get(x, [])] for name, sets in category_sets(game).items()}
    needed_by = units_needing(game, site)
    city = every_city(game)
    sector = {hexid(s['resid']) for s in read('Data', 'EN', 'StructureUpgrades.json') if s.get('is_sector_upgrade')}

    def structure_units(rid):
        f = fields(game.node(rid))
        props = [i for k in ('Colony Properties', 'Structure Properties', 'Sector Properties') for n, i in refs(f.get(k))]
        return [hexid(u['resid']) for i in props if i not in city for u in needed_by.get(i, [])]

    segments = {}

    def segment(src, direct=False):
        """{unit rid: (the way to it, whether it is a province improvement's)} of the units src gives: those it names, those
        a structure on the way recruits, and those of the categories its effects summon from, recruit or raise, unless the
        draw is random and more than MAX_RANDOM units all told. The walk stops at a unit: what a summoned unit summons in
        turn is its own (Totem of the Wild's animals, Summon Balor's Inferno Puppies). A transform the target can resist is
        a curse (Devolve), not a unit. A World Map spell (direct) gives only the unit it summons straight away, when it
        summons one: a unit, the player's pick of a category, or one at random of MAX_RANDOM or fewer (Summon Flame
        Incarnate's Fire Dragon or Herald of War). An army (Awaken the Forest's six summons, Raise Undead Army's), a summon
        by the land (Summon Elemental's spirit, a summon each) and what its statuses and bonuses summon in combat
        (Celestial Guardians, Fortress of Vines) its card lists"""
        if (src, direct) in segments: return segments[src, direct]
        segments[src, direct] = {}
        named, recruited, drawn, random, spi_found, summons = {}, {}, {}, False, set(), 0
        seen, todo = {src}, collections.deque([(src, 0, False, False, False, '')])
        while todo:
            r, depth, randomizer, resisted, spi, why = todo.popleft()
            if game.cls(r) == 'TStructureUpgradeR':
                spi = spi or r in sector
                for u in structure_units(r):
                    recruited.setdefault(u, why + ' > recruits')
                    if spi: spi_found.add(u)
            randomizer = randomizer or 'Randomizer' in game.cls(r)
            resisted = resisted or 'ResistanceCheck' in game.cls(r)
            for path, n, i in stale.refs(game.node(r)):
                if i not in game.raw or NOT_GIVING.search(path): continue
                c, way = game.cls(i), why + ' > ' + n.strip()
                if direct and DIRECT_SUMMON.search(c): summons += 1    # each time named: Awaken the Forest names one 6 times
                if i in units:
                    named.setdefault(i, way)
                    if spi: spi_found.add(i)
                elif c == 'TUnitCategory':
                    if resisted and 'Transform' in game.cls(r) and 'Resurrect' not in game.cls(r): continue
                    us = list(dict.fromkeys(cat_units.get(value(fields(game.node(i)).get('CategoryName')), [])))
                    if 'Recruit' in game.cls(r):
                        offered = int(value(fields(game.node(r)).get('Num Recruit Options')) or 3)    # the schema's default
                        random = random or randomizer or len(us) > offered
                    else: random = random or randomizer or len(us) > 1
                    for u in us:
                        drawn.setdefault(u, way)
                        if spi: spi_found.add(u)
                elif c == DEFENSE and game.cls(src) != 'TSiegeProjectR': continue
                elif i not in seen and depth < DEPTH and c not in NOT_WALKED and (DIRECT if direct else WALKED).search(c):
                    seen.add(i)
                    todo.append((i, depth + 1, randomizer, resisted, spi, way))
        if random and len(drawn) > MAX_RANDOM or summons > 1: drawn = {}
        found = {u: (w, u in spi_found) for u, w in {**recruited, **drawn, **named}.items()}
        segments[src, direct] = found
        return found

    def walk(root, tome):
        """{unit rid: the way to it} of what root gives tome: the unit itself, if it is one the tome lets cities recruit,
        else what it summons, raises or recruits. A province improvement's units are a DLC's tome's, of the same DLC only"""
        if root in units: return {root: game.name(root).strip()}
        return {u: game.name(root).strip() + way for u, (way, spi) in segment(root, game.cls(root) in WORLD_MAP).items()
                if not spi or dlc(tome) and dlc(units[u]) == dlc(tome)}

    # the tome's skills, and the properties of the tome its own: those no other tome holds
    skills = collections.defaultdict(list)
    for r in game.of_class('TGridSkill'):
        f = fields(game.node(r))
        for n, g in refs(f.get('Group Link')):
            if g in tomes: skills[g] += [s for m, s in refs(f.get('Sub Skills')) if s in game.raw]
    group_props = {g: [i for p, n, i in stale.refs(game.node(g)) if i in game.raw and 'Propert' in game.cls(i)] for g in tomes}
    skill_props = {s: [i for p, n, i in stale.refs(game.node(s)) if i in game.raw and 'Propert' in game.cls(i)]
                   for ss in skills.values() for s in ss}
    held = holders(game, {i for ps in list(group_props.values()) + list(skill_props.values()) for i in ps})
    grid = {'TGridSkillGroup', 'TGridSkill', 'TGridSubSkill'}

    def needing(prop):
        """what needs prop, or is unlocked by it: its holders, but the tomes and skills, and those that forbid it"""
        for h in sorted(held.get(prop, ())):
            if game.cls(h) in grid or STORY.search(game.cls(h)): continue
            if all(FORBIDS.search(p) for p, n, i in stale.refs(game.node(h)) if i == prop): continue
            yield h

    out, why = {}, {}
    for g, tome in tomes.items():
        tid = tome['id']
        roots = list(skills.get(g, []))
        for p in group_props[g]:
            if not any(h != g and game.cls(h) == 'TGridSkillGroup' for h in held.get(p, ())):
                roots += [h for h in needing(p) if h not in roots]
        for s in skills.get(g, []):
            for p in skill_props[s]: roots += [h for h in needing(p) if h not in roots]
        got = {}
        for root in roots:
            for u, w in walk(root, tome).items(): got.setdefault(u, w)
        ids = sorted({units[u]['id']: units[u] for u in got}.values(), key=lambda u: (int(u['tier']), u['id']))
        if ids:
            out[tid] = [u['id'] for u in ids]
            why[tid] = {units[u]['id']: w for u, w in got.items()}
    return out, why


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    ap.add_argument('--why', action='store_true', help='print the way to each unit')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    tomes, why = build(game, site)
    if args.why:
        for tid, us in tomes.items():
            print(tid)
            for u in us: print('    %-28s %s' % (u, why[tid][u]))
    out = os.path.join(site, 'Data', 'GEN', 'TomeUnits.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, 'tomes': tomes},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d tomes, %d units -> %s' % (len(tomes), sum(len(us) for us in tomes.values()), out))


if __name__ == '__main__':
    main()
