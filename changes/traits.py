"""The race traits and the Archon Prophecy's Visions as the game has them, for the Traits tab; game_extras.py writes cache/traits.json:
  {hidden: {trait: [[sentence, words of the effect it follows or null]]}    changes the game's texts don't tell, with the values of both sides
   same: [trait]                        the mod words it otherwise, its effect is the same
   unlocked: [trait]                    Is Enabled is off, a Pantheon item gives it (Fractured Eagle, Inferno Hound: players pick the latter)
   visions: {name: [vanilla, mod]}}     each reading of a Vision, in the changes sheet's words with the game's values"""
import json, re
import prophecies
from affinityattacks import fields, refs
from citytree import value
from unitextras import screen_text

bare = lambda s: re.sub(r'\s+', ' ', re.sub(r'<[^>]*>|\[[^\]]*\]|\{[^}]*\}', '', s or '')).strip()
# trait: the values, each (resource, path to the field), what to say of them ({0} vanilla, {1} the mod), and the words of the effect it follows
HIDDEN = {
    'Herbivore': ([('000004970000068A', 'Cooldown')], '(Now has a {1} Turn CD)', 'Consume Flora'),
    'Graceful Judge Mounts': ([('0000049700001440', 'Cooldown')], '(Now has a {1} Turn CD)', 'Touch of Grace'),
    'Ritual Cannibals': ([('0000041B00001C8C', 'Heal Caster Amount')], '(Now heals for {1} instead of {0})', 'Corpse Eating')}
# not a trait's effect, or told of elsewhere on the page
TOLD = re.compile('Name|Description|DevInfo|LockedID|^ID$|Icon|Lore|Bio|Tooltip|Point Cost|Display|Incompatible|Categor|Theme|Overlay|Personality|DataStoreTag|Enabled')
STOP = re.compile('TBaseUnitR|Ambition|TGameIcon|Tome|TUnitRequisite|TRaceTrait$|TMagicSpell|Culture|TCombatBehavior|TGCM|TRMG|Concept|TResourceStatic|TPlayerAttribute')

def leaves(n, p=''):
    if n[0] == 'o':
        for x in n[2]:
            if not TOLD.search(str(x[0])): yield from leaves(x[2], f'{p}/{x[0]}')
    elif n[0] == 'l':
        for i, x in enumerate(n[1]): yield from leaves(x, p if x[0] == 'r' else f'{p}/{i}')
    elif n[0] in 'ft':
        for x in n[1]: yield p, str(x)
    else: yield p, str(n[-1] if n[0] == 'r' else n[1])

base = lambda s: re.sub('[^a-z]', '', re.sub(r's?( Mounts?)?$', '', s.strip()).lower())
def differs(games, back, changed, r, name, depth=5):
    """Whether what a trait gives differs: its resource, those it links to, the data that link to a dynamic group of its, and those named after it
    (changed: {what a name begins with: resources}), as its scripts find some by a tag: Keepers of Knowledge's trigger"""
    V, M = games['V'], games['M']; seen, todo = {r}, [(r, 0)]
    todo += [(q, depth) for q in changed.get(base(name), []) if not STOP.search(M.cls(q) or '')]
    while todo:
        q, d = todo.pop(0)
        if q not in V.raw: return True
        if V.raw[q] != M.raw[q] and sorted(leaves(V.node(q))) != sorted(leaves(M.node(q))): return True
        if d < depth:
            for x in dict.fromkeys([i for _, i in prophecies_links(M.node(q))] + back.get(q, [])):
                if x in M.raw and x not in seen and not STOP.search(M.cls(x) or ''): seen.add(x); todo.append((x, d + 1))
    return False
def prophecies_links(n):
    if n[0] == 'r': yield n[1], n[2]
    for x in n[2] if n[0] == 'o' else n[1] if n[0] == 'l' else (): yield from prophecies_links(x[2] if n[0] == 'o' else x)

def exclusions(game, names):
    """{trait: the traits it can't go with}, by either one's list of traits or of categories"""
    F = {r: fields(game.node(r)) for r in names}
    ids = lambda f, k: {i for _, i in refs(f.get(k))}
    no, no_cat, cat = ({r: ids(f, k) for r, f in F.items()} for k in ('Incompatible Race Traits', 'Incompatible Categories', 'Category'))
    return {names[r]: {names[q] for q in F if q != r and (q in no[r] or r in no[q] or no_cat[r] & cat[q] or no_cat[q] & cat[r])} for r in F}

COUNT = {3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven'}
def join(l, last=' and '):
    """Names in a row; three or more that end alike: the five Hunters"""
    end = {n.split()[-1] for n in l}
    if len(l) in COUNT and len(end) == 1: return f"the {COUNT[len(l)]} {re.sub('s$', '', end.pop())}s"
    return ', '.join(l[:-1]) + last + l[-1] if len(l) > 1 else ''.join(l)

# a Vision's reading: its words are the changes sheet's (the maintainer's). {start} {reward} {mark}: the numbers of the game's lines, {n}: what the
# objectives count, {p[...]}: points of an event of the quest, {aid} and {rally}: the Military Aid's units and points, {types}: the Mark's unit types
DESTINY = 'Gain {start[0]} %s Affinity\nQuest: {n[0]} %s Points - %s, Have {n[1]} %s Affinity\n%s\nRally {aid}, Add {rally} Rally Points, %s'
destiny = lambda a, do, points, mark: DESTINY % (a, a, do, a, points, mark)
DIES = "Unit Dies - {p[T1 Unit is killed]} per Tier"
VISIONS = {
    'Vision of Destiny - Order': destiny('Order', 'Vassalize Cities, Destroy Infestations, Form a Defensive Pact/Alliance',
        'Vassalize City - {p[Vassalize City]}, Destroy Infestation - {p[Destroy Infestation]}, Defensive Pact - {p[Form Defensive Pact]}, Alliance - {p[Form Alliance]}',
        'All Units Gain {mark[0]} Status Resistance, All Units Gain Inspiring Killer'),
    'Vision of Destiny - Chaos': destiny('Chaos', 'Conquer Cities, Slay Heroes, Defeat an Empire',
        'Conquer City - {p[Conquer City]}, Slay Hero - {p[Slay Hero]}, Defeat an Empire - {p[Defeat Empire]}',
        'All Units Gain Life Steal, All Units Gain {mark[0]}% Critical Chance'),
    'Vision of Destiny - Astral': destiny('Astral', 'Clear Ancient Wonders, Unlock Tomes',
        'Unlock Tome - {p[Unlock Tome]}, Bronze Wonder - {p[Explore Bronze Wonder]}, Silver Wonder - {p[Explore Silver Wonder]}, Gold Wonder - {p[Explore Gold Wonder]}',
        'All Units Gain +{mark[0]}% XP, All Units Gain +{mark[1]} Resistance'),
    'Vision of Destiny - Materium': destiny('Materium', 'Construct SPIs, City Structures, Town Halls',
        'SPI - {p[Construct SPI]}, City Structure - {p[Construct City Structure]}, Tier 2 Town Hall - {p[Construct T2 Structure]}, Tier 3 - {p[Construct T3 Structure]}, Tier 4 - {p[Construct T4 Structure]}',
        'All Units deal {mark[0]}% more Retaliation Damage\nAll {types} units gain +{mark[1]} Retaliation Attack'),
    'Vision of Destiny - Nature': destiny('Nature', 'Gain Population', 'Gain Population - {p[Gain Population]}',
        '{reward[0]}% of Food converts to Mana\nOn Enemy Death: All Friendly Units Gain 1 Strengthened, On Friendly Death: All Friendly Units Gain 1 Grace'),
    'Vision of Destiny - Shadow': destiny('Shadow', 'Units Slain or Lost',
        'Friendly Unit Dies - {p[T1 Friendly Unit is killed]} per Tier, Enemy Unit Dies - {p[T1 Enemy Unit is killed]} per Tier',
        '\nOn Enemy Death: All Friendly Units are Healed by {mark[0]}, All Friendly Units Gain Slippery and Flanker for {mark[1]} Turn').replace(', \n', '\n'),
    'Vision of Ruin - Chaos': 'Gain {start[1]} Chaos Affinity. Gain +{start[0]} Draft in the Throne City.\n'
        'Quest: {n[0]} Fuel the War Points - Slay Units that belong to other Empires, Conquer Cities, Slay a Ruler.\nQuest: 1-{n[1]} Wars with Major Justification Declared.\n'
        'Slay a Unit - {p[T1 Unit Dies]} per Tier, Slay a Ruler - {p[Ruler slayed]}, Conquer City - {p[T1 City Conquered]} per Tier.\n'
        'All Rulers, unless Allied / in a Defensive Pact / Vassalized, declare War on each other and unvassalized Free Cities.\n'
        'All Free Cities that are not Vassalized declare War on each other.\nAll friendly Units Gain Power from Slaughter and +{reward[0]}% Experience.',
    'Vision of Ruin - Astral': 'Gain {start[1]} Astral Affinity. Gain +{start[0]} Mana per turn.\nQuest: {n[0]} World Casting Points and Combat Casting Points Spent (combined).\n'
        'Quest: 1 Gold Ancient Wonder bound. 1-2 Magic Material Sets Collected.\n'
        'All Rulers Gain an Extra Spell Cast, Your Spells cost {reward[0]}% less World Map / Combat Casting Points.',
    'Vision of Ruin - Shadow': 'Gain {start[1]} Shadow Affinity. Gain +{start[0]} Souls per turn.\nQuest: {n[0]} Death Points - Units Slain or Lost, Raze Cities, {n[1]} Heroes in the Crypt.\n'
        + DIES + ', City Razed - {p[T1 City Razed]} per Tier.\nAll non-Undead units receive {mark[0]}% less Healing, Gain +{reward[0]} Souls income.\n'
        "On Enemy Death: Summons a Decaying Zombie under the Prophet's control.",
    'Vision of Promise - Order': 'Gain {start[0]} Order Affinity. Gain a Paladin.\nQuest: Conquer a Free City (spawned for the quest).\n+{reward[0]} City Cap, Shrine of Fulfilled Promise (+{reward[1]}% City income)',
    'Vision of Promise - Materium': 'Gain {start[0]} Materium Affinity. Your Throne City gains {start[1]} City Stability per Magic Material you control.\n'
        'Quest: Throne City: Tier IV, 16 Population, Harmony level of City Stability.\nTitan Guardian, Shrine of Fulfilled Promise (+{reward[0]}% City income)',
    'Vision of Promise - Nature': 'Gain {start[0]} Nature Affinity. Gain a Glade Runner.\nQuest: Raise a City from Ruins (guarded by Balor/Horned God/Fire Dragon + T1-T4 units)\n'
        '+{reward[0]} City Cap, Shrine of Fulfilled Promise (+{reward[1]}% City income), +10 Population'}
PER_TIER = re.compile(r'T(\d)(?:/Hero)? (.+)')

class Typed:
    """alltexts.py's Texts for the Prophecy's texts alone, without its index of the whole game: the values their own resources type in or hold,
    a name for the rest"""
    def __init__(self, game, texts):
        self.values, self.held = {}, {}
        for r in game.raw:
            if not re.search('Vision of|Prophecy|Age of|Mark of', game.name(r) or ''): continue
            f = fields(game.node(r)); tag = value(f.get('DataStoreTag'))
            if tag: self.held.setdefault(tag, {}).update({re.sub(r'\W', '', k).lower(): x[1] for k, x in f.items() if x[0] == 'v'})
            for k in ('Screen Description', 'Description'):
                mid = prophecies.msgid(f.get(k))
                for x in (fields(f[k]).get('replacements') or ('l', []))[1] if mid else ():
                    x = fields(x)
                    if value(x.get('value')): self.values.setdefault(mid, {})[value(x['key'])] = value(x['value'])
    def fill(self, s, vals, mid='', context=()):
        def one(m):
            key = m.group(0); tag, _, k = key.strip('{}').partition('>')
            if key in vals or key in self.values.get(mid, {}): return str(vals.get(key) or self.values[mid][key])
            if k: return str(self.held.get(tag, {}).get(k.lower(), key))
            return re.sub(r'(GLOBAL|PROPERTIES|UNITS)\.|\.(Hyperlink|Name)|Concept', '', tag).replace('_', ' ')
        return re.sub(r'\{[^{}]+\}', one, s)

def visions(game, texts, tiers, before={}):
    """{name: (text, all the game's words and values behind it)}; before: that of the game without the mod, whose units keep their order"""
    fill = Typed(game, texts); made, prophecies.Texts = prophecies.Texts, lambda *_: fill
    try: read, warn = prophecies.build(game, texts)
    finally: prophecies.Texts = made
    for w in warn: print('  Visions:', w)
    words = lambda s: bare(re.sub(r'\[/?(?!hyperlink)\w+/?\]', ' ', s))
    line = lambda x: words(re.sub('<<\\w:(.*?)>>', r'\1', x.get('html') or fill.fill(texts[x['text']], {}, x['text'])))
    numbers = lambda l: [int(n) for s in l for n in re.findall(r'(?<![\w.])[+-]?(\d+)', s)]
    objectives = {game.name(r): r for r in game.of_class('TQuestScriptedPointsObjectiveSettings')}
    sets = {}
    for r in game.of_class('TBaseUnitR'):
        tag = value(fields(game.node(r)).get('DataStoreTag'))
        if tag: sets.setdefault(tag, r)
    for r in game.of_class('TUnitSet'):
        f = fields(game.node(r)); us = [i for _, i in refs(f.get('Units')) if i in game.raw]
        if value(f.get('SetName')) and us: sets[value(f.get('SetName'))] = us[0]
    aids = {}
    for r in game.of_class('TSideMilitaryAidBonusProperty'):
        f = fields(game.node(r)); mid = prophecies.msgid(f.get('Name'))
        if mid: aids[mid.rsplit('@', 1)[0]] = ([sets[value(s)] for s in f.get('UnitSetNameList', ('l', []))[1] if value(s) in sets], value(f.get('RecruitmentPoints')))
    retaliates = next(r for r in game.raw if game.name(r) == 'Vision of Destiny - Mark of Materium - Bonus Retaliations - Side Property: Unit')
    types = [t for t in ('Fighter', 'Shield', 'Polearm', 'Shock', 'Skirmisher', 'Ranged', 'BattleMage', 'Support', 'Scout', 'Mythic')
             for x in fields(game.node(retaliates))['Unit Tag Filter'][1] if x.startswith('Contains') and f".{t}'" in x]
    out = {}
    for name, say in VISIONS.items():
        d = read['vision_of_' + name.split(' of ')[1].lower().replace(' - ', '_')]
        points = {}
        for n, r in objectives.items():
            if not n.startswith(d['quest'] + ' Objective #01'): continue
            for e in fields(fields(game.node(r))['Script Events'])['field_1'][1]:
                e = fields(e); points[re.sub(r' \(\d+p\)$', '', value(e['Name']))] = int(value(e['Points'])) if 'Points' in e else 1
        for k, n in points.items():    # "per Tier" holds
            m = PER_TIER.match(k); one = m and points.get('T1 ' + m.group(2))
            if m and one and n != one * int(m.group(1)): print(f'  Visions: {name}: {k} gives {n} points, not {one} per Tier')
        mark = [line({'text': x['description']}) for x in d['granted']]
        units, rally = aids.get((d.get('military_aid') or [None])[0], ([], None))
        had = before[name][1]['units'] if name in before else units    # by tier, the mod's new ones first, last in its lists
        units = sorted(units, key=lambda r: (tiers.get(r, 9), had.index(r) + 1 if r in had else -units.index(r)))
        start, reward = [line(x) for x in d['start']], [line(x) for x in d['rewards']]
        have = dict(start=numbers(start), reward=numbers(reward), mark=numbers(mark), n=[x.get('count') for x in d['objectives']], rally=rally,
                    p={k: f"{n} point{'s' * (n != 1)}" for k, n in points.items()}, aid=', '.join(screen_text(game, texts, r) for r in units), types=', '.join(types[:-1]) + ', and ' + types[-1])
        try: text = say.format(**have)
        except (IndexError, KeyError) as e: print(f'  Visions: {name}: the game lacks {e!r} of the words', start, reward, mark, have); text = ''
        out[name] = text, {'start': start, 'objectives': [line(x) for x in d['objectives']], 'rewards': reward, 'mark': mark, 'units': units, **{k: have[k] for k in ('n', 'p', 'aid', 'rally')}}
    return out

def build(games, texts, dumps, tiers, told_of, warn=print):
    """games, texts, Traits.json and the tiers of the units of both sides; told_of: game_extras.py's"""
    V, M = games['V'], games['M']
    names = {s: {r: bare(screen_text(g, texts[s], r)) for r in g.of_class('TRaceTrait')} for s, g in games.items()}
    T = {s: {bare(t['name']): t for t in dumps[s] if t['type'] in ('form', 'society')} for s in 'VM'}
    of = {n: r for r, n in reversed(list(names['M'].items()))}
    hidden = {}
    for n, (vals, say, after) in HIDDEN.items():
        told = told_of(vals)
        if told: hidden.setdefault(n, []).append([say.format(*told), after])
        else: warn('  no longer different:', n)
    off = {s: {n for n, t in T[s].items() if not t['enabled']} for s in 'VM'}
    unlocked = {names['M'].get(i) for r in M.of_class('TPlayerEmpireItem') for _, i in refs(fields(M.node(r)).get('Race Trait'))} & off['M']
    can = lambda s, n: n in T[s] and (n not in off[s] or n in unlocked)
    # what it goes with
    ex = {s: exclusions(games[s], {r: n for r, n in names[s].items() if can(s, n)}) for s in 'VM'}
    culture = lambda g, r: sorted({c for x in fields(g.node(r)).get('Incompatible TagFilter', ('f', []))[1] for c in re.findall(r"Modularity\.Culture\.(\w+)", str(x))})
    order = list(T['M'])
    for n in order:
        if n not in T['V']: continue
        a, b = ex['V'].get(n, set()), ex['M'].get(n, set()); say = []
        now, no_more = ([x for x in order if x in l] for l in (b - a, a - b))
        if now: say.append(f'(Now incompatible with {join(now)})')
        if no_more: say.append(f'(No longer incompatible with {join(no_more)})')
        r = of[n]; a, b = culture(V, r), culture(M, r)
        if set(a) - set(b): say.append(f"(Now available to {join([c for c in a if c not in b], ' & ')})")
        if set(b) - set(a): say.append(f"(No longer available to {join([c for c in b if c not in a], ' & ')})")
        for s in say: hidden.setdefault(n, []).append([s, None])
    # the texts and the effects
    back = {}
    for r in M.of_class('TUnitDynamicPropertyGroupData'):
        for _, i in refs(fields(M.node(r)).get('Dynamic Group Link')): back.setdefault(i, []).append(r)
    said = lambda t: [bare(x['name']) for x in t.get('effect_descriptions') or []] + [json.dumps(x) for x in t.get('starting_bonuses') or []]
    changed = {}
    for r in M.raw:
        if r in V.raw and V.raw[r] != M.raw[r]: changed.setdefault(base((M.name(r) or '').split(' - ')[0]), []).append(r)
    same = []
    for n in order:
        if n not in T['V']: warn('  only the mod has the trait', n); continue
        text, effect = said(T['V'][n]) != said(T['M'][n]), differs(games, back, changed, of[n], n)
        if text and not effect: same.append(n)
        if effect and not text and can('M', n) and n not in HIDDEN and not n.startswith('Vision of'): warn('  a trait that differs in more than its text tells:', n)
    vis = {'V': visions(V, texts['V'], tiers['V'])}; vis['M'] = visions(M, texts['M'], tiers['M'], vis['V'])
    return {'hidden': hidden, 'same': same, 'unlocked': sorted(unlocked), 'visions': {n: [vis['V'][n][0], vis['M'][n][0]] for n in VISIONS}, 'visions_behind': {n: [vis['V'][n][1], vis['M'][n][1]] for n in VISIONS}}
