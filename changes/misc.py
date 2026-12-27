"""The rest of what the mod touches, for the World Map and Mechanics tabs (the changes sheet's Misc, over two tabs); game_extras.py writes cache/misc.json:
  {World Map, Mechanics: [[section, [{n: names, h: hue, t: texts}]]]}    names and texts of [vanilla, mod], '' where a side has none
The sheet's wording with the files' values; what the game describes itself (landmarks, materials, passives) in its own words, with the dump's tags.
The rows that say the same on both sides are the sheet's: it lists those things whole.

  python -X utf8 misc.py    that file alone, in some 15 seconds"""
import json, os, re, sys
if __name__ == '__main__':
    HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path[:0] = [TOOLS, HERE]; os.chdir(TOOLS)
import alltexts
from affinityattacks import Game, fields, refs
from ancientwonders import text_of
from citytree import value, income, names

GOLD, MANA, KNOWLEDGE = '000003D400000355', '000003D400000357', '000003D400000363'
SETTINGS, HEROES, USER = '000000010B800026', '00000103000001C2', '0000012200000236'
# the materials as the sheet has them, each colour's set bonus first; the colours are the maintainer's
MATERIALS = (('red', '0000042A000008C2', '000003AD00001DDA', '000003AD00001DD8', '000003AD00001DD6', '00000497000030CB'),
             ('blue', '0000042A000008BF', '000003AD00001DCC', '000003AD00001DCE', '000003AD00001DCD'),
             ('green', '0000042A000008BE', '000003AD00001D99', '000003AD00001D97', '000003AD00001D79', '0000049700004523'),
             ('purple', '00000493000003F0', '00000493000003E5'))
TERRAINS = ['Arctic', 'Desert', 'Desolate', 'Highlands', 'Sub-Tropical', 'Temperate', 'Tropical', 'Astral Barrens', 'Underground Fire', 'Underground Ice', 'Underground Rock', 'Underground Astral Barrens']
# the event options whose reward the mod changed: [event, where it happens, what is chosen, the resource, its button]; the option None: "Obtain the {EvolutionTome}!"
EVENTS = (('The Frozen Lake', 'Hidden Wellspring', 'Shatter the Wellspring', '0000048F00000559', 0),
          ('Cabal of Casting', 'Forsaken Temple', 'Learn their secrets', '0000048F0000053F', 1),
          ('Warping Tower', 'Broken Tower', 'Save the Ancient Tome', '0000040E00000134', 2),
          ('Sequestered Developments', 'Vaultsphere', None, '0000048F000000AF', 0),
          ('Thundered Timber', 'World Tree', 'Shatter the Tree', '0000048F0000055D', 0))

def build(games, T, warn=print):
    """games and their texts (alltexts.Texts)"""
    V, M = games['V'], games['M']; out = {'World Map': [], 'Mechanics': []}
    def walk(n, path):
        for k in path.split('/'):
            if not n: return None
            n = fields(n).get(k) if n[0] == 'o' else n[1][int(k)] if n[0] == 'l' and int(k) < len(n[1] or ()) else None
        return n
    def at(s, r, path, missing=None):
        """A field's value on a side; the game leaves one out at its default, which the other side's then tells"""
        if r not in games[s].raw: raise KeyError(f'not in the {"mod" if s == "M" else "game"}: {r}')
        a, b = (walk(games[x].node(r), path) if r in games[x].raw else None for x in (s, 'VM'['MV'.index(s)] if s in 'VM' else s))
        x = a[1] if a else b[2] if b and len(b) > 2 else missing
        if x is None: raise KeyError(f'{r} {games[s].name(r)}: no {path}')
        x = str(x).strip("'")
        try: x = float(x); return int(x) if x == int(x) else x
        except ValueError: return x
    amount = lambda s, r, path='Requirements/Resources/Resources': at(s, r, path + '/Entries/0/Value')
    def deep(s, x):
        """The resources a resource names, or a part of one"""
        return [i for i in re.findall(r"'([0-9A-F]{16})'", str(games[s].node(x) if isinstance(x, str) else x)) if i in games[s].raw]
    name = lambda s, r: text_of(T[s], r, 'Screen Name').strip()
    says = lambda s, r: re.sub(r'^Unique global effect:\s*', '', text_of(T[s], r, 'Screen Description') or text_of(T[s], r, 'Description') or alltexts.site_markup(T[s].link_text(r, 'Description String') or ''))
    section = None
    def tab(where, title): nonlocal section; section = []; out[where].append([title, section])
    def row(label, say, hue='grey', sides='VM', same=False):
        """say: side -> its text; same: nothing of it is the mod's; same = 'hide': and it is listed only once it is"""
        t = []
        for s in 'VM':
            try: t.append(say(s) if s in sides else '')
            except (KeyError, IndexError, TypeError, AttributeError, StopIteration) as e: warn(f'  Misc: {label}: {e!r}'); t.append('?')
        if same == 'hide' and t[0] == t[1] != '?': return
        if bool(same) != (t[0] == t[1]): warn(f'  Misc: {label}: ' + (f'changed now: {t}' if same else f'the same on both sides: {t[0][:80]}'))
        section.append({'n': [label if x else '' for x in t], 'h': hue, 't': t})
    # the World Map
    tab('World Map', 'Cities')
    # How the game works these out, from ResourceED's code (2026-12-27): an operation costs its Resources + Adjusted Cost x the number of cities the player
    # has bought so far (City Costs Tracker), or x the times it was done before (Repeated Operation), the rise within Min/Max Adjusted Cost. No city operation
    # sets an Adjusted Cost, so they never rise and their Max of 600/450 does nothing. Razing (CityE's pillage reward) gives the city's reward and each of its
    # provinces' own; Population counts only for side properties that say so. Integrating: Cost x (1 + the tier's Negotiation Cost Modifier - Diplomatic Cost
    # Modifier Opinion x Relation), + Rising Cost x cities (none set)
    def flat(s, r):
        if walk(games[s].node(r), 'Requirements/Adjusted Cost/Entries'): warn(f'  Misc: {r} now rises with each city')
        return amount(s, r)
    def integrate(s):
        state = '000003D40000052A'; cost = int(amount(s, state, 'Cost')); by = float(at(s, '000003FC00000032', 'Diplomatic Cost Modifier Opinion'))
        if walk(games[s].node(state), 'Rising Cost/Entries'): warn('  Misc: integrating now rises with each city')
        tiers = [float(at(s, r, 'Negotiation Cost Modifier', 1)) for r in ('000003AE000005B6', '000003AE000005B7', '000003AE000005B8', '000003AE000005B9')]    # 1.0 where unset
        return f"{'/'.join(f'{cost * (1 + x):.0f}' for x in tiers)} Imperium by Free City Tier, -{cost * by * 10:.0f} per 10 Relations"
    for label, r in (('Found City', '000004130000186A'), ('Absorb City', '0000033700000097'), ('Migrate City', '0000042E00000059')): row(label, lambda s: f'{flat(s, r)} Imperium', same=True)
    row('Rebuild City', lambda s: f"{flat(s, '0000042A00000891')} Imperium or {flat(s, '0000045E000001E0')} Souls", same=True)
    row('Integrate City', integrate, same=True)
    row('Raze City', lambda s: f"{amount(s, '0000042A0000086C', 'Pillaged City Reward')} Gold, +{amount(s, '0000042A0000086C', 'Pillaged Sector Reward')} Gold per annexed Province", same=True)
    row('Release as Vassal (Owned)', lambda s: f"Free the first time, +{amount(s, '00000417000006D3', 'Requirements/Adjusted Cost')} Imperium each time after (max {amount(s, '00000417000006D3', 'Requirements/Max Adjusted Cost')})", same=True)
    row('Release as Vassal (Conquered)', lambda s: 'Free' if not walk(games[s].node('00000417000006D1'), 'Requirements/Resources/Resources/Entries') else '?', same=True)
    halls = {'000003AD00001D1C', '000003AD00001D1D', '000003AD00001D1E'}    # Town Hall of tier 2, 3, 4
    behind = {s: sum(any(i in halls for _, i in refs(fields(g.node(r)).get('MustHaveStructureProperties'))) for r in g.of_class('TStructureUpgradeR')) for s, g in games.items()}    # 2 and 47
    row('Resource Structures', lambda s: 'Locked behind the previous structure' + (' and Town Hall' if behind[s] > behind['V'] + 20 else ''))
    tab('World Map', 'Free Cities')
    row('T1 Free City Walls', lambda s: f"{at(s, '000003AE000005B6', 'Wall Chance') * 100:.0f}% Wall chance")
    row('Declare War', lambda s: f"{at(s, '00000417000000C6', 'Value')} Alignment")
    tab('World Map', 'Map')
    def terrains(s, r):
        l = []
        for e in walk(games[s].node(r), 'Theme Filter/Items')[1]:
            e = fields(e)
            if e.get('Value.Int') and e['Value.Int'][1] == '1': l.append(re.sub(r'^.*: | Theme$', '', games[s].name(refs(e['ResourceLink'])[0][1])).strip())
        if set(l) - set(TERRAINS): warn(f'  Misc: a terrain misc.py doesn\'t know: {set(l) - set(TERRAINS)}')
        return ', '.join(sorted(l, key=lambda x: TERRAINS.index(x) if x in TERRAINS else 99))
    for label, r in (('Ore Materials', '0000049300000B68'), ('Liquid Materials', '0000049300000B69'), ('Plant Materials', '0000049300000B6A')): row(label, lambda s: terrains(s, r))
    banner = lambda s: any(i == '00000395000002B0' for e in walk(games[s].node('0000042A00000015'), 'PickList/field_1')[1] for _, i in refs(fields(e).get('Pickup Definition')))
    row('Banner Pickup', lambda s: '+1 Rank to all units in the army' if banner(s) else 'Removed from generated maps (still present in handcrafted areas)')
    span = lambda s, r, size: f"{at(s, r, size + '/Min Amount')}-{at(s, r, size + '/Max Amount')}"
    size = lambda s, r: {'Tier 1': 'Small', 'Tier 2': 'Medium', 'Tier 3': 'Large'}[next(str(at(s, r, f'Entries/{i}/Reward Tier')) for i in range(9) if walk(games[s].node(r), f'Entries/{i}/Reward Tier'))]
    def loot(s, r):
        """The loot groups a pickup gives, by the name of what they hold"""
        g = games[s]; link = next(i for e in fields(g.node(r))['Entries'][1] for _, i in refs(fields(e).get('Rewards Link')))
        found, todo = {}, [link]
        while todo:
            q = todo.pop()
            if g.cls(q) == 'TLootGroup' and walk(g.node(q), 'Large/Max Amount'): found[next(g.name(i) for _, i in refs(walk(g.node(q), 'Large/Income Resource Definition Link')))] = q
            else: todo += [i for i in links_of(g.node(q)) if i in g.raw and g.cls(i).startswith('TLoot') and i != q]
        return found
    def links_of(n):
        if not n: return
        if n[0] in 'rl' and n[0] == 'r': yield n[2]
        elif n[0] == 'l':
            for x in n[1] or (): yield from links_of(x)
        elif n[0] == 'o':
            for _, _, x in n[2]: yield from links_of(x)
    row('Imperium Pickup', lambda s: f"{span(s, loot(s, '00000493000008D5')['Imperium'], size(s, '00000493000008D5'))} Imperium")
    row('Luminous Waves', lambda s: ' and '.join(f"{span(s, loot(s, '00000493000017F1')[x], size(s, '00000493000017F1'))} {x}" for x in ('Knowledge', 'Mana')))
    def tiers(s):
        g = games[s]; found = set()
        for z in ('Small', 'Medium', 'Large'):
            for _, i in refs(walk(g.node('0000049300000462'), z + '/Grid Skills')):
                for _, j in refs(fields(g.node(i)).get('Group Link')): found |= {g.name(k).split()[-1] for _, k in refs(fields(g.node(j)).get('Tier'))}
        found = sorted(['I', 'II', 'III', 'IV', 'V'].index(x) + 1 for x in found); return f'Tier {found[0]} through Tier {found[-1]} spells'
    row('Tome Fragment', tiers)
    abyss = ('000004930000044D', '000004930000044E', '000004930000044F', '0000049300000450', '0000049300000451')    # Gold, Draft, Production, Mana, Knowledge
    row('Umbral Abyss Pickups', lambda s: f"{min(at(s, r, 'Large/Min Amount') for r in abyss)}-{max(at(s, r, 'Large/Max Amount') for r in abyss)} depending on resource type")
    def nodes(s):
        gives = {k: n for r in ('00000493000003E3', '00000493000003E9', '00000493000003E0') for k, n in income(games[s], r)}    # Gold, Mana (Void Stones), Knowledge
        by = {n: [k for k in gives if gives[k] == n] for n in dict.fromkeys(gives.values())}
        return ', '.join(f"{n} {' or '.join(filter(None, (', '.join(l[:-1]), l[-1])))}" for n, l in by.items())
    row('Umbral Abyss Nodes', nodes)
    said = {'Structure Production': 'Production', 'Unit Production': 'Draft', 'Happiness': 'City Stability'}
    gives = lambda l: ', '.join(f'+{n} {said.get(k, k)}' for k, n in l)
    row('Lost Tomb', lambda s: gives(income(games[s], '000003AD00002D29')) + ' income')
    tab('World Map', 'Map Size')
    for label, r in (('Small', '0000047600000020'), ('Medium', '000004760000001F'), ('Large', '00000476000000B6'), ('Very Large', '0000047600000021'), ('Extra Large', '8D1FD0C900000290')):
        row(label, lambda s: f"{at(s, r, 'Map Size Per Player')} hexes per player, optimal distance {at(s, r, 'Optimal Player Distance')}/{at(s, r, 'Optimal Player Distance Underground')} provinces", sides=''.join(s for s in 'VM' if r in games[s].raw))
    land = lambda s: at(s, '000003AD00001C0C', 'Land Percentage Maximum')
    row('Pangea', lambda s: f'{land(s)}% Land and {100 - land(s)}% Water')
    tab('World Map', 'Landmarks')
    for r in ('0000049300000762', '000004C0000000D6', '000004C0000000DA'): row(name('M', r), lambda s: says(s, r))
    tab('World Map', 'Materials')
    def local(s, r):
        g, l = games[s], []
        for e in fields(g.node(r))['Entries'][1]:
            if value(fields(e).get('List')) == 'STRUCTUREPROPERTYGIVER':
                for _, i in refs(fields(e).get('Sector Properties')):
                    if i in g.raw and 'Income' in g.cls(i): l += income(g, i)
        most = list(dict.fromkeys(n for _, n in l))
        return '' if not l else f"\n+{most[0]} {', '.join(said.get(k, k) for k, _ in l[:-1])} & {said.get(l[-1][0], l[-1][0])} income" if len(most) == 1 and len(l) > 2 else f'\n{gives(l)} income'
    known = {i for _, *l in MATERIALS for i in l}
    for g in (V, M):
        for r in g.of_class('TStructureR'):
            if r not in known and 'Magic Material' in names(fields(g.node(r)).get('LocationTypes')): warn(f'  Misc: a material misc.py doesn\'t list: {r} {g.name(r)}')
    kept = {'0000042A000008C2', '000003AD00001DDA', '000003AD00001DD8', '000003AD00001DD6', '00000497000030CB', '0000042A000008BF', '000003AD00001DCE', '0000042A000008BE', '0000049700004523', '00000493000003F0'}
    for hue, *l in MATERIALS:
        for r in l:
            def material(s):
                t, own = re.sub(r'(<br>|<br></br>|\n)*Requires:.*$', '', says(s, r), flags=re.S), local(s, r) if games[s].cls(r) == 'TStructureR' else ''
                return own.strip() + t if own and t.count('<bullet>') > 1 else t + own    # as in the sheet, the income first where the effect has several lines
            row(name('M', r), material, hue, same=r in kept)
    tab('World Map', 'Events')
    def unlocked(s, r, b):
        """The tomes or spells an event's option unlocks: 243 and 72 are the script's actions for them; more than one within conditions: the first the player lacks"""
        g, l = games[s], []
        def go(n, kind, inside):
            if not n: return
            if n[0] == 'l':
                for x in n[1] or (): go(x, kind, inside)
            elif n[0] == 'o':
                f = fields(n); k = str(value(f.get('FunctionID'))) if f.get('FunctionID') else kind
                if k == '0' and f.get('FunctionID'): inside = True
                if f.get('ResourceLink') and k in ('243', '72'):
                    i = str(fields(f['ResourceLink'])['ID'][1])
                    if i in g.raw and g.cls(i) in ('TGridSkill', 'TGridSkillGroup'): l.append((g.name(i) if k == '243' else name(s, i), k, inside))
                for x, v in f.items():
                    if x not in ('ResourceLink', 'Hash'): go(v, k if x in ('DataMap', 'Objects') else kind, inside)
        go(walk(g.node(r), f'Buttons/List/{b}/Script/Actions'), None, False)
        if not l: raise KeyError(f'{r}: nothing unlocked')
        got = list(dict.fromkeys(n if k == '72' else n.replace('Tome of ', '') for n, k, _ in l)); spell, first = l[0][1] == '72', l[0][2]    # first: one of them, the first the player lacks
        names_ = ', '.join(got[:-1]) + (' or ' if first else ' and ') * (len(got) > 1) + got[-1]; many = 's' if len(got) > 1 and not first else ''
        return f'the {names_} spell{many}' if spell else f'the Tome{many} of {names_}'
    for event, place, option, r, b in EVENTS:
        mana = lambda s: ' and grants Mana' if r == '0000048F00000559' and '0000040E0000000D' in deep(s, r) else ''
        row(f'{event} ({place})', lambda s: (f'{option}: unlocks ' if option else 'Obtain ') + unlocked(s, r, b) + mana(s))
    hp = lambda s: next(re.search(r'\+(\d+) Max HP', games[s].name(i))[1] for i in deep(s, '0000048F0000055E') if 'Max HP' in games[s].name(i))
    row('Corrupted Guardian (World Tree)', lambda s: f'Leech the life energy: the Hero permanently gains +{hp(s)} Hit Points')
    row('Eternal Bedchambers (Lost Tomb)', lambda s: 'Give the essence of a City\'s Population: no combat, evil deed' if any('Pop Cost' in games[s].name(i) for i in deep(s, walk(games[s].node('000003F5000000C3'), 'Buttons/List'))) else 'This option is removed')
    told = lambda s: next(t for t in (str(T[s].T.get(x)) for x in re.findall(r'[A-Z0-9_]+(?:@[A-Za-z0-9_]+)+', str(games[s].node('000004C80000022C')))) if 'enough experience to level up' in t)
    row('Dark Presence (Lost Souls)', lambda s: 'Let the presence infect you: the Hero levels up ' + re.search(r'(once|twice)', told(s))[1])
    # Mechanics
    tab('Mechanics', 'General')
    row('Form Trait Points', lambda s: f"{at(s, SETTINGS, 'Num Form Trait Points')} points")
    timer = lambda s, field, default=None: '/'.join(str(at(s, USER, field.format(x), default)) for x in ('Short', 'Medium', 'Long'))
    def world_timer(s):    # the game: "+{INT_PERSTACK} seconds for every 6 units beyond your first 6 units. +{INT_PERCOLONY} seconds for every city beyond your first."
        city, units = (timer(s, 'Default Turn Timer {} Per ' + x, 10) for x in ('Colony', 'Stack'))    # Short is at its default on both sides: 10, as the others' is
        return timer(s, 'Default Turn Timer {}') + f' seconds, +{city} seconds per extra City and ' + ('' if city == units else f'+{units} ') + 'per 6 extra Units'
    row('World Map Turn Timer', world_timer)
    row('Combat Turn Timer', lambda s: timer(s, 'Default Tactical Turn Time Limit {}') + ' seconds, +' + timer(s, 'Default Tactical Turn Time Limit Per Unit {}') + ' seconds per Unit')
    tab('Mechanics', 'Heroes')
    row('Dead Ruler Penalty', lambda s: f"No Research, No Spells, {at(s, SETTINGS, 'Throne Settings/Turns To Respawn')} turns respawn")
    row('Free Hero Respec', lambda s: {'true': 'Once', 'false': 'Disabled'}[at(s, HEROES, 'Allow One Free Respec')])
    row('Hero Respec Costs', lambda s: f"{amount(s, HEROES, 'Respec Skills Cost')} Imperium per skill point")
    level = lambda s, phase, x: at(s, SETTINGS, f'{phase} Game/level Hero: {x}', 1)
    row('Offmap Hero Levels', lambda s: ', '.join(f"{level(s, x, 'Unaffiliated')}/{level(s, x, 'House')}" for x in ('Starting', 'Mid', 'Late', 'End')))
    row('Offmap Hero Renown', lambda s: f"+1 at levels {at(s, HEROES, 'Off Map Hero Renown Level Threshold 1')} and {at(s, HEROES, 'Off Map Hero Renown Level Threshold 2')}")
    row('Hero Pool Shuffle', lambda s: f"{amount(s, HEROES, 'Refresh Recruitment Pool Cost')} Gold, {at(s, HEROES, 'Recruitment Pool Refresh Delay')} turn CD")
    row('Hero Cap Costs', lambda s: f"{amount(s, HEROES, 'Boost Cost Per Remaining Turn')} Imperium per remaining turn")
    tab('Mechanics', 'Morale')
    def morale(s, r):
        c, by, end = (at(s, r, 'Morale ' + x, 0) for x in ('Change', 'Falloff', 'Falloff Floor'))
        return f"{c:+} to {f'{end:+}' if end else 0} morale, -{abs(by)} per hex"
    for label, r in (('Vicious Killer', '0000041B000004CB'), ('Inspiring Killer', '000003EB000004C6'), ('Ally Dies', '000003EB00000440'), ('Ally Dies (Half Penalty)', '0000045E0000018D'),
                     ('Ally Hero Dies', '000003E3000065E0'), ('Ally Routs', '000003EB00000442'), ('Enemy Dies', '000003EB00000444'), ('Enemy Hero Dies', '000003E3000065E1'), ('Enemy Routs', '000003EB00000445')): row(label, lambda s: morale(s, r))
    for label, r, k in (('Hit by Critical', '000003EB0000044E', 'Change'), ('Hit by Flanking', '000003EB0000044F', 'Change'), ('New turn 66% army lost', '000003EB00000456', 'Amount')):
        row(label, lambda s: f"{at(s, r, 'Morale ' + k)} morale" if r in games[s].raw else 'Disabled')
    tab('Mechanics', '(De)buffs')
    stacks = lambda s, r: f"{at(s, r, 'Max Stacks')}x"; turns = lambda s, r: f"{at(s, r, 'Num Turns')} Turns"
    for label, r, x in (('Sundered Defense', '000003E1000013D2', 'Defense'), ('Sundered Resistance', '000003E100001404', 'Resistance')): row(label, lambda s: f'{stacks(s, r)} -1 {x}, {turns(s, r)}')
    row('Dissonance', lambda s: f"{stacks(s, '0000048D0000063D')} {at(s, '0000048D00000642', 'field_1/Shock')} Lightning Damage, {turns(s, '0000048D0000063D')}")
    def might(s):
        t = re.sub(r'<[^>]*>|\[/?hyperlink[^\]]*\]', '', says(s, '0000049700000EC3')); r = '0000049700000EBA'
        return f"{stacks(s, r)} {re.search(r'[+]\d+', t)[0]} Fire Damage, {turns(s, r)}. {re.search(r'Fiend units gain [^.]*', t)[0]}."
    row('Infernal Might', might)
    tab('Mechanics', 'Units')
    def upkeep(s):
        l = []
        for r in ('0000011B00000637', '0000011B00000638', '0000011B00000639', '0000011B0000063A', '000003E3000062D5'):
            l.append('+'.join(str(int(float(value(fields(x)['Value'])))) for x in walk(games[s].node(r), 'Upkeep Cost/Entries')[1]))
        return '/'.join(l)
    row('Unit Upkeep', upkeep)
    for label, r in (('Infernal Fiend Type', '000003FE000000C2'), ('Celestial Type', '000003E3000059AF')): row(label, lambda s: re.sub(r'(Desolate Walk(?:\[/hyperlink\])?)</bullet><bullet>', r'\1, ', re.sub(r'^[^<]*unit with:', '', says(s, r))))
    tab('Mechanics', 'Cultures')
    def agenda(s):
        t = re.sub(r'^.*?alignment levels:', '', says(s, '0000042A00000A5E'), flags=re.S); plain = re.sub(r'<[^>]*>|\[/?hyperlink[^\]]*\]', '', t)
        l = [re.findall(rf'(?:Slightly|Very|Pure) {x}: \+(\d+)', plain) for x in ('Good', 'Evil')]
        return t if [len(x) for x in l] != [3, 3] else '\n'.join(f"+{'/'.join(x)} {y} income in all Cities at Slightly/Very/Pure {z}." for x, y, z in zip(l, ('Food and Production', 'Gold and Mana'), ('Good', 'Evil')))
    row('Alignment Agenda (High)', agenda, 'High')
    row('Mortal Blessing (Dark Death)', lambda s: says(s, '0000048D00001A0F'), 'Dark')
    row('Overcharged (Mystic)', lambda s: re.sub(r'^.*?type of spell:', '', says(s, '0000048D000008D0'), flags=re.S), 'Mystic')
    row('Star Blades (Mystic Attunement)', lambda s: f"On friendly spell cast: +1 Damage of the spell's affinity, {turns(s, '0000048D00000671')}. Stacks up to {at(s, '0000048D00000671', 'Max Stacks')} times.", 'Mystic', same='hide')    # the maintainer, 2026-12-27: "no reason to list Star Blades or Echo Infusion if they're unchanged"
    research = lambda s: any(i == '0000048D00000659' for i in deep(s, '0000048D00000609'))
    row('Echo Casting (Mystic Attunement)', lambda s: f"Astral Echoes can replace Casting Points.\nThe cost is {at(s, '0000048D00000658', 'Conversion Rate', 1)}x for Strategic and {at(s, '0000048D00000658', 'Conversion Rate (tactical)') or 1}x for Tactical CP.\n"
        + (f"Research grants {amount(s, '0000048D00000659', 'Reward')} Astral Echoes per spell tier." if research(s) else 'Research no longer grants Astral Echoes.'), 'Mystic')
    row('Astral Resonance (Mystic Summoning)', lambda s: says(s, '0000048D0000092C').replace('When a friendly spell is cast, ', 'On friendly spell cast: '), 'Mystic')
    row('Echo Infusion (Mystic Summoning)', lambda s: f"Astral Echoes can be used to rank up Magic Origin units.\nThe cost is {at(s, '0000048D0000094C', 'Conversion Rate')}x the amount of XP required for the rank.", 'Mystic', same='hide')
    row("Warrior's Soul (Oathsworn)", lambda s: re.sub(r'\[[\w-]+/\]\s*', '', says(s, '00000497000010FF')), 'Oathsworn')
    base = lambda s: any(i == '0000048B00000D45' for i in deep(s, '000004900000154B')); cap = lambda s: at(s, '0000048D0000142D', 'Token Cap')
    row('Affinity Incarnate (Architect)', lambda s: ('1 Baseline and ' if base(s) else '') + f'+1 per Monument, maximum {cap(s)}', 'Architect')
    row('Wonderstone (Architect)', lambda s: f"+{amount(s, '0000048D0000174D', 'Income Flat')} income per Magic Material in the Empire.", 'Architect')
    row('Monuments (Architect)', lambda s: f"Cost multiplied by {at(s, '0000048D0000163C', 'Rising Cost/Entries/1/Value')} per repeat construction.", 'Architect')
    return out

if __name__ == '__main__':
    import aow4diff, tooltips, empiretree
    cfg = aow4diff.load_config(); acp = empiretree.live_mod(cfg)
    games = {'V': Game(cfg, None), 'M': Game(cfg, acp)}
    for g in games.values(): g.cfg = cfg
    T = {s: alltexts.Texts(games[s], tooltips.load_texts(cfg['game'], os.path.dirname(acp) if s == 'M' else '')) for s in games}
    out = build(games, T)
    json.dump(out, open(HERE + '/cache/misc.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    for tab, l in out.items(): print(tab, sum(len(x) for _, x in l), 'rows')
