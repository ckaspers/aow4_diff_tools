"""The Evolved changes page: units, their abilities, tomes, race traits, the Empire Tree, rulers and heroes, governors and ambitions, city structures, Special Province Improvements, siege projects and shops with the mod next to the game without it, laid out as the maintainer's changes
sheet (its columns, order, colours and notations), every value from the game.

  python -X utf8 build.py --vanilla "<folder of a DUMPALL without the mod>"    (update.py runs it)

Reads the two DUMPALLs (the site's Data/EN has the mod), the site's Data/GEN, cache/ (game_extras.py's, after a game update or a change of the
mod) and the site's Server/changes_order.json (the sheet's sections, row order, tome colours and line breaks; a row it lacks finds its own place).
Writes the site's HTML/Changes.html from template.html, and cache/built.json, the rows as data: compare it before and after an update."""
import argparse, collections, difflib, html, itertools, json, os, re, sys
from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import aow4diff
SITE = aow4diff.load_config()['site'].replace('\\', '/')
ap = argparse.ArgumentParser()
ap.add_argument('--vanilla', required=True)
args = ap.parse_args()
J = lambda p: json.load(open(p, encoding='utf-8-sig'))
FILES = ('Units', 'Abilities', 'Spells', 'Tomes', 'StructureUpgrades', 'SiegeProjects', 'Traits', 'EmpireProgression')
V = {f: J(f'{args.vanilla}/{f}.json') for f in FILES}
M = {f: J(f'{SITE}/Data/EN/{f}.json') for f in FILES}
EXTRAS = J(SITE + '/Data/GEN/UnitExtras.json')
TOME_UNITS = J(SITE + '/Data/GEN/TomeUnits.json')
FIGS = J(HERE + '/cache/figures.json')
HIDDEN, RADIUS = J(HERE + '/cache/hidden.json'), J(HERE + '/cache/radius.json')
for s in M['Spells']:    # a radius the dump left out
    if str(s['resid']) in RADIUS: s['description'] = re.sub(r'(?<= )-hex', f"{RADIUS[str(s['resid'])]}-hex", s['description'])
SKILLS, UNIT_UPKEEP = J(HERE + '/cache/skills.json'), J(HERE + '/cache/upkeep.json')
ORDER = J(SITE + '/Server/changes_order.json')    # the maintainer's old sheet: its sections, row order, tome colours and line breaks
AFF = {'V': J(HERE + '/cache/affinity.json'), 'M': J(SITE + '/Data/GEN/AffinityAttacks.json')}

# ------------------------------------------------------------------ texts
WORDS = {'turn': 'Turns', 'mana': 'Mana', 'gold': 'Gold', 'food': 'Food', 'knowledge': 'Knowledge', 'influence': 'Imperium',
         'souls': 'Souls', 'hp': 'Hit Points', 'temphp': 'Temporary Hit Points', 'happiness': 'City Stability',
         'unitprod': 'Draft', 'structureprod': 'Production', 'production': 'Production', 'defense': 'Defense',
         'resistance': 'Resistance', 'statuseffectresistance': 'Status Resistance', 'sitegold': 'Gold', 'range': 'Range',
         'damagephysical': 'Physical', 'damagefire': 'Fire', 'damagefrost': 'Frost', 'damagespirit': 'Spirit',
         'damageblight': 'Blight', 'damagelightning': 'Lightning', 'xp': 'Experience', 'population': 'Population',
         'warspoils': 'War Spoils', 'favors': 'Favors', 'thralls': 'Thralls', 'wonderstone': 'Wonderstone', 'bindingessence': 'Binding Essence'}
FIRST = {'turn': 'turn', 'happiness': ('morale', 'city', 'stability'), 'temphp': 'temp', 'structureprod': 'prod', 'xp': 'exp',
         'influence': 'imperium', 'hp': ('hit', 'hp', 'health')}

def clean(s):
    """A text of the dump as plain lines, a bullet's starting with "• ". An icon whose word doesn't follow gets it."""
    s = (s or '').replace('\\"', '"').replace('\\n', '\n')
    def icon(m):
        tag = m.group(1).lower()
        word = WORDS.get(tag)
        if not word: return ''
        after = re.sub(r'<[^>]+>', '', s[m.end():m.end() + 160]).strip().lower()[:32]
        keys = FIRST.get(tag, word.lower()[:4]); keys = keys if isinstance(keys, tuple) else (keys,)
        return '' if any(k in after for k in keys) else ' ' + word
    s = re.sub(r'<(\w+)></\1>', lambda m: m.group(0) if m.group(1) == 'br' else icon(m), s)
    s = re.sub(r'<br></br>|</?bulletlist>', '\n', s)
    s = re.sub(r'<bullet>', '\n• ', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r' ([.,:;%])', r'\1', s); s = re.sub(r'(?<=\d%)(?=[A-Z])', ' ', s)
    return '\n'.join(l.strip() for l in s.split('\n') if l.strip(' •')).strip()

def word_diff(a, b, word=r'[^\s]+|[ ]+'):
    """Two texts as runs [changed 0/1, text], word by word"""
    if a == b: return [[0, a]] if a else [], [[0, b]] if b else []
    def words(t):    # the names of a list ("For: Ranged Unit, ...") count whole
        out = []
        for i, line in enumerate(t.split('\n')):
            if i: out.append('\n')
            m = re.match(r'(For): ', line)
            out += [m.group(0)] + re.split('(, )', line[m.end():]) if m else re.findall(word, line)
        return out
    A, B = words(a), words(b)
    left, right = [], []
    def add(out, flag, words):
        t = ''.join(words)
        if not t: return
        if flag and not t.strip(' ,.:;'): flag = 0
        if out and out[-1][0] == flag: out[-1][1] += t
        else: out.append([flag, t])
    ops, many = [list(x) for x in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes()], lambda x: sum(w.strip() != '' for w in A[x[1]:x[2]]) > 3
    for x, y, z in zip(ops, ops[1:], ops[2:]):    # one word two whole phrases happen to share: White Wolf with ... Animal Guardian and ..., Primordial Animal unit
        if y[0] == 'equal' and len(''.join(A[y[1]:y[2]]).split()) == 1 and x[0] == z[0] == 'replace' and many(x) and many(z): y[0] = 'replace'
    for op, i, j, k, l in ops:
        add(left, int(op != 'equal'), A[i:j]); add(right, int(op != 'equal'), B[k:l])
    def join(out):    # "2" and "Turns" both new: one mark, not two with a bare space between
        r = []
        for f, t in out:
            if len(r) > 1 and f and r[-1][1] in (' ', ', ') and r[-2][0]: gap = r.pop()[1]; r[-1][1] += gap + t
            elif r and r[-1][0] == f: r[-1][1] += t
            else: r.append([f, t])
        out = []    # a list's comma stays outside the mark
        for f, t in r:
            if f and t.startswith(', '): out += [[0, ', '], [1, t[2:]]]
            elif f and t.endswith(', '): out += [[1, t[:-2]], [0, ', ']]
            else: out.append([f, t])
        return out
    return join(left), join(right)

# ------------------------------------------------------------------ abilities
TYPES = ('physical', 'fire', 'frost', 'spirit', 'blight', 'lightning')
def damage(s):
    return [[int(n), t.lower()] for n, t in re.findall(r'(\d+)\s*<damage(\w+)>', s or '')]
ACTION = {'singleuseaction': 'Single action', 'repeatingaction': 'Repeating action', 'fullaction': 'Full action',
          'freeaction': 'Free action', 'leaveoneaction': 'Leaves one action', 'fullactioncontinue': 'Full action, continues'}
ABIL = {s: {a['slug']: a for a in d['Abilities']} for s, d in (('V', V), ('M', M))}

def ability(side, slug):
    """An ability as [name, damage, {label: text}]: all the dump tells of it"""
    a = ABIL[side].get(slug)
    if not a: return None
    dmg = AFF[side][slug]['damage'] if slug in AFF[side] else a.get('damage')
    notes = [clean(n['note']) for n in a.get('notes') or []]
    f = collections.OrderedDict()
    m = re.search(r'<(\w+)>', a.get('actionPoints') or '')
    if m: f['Action'] = ACTION.get(m.group(1), m.group(1))
    if damage(dmg): f['Damage'] = ' + '.join(f'{n} {t.capitalize()}' for n, t in damage(dmg))
    if a.get('range') and damage(dmg) or str(a.get('range') or '0') not in ('0', '1'): f['Range'] = str(a.get('range'))
    if a.get('accuracy'): f['Accuracy'] = a['accuracy']
    cd = [n for n in notes if re.match('Cooldown|Can only be used once|Starts on cooldown', n)]
    if cd: f['Cooldown'] = '\n'.join(re.sub(r'^Cooldown: ', '', n) for n in cd)
    f['Effect'] = '\n'.join(x for x in [clean(a.get('description'))] + [
        clean(m.get('name')) + (f" ×{m['count']}" if m.get('count', 1) > 1 else '') + ': ' + clean(m.get('description'))
        for m in sorted(a.get('modifiers') or [], key=lambda m: m.get('name') or '')] if x)
    rest = [n for n in notes if n not in cd]
    if rest: f['Notes'] = '\n'.join(sorted(rest))
    req = sorted(clean(r['requisite']) for r in a.get('requisites') or [])
    if req: f['Tags'] = ', '.join(req)
    if not f['Effect']: del f['Effect']
    any_type = re.search(r'Deal (\d+) damage of a random channel', clean(a.get('description')) or '')    # Cosmos Bolts: no damage field
    return [clean(a['name']), damage(dmg) or ([[int(any_type.group(1)), 'any']] if any_type else []), f]

# A text can stay the same while a thing it names changes: the ammunition an ability loads, the status a spell leaves. Such a
# thing counts when nothing of another name speaks of it too (a status many abilities inflict is changed once for all of them).
norm = lambda s: re.sub(r"[^a-z0-9' ]+", ' ', (s or '').lower().replace('’', "'")).strip()
squash = lambda s: ' ' + re.sub(r'\s+', ' ', norm(s)) + ' '
HELD = {norm(ABIL['M'][x['slug']]['name']) for u in M['Units'] for f in ('abilities', 'primary_passives', 'secondary_passives')
        for x in u.get(f) or [] if x['slug'] in ABIL['M']}    # what units have themselves is marked on those units
CHANGED = {}    # name: (name, before, after) of an ability, passive or status effect
for slug, a in ABIL['M'].items():
    if slug in ABIL['V']:
        x, y = ability('V', slug), ability('M', slug)
        # only a status or the like, whose slug is an id: the hero skill Weaver isn't what Spider Rebirth's "Weaver Spider" names
        if x[2] != y[2] and len(norm(y[0])) > 5 and norm(a['name']) not in HELD and re.fullmatch('[0-9a-f]{16}', slug): CHANGED.setdefault(squash(y[0]).strip(), []).append((y[0], x[2], y[2], slug))
NAMING = collections.defaultdict(set)
for a in ABIL['M'].values():
    t = squash(clean(a.get('description')) + ' ' + ' '.join(clean(m.get('description')) for m in a.get('modifiers') or []))
    for k in CHANGED:
        if f' {k} ' in t and squash(a['name']).strip() != k: NAMING[k].add(squash(a['name']).strip())

def beneath(name, text, itself):
    """The changed things a text names, or (itself) that carry its own name: [(name, before, after)]"""
    own, t, out = squash(name).strip(), squash(text), []
    for k, l in CHANGED.items():
        if k == own and itself or k != own and f' {k} ' in t and not (NAMING[k] - {own}):
            seen = set()
            for n, x, y, _ in l:
                key = json.dumps([x, y])
                if key not in seen: seen.add(key); out.append((n, x, y)); break
    return out

# ------------------------------------------------------------------ units
def protections(u):
    out = {}
    for r in u.get('resistances') or []:
        m = re.match(r'(\w+?)_(resistance|weakness)_(\d+)$', r['slug'], re.I)
        if m: out[{'Shock': 'Lightning'}.get(m.group(1).capitalize(), m.group(1).capitalize())] = (1 if m.group(2).lower() == 'resistance' else -1) * int(m.group(3))
    return out

def type_protections(side, u):
    """What its creature types give of those (Celestial, Ethereal...): their own changes are the Misc tab's (the maintainer, 2026-12-25)"""
    out = collections.Counter()
    for q in {p['slug'] for f in ('primary_passives', 'secondary_passives') for p in u.get(f) or []}:
        d = (ABIL[side].get(q) or {}).get('description') or ''
        if re.match(r'(An? )?[\w ]+ unit with:', d):
            for n, t in re.findall(r'([+-]\d+) <defense(\w+)>', d): out[t.capitalize()] += int(n)
    return out

def cost(s):
    c = {t.lower(): int(n) for n, t in re.findall(r'(\d+)\s*<(\w+)>', s or '')}
    draft = c.pop('unitprod', 0)
    return draft, [[n, WORDS.get(t, t.capitalize())] for t, n in c.items()]

SKIP = {'Defense Mode'}
CLASSES = {c['name'] for c in J(SITE + '/Data/GEN/SpellBook.json')['unit_classes']}
SECTIONS = ('abilities', 'primary_passives', 'secondary_passives')
def section(u):
    """{ability: 0 active, 1 and 2 passive}"""
    out = {}
    for i, f in enumerate(SECTIONS):
        for a in u.get(f) or []: out.setdefault(a['slug'], i)
    return out
def lists(side, u):
    out = collections.OrderedDict()
    for f in SECTIONS:
        for a in u.get(f) or []:
            x = ability(side, a['slug'])
            if x and x[0] and x[0] not in SKIP: out[a['slug']] = x
    return out

def main_attack(u, side):
    best = None
    for a in u.get('abilities') or []:
        x = ability(side, a['slug'])
        if not x or not x[1]: continue
        if 'Base' in x[2].get('Tags', '').split(', '): return x
        best = best or x
    return best

def champion(side, u):
    for r in u.get('medal_rewards_5') or []:
        a = ABIL[side].get(r['slug'])
        if a and 'Hit Points' not in clean(a['name']) and not a['name'].startswith('+'):
            return re.sub(r'^Champion( Medal:)? ', '', clean(a['name'])).replace('Retaliation Damage', 'Retaliation DMG'), ability(side, r['slug'])
    return None

PAIRS = []    # (vanilla unit, unit, [(ability, ability)]), None where a side lacks it: for the Unit Abilities tab
def unit(v, u):
    """One unit's row: the stats of both sides and its abilities as [mark, name, detail id]"""
    def stats(side, x):
        a = main_attack(x, side); d, o = cost(x.get('cost'))
        return [a[1] if a else [], int(a[2].get('Range', 1)) if a and str(a[2].get('Range', 1)).isdigit() else 0, x['armor'],
                x['resistance'], x['hp'], x['status_resistance'], x['combat_speed'], d, o]
    s = [stats('V', v), stats('M', u)]
    old, new = lists('V', v), lists('M', u)
    for x, l in zip(s, (old, new)): x[2] -= 3 * any(n == 'Shield Defense' for n, _, _ in l.values())    # the sheet's DEF is without it
    mains = [a[0] for a in (main_attack(v, 'V'), main_attack(u, 'M')) if a]
    shown = lambda name, f: {k: x for k, x in f.items() if not (name in mains and k in ('Damage', 'Range'))}
    marks, now = [], {k: k for k in old if k in new}
    gone = [k for k in old if k not in new]
    PAIRS.append((v, u, pairs := []))
    for k, (name, _, f) in new.items():
        o = old.get(k)
        if o is None:    # another entry of the same name: the ability is edited, not new
            twin = next((g for g in gone if old[g][0] == name), None)
            if twin: o = old[twin]; gone.remove(twin); now[twin] = k
        pairs.append((next((a for a, b in now.items() if b == k), None), k))
        if o is None: marks.append(['+', name])
        elif o[0] != name or shown(name, o[2]) != shown(name, f): marks.append(['~', name if o[0] == name else f'{o[0]} > {name}'])
        else:
            marks.append(['~' if beneath(name, f.get('Effect', ''), False) else '', name])
    pairs += [(k, None) for k in gone]
    # actives before passives, a removed one where it was, as in the sheet (the maintainer, 2026-12-25): an active after the one before it, a passive
    # (the game sorts them by name) before the one after it
    was, sec, seq, mark = section(v), section(u), list(new), dict(zip(new, marks))
    for k in gone:
        mark[k] = ['-', old[k][0]]; sec[k] = was[k]
        l = [o for o in old if was[o] == was[k]]; i = l.index(k)
        by_ = [now[o] for o in (reversed(l[:i]) if not was[k] else l[i + 1:]) if o in now]
        seq.insert((seq.index(by_[0]) + (not was[k])) if by_ else len(seq) if was[k] else 0, k); now[k] = k
    seq.sort(key=sec.get); marks = [mark[k] for k in seq]; sec = {mark[k][1]: sec[k] for k in reversed(seq)}
    pv, pm = protections(v), protections(u); tv, tm = type_protections('V', v), type_protections('M', u)
    for t in dict.fromkeys(list(pv) + list(pm)):
        a, b = pv.get(t, 0), pm.get(t, 0)
        w = lambda n: f'{t} {"Protection" if n > 0 else "Weakness"} {abs(n)}'
        if a - tv[t] == b - tm[t]: marks.append(['', w(b or a)])    # the unit's own part is the same
        elif not b: marks.append(['-', w(a)])
        elif not a: marks.append(['+', w(b)])
        else: marks.append(['~', f'{w(a)} > {abs(b)}' if a * b > 0 else f'{w(a)} > {w(b)}'])
    fig = [FIGS[k].get(str(u['resid'])) for k in 'VM']
    if None not in fig and fig[0] != fig[1]: marks.append(['~', f'({fig[0]} > {fig[1]} models)'])
    if v['tier'] != u['tier']: marks.append(['~', f"(Tier {v['tier']} > {u['tier']})"])
    if v.get('evolve_target') != u.get('evolve_target'):
        name = next((x['name'] for x in M['Units'] if x['id'] == u.get('evolve_target')), None)
        marks.append(['+', f'Evolves into {name}'] if name else ['-', 'Evolves'])
    cv, cm = champion('V', v), champion('M', u)
    champ = None
    if cm:
        if cv and cv[0] != cm[0]: champ = ['~', f'{cv[0]} > {cm[0]}']
        elif cv and cv[1][2] != cm[1][2]: champ = ['~', cm[0]]
        else: champ = ['', cm[0]]
    marks = [m for m in marks if m[0] or m[1] != 'Land Movement']
    classes = [m[:2] for m in marks if m[1] in CLASSES]; marks = [m for m in marks if m[1] not in CLASSES]
    return {'id': u['id'], 'k': classes, 'n': clean(u['name']), 'nv': clean(v['name']), 't': [v['tier'], u['tier']], 's': s, 'a': marks, 'c': champ, 'sec': sec}

CULTURES = ['Feudal', 'High', 'Barbarian', 'Industrious', 'Dark', 'Mystic', 'Reaver', 'Primal', 'Oathsworn', 'Architect', 'Nomad', 'Mercantile']
AFFINITY = {'nature': 'Nature', 'chaos': 'Chaos', 'arcana': 'Astral', 'matter': 'Materium', 'order': 'Order', 'shadow': 'Shadow'}
tomes = {t['id']: t for t in M['Tomes']}
def affinities(t): return [AFFINITY[a.lower()] for a in re.findall(r'<empire(\w+)>', t.get('affinities') or '')]
tome_of = {}
for t, ids in TOME_UNITS['tomes'].items():
    for i in ids:
        if i not in tome_of or (tomes[t].get('tier') or 9) < (tomes[tome_of[i]].get('tier') or 9): tome_of[i] = t

def place(u):
    """(group, the tome that gives it, that tome's affinities), from the unit's own groups in the game and the tomes' units"""
    groups = EXTRAS.get(str(u['resid']), {}).get('groups', [])
    for c in CULTURES:
        if any(g.split('.')[0].rstrip('s').startswith(c) and g.split('.')[0].endswith('BaseUnit') or g.split('.')[0] == f'{c}sBaseUnit' for g in groups): return c, None, []
    if 'CultureUnitNonRacial' in groups: return 'Mystic', None, []
    t = tome_of.get(u['id'])
    if t:
        a = affinities(tomes[t])
        if len(a) == 1: return a[0], tomes[t]['name'], a
        if a: return 'Dual tomes', tomes[t]['name'], a
        return 'Neutral', tomes[t]['name'], []
    return 'Neutral', None, []

# one resource is in the dump once per sub-culture: they become one row, an ability only some have named with whose it is
versions = lambda d: collections.OrderedDict((( u['resid'], u.get('sub_culture_name') or ''), u) for u in d['Units'])
vv, mv = versions(V), versions(M)
rows = collections.OrderedDict()
for key, u in mv.items():
    if key not in vv or not clean(u['name']) or EXTRAS.get(str(u['resid']), {}).get('unused') or re.search(r' Unit$', u['name']): continue
    rows.setdefault(u['resid'], []).append((key[1], unit(vv[key], u), u))

def merge(l):
    base = l[0][1]
    if len(l) == 1: return base
    subs = [s for s, _, _ in l]
    for i in (0, 1):    # an attack of the same damage in each one's own type: X, as in the sheet (12 Spirit, 6 Fire + 6 Spirit: 6X + 6S)
        dmg = [r['s'][i][0] for _, r, _ in l]
        most = [d for d in dmg if len(d) == max(map(len, dmg))]
        if len({sum(n for n, _ in d) for d in dmg}) == 1 and len({tuple(n for n, _ in d) for d in most}) == 1:
            base['s'][i][0] = [[c[0][0], c[0][1] if len({t for _, t in c}) == 1 else 'any'] for c in zip(*most)]
    marks, seen = [], {}
    for s, r, _ in l:
        for m in r['a']:
            k = (m[0], m[1])
            if k in seen: seen[k][1].append(s)
            else: seen[k] = (list(m), [s]); marks.append(seen[k])
    base['a'] = []
    for m, who in marks:
        who = list(dict.fromkeys(who))
        if len(who) < len(subs): m = m[:2] + [', '.join(re.sub('^Architects of ', '', w) for w in who)]
        base['a'].append(m)
    base['sec'] = {n: i for _, r, _ in reversed(l) for n, i in r['sec'].items()}
    base['a'].sort(key=lambda m: base['sec'].get(m[1], 3))
    return base

# the passive each sub-culture's units share: only on the units that have it in every version, the tier III ones unique to a sub-culture among
# them; its changes are the Misc tab's (the maintainer, 2026-12-25, of Oathsworn; the sheet has the other three cultures so too)
SHARED = {'Oathsworn': ('Nobility', 'Harmonize', "Warrior's Soul"), 'Dark': ('Aura of Tyranny', 'Power from Death'),
          'Mystic': ('Attunement: Star Blades', 'Astral Connection'), 'Nomad': ('Scavenger', 'Empowering Momentum')}
def with_x(marks, group):
    """One entry with "X" for an ability each sub-culture has its own of, as in the sheet: listing all seven makes the row very tall (the
    maintainer, 2026-12-25)"""
    out = []
    for m in marks:
        n = m[1]
        if len(m) > 2 and n in SHARED.get(group, ()): continue
        if group == 'Primal' and len(m) > 2: n = re.sub(r'^\w+ (Blast|Walk)$', r'"X" \1', re.sub(r'^Summon Primal \w+$', 'Summon Primal "X"', n))
        elif group == 'Oathsworn' and len(m) > 2: n = re.sub(r'^\w+ Seal$', '"X" Seal', n)
        elif group in ('Nomad', 'Mystic') and len(m) > 2: n = re.sub(r'^\w+ (Bolts|Blast)$', r'"X" \1', n)
        elif group == 'Architect': n = re.sub(r'^Conjure \w+ Tesseract$', 'Conjure "X" Tesseract', n)
        if n == m[1]: out.append(m); continue
        o = next((o for o in out if o[1] == n), None)
        if o is None: out.append([m[0], n])
        elif m[0]: o[0] = m[0]
    return out

def changed(r):
    c = r['s'][0] != r['s'][1], r['t'][0] != r['t'][1] or any(m[0] for m in r['a'] + r['k']) or bool(r['c'] and r['c'][0]) or r['s'][0][:7] != r['s'][1][:7]
    return 2 if c[1] else 1 if c[0] else 0    # 2: more than the cost, 1: only the cost

groups = {g: [] for g in CULTURES + list(AFFINITY.values()) + ['Dual tomes', 'Neutral']}
for l in rows.values():
    r = merge(l); g, tome, aff = place(l[0][2]); r['a'] = with_x(r['a'], g); r['dlc'] = l[0][2].get('DLC')
    if tome: r['o'] = re.sub(r'^Tome of (the )?', '', tome); r['f'] = aff
    r['x'] = changed(r); r['sub'] = l[0][0] if len(l) == 1 else ''; groups[g].append(r)
for g, l in groups.items():
    l.sort(key=lambda r: (r['t'][1], r['n']))
    out = []
    for r in l:    # one unit in two resources (Feudal's Archer, with and without its Aspirant): one row when its stats are the same
        o = next((o for o in out if all(o.get(k) == r.get(k) for k in ('n', 't', 's', 'k'))), None)
        if o is None: out.append(r); continue
        has = lambda q: {tuple(m[:2]) for m in q['a']}
        both = has(o) & has(r)
        o['a'] = [m if tuple(m[:2]) in both else m[:2] + [q['sub'] or 'one version'] for q in (o, r) for m in q['a'] if q is o or tuple(m[:2]) not in both]
        o['x'] = max(o['x'], r['x']); o['sec'] = {**r['sec'], **o['sec']}; o['a'].sort(key=lambda m: o['sec'].get(m[1], 3))
    for r in out: r.pop('sub', None)
    groups[g] = out

# ------------------------------------------------------------------ tomes
by = lambda l, k: {x[k]: x for x in l}
SV, SM = by(V['Spells'], 'id'), by(M['Spells'], 'id')
SVr = by(V['Spells'], 'resid')
PV, PM, GV, GM = by(V['StructureUpgrades'], 'id'), by(M['StructureUpgrades'], 'id'), by(V['SiegeProjects'], 'id'), by(M['SiegeProjects'], 'id')
UV, UM = by(V['Units'], 'id'), by(M['Units'], 'id')
def costs(x):
    return [[n, WORDS.get(t, t.capitalize())] for n, t in ((int(n), t.lower()) for n, t in re.findall(r'(\d+)\s*<(\w+)>', x or ''))]
unit_names = {}
for d in (V, M):
    for u in d['Units']: unit_names[u['id']] = clean(u['name'])
def compact(t):
    """A text as the sheet writes it: a list's lines run on after the line above them"""
    out = []
    for l in t.split('\n'):
        if not l.startswith('• '): out.append(l); continue
        l = l[2:].strip(); l += '' if l[-1:] in '.:!?' else '.'
        if out: out[-1] += ('' if out[-1][-1:] in '.:!?,' else ':') + ' ' + l
        else: out.append(l)
    return '\n'.join(out)
def spell_extra(s):
    q = sorted(clean(r['requisite']) for r in s.get('enchantment_requisites') or [])
    return [('For: ' + ', '.join(q)) if q else '']
def can_summon(d, s):
    """What a spell can summon: {unit: tier}. The page never lists it: the game doesn't show it and the site's database covers it (the maintainer, 2026-12-25)"""
    return {unit_names.get(x['slug'], x['slug']): d[x['slug']]['tier'] for x in s.get('summoned_units') or [] if x['slug'] in d}
def summon_note(a, b):
    """A changed pool that the spell's text doesn't tell, in the sheet's words"""
    names = lambda l: ' and '.join(filter(None, [', '.join(l[:-1]), l[-1]]))
    tiers = lambda x: sorted(set(x.values()))
    new, gone, out = sorted(set(b) - set(a)), sorted(set(a) - set(b)), []
    if tiers(a) != tiers(b): out.append(f"now only summons {names([f'T{t}' for t in tiers(b)])} units")
    elif gone: out.append(f'{names(gone)} removed from the pool')
    if new: out.append(f'{names(new)} added to the pool')
    return 'Same effect, ' + '. '.join(out) + '.'
def struct_text(p):
    d, q = clean(p.get('description')), re.sub(':$', '', clean(p.get('prediction_description')), flags=re.M)    # the second repeats the first's numbers
    return d or q, q if d else ''
kind = lambda s: re.sub(r'\s+', ' ', clean(s)).strip()

def entry(side, s):
    """A tome's skill as {id, name, type, cost, points, upkeep, text}"""
    S, P, G = (SV, PV, GV) if side == 'V' else (SM, PM, GM)
    if not any(s.get(k) for k in ('spell_slug', 'upgrade_slug', 'siege_project_slug', 'unit_slug')):    # some give the name alone
        n = clean(s.get('name'))
        siege = 'Siege Project' in (s.get('type') or '')    # Ritual of Calamity: an old spell nothing gives has the project's name
        s = {**s, **{k: next((i for i, x in d.items() if clean(x['name']) == n), None) for k, d in (('spell_slug', {} if siege else S), ('siege_project_slug', G))}}
    if s.get('spell_slug') in S:
        x = S[s['spell_slug']]
        return dict(id=('s', x['resid']), n=clean(x['name']), k=kind(x.get('spellType')) or kind(s.get('type')), c=costs(x.get('casting_cost')),
                    p=x.get('operation_point_cost') or 0, w='strategic' if not x.get('tactical') else 'tactical', u=costs(x.get('upkeep')),
                    d=re.sub(r'(dominant Affinity): .+\n', r'\1. ', clean(x.get('description'))),    # the dump's example unit goes
                    e=spell_extra(x), o=can_summon(UV if side == 'V' else UM, x), r=str(x['resid']))
    if s.get('upgrade_slug') in P:
        x = P[s['upgrade_slug']]
        return dict(id=('p', x['resid']), n=clean(x['name']), k=kind(s.get('type')) or 'Special Province Improvement', c=costs(x.get('cost')), p=0, u=[], d=struct_text(x)[0], q=struct_text(x)[1])
    if s.get('siege_project_slug') in G:
        x = G[s['siege_project_slug']]
        return dict(id=('g', x['resid']), n=clean(x['name']), k='Siege Project', c=costs(x.get('cost')), p=0, u=[],
                    d=clean(x.get('description')) + (f"\nFortification Damage: {x['siege_health_damage']}" if x.get('siege_health_damage') else ''))
    if s.get('unit_slug'):
        return dict(id=('u', s['unit_slug']), n=clean(s.get('name')) or unit_names.get(s['unit_slug'], ''), k='Unit', c=[], p=0, u=[],
                    d=re.sub(r'\s*Draftable in cities\.$', '', clean(s.get('description'))), unit=1)    # only Crystal Pact's say so (the maintainer: not needed)
    return dict(id=('x', clean(s.get('name'))), n=clean(s.get('name')), k=kind(s.get('type')) or 'Tome Passive', c=[], p=0, u=[], d=clean(s.get('description')))

def contents(side, t):
    out = collections.OrderedDict()
    for f in ('skills', 'initial_upgrades', 'passives'):
        for s in t.get(f) or []:
            e = entry(side, s)
            if e['n']: out[e['id']] = e
            e['f'] = SKILLS[side].get(str(t.get('resid')), {}).get((s.get('name') or '').strip(), [0, 0])
    return out

Vt = by(V['Tomes'], 'resid')
where = {'V': {}, 'M': {}}
for side, d in (('V', V), ('M', M)):
    for t in d['Tomes']:
        for k in contents(side, t): where[side].setdefault(k, []).append(t.get('name'))

# ------------------------------------------------------------------ cells
# a cell is (text or runs [[mark, text]], class): u raised, d lowered, e edited; a run's mark is a added, r removed, e edited
LETTER = {'physical': 'P', 'fire': 'F', 'frost': 'FR', 'spirit': 'S', 'blight': 'B', 'lightning': 'SH', 'any': 'X'}
def level(a, b):
    """Raised, lowered or edited: two lists of numbers"""
    if a == b: return ''
    n = max(len(a), len(b)); a, b = a + [0] * (n - len(a)), b + [0] * (n - len(b))
    return 'u' if all(y >= x for x, y in zip(a, b)) else 'd' if all(y <= x for x, y in zip(a, b)) else 'e'
def dmg_text(d): return '+'.join(f'{n}{LETTER[t]}' for n, t in d) or '0'
def damage_level(a, b):
    if a == b: return ''
    x, y = sum(n for n, _ in a), sum(n for n, _ in b)
    return 'u' if y > x else 'd' if y < x else 'e'
amounts = lambda c: '/'.join(str(n) for n, _ in c) or '-'

NOISE = re.compile(r"Magic Origin|Large Target|.* (Protection|Weakness) \d+|Animal|Floating|Defense Mode.*|Cavalry|Flying|Evolve|"
                   r"(Lava|Desolate|Sand|Grassland) Walk|Ethereal|Construct|Elemental|Undead|Amphibious|Dragon|Plant|Spider|Fey|Tiny|Tower|"
                   r"(Lesser |Greater )?(Fiend|Demon|Celestial|Giant)( Unit)?|.*'s Boon|Status Effect Immunity.*|Cannot be Displaced|Land Movement|.* Unit|Mounted|Racial Unit|"
                   r"Optional Cavalry|Water Movement")
# a unit's types, also those of a later DLC: only written where a unit gained or lost one (the maintainer, 2026-12-25, on Accursed Fiend)
KINDS = {ABIL[side][p['slug']]['name'] for side, d in (('V', V), ('M', M)) for u in d['Units'] for p in u.get('secondary_passives') or []
         if p['slug'] in ABIL[side] and re.match(r'(An? )?[\w ]+ unit(\.| with\b|, which:)', re.sub('<[^>]+>', '', ABIL[side][p['slug']].get('description') or ''), re.I)}
TYPE = re.compile('Celestial|.*(Fiend|Demon)|Elemental|Undead|Dragon|Plant|Construct|Giant|Fey|Animal')
MARK = {'+': 'a', '-': 'r', '~': 'e', '': ''}
def unit_cells(r):
    a, b = r['s']
    if not r.get('hire'): a, b = a[:7] + [0, []], b[:7] + [0, []]    # nobody recruits it: its costs say nothing
    side = lambda s: [dmg_text(s[0]), s[1] or '-'] + s[2:7] + [s[7] or '-', amounts(s[8])]
    A, B = side(a), side(b)
    marks = [''] * 9
    marks[0] = damage_level(a[0], b[0])
    for i in range(1, 8): marks[i] = level([a[i]], [b[i]])
    marks[8] = level([n for n, _ in a[8]], [n for n, _ in b[8]])
    told = [m[1] for m in r['a'] if m[0]]
    kinds = [k for k in r['k'] if k[0]]
    abil = [[MARK[m[0]], m[1] + (f' ({m[2]})' if len(m) > 2 else '')] for m in r['a'] + kinds
            if (m[0] or not NOISE.fullmatch(m[1]) and m[1] not in KINDS) and not (m[1] == 'Evolve' and any(t.startswith('Evolves into') for t in told))
            and not (m[0] == '~' and TYPE.fullmatch(m[1]))]    # a creature type's change is the Misc tab's
    abil = [m for m in abil if not m[1].startswith('(')] + [m for m in abil if m[1].startswith('(')]
    c = r['c']
    return [(r['nv'], 'n')] + [(x, '') for x in A], [(r['n'], 'n e' if r['n'] != r['nv'] else 'n')] + list(zip(B, marks)), abil, [[MARK[c[0]], c[1]]] if c else []

SOULS = '0000042A0000077A'
UPKEEP_ORDER = ('000003D400000355', '000003D400000357')    # Gold / Mana, the game's Display Order; the sheet has them as Triumph's
# resource names do ("Moderate (3/2 per unit)"), mana first (the maintainer, 2026-12-25)
def upkeep(side, e):
    """(text, numbers): a unit enchantment's, for each unit it is on, as gold/mana"""
    u = UNIT_UPKEEP[side].get(e.get('r'))
    if u:
        v = [u.get(k, 0) for k in UPKEEP_ORDER]
        if u.get(SOULS): return f'{v[0]}/{u[SOULS]}', v + [u[SOULS]]    # Undead Resentment: gold/souls
        if set(u) - {*UPKEEP_ORDER, SOULS}: warn.append(f"{e['n']}: an upkeep in another resource {u}")
        if any(v): return '/'.join(map(str, v)), v
    return amounts(e['u']), [n for n, _ in e['u']]

warn = []
def pair(a, b, first):
    """One row of a tome: the cells [name, cost, CP, upkeep, start, unlock, effect] of each side; first: its spells can be a
    realm's starting ones"""
    e = b or a; spell = e['id'][0] == 's'; shows = e['id'][0] == 's'    # a building's cost is the Structures tab's, a siege project's the Siege tab's
    def side(s, x):
        if x is None: return None
        up = upkeep(s, x)
        return dict(c=amounts(x['c']), cn=[n for n, _ in x['c']], p=x['p'], u=up[0], un=up[1], f=[x['f'][0] if first else 0, x['f'][1]] if x.get('f') else [0, 0])
    A, B = side('V', a), side('M', b)
    def texts():
        l, r = [compact(a['d'])], [compact(b['d'])]
        if l == r and a.get('q') != b.get('q'): l.append(compact(a.get('q', ''))); r.append(compact(b.get('q', '')))
        for x, y in zip(a.get('e', []), b.get('e', [])):
            if x != y: l.append(x); r.append(y)
        if spell:
            for n, x, y in beneath(b['n'], b['d'], a['d'] == b['d']):    # what changed in a thing the text names
                for k in dict.fromkeys(list(x) + list(y)):
                    if x.get(k) == y.get(k) or k == 'Tags': continue
                    p, q = compact(x.get(k, '')).split('\n'), compact(y.get(k, '')).split('\n')
                    head = f'{n}: ' if k in ('Effect', 'Notes') else f'{n}, {k}: '
                    l.append(head + ' '.join(t for t in p if t not in q)); r.append(head + ' '.join(t for t in q if t not in p))
        return '\n'.join(t for t in l if t), '\n'.join(t for t in r if t)
    row = {'n': [a and a['n'], b and b['n']], 'k': e['k'], 'id': e['id']}
    dash = lambda s, x: [(x['c'] if x['cn'] or not x['p'] else 0, ''), (x['p'] or '-', ''), (x['u'], '')] if s else [('-', '')] * 3
    x = lambda f: [('x' if i else '', '') for i in f]
    if a and b:
        t, w = texts()
        L, R = dash(shows, A), dash(shows, B)
        if shows: R = [(R[0][0], level(A['cn'], B['cn'])), (R[1][0], level([A['p']], [B['p']])), (R[2][0], level(A['un'], B['un']))]
        l, r = word_diff(t, w)
        if sum(len(q) for f, q in r if f) > .7 * len(w): l, r = [[1, t]], [[1, w]]    # rewritten: all of it, not the few words both have
        row['v'] = L + x(A['f']) + [([['r' if f else '', s] for f, s in l], '')]
        row['m'] = R + [(s, 'e' if i != j else '') for (s, _), i, j in zip(x(B['f']), A['f'], B['f'])] + [([['a' if f else '', s] for f, s in r], 'e' if t != w else '')]
        note = HIDDEN.get(str(b['id'][1])) if spell else None    # what neither side's text tells
        if not note and t == w and set(a.get('o', ())) != set(b.get('o', ())): note = summon_note(a['o'], b['o'])
        if note: row['m'][-1] = ([['e', note]], 'e')
        row['x'] = int(a['n'] != b['n'] or any(c for _, c in row['m']))
    elif b:
        row['v'] = None
        row['m'] = dash(shows, B) + x(B['f']) + [([['a', compact(b['d'])]], 'e')]; row['x'] = 1
    else:
        other = where['M'].get(a['id'])
        row['v'] = dash(shows, A) + x(A['f']) + [([['' if other else 'r', compact(a['d'])]], '')]
        row['m'] = [('-', '')] * 3 + [('', '')] * 2 + [([['e', f'Moved to {other[0]}.'] if other else ['r', 'Removed.']], 'e')]; row['x'] = 1
    return row

def tome_rows(t, w):
    a, b = contents('V', w), contents('M', t)
    used, items = set(), []
    for k, e in b.items():
        o = a.get(k)
        if o is None:    # another spell in the same place under the same name
            tw = next((x for x in a if x not in b and x not in used and a[x]['n'] == e['n']), None)
            if tw: o = a[tw]; used.add(tw)
        items.append(pair(o, e, (t.get('tier') or 1) < 2))
    return items + [pair(a[k], None, (t.get('tier') or 1) < 2) for k in a if k not in b and k not in used]

def tome_label(name, aff):
    if aff: return re.sub(r'^Tome of (the )?', '', name)
    c, _, s = name.partition(' - ')
    return f"{c} ({s.replace('School of ', '')})" if s else re.sub(' Research$', '', name)

# ------------------------------------------------------------------ the sheet's order, with what it lacks
low = lambda s: re.sub(r'[^a-z0-9 ]', '', s.lower().replace('’', "'"))
pool = {('Dual Tome' if g == 'Dual tomes' else g): list(l) for g, l in groups.items()}
given = {s['unit_slug'] for t in M['Tomes'] for f in ('skills', 'initial_upgrades', 'passives') for s in t.get(f) or [] if s.get('unit_slug')}
for g, l in pool.items():
    for r in l: r['hire'] = g == 'Mercantile' or r['id'] in given    # for the sheet's units, as the sheet has it
def seen_change(r):    # more than the maintenance abilities, which changed for every unit that has them
    _, b, abil, champ = unit_cells(r)
    return any(k not in ('', 'n') for _, k in b) or any(m and not t.endswith(' Maintenance') for m, t in abil + champ)
def own_change(r):    # nor Draft and Cost, which changed for a whole tier: Neutral lists only such units, or it would be twice as long (the maintainer, 2026-12-25)
    _, b, abil, champ = unit_cells(r)
    return any(k not in ('', 'n') for _, k in b[:8]) or any(m and not t.endswith(' Maintenance') for m, t in abil + champ)
for l in pool.values():    # one unit in more resources that differ in nothing the page shows
    seen = set()
    for r in list(l):
        k = json.dumps(unit_cells(r))
        if k in seen: l.remove(r)
        seen.add(k)
def take(group, names):
    for g in [group] + [g for g in pool if g != group]:
        for r in pool.get(g, []):
            if low(r['n']) in names or low(r['nv']) in names: pool[g].remove(r); return r
unit_groups = []
for g, l in ORDER['units']:
    out = []
    for new, old, hire in l:
        names = {low(new), low(old)}; m = re.match(r'\((.+)\) (.+)', new)
        found = [take(g, {low(x)}) for x in (m.group(2), f'{m.group(1)} {m.group(2)}')] if m else [take(g, names)]
        if None in found: warn.append(f'unit of the sheet not in the game: {g} {new}')
        for r in found:
            if r: r['hire'] = hire; out.append(r)
    unit_groups.append([g, out])
    if g == 'Nomad': unit_groups.append(['Mercantile', []])
# what the sheet lacks goes where the maintainer's own order would have it (2026-12-25): an affinity's units by their tome's tier, those of a DLC
# after the base game's of that tier; Dual Tomes' by the DLC's release, then by their own tier; tomes by tier, then release
DLCS = ['', 'DRAGONLORDS', 'EMPIRESANDASHES', 'PRIMALFURY', 'ELDRITCHREALMS', 'WAYSOFWAR', 'GIANTKINGS', 'ARCHONPROPHECY', 'THRONESOFBLOOD', 'RISEFROMRUIN',
        'SECRETSOFTHEARCHMAGES', 'SILVERSEAS']
def release(d):
    d = (d or '').strip()
    if d not in DLCS: warn.append(f'a DLC without a place in DLCS: {d}'); DLCS.append(d)
    return DLCS.index(d)
def unit_place(g, r):
    t = tomes.get(tome_of.get(r['id']))
    if not t or g not in ('Dual Tome', *AFFINITY.values()): return None
    if g == 'Dual Tome': return release(t.get('DLC')), r['t'][1]
    return t.get('tier') or 9, max(release(t.get('DLC')), release(r['dlc'])), r['t'][1]
def put(out, x, key):
    k = key(x)
    out.insert(len(out) if k is None else max((i + 1 for i, o in enumerate(out) if key(o) is not None and key(o) <= k), default=0), x)
FAMILIES = ('Animated', 'Fractured', 'Lithorine', 'Scourge')
def by_release(units):
    """By DLC and tier, units of one kind (the last word of their names, or the first for FAMILIES) side by side (the maintainer, 2026-12-25: "the 3
    Dragons are now separated by Karagh"): first the kind the tier before ended with, last the one the next tier goes on with; Animated Sword before
    Animated Fire Sword"""
    word, words = lambda r: r['n'].split()[-1], lambda r: set(r['n'].split())
    kind = lambda r: r['n'].split()[0] if r['n'].split()[0] in FAMILIES else word(r)
    blocks = collections.OrderedDict()
    for r in sorted(units, key=lambda r: (release(r['dlc']), r['t'][1])): blocks.setdefault((release(r['dlc']), r['t'][1]), []).append(r)
    out, l = [], list(blocks.values())
    for i, b in enumerate(l):
        kinds, types = list(dict.fromkeys(map(kind, b))), list(dict.fromkeys(map(word, b)))
        before, after = kind(out[-1]) if out else None, {kind(r) for r in l[i + 1]} if i + 1 < len(l) else set()
        out += sorted(b, key=lambda r: (kind(r) != before, kind(r) in after, kinds.index(kind(r)), types.index(word(r)),
                                        not any(words(r) < words(o) for o in b if word(o) == word(r))))
    return out
added = []
def of_tome(r):
    """A tome's unit: listed changed or not, as the sheet lists them (the maintainer, 2026-12-25), but not a stationary or siege one, as it leaves out the
    Amplification Pylon"""
    return r['id'] in tome_of and not any(m[1] in ('Immobilized', 'Non-Vital') for m in r['a'])
for g, out in unit_groups:
    if g == 'Neutral': out[:] = [r for r in out if own_change(r)]    # the sheet's own too
at_tome = {t['id']: i for i, t in enumerate(M['Tomes'])}
for g, out in unit_groups:
    # the Thorned Skeletons in the sheet's order of the plain ones
    like = {r['id']: next((i for i, o in enumerate(out) if r['n'].endswith(' ' + o['n'])), len(out)) for r in pool.get(g, [])}
    for r in sorted(pool.get(g, []), key=lambda r: (unit_place(g, r) or (), at_tome.get(tome_of.get(r['id']), 0), like[r['id']])):
        if own_change(r) if g == 'Neutral' else seen_change(r) or g == 'Mercantile' or of_tome(r): put(out, r, lambda o: unit_place(g, o)); added.append(f"{g}: {r['n']}")
    # as Dual Tome's: the base game's by tier, then each DLC's in turn (the maintainer, 2026-12-25); within a tier the sheet's order, then the added ones
    if g == 'Neutral': out[:] = by_release(out)

recs = {}
for t in M['Tomes']:
    if not t.get('name'): continue
    aff = affinities(t); label = tome_label(t['name'], aff)
    cult = next((c for c in CULTURES if t['name'].split(' - ')[0] == c), None)
    recs[low(label)] = {'n': label, 'g': aff[0] if len(aff) == 1 else 'Dual' if aff else 'Culture' if cult else 'None', 'c': cult, 'l': tome_rows(t, Vt.get(t['resid'], {})),
                        'p': (t.get('tier') or 9, release(t.get('DLC'))) if aff else None}
# the Primal animals' tomes differ in the animal alone: one, with X for it
prim = [(k, recs.pop(k)) for k in list(recs) if k.startswith('primal ')]
def as_x(row, animal):
    long, short = animal, animal.split()[-1]
    f = lambda s: s if 'Fury of the' in s else re.sub(r'\w+ Walk\b', 'X Walk', s.replace(long, 'X').replace(short, 'X')).replace(' Status Effect Immunity: Diseased.', '')
    c = lambda l: l and [(x if not isinstance(x, list) else [[m, f(t)] for m, t in x], k) for x, k in l]
    return {**row, 'n': [n and f(n) for n in row['n']], 'v': c(row['v']), 'm': c(row['m'])}
merged, prim_seen = collections.OrderedDict(), []
for _, r in prim:
    animal = re.search(r'\((.+)\)', r['n']).group(1)
    for row in r['l']:
        if row['k'] in ('Special Province Improvement', 'Tome Passive') and not row['x']: continue
        y = as_x(row, animal); merged.setdefault(json.dumps([y['n'], y['v'], y['m']]), y); prim_seen.append((animal, y))
if len(merged) != 3: warn.append(f"the Primal tomes differ: {[r['n'] for r in merged.values()]}")
recs['primal'] = {'n': 'Primal', 'g': 'Culture', 'c': 'Primal', 'l': list(merged.values())}

SVn, SMn = {}, {}
for s in V['Spells']: SVn.setdefault(s['resid'], s)
for s in M['Spells']: SMn.setdefault(low(clean(s['name'])), s)
def loose(s):
    o = SVn.get(s['resid'])
    return pair(entry('V', {'spell_slug': o['id']}) if o else None, entry('M', {'spell_slug': s['id']}), False)
shown = set()
tome_groups = []
for g, l in ORDER['tomes']:
    out = []
    for label, names, tint in l:
        r = recs.pop(low(label), None) or recs.pop(low(label).replace(' ', ''), None)
        if not r: warn.append(f'tome of the sheet not in the game: {label}'); continue
        rows_, rest = [], list(r['l'])
        for new, old, *said in names:
            x = next((i for i in rest if {low(n) for n in i['n'] if n} & {low(new), low(old)}), None)
            if x: rest.remove(x); rows_.append({**x, 's': said})
            elif low(new) in SMn and ('s', SMn[low(new)]['resid']) not in where['M']: rows_.append({**loose(SMn[low(new)]), 's': said})
            else: warn.append(f'{label}: {new} is not in the tome')
        rows_ += [i for i in rest if i['k'] != 'Special Province Improvement' and (i['x'] and g != 'Culture' or i['k'] != 'Tome Passive')]    # a culture's passives are the Misc tab's
        out.append({**r, 'l': rows_, 'h': 'h-' + tint})
    if g in ('Dual', *AFFINITY.values()): out.sort(key=lambda t: t['p'][0])    # by tier; only Gluttony moves (the maintainer's yes, 2026-12-25)
    tome_groups.append([g, out])
for r in recs.values():
    r['l'] = [i for i in r['l'] if i['k'] != 'Special Province Improvement' and (i['x'] or i['k'] != 'Tome Passive')]
    put(next(o for g, o in tome_groups if g == r['g']), r, lambda o: o.get('p')); added.append(f"tome {r['n']}")
shown = {i['id'] for _, o in tome_groups for t in o for i in t['l']}
# changed spells that no tome gives, without those nothing in the mod gives: named, not shown (the rituals are the sheet's Rulers & Heroes tab's)
left_out = {x['name'] for x in J(SITE + '/Data/GEN/SpellBook.json')['left_out']}
more = [r for r in (loose(s) for s in M['Spells'] if ('s', s['resid']) not in shown and ('s', s['resid']) not in where['M']
                    and ('s', s['resid']) not in where['V'] and s['name'] not in left_out) if r['x']]

# ------------------------------------------------------------------ the units' abilities
# the sheet's Unit Abilities tab: what changed in an ability itself, once, not per unit. Everything the Units tab marks orange, but for what is another tab's
ELSEWHERE = {'Vicious Killer', *(n for l in SHARED.values() for n in l)}    # Misc (morale, cultures), as are the creature types
COST = {'Single action': 'Single', 'Repeating action': 'Repeating', 'Full action': 'Full', 'Free action': 'Free', 'Leaves one action': 'Leave One', 'Full action, continues': 'Full (Cont)'}
HIDDEN_ABILITIES, NEW_PASSIVES, CONCEPTS = J(HERE + '/cache/hidden_abilities.json'), J(HERE + '/cache/passives.json'), J(SITE + '/Data/EN/concept_tooltips.json')
template = lambda slug: re.sub(r'(_[0-9A-Fa-f]{16})+$', '', slug)    # a slug less the unit's and the subculture's ids
having, bearers = collections.defaultdict(set), collections.defaultdict(set)
for u in M['Units']:
    for f in SECTIONS:
        for a in u.get(f) or []:
            having[template(a['slug'])].add(clean(u['name']))
            if a['slug'] in ABIL['M']: bearers[clean(ABIL['M'][a['slug']]['name'])].add(clean(u['name']))
NAMES = {s: {clean(a['name']) for a in ABIL[s].values()} for s in 'VM'}

def told(side, slug):
    """An ability as {n name, c cost, cd, d damage, r range, t text, f all of it}"""
    a, (n, d, f) = ABIL[side][slug], ability(side, slug)
    active = 'Action' in f
    cd = f.get('Cooldown', ''); m = re.search(r'^(\d+) Turn', cd, re.M)
    mods = [clean(m['description']) for m in sorted(a.get('modifiers') or [], key=lambda m: m.get('name') or '')]    # without their names, as in the sheet
    text = [re.sub(r'• (\w+)\n(?=Inflicts \1\b)', '', clean(a.get('description')))] + [m for m in mods if not re.fullmatch(r'\+\d+ ?Range\.?', m)]    # the range has it
    return {'n': n, 'c': COST[f['Action']] if active else '-', 'cd': 'Once' if 'once per battle' in cd else m.group(1) if m else '-', 'd': d,
            'r': str(a.get('range')) if active else '-', 't': '\n'.join(compact(t) for t in text if t), 'f': f}

def at_champion(side, u, name):
    """What the Champion rank does to this ability of the unit's, None if its rank gives something else"""
    for r in u.get('medal_rewards_5') or []:
        a = ABIL[side].get(r['slug']); t = clean(a.get('description')) if a else ''
        if t.startswith(name + ':'): return compact(t[len(name) + 1:].strip())
def champions(x, t):
    """The ability as the Champion has it: its cooldown and damage in their columns, what else the rank adds in the game's words"""
    x, rest = {**x, 'd': [[*d] for d in x['d']]}, []
    for line in re.split(r'(?<=\.)\s+', t):
        cd = re.fullmatch(r'Reduced cooldown by (\d+) Turns?\.', line)
        more, total = (re.fullmatch(w + r' (\d+) (\w+) Damage\.', line) for w in ('Deals an additional', 'Base damage increases to'))
        hit = more or total
        if cd and x['cd'].isdigit(): x['cd'] = str(int(x['cd']) - int(cd.group(1)))
        elif hit and len(x['d']) == 1 and x['d'][0][1] == hit.group(2).lower(): x['d'][0][0] = int(hit.group(1)) + (x['d'][0][0] if more else 0)
        else: rest.append(line)
    return {**x, 't': ' '.join(rest) or x['t']}

def unsaid(o, n, slug):
    """What changed that neither the text nor a column tells, as phrases that go on after "Same effect, " """
    out, x, y = [], o['f'], n['f']
    a, b = (int(m.group(1)) if m else 0 for m in (re.search(r'Starts on cooldown: (\d+)', q.get('Cooldown', '')) for q in (x, y)))
    if a != b: out.append(f'now starts on a {b} Turn CD' if b else f'no longer starts on a {a} Turn CD')
    if x.get('Accuracy') != y.get('Accuracy'): out.append('now always hits' if y.get('Accuracy') == 'Always Hits' else f"now has {y.get('Accuracy')} accuracy")
    a, b = (set(filter(None, q.get('Notes', '').split('\n'))) for q in (x, y))
    for t in sorted(a ^ b):
        new = t in b
        if 'Zone of Control' in t: out.append('can no longer be used within an enemy Zone of Control' if new else 'can now be used within an enemy Zone of Control')
        elif 'Line of Sight' in t: out.append('is now affected by Line of Sight' if new else 'is no longer affected by Line of Sight')
        else: warn.append(f"{n['n']}: a note without words here: {t}")
    a, b = (set(filter(None, q.get('Tags', '').split(', '))) for q in (x, y))
    kinds = {'Magic', 'Melee', 'Missile'}
    if a & kinds and b & kinds and a & kinds != b & kinds: out.append(f"is now a {' and '.join(sorted(b & kinds))} ability"); a, b = a - kinds, b - kinds
    if b - a: out.append(f"now counts as {' and '.join(sorted(b - a))}")
    if a - b: out.append(f"no longer counts as {' and '.join(sorted(a - b))}")
    said = HIDDEN_ABILITIES.get(template(slug))
    if said: out.insert(len(out) if said.startswith('its ') else 0, said)    # one about something else it gives last
    return [t if not i else re.sub(r'\bnow ', '', t, count=1) for i, t in enumerate(out)]

seen_at = {r['n']: i for i, r in enumerate(r for _, l in unit_groups for r in l)}
def owner(u, i):
    """Where an ability stands within its section, by the unit that has it: its DLC (its tome's, if later), its tier, its row in the Units
    tab, the ability's place on the unit"""
    t = tomes.get(tome_of.get(u['id'])) or {}
    return max(release(t.get('DLC')), release(u.get('DLC'))), u['tier'], seen_at.get(clean(u['name']), 999), i
NOBODY = (99, 0, 0, 0)    # what a structure gives, after what units have

rows_a = []
def add_ability(old, new, note, unit, passive, slug='', at=NOBODY, champ=None):
    """One changed ability; the same change of another unit's goes with it, at the first of these units"""
    v, m = ({**x} if x else None for x in (old, new))
    for x in (v, m):    # the seven animals of Summon Primal "X"
        if x and re.match(r'Summon Primal \w+$', x['n']): x['t'] = x['t'].replace(x['n'][7:], 'Primal "X"'); x['n'] = 'Summon Primal "X"'
    show = lambda x: x and [x[k] for k in ('n', 'c', 'cd', 'd', 'r', 't')]
    key = json.dumps([show(v), show(m), note])
    r = next((r for r in rows_a if r['key'] == key), None)
    if r: r['units'] |= {unit} - {None}; r['at'] = min(r['at'], at); r['champ'] = r['champ'] or champ; return
    rows_a.append({'key': key, 'v': v, 'm': m, 'note': note, 'units': {unit} - {None}, 'passive': passive, 'slug': slug, 'at': at, 'champ': champ})

for v, u, pairs in PAIRS:
    sec = {**section(v), **section(u)}
    fresh = [k for o, k in pairs if o is None and k in ABIL['M'] and clean(ABIL['M'][k]['name']) not in NAMES['V']]    # new to the game, not just to the unit
    lost = [o for o, k in pairs if k is None and o in ABIL['V'] and clean(ABIL['V'][o]['name']) not in NAMES['M']]
    for k in list(lost):    # one that made way for a new one of its kind: Innate Spell Jammer, Spell Devourer
        twin = next((n for n in fresh if (sec[n] > 0) == (sec[k] > 0)), None)
        if twin: fresh.remove(twin); lost.remove(k); pairs = pairs + [(k, twin)]
    order = {k or o: i for i, (o, k) in enumerate(pairs)}
    for o, k in [p for p in pairs if None not in p] + [(None, k) for k in fresh] + [(k, None) for k in lost]:
        a, b = o and told('V', o), k and told('M', k)
        name, passive = (b or a)['n'], sec[k or o] > 0
        if name in ELSEWHERE or TYPE.fullmatch(name) or NOISE.fullmatch(name) or name in KINDS: continue
        if a and b and a['n'] != b['n'] and {a['n'], b['n']} <= NAMES['V']: continue    # another ability of the game's in its place: the Units tab tells
        note = unsaid(a, b, k) if a and b else []
        x, y = a and at_champion('V', v, a['n']), b and at_champion('M', u, b['n'])
        champ = {'v': x and champions(a, x), 'm': y and champions(b, y)} if x != y and a and b else None    # a second entry, as "Revitalize (Champion)" (the maintainer, 2026-12-26)
        if a and b and not note and all(a[q] == b[q] for q in ('n', 'c', 'cd', 'd', 'r', 't')): pass
        elif a and b and not note and all(a[q] == b[q] for q in ('n', 'c', 'cd', 't')) and 'Base' in b['f'].get('Tags', '').split(', ') and len(having[template(k)]) > 4:
            continue    # an everyday attack (Melee Strike, Shoot Bow, X Bolts) that only hits harder: the unit's DMG
        else: add_ability(a, b, note, clean(u['name']), passive, k or o, owner(u, order[k or o]), champ); champ = None
        if champ: warn.append(f'{name}: only its Champion effect changed, it has no row')
        if b:    # what it names and only it leaves or loads: Ammunition: Sundering Shot
            for n, x, y in beneath(name, clean(ABIL['M'][k].get('description')), False):
                x, y = ({'n': n, 'c': '-', 'cd': '-', 'd': [], 'r': '-', 't': compact(q.get('Effect', '')), 'f': q} for q in (x, y))
                if n not in ELSEWHERE and x['t'] != y['t']: add_ability(x, y, [], None, True, at=owner(u, order[k] + .5))
# the mod's own passives, which an ability above or a structure names: Led by Shepherd, Quick Learner
named_in = squash(' '.join(r['m']['t'] for r in rows_a if r['m']) + ' ' + ' '.join(clean(p.get('description')) for p in M['StructureUpgrades']))
known = squash(' '.join(clean(p.get(k)) for p in V['StructureUpgrades'] for k in ('name', 'description', 'prediction_description')))
for tag in NEW_PASSIVES:
    c = CONCEPTS['GLOBAL.PROPERTIES.' + tag]; n = clean(c['name'])
    if squash(n) in named_in and squash(n) not in known and n not in NAMES['V']:
        by = min((r['at'] for r in rows_a if r['m'] and squash(n) in squash(r['m']['t'])), default=NOBODY)    # next to the ability that names it
        add_ability(None, {'n': n, 'c': '-', 'cd': '-', 'd': [], 'r': '-', 't': compact(clean(re.sub(r'\[/?hyperlink[^\]]*\]', '', c['description']))), 'f': {}}, [], None, True, at=by[:3] + (by[3] + .5,))

def joined(l):
    """Rows of one name that differ in nothing but their damage and range as one: 12/16P; the same amount in each one's own type: 25X"""
    base = l[0]
    for s in ('v', 'm'):
        d = [r[s]['d'] for r in l]
        if len({json.dumps(x) for x in d}) > 1:
            if len({tuple(n for n, _ in x) for x in d}) == 1: base[s]['d'] = [[c[0][0], c[0][1] if len({t for _, t in c}) == 1 else 'any'] for c in zip(*d)]
            else: base[s]['several'] = '/'.join(str(x[0][0]) for x in d) + LETTER[d[0][0][1]]
        base[s]['r'] = '/'.join(dict.fromkeys(r[s]['r'] for r in l))
    base['units'] = [u for r in l for u in sorted(r['units'])]; base['at'] = min(r['at'] for r in l)
    return base
alike = collections.OrderedDict()
for r in rows_a: r['units'] = sorted(r['units'])
same_name = collections.defaultdict(list)
for r in rows_a: same_name[(r['m'] or r['v'])['n']].append(r)
for l in same_name.values():    # each in its own type and with its own status, as the four Scourges' Phantom Charge: what they share, 25X
    if len(l) > 1 and all(r['v'] and r['m'] and r['v']['t'] == r['m']['t'] and not r['note'] for r in l) \
            and all(len({tuple(n for n, _ in r[s]['d']) for r in l}) == 1 and len({json.dumps(r[s]['d']) for r in l}) == len(l) for s in ('v', 'm')):
        shared = [t for t in l[0]['m']['t'].split('\n') if all(t in r['m']['t'].split('\n') for r in l)]
        for r in l: r['v']['t'] = r['m']['t'] = '\n'.join(shared)
for r in rows_a:
    x = {s: r[s] and [r[s][k] for k in ('n', 'c', 'cd', 't')] + [len(r[s]['d'])] for s in ('v', 'm')}
    alike.setdefault(json.dumps([x, r['note']]), []).append(r)
rows_a = [joined(sorted(l, key=lambda r: r['v']['d'])) if len(l) > 1 and all(r['v'] and r['m'] for r in l) else l[0] for l in alike.values()]
for r in rows_a:    # whose it is, where others have one of that name that didn't change so: Shoot Bow (Archer/Longbow)
    n = (r['m'] or r['v'])['n']
    r['of'] = f" ({'/'.join(r['units'])})" if r['units'] and not r['passive'] and '"X"' not in n and bearers[n] - set(r['units']) else ''

CORPSE = re.compile(r'^Consumes? target .*corpse')
def family(r):
    """What goes side by side: the Cleaves, the Smashes, what eats corpses, as the units of one kind do in Neutral"""
    x = r['m'] or r['v']
    return 'corpse' if CORPSE.search(x['t']) else 'guild' if 'due to being produced in a City' in x['t'] else 'Shoot' if x['n'].startswith('Shoot ') else x['n'].split()[-1]
tagged = lambda r, t: t in (r['m'] or r['v'])['f'].get('Tags', '').split(', ')
def missile(r): return 'Missile' if tagged(r, 'Missile') else 'Magic'
def kind_of(r):
    """The section for an ability the sheet lacks"""
    x = r['m'] or r['v']; tags, t = x['f'].get('Tags', '').split(', '), x['t']
    if r['passive']: return 'Passive'
    if CORPSE.search(t): return 'Melee'    # with Consume Corpse
    if 'Teleport' in tags: return 'Movement'
    if 'Summoning' in tags: return 'Summon'
    if 'Support' in tags: return 'Support'
    if 'Magic' in tags: return 'Magic'
    if 'Melee' in tags and x['r'] in ('0', '1') or x['r'] == '1' and not re.search(r'[2-9]-hex (cone|line|long)', t) or x['r'] == '0' and re.search(r'adjacent|-hex radius', t): return 'Melee'
    return 'Melee' if 'Melee' in tags else missile(r)
ability_groups = []
for g, l in ORDER['abilities']:
    out = []
    for new, old, *said in l:
        bare = lambda s: low(re.sub(r' \(.+\)$', '', s))
        r = next((r for r in rows_a if {low(x['n']) for x in (r['v'], r['m']) if x} & {bare(new), bare(old)}), None)
        if not r: warn.append(f'ability of the sheet without a change in the game: {new}'); continue
        rows_a.remove(r); m = re.search(r' \(.+\)$', new); out.append({**r, 's': said, 'of': m.group(0) if m else r['of'], 'place': kind_of(r)})
    # the sheet's Ranged in two, by the game's own tag in Evolved (the maintainer, 2026-12-26); what has neither tag, such as Convert, is Magic
    ability_groups += [[k, [r for r in out if missile(r) == k]] for k in ('Missile', 'Magic')] if g == 'Ranged' else [[g, out]]
by_kind = dict(ability_groups)    # the sheet's Melee ones that the game tags Magic, Wail of the Banshee and the like, too (the maintainer, 2026-12-26)
by_kind['Magic'] += [r for r in by_kind['Melee'] if tagged(r, 'Magic')]; by_kind['Melee'][:] = [r for r in by_kind['Melee'] if not tagged(r, 'Magic')]
for r in rows_a:
    next(l for g, l in ability_groups if g == kind_of(r)).append({**r, 's': []}); added.append(f"ability {(r['m'] or r['v'])['n']}{r['of']}")
for g, l in ability_groups:
    # the sections are the sheet's, the order in them the maintainer's (2026-12-26): as Neutral's units, the base game's by the unit's tier, then each
    # DLC's in turn; abilities of one kind side by side, also over the end of a tier, as in by_release
    for r in l:
        if len(r['units']) > 10: r['at'] = (0, 0, 0, 0)    # no unit's in particular: High and Low Maintenance, first as in the sheet
    blocks, out = collections.OrderedDict(), []
    for r in sorted(l, key=lambda r: r['at']): blocks.setdefault(r['at'][:2], []).append(r)
    b = list(blocks.values())
    for i, x in enumerate(b):
        kinds, before, after = list(dict.fromkeys(map(family, x))), family(out[-1]) if out else None, set(map(family, b[i + 1])) if i + 1 < len(b) else set()
        out += sorted(x, key=lambda r: (family(r) != before, family(r) in after, kinds.index(family(r))))
    l[:] = [x for r in out for x in ([r, {**r, **r['champ'], 'note': [], 's': [], 'of': ' (Champion)'}] if r['champ'] else [r])]

def line_diff(a, b):
    """word_diff line by line, so a line that is new counts whole, and with a word's comma or full stop apart from it"""
    left, right = [], []
    def add(out, l):
        for f, t in l:
            if out and out[-1][0] == f: out[-1][1] += t
            else: out.append([f, t])
    A, B = a.split('\n'), b.split('\n')
    for op, i, j, k, l in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        x, y = '\n'.join(A[i:j]), '\n'.join(B[k:l])
        if left and i < j: add(left, [[0, '\n']])
        if right and k < l: add(right, [[0, '\n']])
        p, q = word_diff(x, y, r'\S+?(?=[.,:;]*(?:\s|$))|[.,:;]+|[ ]+') if op != 'insert' and op != 'delete' else ([[1, x]] if x else [], [[1, y]] if y else [])
        add(left, p); add(right, q)
    return left, right
def ability_cells(r):
    """[name, cost, CD, DMG, range, effect] of both sides, a blank side None"""
    v, m = r['v'], r['m']
    hit = lambda x: x.get('several') or (dmg_text(x['d']) if x['d'] else '-')
    side = lambda x: [x['c'], x['cd'], hit(x), x['r']]
    name = lambda x: x['n'] + r['of']
    if not v: return None, [([['a', name(m)]], '')] + [(s, '') for s in side(m)] + [([['a', m['t']]], '')]
    if not m: return [([['r', name(v)]], '')] + [(s, '') for s in side(v)] + [([['r', v['t']]], '')], [([['r', name(v)]], '')] + [('-', '')] * 4 + [([['r', 'Removed.']], '')]
    turns = lambda x: [99 if x['cd'] == 'Once' else -1 if x['cd'] == '-' else int(x['cd'])]
    reach = lambda x: [int(n) if n.isdigit() else 0 for n in x['r'].split('/')]
    marks = ['e' if v['c'] != m['c'] else '', level(turns(v), turns(m)), damage_level(v['d'], m['d']), level(reach(v), reach(m))]
    l, w = line_diff(v['t'], m['t'])
    if sum(len(q) for f, q in w if f) > .7 * len(m['t']): l, w = [[1, v['t']]], [[1, m['t']]]
    p, q = ([[int(v['n'] != m['n']), name(x)]] for x in (v, m))
    paint = lambda k, l: [[k if f else '', s] for f, s in l]
    note = ', '.join(r['note'][:-1]) + (' and ' if len(r['note']) > 1 else '') + r['note'][-1] + '.' if r['note'] else ''
    if note.startswith('is now ') and v['t'] != m['t']: note = note[3:]
    if note and v['t'] == m['t']: right = [['e', 'Same effect, ' + note]]
    else: right = paint('a', w) + ([['', '\n'], ['e', note[0].upper() + note[1:]]] if note else [])
    return [(paint('r', p), '')] + [(s, '') for s in side(v)] + [(paint('r', l), '')], [(paint('a', q), '')] + list(zip(side(m), marks)) + [(right, '')]

# ------------------------------------------------------------------ the race traits
TRAITS = J(HERE + '/cache/traits.json')    # what the texts don't tell, and the Visions
GIVES = {s: {(k, x['id']): clean(x['name']) for k, f in (('empire_progression_slug', 'EmpireProgression'), ('structure_upgrade_slug', 'StructureUpgrades')) for x in d[f]}
         for s, d in (('V', V), ('M', M))}
ended = lambda s: s + ('' if s[-1:] in '.:!?' else '.')
def gives(side, t):
    """A trait's effects and starting bonuses, a line each"""
    out = [ended(l) for e in t.get('effect_descriptions') or [] for l in compact(clean(e['name'])).split('\n') if l]
    start = []
    for b in t.get('starting_bonuses') or []:
        s = clean(b['description']) if b.get('description') else next(GIVES[side][x] for x in b.items() if x in GIVES[side])
        s = re.sub(r'^Start with (?!the )(?:an? )?(?:extra )?', '', s); s = s[:1].upper() + s[1:]    # the sheet's short form
        if s != clean(t['name']): start.append(ended(s))    # Transformation Ascetics gives itself
    return out + (['Starting Bonus: ' + ' '.join(start)] if start else [])
FILLER = re.compile(r"\b(gains?|grants?|the|passive|ability)\b|[^\w+%-]")
def alike(a, b):
    """The vanilla lines in Evolved's order and, where only the wording differs (Gains Swift, Gain the Swift passive), in its words"""
    near, k = [], -1
    for x in a:
        ratio, j = max(((difflib.SequenceMatcher(None, x, y).ratio(), -j) for j, y in enumerate(b)), default=(0, 0))
        k = -j if ratio > .6 else k + .5
        if ratio > .6:
            y = b[-j]
            if FILLER.sub(' ', x.lower()).split() == FILLER.sub(' ', y.lower()).split(): x = y
            p, q = re.findall(r'\w+|\W+', x), re.findall(r'\w+|\W+', y)    # tomes, Tomes
            for op, i, i2, l, _ in difflib.SequenceMatcher(None, [w.lower() for w in p], [w.lower() for w in q], autojunk=False).get_opcodes():
                if op == 'equal': p[i:i2] = q[l:l + i2 - i]
            x = ''.join(p)
        near.append((k, x))
    return [x for _, x in sorted(near, key=lambda n: n[0])]
def after(l, at, note):
    """The runs with an orange note put in behind that many letters"""
    out, n = [], 0
    for k, t in l:
        if note and n + len(t) >= at: out += [[k, t[:at - n]], ['', ' '], ['e', note], [k, t[at - n:]]]; note = None
        else: out.append([k, t])
        n += len(t)
    return [r for r in out if r[1]]
EACH = re.compile(r'([+-]\d+%?) ([A-Z][\w ]*(?:, [A-Z][\w ]*)*)(, and |, | and )\1 (?=[A-Z])')
def brief(s, said):
    """+15% Knowledge, +15% Food as +15% Knowledge, Food, unless the sheet writes each out"""
    if any(EACH.search(x or '') for x in said): return s
    while EACH.search(s): s = EACH.sub(r'\1 \2\3', s)
    return s
JOINTS = ('per', 'and', 'for', 'when', 'that')
OPENS = {'per': 2, 'for': 2, 'when': 2, 'if': 2, 'to': 2, 'with': 2, 'are': 2.2, 'is': 2.2, 'and': 2.2, 'that': 2.4}
def fill(l, said, room):
    """The runs in fewer lines, as few as the sheet's text has where they fit (the maintainer, 2026-12-26: "try to keep descriptions short", of a line that
    could follow the one before it). Broken after a sentence, else a comma, else before a word of OPENS; the starting bonus rather on its own line"""
    text = ''.join(t for _, t in l); ws, goal = text.split(), (said[0].strip().count('\n') if said else 0) + 1
    if said and wide(' '.join(ws)) <= room < wide(' '.join(said[0].split())): goal = 1    # the sheet's text was longer
    if text.count('\n') < goal: return l
    had, n = set(), 0
    for x in text.split('\n'): n += len(x.split()); had.add(n)
    cost = lambda e: (0 if ws[e - 1][-1] in '.!)' else 1 if ws[e - 1][-1] == ',' else OPENS.get(ws[e], 99)) - 2 * (ws[e:e + 2] == ['Starting', 'Bonus:']) + .1 * (e not in had)
    best = {0: (0, ())}    # after so many lines: {words used: (cost, where the lines begin, minus: the later the better)}
    for k in range(1, text.count('\n') + 1):
        step = {}
        for s, (c, at) in best.items():
            for e in range(s + 1, len(ws) + 1):
                if wide(' '.join(ws[s:e])) > room: break
                new = (c + (cost(e) if e < len(ws) else 0), (*at, -e))
                if new[0] < 50 and (e not in step or new < step[e]): step[e] = new
        best = step
        if k >= goal and len(ws) in best: break
    else: return l
    at, n, cuts = {-e for e in best[len(ws)][1][:-1]}, 0, set()
    for i, m in enumerate(re.finditer(r'\S+', text)):
        if i in at: cuts.add(m.start() - 1)
    out = []
    for k, t in l: out.append([k, ''.join('\n' if n + i in cuts else ' ' if c == '\n' else c for i, c in enumerate(t))]); n += len(t)
    return out
def trait_row(v, m, name, said=()):
    a, b = ([brief(x, said) for x in gives(s, t)] for s, t in (('V', v), ('M', m)))
    if name in TRAITS['same']: a = b = max(a, b, key=lambda l: len(' '.join(l)))    # the mod words it otherwise, the effect is the same
    a = alike(a, b); p, q = line_diff('\n'.join(a), '\n'.join(b))
    p, q = ([[k if f else '', s] for f, s in l] for k, l in (('r', p), ('a', q)))
    for note, words in reversed(TRAITS['hidden'].get(name, [])):
        text = '\n'.join(b)
        q = after(q, len(text) if not words else next(m.end() for m in re.finditer('.+', text) if words in m.group()), note)
    said = [s for s in said if s]
    p, q = (fill(lay(l, x, 731, False, JOINTS), x, 731) for l, x in ((p, said), (q, said[::-1])))
    form = m['type'] == 'form'
    c = [str(x['point_cost']) if form else '-' for x in (v, m)]
    hues = [AFFINITY[t.lower()] for x in m.get('affinities') or [] for t in re.findall(r'<(\w+)></', x['name']) if t.lower() in AFFINITY]
    return {'n': [clean(v['name']), clean(m['name'])], 'h': '' if form else hue(hues[0]), 'c': c, 'v': p, 'm': q, 'g': m.get('group_name')}
def vision_row(name):
    p, q = line_diff(*TRAITS['visions'][name])
    return {'n': [name, name], 'h': hue(name.split(' - ')[1]), 'c': ['-', '-'], 'v': [['r' if f else '', s] for f, s in p], 'm': [['a' if f else '', s] for f, s in q]}
singular = lambda s: re.sub('mounts$', 'mount', low(s)).strip()
race = {s: {singular(clean(t['name'])): t for t in d['Traits'] if t['type'] in ('form', 'society') and clean(t['name'])} for s, d in (('V', V), ('M', M))}
def trait_groups():
    out, seen = [], set()
    for g, l in ORDER['traits']:
        rows = []
        for new, old, *said in l:
            k = singular(new); seen.add(k)
            if new in TRAITS['visions']: rows.append(vision_row(new))
            elif k in race['M'] and k in race['V']: rows.append(trait_row(race['V'][k], race['M'][k], clean(race['M'][k]['name']), said))
            else: warn.append(f'trait of the sheet not in the game: {new}')
        out.append([g, rows])
    for k, t in race['M'].items():    # what one can choose that the sheet lacks: after the last of its group with most of its name
        if k in seen or not (t['enabled'] or clean(t['name']) in TRAITS['unlocked']) or not t.get('front_end') or clean(t['name']) in {n.split(' - ')[0] for n in TRAITS['visions']}: continue
        if k not in race['V']: warn.append(f"trait only the mod has: {t['name']}"); continue
        l = next(l for g, l in out if g.lower() == t['type'])
        shared = lambda r: (r['g'] == t.get('group_name'), len(set(low(r['n'][1]).split()) & set(low(t['name']).split())))
        i = max(range(len(l)), key=lambda i: (*shared(l[i]), i))
        l.insert(i + 1, trait_row(race['V'][k], t, clean(t['name']))); added.append('trait ' + clean(t['name']))
    return out

# ------------------------------------------------------------------ the Empire Tree
EMPIRE = J(HERE + '/cache/empire.json')    # the skills in the tree, and what their texts don't tell
TREE = {s: {low(clean(e['name'])): e for e in d['EmpireProgression'] if e['name'] in EMPIRE['tree'][s]} for s, d in (('V', V), ('M', M))}
# sentences of a skill's text that the sheet leaves out: how to use it, and what each of the ten knightly orders is (the maintainer, 2026-12-26, of
# the traits: "Please try to keep descriptions short")
LEAVE_OUT = {'Road Building': r'(?<=\. )Most terrain costs .*?panel\.\s', 'Order of Knightly Oaths': r'(?<=type\.) .*'}
def skill_text(x):
    s, name = compact(clean(x['description'])), clean(x['name'])
    if name not in LEAVE_OUT: return s
    if not re.search(LEAVE_OUT[name], s, re.S): warn.append(f'Empire Tree: the text of {name} no longer has what is left out')
    return re.sub(LEAVE_OUT[name], '', s, flags=re.S)
def empire_row(v, m, said=()):
    """{n: names, c: [Imperium, Affinity, Repeat, CD] and their marks, v, m: effects} of a skill, None for a side that lacks it"""
    figure = lambda x: [int(re.sub(r'\D', '', str(x.get(k) or '')) or 0) for k in ('cost', 'required_xp', 'repeat_cost_increase', 'cooldown')]
    a, b = ([str(n or '-') for n in figure(x)] if x else ['-'] * 4 for x in (v, m))
    marks = [level([x], [y]) for x, y in zip(figure(v), figure(m))] if v and m else [''] * 4
    p, q = (brief(skill_text(x), said) if x else '' for x in (v, m)); name = [clean((x or v or m)['name']) for x in (v, m)]
    if name[1] in EMPIRE['same']: p = q
    p, q = line_diff(p, q)
    p, q = ([[k if f else '', s] for f, s in l] for k, l in (('r', p), ('a', q)))
    if name[1] in EMPIRE['hidden']: q = [['e', EMPIRE['hidden'][name[1]]]]
    if not m: q = [['r', 'Removed.']]
    said = [s for s in said if s]
    p, q = (fill(lay(l, x, 731, False, JOINTS), x, 731) for l, x in ((p, said), (q, said[::-1])))
    return {'n': name, 'one': 'V' if not m else 'M' if not v else '', 'c': [a, b], 'k': marks, 'v': p, 'm': q, 'at': (m or v).get('required_xp') or 0}
def empire_groups():
    out, seen = [], set()
    for g, l in ORDER['empire']:
        rows = []
        for new, old, *said in l:
            v, m = TREE['V'].get(low(old)), TREE['M'].get(low(new)); seen |= {low(new), low(old)}
            if v or m: rows.append(empire_row(v, m, said))
            else: warn.append(f'Empire Tree skill of the sheet not in the game: {new}')
        out.append([g, rows])
    for k in dict.fromkeys([*TREE['M'], *TREE['V']]):    # what the sheet lacks: after the last of its affinity that needs as much
        if k in seen: continue
        v, m = TREE['V'].get(k), TREE['M'].get(k); r = empire_row(v, m)
        l = next(l for g, l in out if g in (m or v)['category'])
        l.insert(next((i for i, x in enumerate(l) if x['at'] > r['at']), len(l)), r); added.append('Empire Tree skill ' + r['n'][1])
    return out

# ------------------------------------------------------------------ the rulers and heroes
HERO = json.loads(re.sub(r'\[/?hyperlink[^\]]*\]', '', open(HERE + '/cache/heroes.json', encoding='utf-8').read()).replace('<br></br>', '<br>').replace('<br>', '<br></br>'))    # heroes.py: their skills and abilities as the mod is now, the levels, what no text tells
for s in 'VM': ABIL['H' + s], AFF['H' + s] = HERO['abilities'][s], {}
ABIL['HV'].update({k: a for k, a in ABIL['V'].items() if 'item_tier' in k}); ABIL['HM'].update({k: a for k, a in ABIL['M'].items() if 'item_tier' in k})
skill_name = lambda k: clean((HERO['skills']['M'].get(k) or HERO['skills']['V'][k])['n'])
BREATH = re.compile(r' Base \d+% chance of inflicting \w+ for \d Turns\.$')    # of the element chosen, which has a row of its own
FREE = {'Enthralling Presence', 'Eldritch Mind Control'}    # what an Eldritch Sovereign begins with; every other skill costs a point
OWN_TEXT = {'Dragon Lord', 'Eldritch Sovereign', 'Giant King'}    # whose signature skills' own text tells more than their ability's (an upkeep, the Hit Points)
ALIAS = {'comet breath': 'dragon breath comet', 'line breath': 'dragon breath line', 'cone breath': 'dragon breath cone', 'lesser breath': 'lesser dragon breath',
         'blight srikes': 'blight strikes', 'inpiring killer': 'inspiring killer', 'soul keeper': 'undead retinue', 'tyrant': 'demoralizer'}    # the sheet's names
REWORDED = {'Reaper'}    # the mod words it otherwise, the effect is the same but for the notes
TAGS_LEFT_OUT = {'Forgotten Tome', 'Second Wind'}    # of the mod's own, for its other skills to find these by
# the clans' trees are one but for the clan's own element and weapons: one row, "X" for it, as in the sheet
CLANS = {'Disenchanter': 'disenchanter', 'Rune of Power': r'rune_of_power_\w+', 'Rune of Protection': r'rune_of_protection_\w+', 'Rune of Command': r'rune_of_command_\w+',
         'Rune of Creation': r'rune_of_creation_\w+', 'Forge Master': 'forge_master', 'Conjure Animated "X" Sword': r'conjure_\w+_sword', 'Impactful Animated Weapon': r'impactful_animated_weapon_\w+',
         'Conjure Animated "X"': 'conjure_(ice_glaive|storm_glaive|steel_hammer|lava_hammer)', 'Conjure Animated "X" 2': 'conjure_(ice_bow|storm_shield|steel_shield|lava_bow)',
         'Sharpened Conjure Weapon': r'sharpened_conjured_weapon_\w+', 'Reinforced Conjure Weapon': r'reinforced_conjured_weapon_\w+', 'Hurl "X"': 'hurl_(ice|lightning|boulder|flame)',
         'Sundering "X"': 'sundering_(ice|lightning|boulder_rock|flame)', 'Large "X"': 'large_ice_boulder|chain_lightning|large_boulder|large_flame',
         'Massive "X"': 'massive_ice_boulder|mass_chain_lightnning|massive_boulder|massive_flame', 'Unique Slot': 'freezing_boulder|stunning_lightning|concussive_boulder|impactful_flame',
         'Empowered "X"': r'empowered_throw_\w+'}
sentences = lambda t: [x for x in re.split(r'(?<=[.:])\s+', t) if x]
def as_clan(t):
    """A clan's text with "X" for what is its own"""
    t = re.sub(r'\b(Frost|Lightning|Physical|Fire) Damage', '"X" Damage', t); t = re.sub(r'(Rune of \w+): \w+', r'\1: "X"', t)
    t = re.sub(r'Hurl (Ice Boulder|Lightning|Boulder|Flame)', 'Hurl "X"', t); t = re.sub(r'(Tier I Animated) (?:\w+ )?Sword', r'\1 "X" Sword', t)
    return re.sub(r'(Tier II Animated) [\w ]+?(?=\.)', r'\1 "X"', t)
def of_clans(name, l):
    """The clans' texts [(clan, text)] as one: what most have, a number of another clan's in brackets behind it, and what else it has on a line of its own"""
    texts = collections.OrderedDict()
    for c, t in l: texts.setdefault(t, []).append(c)
    if len(texts) == 1: return l[0][1]
    if name == 'Sharpened Conjure Weapon': return ' '.join([x for x in sentences(l[0][1]) if all(x in sentences(t) for t in texts)] + ['Gain a unique effect.'])    # the sheet's words
    if name == 'Unique Slot': return '\n'.join(f"{'/'.join(sorted(c))} - {re.sub(r'^Hurl .X.(:| gains a)? ', '', t)}" for t, c in sorted(texts.items(), key=lambda x: sorted(x[1]))).replace('- base', '- Base')
    if len(texts) == len(l) > 2:    # nothing but what each has of its own beside the sentences most share
        n = collections.Counter(x for t in texts for x in sentences(t)); shared = [x for x in sentences(l[0][1]) if n[x] > len(l) / 2]
        return '\n'.join([' '.join(shared)] + [f"{c} - {' '.join(x for x in sentences(t) if x not in shared)}" for c, t in sorted(l)])
    most = max(texts, key=lambda t: len(texts[t])); out, more = most, []
    for t, c in texts.items():
        if t == most: continue
        A, B = (re.findall(r'\d+|\D+', x) for x in (most, t)); w = '/'.join(c)
        if [x for x in A if not x.isdigit()] == [x for x in B if not x.isdigit()]: out = ''.join(a if a == b else f'{a} ({w}: {b})' for a, b in zip(A, B))
        else:
            rest = [x for x in sentences(t) if x not in sentences(most) and not re.search(r':$', x)]
            if rest: more.append(f"{w} - {' '.join(rest)}")
    return '\n'.join([out] + more)

def flow(t):
    """A text of several lines with a full stop where a line that ends without one is followed by a new sentence; the game's own slips mended"""
    l = t.split('\n')
    t = '\n'.join(ended(x) if y[:1].isupper() or re.match(r'[+-] ?\d', y) else x for x, y in zip(l, l[1:] + ['']))
    t = re.sub(r'(?<=[a-z\d])\.(?=[A-Z])', '. ', t).replace('Damage damage', 'Damage').replace('its Turns cooldown', 'its cooldown')
    return re.sub(r'\.(\s*\.)+', '.', re.sub(r'\+ (?=\d)', '+', t))
def lines(t):
    """clean() and compact() of a text with lines of its own within a list's item: each of them another item, no new list"""
    return flow(compact(re.sub(r'\n(?!• )(?=[+-] ?\d)', '\n• ', clean(t))))
def hero_parts(s, k, own):
    """A skill as its rows: itself, or each ability it gives; own: the text the game shows when it is offered, before its ability's"""
    x = HERO['skills'][s].get(k)
    if not x: return []
    name, text = clean(x['n']), lines(x['d'] or (x['t'] if own else ''))
    if re.fullmatch(r'Unit gains: Undying\.', text): text = ''    # Life Rune: what that is, its ability tells
    text = ' '.join([text] * bool(text) + [ended(q) for q in x['s']])
    l = [hero_told(s, a) for a in x['a'] if a in ABIL['H' + s]]
    if 'Dragon Breath' in name:
        if not BREATH.search(l[0]['t'].replace('\n', ' ')): warn.append(f'{name}: its text no longer ends with the status effect')
        l[0]['t'] = BREATH.sub('', l[0]['t'].replace('\n', ' ')); l[0]['several'] = f"{l[0]['d'][0][0]} \"X\""
    upkeep = next((a['t'] for a in l if a['n'] == 'Increased Upkeep'), ''); l = [a for a in l if a['n'] != 'Increased Upkeep']
    if not l: return [{'n': name, 'c': '-', 'cd': '-', 'd': [], 'r': '-', 't': text, 'f': {}}]
    if len(l) == 1:
        a = l[0]
        if text: a['t'] = text
        elif own and a['c'] != '-' and a['n'] != name: a['t'] = f"{a['n']} - {a['t']}"    # Brawn Rune's Mighty Stomp
        a['n'] = name
    if upkeep: l[0]['t'] += ' ' + ended(upkeep)
    return l
def hero_told(s, slug): x = told('H' + s, slug); return {**x, 't': flow(x['t'])}
def hero_notes(o, n, k, first):
    """What neither text tells: (what goes on after "Same effect, ", what stands in brackets behind the text)"""
    says, behind = [], []
    for t in HERO['hidden'].get(k, []) if first else []: (behind if t[0] == '(' else says).append(t)
    bare = lambda x: {**x, 'f': {**x['f'], 'Tags': ', '.join(t for t in x['f'].get('Tags', '').split(', ') if t not in TAGS_LEFT_OUT)}}
    for t in unsaid(bare(o), bare(n), '') if o and n else []:
        t = re.sub(r'^now counts as (.+)$', lambda m: 'can no longer be refreshed' if m.group(1).lower() == "can't be refreshed" else f'is now a {m.group(1)} skill', t)
        behind.append(f'({t[:1].upper()}{t[1:]})')
    return says, behind
def hero_row(v, m, k, lead, h='', first=True, says=None, behind=None):
    """{n names, h colour, l [the section's own two columns] of both sides, v, m: the skill as told() has it, says, behind: notes}"""
    if says is None: says, behind = hero_notes(v, m, k, first)
    if v and m and m['n'] in REWORDED: v = {**v, 't': m['t']}
    return {'k': k, 'h': h, 'l': lead, 'v': v, 'm': m, 'says': says, 'behind': behind, 's': []}
def hero_rows(k, lead, h='', own=False):
    """The rows of a skill, one of each ability; the second and further ones without its level"""
    a, b = (hero_parts(s, k, own) for s in 'VM'); out = []
    for i in range(max(len(a), len(b))):
        v, m = (x[i] if i < len(x) else None for x in (a, b))
        out.append(hero_row(v, m, k, lead if not i else [['-', '-']] * 2, h, not i))
    return out
moved = lambda r: bool(r['says'] or r['behind'] or r['l'][0] != r['l'][1] or not r['v'] or not r['m'] or any(r['v'][x] != r['m'][x] for x in ('n', 'c', 'cd', 'd', 'r', 't')))

def giant_tree():
    out = []
    for name, ids in CLANS.items():
        found = [(HERO['trees'][k][2], k) for k, x in HERO['skills']['M'].items() if k in HERO['trees'] and HERO['trees'][k][1] == 'Giant King' and re.fullmatch('hs_(' + ids + ')', x['id'])]
        if len(found) not in (1, 4): warn.append(f'Giant King: {len(found)} skills for {name}')
        clan = {c: (c or '').split()[0] for c, _ in found if c}
        side = {}
        for s in 'VM':
            l = [(clan.get(c), hero_parts(s, k, False)[0]) for c, k in found]; x = {**l[0][1], 'n': name.removesuffix(' 2')}
            if len(l) > 1:
                x['t'] = of_clans(name, [(c, as_clan(p['t'])) for c, p in l])
                for q in ('c', 'cd', 'r'):
                    x[q] = '/'.join(dict.fromkeys(p[q] for _, p in l))
                    if '/' in x[q]: warn.append(f'Giant King: {name} differs by clan: {q} {x[q]}')
                if x['d']: x['d'] = [[sum(p['d'][0][0] for _, p in l), 'any']]; x['several'] = '/'.join(map(str, sorted({p['d'][0][0] for _, p in l}, reverse=True))) + ' "X"'
            side[s] = x
        notes = [hero_notes(hero_parts('V', k, False)[0], hero_parts('M', k, False)[0], k, True) for _, k in found]
        if any(n != notes[0] for n in notes): warn.append(f'Giant King: {name} has notes of its own by clan')
        out.append(hero_row(side['V'], side['M'], found[0][1], [['-', '-']] * 2, says=notes[0][0], behind=notes[0][1]))
    return out
def signature_rows(ruler):
    """A ruler's signature skills, one row where a second affinity or a clan has a version of its own"""
    versions = collections.OrderedDict()
    for k, (kind, at, aff) in HERO['signature'].items():
        if kind == ruler: versions.setdefault((skill_name(k), at, aff[0] if skill_name(k) != 'Primal Dragon' else ''), []).append(k)
    out = []
    for (name, at, aff), l in versions.items():
        l.sort(key=lambda k: len(HERO['skills']['M'][k]['id'])); k = l[0]    # shadow_frostbreath, before shadow_order_frostbreath
        need = [str((HERO['skills'][s].get(k) or {'u': {}})['u'].get(aff, '-')) for s in 'VM'] if ruler == 'Heroes' else ['-', '-']
        rows = hero_rows(k, [[n, at] for n in need], hue(aff) if aff else '', ruler in OWN_TEXT)
        if ruler == 'Giant King' and len(l) > 1:
            for r in rows: r['v']['t'], r['m']['t'] = as_clan(r['v']['t']), as_clan(r['m']['t'])
        if not any(map(moved, rows)) and any(moved(r) for q in l[1:] for r in hero_rows(q, [['-', '-']] * 2, '', ruler in OWN_TEXT)): warn.append(f'{ruler}: another version of {name} changed')
        out += rows
        if 'Forgotten Tome of' in name:    # its spells below it
            for n in re.findall(r'[A-Z][\w ]+?(?=\.)', re.search(r'abilities: (.+?) Every', rows[0]['m']['t'].replace('\n', ' ')).group(1)): out.append(hero_row(hero_told('V', n), hero_told('M', n), n, [['-', '-']] * 2, hue(aff)))
    return out
def ritual_row(old, new):
    """A ritual: what it costs as thralls (or mana, or souls)/casting points"""
    x = []
    for d, n in ((V, old), (M, new)):
        q = next((q for q in d['Spells'] if low(q['name']) == low(n)), None)
        if not q: return None
        c = [n for n, _ in costs(q['casting_cost'])] + [int(q['operation_point_cost'])]
        x.append({'n': clean(q['name']), 'c': '/'.join(map(str, c)), 'n_': c, 'cd': '-', 'd': [], 'r': '-', 't': lines(q['description']), 'f': {}})
        RITUALS.add(q['name'])
    return hero_row(*x, None, [['-', '-']] * 2, says=[], behind=[])
RITUALS = set()
def breath_rows():
    out = []
    for a in AFFINITY.values():
        x = []
        for s in 'VM':
            low_, high = (clean(t) for t in HERO['breath'][s][a])
            p, q = re.findall(r'\d+%|\D+|\d+', low_), re.findall(r'\d+%|\D+|\d+', high)
            x.append({'n': f'{a} Dragon Breath', 'c': '-', 'cd': '-', 'd': [], 'r': '-', 't': ''.join(i if i == j else f'{i}/{j}' for i, j in zip(p, q)), 'f': {}})
        out.append(hero_row(*x, None, [['-', '-']] * 2, hue(a), says=[], behind=[]))
    return out
def item_rows():
    """The weapons and other items whose own ability changed, those of the Item Forge apart"""
    side = lambda s, name, slug: {**hero_told(s, slug), 'n': name}
    out = [hero_row(hero_told('V', '0000048d0000036a'), hero_told('M', '0000048d0000036a'), None, [['-', '-']] * 2)]
    for name, slug in (("Spider Monarch's Leg", 'spider_monarchs_leg_ability_desiccated_spider_monarchs_leg_item_tier_4'), ('Wand of the Rising Undead', 'raise_undead_ability_wand_of_raise_undead_item_tier_1')):
        out.append(hero_row(side('V', name, slug), side('M', name, slug), None, [['-', '-']] * 2))
    ring = [next(i for i in J(d + '/HeroItems.json') if i['id'] == 'murder_ring_item_tier_3') for d in (args.vanilla, SITE + '/Data/EN')]
    x = [[clean(ABIL[s][a['slug']]['name']) for a in i['ability_slugs']] for s, i in zip('VM', ring)]
    out.append(hero_row(*({'n': 'Murder Ring', 'c': '-', 'cd': '-', 'd': [], 'r': '-', 't': 'Grants: ' + ' '.join(n + '.' for n in l), 'f': {}} for l in x), None, [['-', '-']] * 2))
    return [r for r in out if moved(r)]

# what a ruler has besides its skills, which the game nowhere tells in one place: the sheet's words with the game's numbers
RULERS = {'Wizard King': 'Channeling Ritual, All Conduits grant +{0} Mana, Hero Skills.', 'Champion': 'Command, +20% XP, +100 Relations with Free Cities, Hero Skills.',
          'Dragon Lord': 'Dragon Hoard, 30 Gold Upkeep, Hero Skills and Signature Skills.', 'Eldritch Sovereign': 'Thralls, Rituals, 5 Mana Upkeep, Hero Skills and Signature Skills.',
          'Storm Giant King': '+{0} Food +{1} Mana per Coastal/Water/River province, Hero Skills and Signature Skills.', 'Frost Giant King': '+{0} Mana per Snow/Ice province, Hero Skills and Signature Skills.',
          'Rock Giant King': '+{0} Production per Mountain/Stalagmite province, Hero Skills and Signature Skills.', 'Fire Giant King': '+{0} Production per Lava/Lava Chasm province, Hero Skills and Signature Skills.',
          'Elder Vampire': "Thralls, Rituals, XP Drain, 5 Gold Upkeep, Hero and Signature Skills.\nFaction is immune to Sunless terrain's penalties to City Stability and Morale.", 'Heroes': '-'}
PROTECTION = {'Shock': 'SH', 'Frost': 'FR', 'Fire': 'F', 'Physical': 'PH', 'Spirit': 'S', 'Blight': 'B'}
def base_rows():
    """[name, both sides' cells, Evolved's marks, both texts]"""
    out = []
    for n, t in RULERS.items():
        a, b = (HERO['base'][s][n] for s in 'VM')
        cells = lambda x: ['-', '-', str(x['def']), str(x['res']) + (f" ({' '.join(f'{i} {PROTECTION[k]}' for i, k in x['prot'])})" if x['prot'] else ''), str(x['status']), str(x['hp']), str(x['mv'])]
        marks = ['', '', level([a['def']], [b['def']]), level([a['res']], [b['res']]) or 'e' * (a['prot'] != b['prot']), *(level([a[q]], [b[q]]) for q in ('status', 'hp', 'mv'))]
        out.append({'n': n, 'c': [cells(a), cells(b)], 'k': marks, 't': [t.format(*x['income']) for x in (a, b)]})
    return out
def hero_groups():
    """The sheet's sections, each [title, the names of its two own columns, rows]; a ruler's, the heroes' and the shop's skills all, of the classes and items what changed"""
    trees = collections.defaultdict(list)
    for k, (kind, name, _) in HERO['trees'].items(): trees[name].append(k)
    free = lambda k: [['0' if skill_name(k) in FREE else '1', '-']] * 2
    dash = [['-', '-']] * 2
    every = {'CHAMPION': [r for k in trees['Champion'] for r in hero_rows(k, free(k))], 'WIZARD KING': [r for k in trees['Wizard King'] for r in hero_rows(k, free(k))],
             'DRAGON LORD': [r for k in trees['Dragon Lord'] for r in hero_rows(k, dash)] + breath_rows() + signature_rows('Dragon Lord'),
             'ELDRITCH SOVEREIGN': [r for k in trees['Eldritch Sovereign'] for r in hero_rows(k, free(k))] + [hero_row(hero_told('V', 'Eldritch Mind Control'), hero_told('M', 'Eldritch Mind Control'), None, [['0', '-']] * 2)] + signature_rows('Eldritch Sovereign'),
             'GIANT KING': giant_tree() + signature_rows('Giant King'), 'ELDER VAMPIRE': [r for k in trees['Elder Vampire'] for r in hero_rows(k, dash)] + signature_rows('Elder Vampire'),
             'HEROES': signature_rows('Heroes') + [r for k in HERO['affinity'] for r in hero_rows(k, dash)], 'SHOPS': [r for k in HERO['shop'] for r in hero_rows(k, dash)], 'WEAPONS': item_rows()}
    out, base = [], {r['n']: r for r in base_rows()}
    elsewhere = {low(n): said for title, _, l in ORDER['heroes'] for new, old, *said, _ in l for n in (new, old)}    # Execute, which only Warrior lists
    for title, heads, l in ORDER['heroes']:
        if title == 'BASE STATS': out.append([title, heads, [{**base[new], 's': said, 'h': 'h-' + colour} for new, old, *said, colour in l]]); continue
        rows = []
        have = every[title] if title in every else [r for k in trees[title.title()] for r in hero_rows(k, dash) if moved(r)]
        for new, old, *said, colour in l:
            want = {low(x) for x in (new.replace(' X', ' "X"'), old)}; want |= {ALIAS[x] for x in want if x in ALIAS}
            r = next((r for r in have if want & {low(x['n']) for x in (r['v'], r['m']) if x}), None)
            if 'Ritual' in new or new in ('Enthrall Population', 'Thrall Effigy'):    # a ritual's name is also that of the skill that gives it, which stands first
                r = r or ritual_row(old, new)
            if not r: warn.append(f'{title}: {new} of the sheet has no change in the game or is not in it'); continue
            if r in have: have.remove(r)
            if r['h'] not in ('', 'h-' + colour) and title != 'ELDER VAMPIRE': warn.append(f"{title}: {new} has another colour in the sheet: {colour}, {r['h']}")
            rows.append({**r, 's': said, 'h': 'h-' + colour})
        if title in ('ELDRITCH SOVEREIGN',): put_before(rows, [r for r in have if r['m']['n'].startswith('Eldritch Caster')], 'Forgotten Tome Mastery'); have = [r for r in have if not r['m']['n'].startswith('Eldritch Caster')]
        for r in have:
            if title == 'HEROES':    # the affinity skills of later DLCs, which the sheet leaves out; what changed in them is an ability of a unit's or Misc's
                if moved(r) and r['m']['n'] not in ELSEWHERE | {(x['m'] or x['v'])['n'] for _, q in ability_groups for x in q}: warn.append(f"HEROES: changed but not listed: {r['m']['n']}")
                continue
            rows.append({**r, 's': elsewhere.get(low((r['m'] or r['v'])['n']), [])}); added.append(f"{title.title()} {(r['m'] or r['v'])['n']}")
        for r in rows: r['h'] = r['h'] or 'h-' + l[0][-1]
        out.append([title, heads, rows])
    return out
def hidden_changes():
    """What differs beneath a skill, where the skill's row shows no change"""
    shown = {low((r['m'] or r['v'])['n']) for title, _, l in hero_sections if title != 'BASE STATS' for r in l if moved(r)} | {low((r['m'] or r['v'])['n']) for _, l in ability_groups for r in l}
    for k, l in HERO['silent'].items():
        name = next((n for n, ids in CLANS.items() if re.fullmatch('hs_(' + ids + ')', HERO['skills']['M'][k]['id'])), skill_name(k)).removesuffix(' 2')
        if low(name) not in shown and name != 'Spreading Wildgrowth':    # that one: Hostile Wildgrowth's new text, whose own row tells it
            warn.append(f"{name}: changed beneath, which its row doesn't tell: {', '.join(l)}")
def put_before(rows, new, name):
    i = next(i for i, r in enumerate(rows) if r['m']['n'] == name); rows[i:i] = sorted(new, key=lambda r: r['m']['n'])
    added.extend('Eldritch Sovereign ' + r['m']['n'] for r in new)
def hero_cells(r):
    """[name, its section's two columns, cost, CD, DMG, range, effect] of both sides, a blank side None"""
    v, m = r['v'], r['m']; hit = lambda x: x.get('several') or dmg_text(x['d']).replace('X', ' "X"') if x['d'] else '-'
    side = lambda x, l: [*l, x['c'], x['cd'], hit(x), x['r']]
    if not v or not m:
        x = v or m; k = 'r' if v else 'a'; cells = [([[k, x['n']]], '')] + [(s, '') for s in side(x, r['l'][0 if v else 1])] + [([[k, x['t']]], '')]
        return (cells, [([['r', x['n']]], '')] + [('-', '')] * 6 + [([['r', 'Removed.']], '')]) if v else (None, cells)
    n = lambda s: int(s) if s.isdigit() else 0
    kind = 'e' if v['c'] != m['c'] else ''
    if 'n_' in v: kind = level(v['n_'], m['n_'])
    turns = 'e' if 'Once' in (v['cd'], m['cd']) and v['cd'] != m['cd'] else level([n(v['cd'])], [n(m['cd'])])    # the sheet's orange for once per battle to a cooldown
    marks = [level([n(r['l'][0][0])], [n(r['l'][1][0])]), '', kind, turns, damage_level(v['d'], m['d']), level([n(v['r'])], [n(m['r'])])]
    p, q = line_diff(v['t'], m['t'])
    if sum(len(t) for f, t in q if f) > .7 * len(m['t']): p, q = [[1, v['t']]], [[1, m['t']]]
    paint = lambda k, l: [[k if f else '', s] for f, s in l]
    p, q = paint('r', p), paint('a', q)
    if r['says'] and v['t'] == m['t'] and not r['behind']: q = [['e', 'Same effect, ' + ', '.join(r['says']) + '.']]
    else:
        for t in [f"({t[:1].upper()}{t[1:]})" for t in r['says']] + r['behind']: q += [['', ' '], ['e', t]]
    a, b = ([[int(v['n'] != m['n']), x['n']]] for x in (v, m))
    return [(paint('r', a), '')] + [(s, '') for s in side(v, r['l'][0])] + [(p, '')], [(paint('a', b), '')] + list(zip(side(m, r['l'][1]), marks)) + [(q, '')]

# ------------------------------------------------------------------ the governors and ambitions
GOVERN = json.loads(re.sub(r'\[/?hyperlink[^\]]*\]', '', open(HERE + '/cache/governance.json', encoding='utf-8').read()).replace('<br></br>', '<br>').replace('<br>', '<br></br>'))    # governance.py
def governor_levels(s):
    """{name and level: its text}; the Giant King's four differ in their clan's giants only: "X\""""
    out = collections.defaultdict(list)
    for _, n, l in GOVERN['governors'][s]:
        for i, t in enumerate(l):
            t = ended(flow(compact(clean(t)))).replace('+5 Combat Casting Points. +5 World Map Casting Points.', '+5 Combat and World Map Casting Points.') \
                .replace('+5 Combat Casting Points.\n+5 World Map Casting Points.', '+5 Combat and World Map Casting Points.')    # and the game's own "Each Mine grant +5", "grants 2 Food"
            out[f'{clean(n)} {i + 1}'].append(re.sub(r'(?<=grants )(?=\d)', '+', re.sub(r'^(Each \w+) grant (?=\+)', r'\1 grants ', t)))
    for n, l in out.items():
        if len(set(l)) > 1:
            l[:] = [re.sub(r'\b\w+(?= Giant units)', '"X"', t) for t in l]
            if len(set(l)) > 1: warn.append(f'{n}: more than its giants differ')
    return {n: l[0] for n, l in out.items()}
def ambition_line(t, room=615):
    """One of an ambition's lines, shorter as the sheet writes it where it would not fit, else broken behind its first sentence"""
    t = re.sub(r'(\w+) Units, (\w+) Units, (\w+) Units, and (?=\w+ Units)', r'\1, \2, \3, and ', t)
    for a, b in ((r'\bDefense\b', 'DEF'), (r'\bResistance\b', 'RES'), (r'\bHit Points\b', 'HP'), (r'\bbase (?=Unit Upkeep)', '')):
        if wide(t) > room and wide(re.sub('.*\\. (?=Reward: )', '', t)) > room: t = re.sub(a, b, t)
    if wide(t) <= room: return t
    if '. ' not in t: warn.append(f'an ambition\'s sentence longer than its column: {t}'); return t
    return t.replace('. ', '.\n', 1)
def ambition_texts(s):
    """{name and Major or Minor: its text}, as the sheet has them: what to do and the Renown, then what the hero gets on its own line; a mere passive's name follows on the first (the maintainer, 2026-12-26, of Demolitionist)"""
    out = {}
    for n, l in GOVERN['ambitions'][s]:
        for a in l:
            bare = [ended(clean(name)) for name, text in a['rewards'] if re.fullmatch(r'Unit has:?', clean(text))]
            gives = [ended(flow(compact(clean(text)))) for _, text in a['rewards'] if not re.fullmatch(r'Unit has:?', clean(text))]
            out[f"{clean(n)} {a['type'].title()}"] = '\n'.join(ambition_line(x) for x in [f"{ended(flow(compact(clean(a['text']))))} Reward: {a['renown']} Renown{' (repeatable)' * a['repeatable']}.{''.join(' ' + x for x in bare)}", *'\n'.join(gives).split('\n')] if x)
    return out
def governance_groups():
    """[[section, [{n: names, v, m: effects}]]]"""
    out, seen = [], set(); have = {'Governors': governor_levels, 'Ambitions': ambition_texts}
    def row(name, v, m, said=()):
        if v and m and ' in army have:' in v: m = m.replace(' in army gain:', ' in army have:')    # the same
        p, q = line_diff(v or '', m or '')
        whole = lambda l, t: sum(len(x) for f, x in l if f) > .7 * len(t or '')
        if whole(p, v) and whole(q, m) and '\n' not in v + m: p, q = [[1, v]], [[1, m]]    # another effect
        p, q = ([[k if f else '', x] for f, x in l] for k, l in (('r', p), ('a', q))); said = [x for x in said if x]
        if g == 'Governors': p, q = (fill(lay(l, x, 615, False, JOINTS), x, 615) for l, x in ((p, said), (q, said[::-1])))    # of 621 px, no padding on the right
        one, two = (''.join(t for _, t in l) for l in (p, q))
        if '\n' in two and '\n' not in one and one.endswith(' ' + two.split('\n')[1]):    # broken alike on both sides
            p[-1][1] = p[-1][1][:-len(two.split('\n')[1]) - 1] + '\n' + two.split('\n')[1]
        return {'n': [name if v else '', name if m else ''], 'v': p, 'm': q}
    for g, l in ORDER['governance']:
        v, m = have[g]('V'), have[g]('M'); rows = []
        for new, old, *said in l:
            seen.add(new)
            if new in v or new in m: rows.append(row(new, v.get(new), m.get(new), said))
            else: warn.append(f'Governance: of the sheet, not in the game: {new}')
        for n in dict.fromkeys([*m, *v]):
            if n not in seen: rows.append(row(n, v.get(n), m.get(n))); added.append(f'{g[:-1].lower()} {n}')
        out.append([g, rows])
    for n, l in GOVERN['silent'].items(): warn.append(f"Governance, no text tells it: {n}: {', '.join(l)}")
    return out

# ------------------------------------------------------------------ the world map and the mechanics: the sheet's Misc, over two tabs
MISC = json.loads(re.sub(r'\[/?hyperlink[^\]]*\]', '', open(HERE + '/cache/misc.json', encoding='utf-8').read()))    # misc.py
def statements(t):
    """A text of the game, each statement a line of its own, ended with a full stop"""
    return '\n'.join(ended(flow(re.sub(r'^• *', '', x))) for x in clean(t).split('\n') if x.strip(' •'))
def headed(l, room):
    """packed(), but what opens a list ("A City with 3 Provinces adjacent to this Landmark gain:") begins a line"""
    out, part = [], []
    def close():
        if not part: return
        if out: out.append(['', '\n'])
        out.extend(packed([list(x) for x in part], room, True)); part.clear()
    text = ''.join(t for _, t in l)
    starts = [i for i, x in zip([0] + [m.end() for m in re.finditer('\n', text)], text.split('\n')) if x.endswith(':')]
    n = 0
    for k, t in l:
        while t:
            cut = next((i for i in starts if n < i <= n + len(t)), None)
            if cut is None: part.append([k, t]); n += len(t); break
            head, t = t[:cut - n], t[cut - n:]; n = cut
            part.append([k, head[:-1]]); close()    # without its line break
        else: continue
    close(); return [x for x in out if x[1]]
def misc_groups(tab):
    """[[section, [{n: names, h: colour, v, m: effects}]]]"""
    out = []
    for g, l in MISC[tab]:
        rows = []
        for r in l:
            v, m = (statements(t) if '<' in t else t for t in r['t'])
            if g == 'Map' and r['n'][1].endswith(' Materials'):
                p, q = ([[int(x not in y.split(', ')), x + (', ' if i < t.count(', ') else '')] for i, x in enumerate(t.split(', '))] for t, y in ((v, m), (m, v)))    # a list of terrains
                for l in (p, q):
                    under = next((i for i, x in enumerate(l) if x[1].startswith('Underground')), 0)
                    if under and wide(''.join(x for _, x in l)) > 612: l[under - 1][1] = l[under - 1][1][:-1] + '\n'    # too long for a line: the underground ones on their own
            elif g == 'Events' and (k := re.match(r'.*: unlocks the |Obtain the ', v)) and m.startswith(k[0]): p, q = ([[0, k[0]], [1, t[k.end():]]] for t in (v, m))    # another reward
            elif re.fullmatch(r'[\d/+]+', v): p, q = word_diff(v, m, r'\d+|\D+')
            else: p, q = line_diff(v, m)
            share = lambda l, t: sum(len(x) for f, x in l if f) / (len(t) or 1)
            if '%' not in v + m and v and m and g != 'Events' and share(p, v) > .6 and share(q, m) > .6 and not re.search(r'\d.*\d', v) or r['n'][1].startswith('Alignment Agenda'): p, q = [[1, v]], [[1, m]]    # another effect
            v, m = ([[k if f else '', x] for f, x in l] for k, l in (('r', p), ('a', q)))
            headed_ = (lambda l, room: fill(lay(l, [], room, False), [], room)) if g == 'Events' else headed
            rows.append({'n': r['n'], 'h': 'h-' + r['h'] if r['h'] in ('grey', 'red', 'blue', 'green', 'purple') else hue(r['h']), 'v': v and headed_(v, 612), 'm': m and headed_(m, 612)})    # of 621 px
        out.append([g, rows])
    return out

# ------------------------------------------------------------------ the city structures
CITY, CITY_TREE = json.loads(re.sub(r'\[/?hyperlink[^\]]*\]', '', open(HERE + '/cache/structures.json', encoding='utf-8').read())), J(SITE + '/Data/GEN/CityTreeLinks.json')    # structures.py: what the dump lacks; citytree.py: what players can build
BUILDINGS = {s: {str(x['resid']): x for x in d['StructureUpgrades'] if not x['is_sector_upgrade']} for s, d in (('V', V), ('M', M))}
LINES = {'gold': 'Gold', 'mana': 'Mana', 'knowledge': 'Knowledge', 'food': 'Food', 'structureprod': 'Production', 'unitprod': 'Draft', 'happiness': 'City Stability', 'coastal': 'Coastal',
         'lava': 'Lava', 'trade_route_upgrade': 'Trade', 'townhall': 'Town Hall', 'special': 'Cultural', 'fortification': 'Defensive', 'affinity': 'Affinity', 'tome': 'Tomes'}
PAID = {'Embalmedsacrifice': ' ES', 'War Spoils': ' WS', 'Wonderstone': ' W'}    # not Gold: ES as in the sheet
RES = 'Food|Production|Draft|Gold|Mana|Knowledge|Imperium|City Stability|Astral Echoes'
BESIDE = r'\+\d+ (?:Province Annex Range|Vision Range|Fortification Health|Spell Slot)'
# what the sheet leaves out: the kind of a defensive structure, and what any wall does
KIND_LINE = re.compile(r'(Wall|Battlement|Support|Tower) Structure|A Wall Structure in a City forces enemies to enter a siege when attacking the city\.')
CONCEPTS = {x['name']: clean(re.sub(r'\[/?hyperlink[^\]]*\]', '', x['description'] or '')) for x in J(SITE + '/Data/EN/concept_tooltips.json').values() if x.get('name')}
# the mod's words for the same: both name the Coast and the Underground Water
SAME_WORDS = {"Seafarers' Guild": (r'income per Coast or (Water|Underground Lake) province', 'per Coast or Underground Lake')}
def listing(l, last=' and '): return ', '.join(l[:-1]) + last + l[-1] if len(l) > 1 else l[0]
def granted(t):
    """A passive the mod's guilds give, by what it does, as the sheet has it: "Units produced in this City: +1 Defense and +1 Resistance (Reinforced Armor)" """
    m = re.fullmatch(r'Grants ([\w ]+) to units produced in this City', t)
    x = m and re.match(r'Unit (?:costs|gains) (.+?) due to being produced', CONCEPTS.get(m.group(1), ''))
    return f'Units produced in this City: {x.group(1)} ({m.group(1)})' if x else t
def city_text(d, p, first=()):
    """A structure's description (d) and the effects the game predicts (p) as one, as the sheet writes them: what it yields on one line, those of first (the
    structure it takes the place of) before its own, then the rest in the game's words; of p only what d doesn't say"""
    flat, beside, per, unlock, rest = [], [], [], [], []
    def sort(t, seen=None):
        """Put a line where it belongs; seen: the description, to leave out what it says already"""
        t = t.rstrip(':.')
        said = lambda *x: seen is not None and all(y in seen for y in x)
        if m := re.fullmatch(rf'([+-]?\d+) ({RES})(?: income)?', t):
            if not said(f'{int(m[1]):+d} {m[2]}'): flat.append((int(m[1]), m[2]))
        elif m := re.fullmatch(rf'([+-]\d+) ({RES}) (?:income )?per (.+)', t):
            if not said(f'{m[1]} {m[2]}'): per.append((m[1], m[2], m[3]))
        elif m := re.fullmatch(r'\+?(\d+) (World Map|Combat) Casting Points?( and Combat Casting Points)?', t):
            if not said('Casting Points'): beside.extend((f'+{m[1]}', x) for x in ([m[2]] if not m[3] else ['Combat', 'World Map']))
        elif re.fullmatch(BESIDE, t): beside.append(t)
        elif m := re.fullmatch(r'Unlocks? (?:the )?(.+?)( in [Cc]ombat)?', t):
            if not said(m[1]): (rest if seen is None else unlock).append(t)
        elif m := re.fullmatch(r"Grants ([\w' ]+?) to every Friendly Unit inside this Domain", t):
            if not said(m[1]): rest.append(t)
        else: rest.append(granted(t))
    d = [l for l in clean(d).split('\n') if l and not KIND_LINE.fullmatch(l)]; listed, under = [], False
    for l in d:
        bare = re.sub('^• ', '', l)
        if l == bare and not l.endswith(':'): under = False
        if m := re.fullmatch('Per (.+):', bare): under = m[1]
        elif isinstance(under, str) and re.fullmatch(rf'\+\d+ ({RES})( income)?', bare): listed.append(re.sub(' income$', '', bare) + f' income per {under}')    # +5 Production, +3 Knowledge income per Lava province
        elif isinstance(under, str): listed.append(bare)
        elif bare.endswith(':'): under = True; listed.append(bare)
        elif under: listed[-1] += f' {ended(bare)}'
        else: listed.append(bare)
    for l in listed: rest.append(l) if ':' in l else sort(l)
    whole = ' '.join(listed)
    for l in clean(p).split('\n'):
        if l and not KIND_LINE.fullmatch(re.sub('^• ', '', l)): sort(re.sub('^• ', '', l), whole)
    flat.sort(key=lambda x: first.index(x[1]) if x[1] in first else len(first))
    casting = [x for x in beside if isinstance(x, tuple)]
    if len(casting) == 2 and casting[0][0] == casting[1][0]: casting = [(casting[0][0], 'Combat and World Map')]
    line = [', '.join(f'{n:+d} {r}' for n, r in flat) + ' income'] if flat else []
    line += [x for x in beside if not isinstance(x, tuple)] + [f'{n} {x} Casting Points' for n, x in casting]
    each = collections.OrderedDict()    # +5 Gold & Mana income per ..., +5 City Stability income per Conduit & Research Post, as in the sheet
    for n, r, x in per: each.setdefault((n, r), []).append(x)
    of = collections.OrderedDict()
    for (n, r), x in each.items(): of.setdefault(' & '.join(x), collections.OrderedDict()).setdefault(n, []).append(r)
    line += [', '.join(f"{n} {listing(r, ' & ')}" for n, r in l.items()) + f' income per {x}' for x, l in of.items()]
    if flat and list(each) == [(f'{n:+d}', r) for n, r in flat] and len(of) == len({n for n, _ in flat}) == 1: line[0] = f"{flat[0][0]:+d} {listing([r for _, r in flat], ' & ')} income"    # Material Refinery
    if len(line) > 1 and ' & ' in line[0] and wide(', '.join(line) + '.') > 551 >= wide(', '.join(line).replace(' income', '', 1) + '.'): line[0] = line[0].replace(' income', '')
    ranks = [re.fullmatch(r'\+1 Starting Rank to every (.+)', t) for t in rest]
    if sum(map(bool, ranks)) > 1:
        i = next(i for i, m in enumerate(ranks) if m); who = [m[1] for m in ranks if m]
        who = listing(sorted(re.sub(' Unit$', '', w) for w in who)) + ' Unit' * all(w.endswith(' Unit') for w in who)
        rest = [t for t, m in zip(rest[:i], ranks[:i]) if not m] + ['+1 Starting Rank to every ' + who] + [t for t, m in zip(rest[i:], ranks[i:]) if not m]
    if rest and unlock and not rest[0].startswith('City gains'): rest, unlock = rest + unlock, []    # Temple of the Pyre, as in the sheet; not the Beacon of Valor
    t = '\n'.join(ended(x) for x in ([', '.join(line)] if line else []) + unlock + rest)
    t = re.sub(r'(?:, allowing (?:you|friendly)|, which allows your) [^.]*', '', t)    # what the Item Forge, Teleportation Circle and Recall Ruler are, left out in the sheet
    t = re.sub(r'\b1 stacks\b', '1 stack', t)
    return re.sub(r'([+-]\d+ [\w ]+?) (for each [^.\n]+)\. ([+-]\d+ [\w ]+?) \2\.', r'\1, \3 \2.', t)    # Stormport
def packed(l, room, heads=False):
    """The runs of a text whose lines are its statements, as many of them on a line as fit; one too long for a line is broken after a sentence or colon, one
    of its sentences too long as lay() does; heads: a heading stays with what it opens"""
    text = ''.join(t for _, t in l); parts = []    # [statement or a part of one, whether it begins a line]
    for x in text.split('\n'):
        if wide(x) <= room: parts.append([x, 0]); continue
        for y in re.split(r'(?<=[.:]) ', x):
            if wide(y) <= room: parts.append([y, 0])
            else: parts += [[z, 1] for z in lay([['', y]], [], room, False, (*JOINTS, 'or', 'from'))[0][1].split('\n')]
    yields = [bool(re.fullmatch(rf'[+-]?\d+ ({RES})( income)?\.', x)) for x, _ in parts]
    for i in range(len(parts) - 1, 0, -1):    # "+10 Food. +10 Draft. +5 City Stability." stay together
        if yields[i] and yields[i - 1] and wide(parts[i - 1][0] + ' ' + parts[i][0]) <= room: parts[i - 1][0] += ' ' + parts.pop(i)[0]
    for i in range(len(parts) - 1, 0, -1):
        if heads and parts[i - 1][0].endswith(':') and not parts[i][1] and wide(parts[i - 1][0] + ' ' + parts[i][0]) <= room: parts[i - 1][0] += ' ' + parts.pop(i)[0]
    out = parts[0][0]
    for x, own in parts[1:]: out += ('\n' if own or wide(out.split('\n')[-1] + ' ' + x) > room else ' ') + x
    assert len(out) == len(text) and out.replace('\n', ' ') == text.replace('\n', ' '), (text, out)
    r, n = [], 0
    for k, t in l: r.append([k, out[n:n + len(t)]]); n += len(t)
    return r
def worded(a, b):
    """The vanilla text with the mod's capitals: This city, This City"""
    p, q = re.findall(r'\w+|\W+', a), re.findall(r'\w+|\W+', b)
    for op, i, j, k, _ in difflib.SequenceMatcher(None, [w.lower() for w in p], [w.lower() for w in q], autojunk=False).get_opcodes():
        if op == 'equal': p[i:j] = q[k:k + j - i]
    return ''.join(p)
def city_flat(x): return re.findall(rf'[+-]\d+ ({RES}) income(?! per)', clean(x['prediction_description']))
def city_effect(s, rid):
    x, more = BUILDINGS[s][rid], CITY['structures'].get(rid, {}); links = CITY_LINKS.get(rid, {})
    d, p = x['description'], x['prediction_description']
    if s == 'M': d = more.get('text', d)
    if more.get('alone', [0, 0])[s == 'M']: p = ''
    if s == 'M':
        for r, (a, b) in more.get('income', {}).items():
            p, n = re.subn(rf'\{a:+d}(?= (?:<[^>]*> ?)*{r}(?:<[^>]*>)* income)', f'{b:+d}', p)
            if n != 1: warn.append(f"Structures: {x['name']}: no {a:+d} {r} to replace")
    return city_text(d, p, [r for o in links.get('replaces', []) if o in BUILDINGS[s] for r in city_flat(BUILDINGS[s][o])])
def tome_hue(t):
    """The colour of what a tome gives: its primary affinity's, the first the game lists, also where the sheet has another (the maintainer, 2026-12-26: "I want to
    follow Primary affinities"); of a tome of none (a pact) or all six (Cosmos) as in Tomes"""
    a = affinities(t)
    if 0 < len(a) < 3: return hue(a[0])
    return next((x.get('h') or TINT.get(x['n']) or hue(x['c'] or x['g']) for _, g in tome_groups for x in g if low(x['n']) == low(tome_label(t['name'], a))), 'h-grey')
def beside(l, h, tier, tier_of):
    """Where a row of that colour goes in a list sorted by colour, then by tier"""
    same = [i for i, o in enumerate(l) if o['h'] == h]; upto = [i for i in same if 0 < tier_of(l[i]['rid']) <= tier]
    return max(upto) + 1 if upto else min(same, default=len(l))
CITY_LINKS = {x['resid']: x for x in CITY_TREE['structures']}
def city_label(rid):
    """(what stands in brackets behind its name, the colour of its name)"""
    x = CITY_LINKS.get(rid, {}); names = [CITY['cultures'][k] for k in x.get('cultures', [])]
    if names:
        main = names[0].split()[0]
        return names[0] if len(names) == 1 else main, hue(main)
    if x.get('tome'): return '', tome_hue(TOME_BY[x['tome']])
    return '', hue(clean(BUILDINGS['M'][rid]['name']).split()[0]) if x.get('line') == 'affinity' else 'h-grey'
TOME_BY = {str(t['resid']): t for t in M['Tomes']}
def city_row(rid, name=None, label=None, reword=lambda t: t):
    more = CITY['structures'].get(rid, {}); gone = more.get('removed'); own, h = city_label(rid); label = own if label is None else label
    def figures(s):
        x = BUILDINGS[s][rid]; c = {r: n for n, r in costs(x['cost'])}; other = [r for r in c if r not in ('Gold', 'Mana', 'Production')]
        if len(other) > 1 or other and ('Gold' in c or other[0] not in PAID): warn.append(f"Structures: {x['name']}: a cost without a column: {c}")
        boost = re.findall(r'(?:Build|Have) (\d+) (\w+)', clean(x.get('boost_requirements')))
        if bool(boost) != bool((x.get('boost_requirements') or '').strip()): warn.append(f"Structures: {x['name']}: a Boost told otherwise: {clean(x.get('boost_requirements'))}")
        gold = c.get('Gold') or (c[other[0]] if other else 0)
        return [[gold], [c.get('Mana', 0)], [c.get('Production', 0)], [int(n) for n, _ in boost]], [f"{gold or '-'}{PAID[other[0]] if other else ''}", str(c.get('Mana') or '-'), str(c.get('Production') or '-'), ' '.join(f'{n} {k}' for n, k in boost) or '-']
    (a, v), (b, m) = figures('V'), figures('M'); marks = [level(x, y) or ('e' if p != q else '') for x, y, p, q in zip(a, b, v, m)]
    names = [f"{name or clean(BUILDINGS[s][rid]['name'])}" + (f' ({label})' if label else '') for s in 'VM']
    names = [[['', n]] for n in names]
    if 'affinity' in more:
        i, j = more['affinity']; names = [n + [['', ' ('], [k if i != j else '', str(x)], ['', ' affinity)']] for n, x, k in zip(names, (i, j), 'ra')]
    t, w = (re.sub(*SAME_WORDS.get(clean(BUILDINGS['M'][rid]['name']), ('^', '')), reword(city_effect(s, rid))) for s in 'VM'); t = worded(t, w)
    t, w = (re.sub(rf'([+-]\d+) ({RES}) & ({RES}) (?=income per)', lambda m: f'{m[1]} {m[2]}, {m[1]} {m[3]} ' if re.search(rf'{re.escape(m[1])} {m[2]}, [+-]\d+ {m[3]} income per', y) else m[0], x) for x, y in ((t, w), (w, t)))    # Volcanologists' Guild
    if BUILDINGS['V'][rid].get('requirement_description') != BUILDINGS['M'][rid].get('requirement_description'): warn.append(f"Structures: {names[1][0][1]}: another requirement")
    if more.get('silent'): warn.append(f"Structures, no text tells it: {names[1][0][1]}: {', '.join(more['silent'])}")
    p, q = line_diff(t, w); p, q = ([[k if f else '', x] for f, x in l] for k, l in (('r', p), ('a', q)))
    if m2 := re.fullmatch(rf'([+-]\d+ (?:{RES}))((?:, (?:{RES}))*) & ({RES})( per .+)', t):    # Seafarers' Guild: more of the same list
        same = m2[1] + m2[2] + ', ' + m2[3]
        if w.startswith(same + ', '): p, q, x = [['', t]], [['', same + ', ']], w[len(same) + 2:]; i = x.index(' per '); q += [['a', x[:i]], ['', m2[4]], ['a', x[i + len(m2[4]):]]]; assert x[i:].startswith(m2[4])
    if gone: names = [[['r', n[0][1]]] for n in names]; p, q, m, marks = [['r', t]], [['r', 'Removed.']], ['-'] * 4, [''] * 4
    elif more.get('needs'): q = after(q, w.index('.') + 1, f"(Now requires {listing([clean(BUILDINGS['M'][o]['name']) for o in more['needs']])})")
    p, q = (packed(l, 551) for l in (p, q))    # of 561 px
    return {'rid': rid, 'n': names, 'h': h, 'c': [v, m], 'k': marks, 'v': p, 'm': q}
def city_roots():
    """{name: row} of the Throne and Town Hall I"""
    out = {}
    names = {'Structure Production': 'Production', 'Unit Production': 'Draft', 'Happiness': 'City Stability'}
    text = lambda x: ', '.join([', '.join(f'{v:+d} {names.get(r, r)}' for r, v in x[1]) + ' income'] + [f'+{x[2]} Fortification Health'] * bool(x[2])) + '.'
    for a, b in zip(*(CITY['roots'][s] for s in 'VM')):
        p, q = line_diff(text(a), text(b))
        out[low(clean(b[0]))] = {'rid': '', 'n': [[['', clean(x[0])]] for x in (a, b)], 'h': 'h-grey', 'c': [['-'] * 4] * 2, 'k': [''] * 4, 'v': [['r' if f else '', x] for f, x in p], 'm': [['a' if f else '', x] for f, x in q]}
    return out
def city_groups():
    """[[section, [rows]]], the sheet's, with what it lacks after its kin: those of the structure it takes the place of, its culture's or its tome's affinity's"""
    out, seen, roots = [], set(), city_roots()
    named = collections.defaultdict(list)
    for rid in [*CITY_LINKS, *(k for k, x in CITY['structures'].items() if x.get('removed'))]: named[low(clean(BUILDINGS['M'][rid]['name']))].append(rid)
    def one(rids):
        """One row for what each sub-culture has its own of, as the sheet has the Paragon Quarters"""
        if len(rids) == 1: return city_row(rids[0])
        names = [clean(BUILDINGS['M'][r]['name']) for r in rids]; main = CITY['cultures'][CITY_LINKS[rids[0]]['cultures'][0]].split()[0]
        if main == 'Primal':    # the animals' temples
            animal = [re.sub(' Temple$', '', n) for n in names]; short = min(rids, key=lambda r: len(BUILDINGS['M'][r]['description']) + 999 * ('Underground' in BUILDINGS['M'][r]['description']))
            x = re.compile(r'(?<=one of the Provinces gains )[\w ]+'); rows = [city_row(short, '"X" Temple', main, lambda t: x.sub('"X"', re.sub('|'.join(animal), '"X"', t).replace('Surface ', '')))]
        else:    # the Paragon Quarters' unit
            tiers = {x['name']: x['tier'] for x in M['Units']}; same = re.compile(r'Adds an? ([\w ]+) unit')
            rows = [city_row(r, None, main, lambda t: same.sub(lambda m: f'Adds a T{tiers[m[1]]} unit', t)) for r in rids]
        if len({json.dumps([r[k] for k in 'nckvm']) for r in rows}) > 1 or any(BUILDINGS['V'][r]['description'] != BUILDINGS['M'][r]['description'] for r in rids): warn.append(f'Structures: more than the name differs: {names}')
        return rows[0]
    for g, l in ORDER['structures']:
        rows, moved = [], []
        for new, *_, tint in l:
            name = low(re.sub(r'\s*\([^()]*\)$', '', new)); rids = named.get(name)
            if name in roots: rows.append(roots[name])
            elif rids:
                r = one(rids); seen.update(rids); (moved if g == 'Tomes' and r['h'] != 'h-' + tint else rows).append(r)
            else: warn.append(f'Structures: of the sheet, not in the game: {new}')
        tier = lambda rid: (TOME_BY.get(CITY_LINKS.get(rid, {}).get('tome')) or {}).get('tier') or 0
        for r in sorted(moved, key=lambda r: tier(r['rid'])): rows.insert(beside(rows, r['h'], tier(r['rid']), tier), r)    # of another colour than the sheet's
        out.append([g, rows])
    lack = [r for r in CITY_LINKS if r not in seen]; temples = [r for r in lack if BUILDINGS['M'][r]['name'].endswith(' Temple') and CITY_LINKS[r]['line'] == 'special']
    main = lambda r: {CITY['cultures'][k].split()[0] for k in CITY_LINKS.get(r, {}).get('cultures', [])}
    for rids in [temples] * bool(temples) + [[r] for r in sorted((r for r in lack if r not in temples), key=lambda r: (CITY_LINKS[r].get('th') or 0, r))]:
        x, r = CITY_LINKS[rids[0]], one(rids); section = LINES.get(x['line']) or ('Vampire Castle' if x.get('variant') == 'vampire' else 'Wizard Tower')
        l = next(l for g, l in out if g == section); at = lambda f: max((i for i, o in enumerate(l) if o['rid'] in CITY_LINKS and f(o)), default=None)
        i = at(lambda o: set(CITY_LINKS[o['rid']].get('replaces', [])) & set(x.get('replaces', [])) and section != 'Town Hall')
        if i is None and section == 'Town Hall': i = at(lambda o: CITY_LINKS[o['rid']].get('th') == x['th'])
        if i is None: i = at(lambda o: main(o['rid']) & main(rids[0]))
        if i is None and section == 'Defensive': i = at(lambda o: main(o['rid']) and CITY_LINKS[o['rid']].get('th') == x['th'])    # the Nomads' Sentry Nests
        if i is None and section == 'Tomes': i = at(lambda o: o['h'] == r['h'])
        l.insert(len(l) if i is None else i + 1, r); added.append('structure ' + r['n'][1][0][1])
    return out

# ------------------------------------------------------------------ the Special Province Improvements
IMPROVEMENTS = J(SITE + '/Data/GEN/StructurePredictions.json'); OUT_OF_REACH = {*IMPROVEMENTS['unobtainable']}    # citytree.py: which no player can build
SPIS = {s: {str(x['resid']): x for x in d['StructureUpgrades'] if x['is_sector_upgrade'] and str(x['resid']) not in OUT_OF_REACH} for s, d in (('V', V), ('M', M))}
SPI_KINDS = {'Farm': 'Farms', 'Forester': 'Foresters', 'Quarry': 'Quarries', 'Mines': 'Mines', 'Conduit': 'Conduits', 'Research Post': 'Research Posts', 'Teleporter': 'Teleporters'}
SPI_KIND = {r: SPI_KINDS.get(k['key']) for k in IMPROVEMENTS['improvements']['kinds'] for r in k['resids']}    # none: the Beacon of Unity, of a victory
SPI_TOME = {}    # {resid: the entries of Tomes.json that give it, a tome's or a culture's}
for t in M['Tomes']:
    said = json.dumps(t)
    for y in SPIS['M'].values():
        if f'"{y["id"]}"' in said: SPI_TOME.setdefault(str(y['resid']), []).append(t)
SPI_NOTES = {'Spell Jammer': '(Applies to Spellward too)'}    # the sheet's own
# left out in the sheet: its kind, which the section is, and what the game says of every Monument
SPI_LEFT = re.compile(r"(?:Counts|Functions) as an? .*|Can only be built once in your Throne City|Upgrades the Monument:?|This monument can be further .*|Your Empire may only gain up to .*")
UNIT_OF = 'X Affinity|World Map Casting Points|Combat Casting Points|Fortification Health|Souls?|Binding Essence'
def nested(d):
    """A description's lines with how deep in its lists each stands"""
    out, depth = [], 0
    for x in re.split(r'(</?bulletlist>|<bullet>|<br></br>|\n)', d or ''):
        if x == '<bulletlist>': depth += 1
        elif x == '</bulletlist>': depth -= 1
        elif (y := re.sub(' +', ' ', clean(x)).strip(' •')) and not SPI_LEFT.fullmatch(y.rstrip('.')): out.append((depth, y))
    return out
def spi_text(d, joined=True, same=lambda t: t):
    """An improvement's description as the sheet writes it: what it yields and what it yields per neighbour on one line, then the rest; joined: +2 Food & Mana
    where both are +2, not where the other game's differ; same: puts X for what differs between those of one row"""
    flat, per, rest, under = [], collections.OrderedDict(), [], None; yields = re.compile(rf'([+-]?\d+) ({RES}|{UNIT_OF})(?: income)?')
    for depth, l in nested(d):
        l = re.sub(r'(?<=\d )Soul$|(?<=\d )Soul(?= per)', 'Souls', same(l.rstrip('.').strip())); l = re.sub(r'at the start of the next Combat to all friendly (.+)\. (?=\d+ Turn cooldown)', r'at start of next Combat to friendly \1, ', l)    # as at the Sacred Meadow
        l = re.sub(r'^Gain \+1 of the chosen Affinity$', '+1 X Affinity', l)
        if under and depth < under[0]: under = None
        if m := re.fullmatch(r'Per (.+?)(?: available to your empire)?(?: gain)?:', l): under = (depth, m[1]); continue
        if rest and rest[-1][1].endswith(':') and depth > rest[-1][0]: rest.append((depth, l)); continue    # Trade District: For each Trade Route ..., the city gains: +10 Gold
        if m := yields.fullmatch(l): (per.setdefault(under[1], []) if under else flat).append((int(m[1]), m[2])); continue
        if under and depth == under[0]: under = None
        if m := re.fullmatch(rf'([+-]?\d+) ({RES}|{UNIT_OF})(?: and (?:([+-]\d+) )?({RES}))?(?: income)? (?:per|for each) (.+)', l):
            per.setdefault(m[5], []).extend([(int(m[1]), m[2])] + [(int(m[3] or m[1]), m[4])] * bool(m[4])); continue
        rest.append((depth, re.sub('^A Province Improvement which enables', 'Enables', l)))
    casting = {n for n, r in flat if r == 'World Map Casting Points'} & {n for n, r in flat if r == 'Combat Casting Points'}
    out = [f'{n:+d} {r}' for n, r in flat if not (casting and r.endswith('Casting Points'))] + [f'{n:+d} Combat and World Map Casting Points' for n in casting]
    flat = len(out)
    for x, l in per.items():
        by = collections.OrderedDict()
        for n, r in l: by.setdefault(n if joined else (n, r), []).append((n, r))
        out.append(' & '.join(f'{k[0][0]:+d} {listing([r for _, r in k], " & ")}' for k in by.values()) + f' per {x}')
    line = ', '.join(out) + '.'
    if flat and wide(line) > 616 >= wide(', '.join(out[flat:]) + '.'): line = ', '.join(out[:flat]) + ',\n' + ', '.join(out[flat:]) + '.'    # what it yields per neighbour on a line of its own
    said = []    # a heading and what stands deeper below it are one statement
    for i, (depth, l) in enumerate(rest):
        if said and (depth > said[-1][0] or rest[i - 1][1].endswith(':')): said[-1][1] += ' ' + ended(l)
        else: said.append([depth, ended(l)])
    said = [l for _, l in said]; first, last = ([l for l in said if l.startswith(x)] for x in ('Architect units', 'Unit deployment'))
    return '\n'.join(first + [line] * bool(out) + [l for l in said if l not in first + last] + last)
def spi_label(rid):
    """(what stands in brackets behind its name, the colour of its name)"""
    l = SPI_TOME.get(rid, [])
    if not l: return '', 'h-grey'
    name = l[0]['name']; main, _, sub = name.partition(' - ')
    if l[0]['tier'] or 'Pact' in name or 'Bond' in name:
        return '', tome_hue(l[0])
    assert all(t['name'].startswith(main) for t in l), l
    if main in ('Primal', 'Architect'): return '', hue(main)    # a section of their own, and the Monuments, as in the sheet
    sub = re.sub('^(Cult|School) of ', '', sub) if len(l) == 1 and main != 'Oathsworn' else ''    # Farmstead: both of Feudal's; the Oathsworn's three as in the sheet
    return next((x for x in CITY['cultures'].values() if sub and x != main and f'{main} {sub}'.startswith(x)), main), hue(main)
def item_diff(a, b):
    """line_diff(), but where one side yields something more, that whole: +3 Draft per Forester"""
    x, y = (t.split('\n', 1) for t in (a, b)); p, q = (re.split(r'(?<=,) ', t[0]) for t in (x, y))
    if len(p) == len(q) or min(len(p), len(q)) < 3: return line_diff(a, b)
    few, many = sorted((p, q), key=len); kin = lambda i, j: difflib.SequenceMatcher(None, few[i], many[j]).ratio()
    skip = min(itertools.combinations(range(len(many)), len(many) - len(few)), key=lambda c: -sum(kin(i, j) for i, j in enumerate(k for k in range(len(many)) if k not in c)))
    l, r, i = [], [], 0
    for j, t in enumerate(many):
        if j in skip: r += [[1, t], [0, ' ']]; continue
        c, d = line_diff(few[i], t); l += [*c, [0, ' ']]; r += [*d, [0, ' ']]; i += 1
    l, r = (l[:-1], r[:-1]) if few is p else (r[:-1], l[:-1]); u, w = (t[1] if len(t) > 1 else '' for t in (x, y)); c, d = line_diff(u, w)
    l, r = l + ([[0, '\n']] + c) * bool(u), r + ([[0, '\n']] + d) * bool(w); assert [''.join(t for _, t in z) for z in (l, r)] == [a, b], (l, a, r, b)
    return l, r
def spi_row(rids, tint=None):
    """rids: one improvement, or a Monument of each affinity, which the sheet has as X"""
    same = (lambda t: re.sub(r'(?:Order|Chaos|Nature|Materium|Shadow|Astral) Affinity', 'X Affinity', re.sub(r'(\+\d+) (?:Physical|Spirit|Fire|Blight|Lightning|Frost) Protection', r'\1 X Protection', t))) if len(rids) > 1 else lambda t: t
    more = lambda r: CITY['structures'].get(r, {}); told = lambda r, j: tuple(spi_text(d, j, same) for d in (SPIS['V'][r]['description'], more(r).get('text', SPIS['M'][r]['description'])))
    tell = collections.Counter(told(r, True) for r in rids).most_common(1)[0][0]; rid = next(r for r in rids if told(r, True) == tell); t, w = tell
    joins = lambda x: [re.sub(r'[+-]\d+', '+', y) for y in x.split('\n')[0].rstrip('.').split(', ')]
    if joins(t) != joins(w) and joins((z := told(rid, False))[0]) == joins(z[1]): t, w = z    # the Great Foundry: +5 Draft & +3 Gold, +5 Draft & +5 Gold
    if more(rid).get('income'): warn.append(f"SPIs: {SPIS['M'][rid]['name']}: an income newer than its text: {more(rid)['income']}")
    if more(rid).get('silent'): warn.append(f"SPIs, no text tells it: {SPIS['M'][rid]['name']}: {', '.join(more(rid)['silent'])}")
    label, h = spi_label(rid); h = 'h-' + tint if tint and not (l := SPI_TOME.get(rid)) or tint and not l[0]['tier'] else h    # a tome's by its affinity
    def figures(s):
        x = SPIS[s][rid]; c = {r: n for n, r in costs(x['cost'])}; other = [r for r in c if r not in ('Gold', 'Production')]
        if len(other) > 1 or other and ('Gold' in c or other[0] not in PAID): warn.append(f"SPIs: {x['name']}: a cost without a column: {c}")
        gold = c.get('Gold') or (c[other[0]] if other else 0)
        return [[gold], [c.get('Production', 0)]], [f"{gold or '-'}{PAID[other[0]] if other else ''}", str(c.get('Production') or '-')]
    (a, v), (b, m) = figures('V'), figures('M'); marks = [level(x, y) or ('e' if p != q else '') for x, y, p, q in zip(a, b, v, m)]
    names = [[['', clean(SPIS[s][rid]['name']) + (f' ({label})' if label else '')]] for s in 'VM']; t = worded(t, w)
    p, q = item_diff(t, w); p, q = ([[k if f else '', x] for f, x in l] for k, l in (('r', p), ('a', q)))
    if x := SPI_NOTES.get(clean(SPIS['M'][rid]['name'])): q += [['', ' '], ['e', x]]
    p, q = (packed(l, 616, True) for l in (p, q))    # of 626 px
    return {'rid': rid, 'n': names, 'h': h, 'c': [v, m], 'k': marks, 'v': p, 'm': q}
def spi_groups():
    """[[section, [rows]]], the sheet's, with what it lacks after the last of its culture's or of its tome's tier"""
    out, seen, named = [], set(), collections.defaultdict(list)
    for rid, x in SPIS['M'].items(): named[low(clean(x['name']))].append(rid)
    for g, l in ORDER['spis']:
        rows = []
        for new, *_, tint in l:
            rids = named.get(low(re.sub(r'\s*\([^()]*\)$', '', new)))
            if rids: rows.append(spi_row(rids, tint)); seen.update(rids)
            else: warn.append(f'SPIs: of the sheet, not in the game: {new}')
        out.append([g, rows])
    tier = lambda r: next((t['tier'] for t in SPI_TOME.get(r, []) if t['tier']), 0)
    for rid in sorted((r for r in SPIS['M'] if r not in seen and SPI_KIND.get(r)), key=lambda r: (tier(r), r)):
        l = next(l for g, l in out if low(g) == low(SPI_KIND[rid])); at = [i for i, o in enumerate(l) if tier(o['rid']) == tier(rid)] or [i for i, o in enumerate(l) if 0 < tier(o['rid']) < tier(rid)]
        l.insert(max(at, default=-1) + 1, spi_row([rid])); added.append('improvement ' + clean(SPIS['M'][rid]['name']))
    return out

# ------------------------------------------------------------------ the siege projects
SIEGE = {s: {str(x['resid']): x for x in d['SiegeProjects']} for s, d in (('V', V), ('M', M))}
SIEGE_FROM = {x['id']: x['sources'] for x in J(SITE + '/Data/GEN/SpellBook.json')['siege']}    # spells.py: the tome, culture ... that gives it
SIEGE_ROOM = 568    # of the Effect columns' 576 px
# left out in the sheet: what kind of unit it brings, and what else a player needs for it
SIEGE_LEFT = re.compile(r'Only one type of Siegecraft unit can be brought into Combat|Requires a captured .+ Ancient Wonder|.+ (?:is|are) (?:an? )?(?:immobile )?Siegecraft Units? .*|.+ (?:is|are) (?:an? )?(?:immobile )?Siegecraft Units?')
def siege_text(d):
    """A siege project's description, each statement on a line, as the sheet words it"""
    out = []
    for _, l in nested(d):
        l = l.rstrip('.').strip()
        if SIEGE_LEFT.fullmatch(l): continue
        l = re.sub(r"(attacker's side|Devastator Spheres?) until the end of battle$", r'\1', l)
        l = re.sub('^During combat, whenever you cast a Combat Spell', 'Whenever you cast a Combat Spell', l)
        l = re.sub(r'(\d+ \w+) Damage(?=, (?:and )?\d+ \w+ Damage)', r'\1', l)    # 5 Lightning, 5 Frost, and 5 Fire Damage
        out.append(ended(re.sub(r'\b1 Turns\b', '1 Turn', l)))
    return '\n'.join(out)
def siege_row(rid, h):
    more = CITY['siege'].get(rid, {}); x = {s: SIEGE[s][rid] for s in 'VM'}
    if more.get('silent'): warn.append(f"Siege, no text tells it: {clean(x['M']['name'])}: {', '.join(more['silent'])}")
    def figures(s):
        c = {r: n for n, r in costs(x[s]['cost'])}
        if set(c) - {'Gold', 'Mana'}: warn.append(f"Siege: {clean(x[s]['name'])}: a cost without a column: {c}")
        return [c.get('Gold', 0), c.get('Mana', 0), x[s]['siege_health_damage']]
    a, b = figures('V'), figures('M'); shown = lambda l: [str(l[0] or '-'), str(l[1] or '-'), str(l[2])]
    w = siege_text(more.get('text', x['M']['description'])); t = worded(siege_text(x['V']['description']), w)
    p, q = line_diff(t, w); p, q = (packed([[k if f else '', y] for f, y in l], SIEGE_ROOM, True) for k, l in (('r', p), ('a', q)))
    return {'rid': rid, 'n': [[['', clean(x[s]['name'])]] for s in 'VM'], 'h': 'h-' + h, 'c': [shown(a), shown(b)], 'k': [level([i], [j]) for i, j in zip(a, b)], 'v': p, 'm': q}
SIEGE_KIND = {'Culture': 'Culture', 'Tome': 'Tomes', 'Ancient Wonder': 'Wonder', 'Cosmic Happening': 'Happening'}
def siege_groups():
    """[[origin, [rows]]]: the sheet's rows in its order and colours, a tome's affinity told by its colour alone, as on Structures (the maintainer, 2026-12-26), with what it lacks after its kin: a tome's after those of its colour up to its tier, a culture's after the culture's"""
    named = {low(clean(x['name'])): r for r, x in SIEGE['M'].items()}; out, sheets = [], {low(x[0]) for x in ORDER['siege']}
    source = lambda r: next(iter(SIEGE_FROM.get(SIEGE['M'][r]['id'], [])), {}); tier = lambda r: source(r).get('tier') or 0; tomes = {t['id']: t for t in M['Tomes']}
    colour = lambda r: tome_hue(tomes[source(r)['id']]) if source(r).get('kind') == 'Tome' else 'h-white'
    for new, *_, h in ORDER['siege']:
        if low(new) not in named: warn.append(f'Siege: of the sheet, not in the game: {new}')
        elif colour(named[low(new)]) == 'h-' + h: out.append(siege_row(named.pop(low(new)), h))
    for name, rid in sorted(named.items(), key=lambda x: (tier(x[1]), x[1])):    # what the sheet lacks or has in another colour
        kin = [i for i, o in enumerate(out) if source(o['rid']).get('kind') == source(rid).get('kind')]
        out.insert(beside(out, colour(rid), tier(rid), tier) if tier(rid) else max(kin, default=len(out) - 1) + 1, siege_row(rid, colour(rid)[2:]))
        if name not in sheets: added.append('siege project ' + clean(SIEGE['M'][rid]['name']))
    groups = {g: [] for g in ('General', 'Culture', 'Tomes', 'Wonder', 'Happening')}
    for r in out:
        k = source(r['rid']).get('kind')
        if SIEGE['M'][r['rid']]['id'] == 'captivating_mists': k = 'Cosmic Happening'    # that of the Evocations, its armies' own: players can't choose it
        if k == 'Culture':    # named and coloured as on Structures; what no culture or tome gives is grey, as in Tomes (the maintainer, 2026-12-26)
            label = source(r['rid'])['name'].replace(': ', ' '); assert label in CITY['cultures'].values(), label
            r['h'] = hue(next(x for x in CITY['cultures'].values() if x in KEY and label.startswith(x)))
            for n in r['n']: n[0][1] += f' ({label})'
        elif k != 'Tome': r['h'] = 'h-grey'
        groups[SIEGE_KIND[k] if k else 'General'].append(r)
    return [[g, l] for g, l in groups.items() if l]

# ------------------------------------------------------------------ the shops
SHOPS = J(HERE + '/cache/shops.json')    # shops.py: from the game's files, the dump has none of it
SHOP_NAMES = {'Mystical Seer': 'Seer', 'Training Camp': 'Trainer', 'Beast Wrangler': 'Wrangler'}    # the sheet's
OTHER_PRICE = {'Dire Bear Mount'}    # half of what the other Tier 2 mounts cost, with the mod and without; the sheet has one row for them all
def shop_kinds(l):
    """{the sheet's name: [items]}: the classes, a tier's mounts and the exotic mounts one row each, with "X" for which; of the exotic ones those that fly cost more"""
    out = collections.OrderedDict(); least = min((x['cost']['V'][0][0] for x in l if x['cls'] == 'TRaceTraitShopItem'), default=0)
    for x in l:
        k = {'THeroArchetypeShopItem': 'Reeducation', 'THeroEquipmentShopItem': 'Tier ' + x['group'][-1] + ' Mount',
             'TRaceTraitShopItem': 'Exotic Mount Contract' if x['cost']['V'][0][0] == least else 'Exotic Flying Mount Contract'}.get(x['cls'], x['key'])
        out.setdefault(k, []).append(x)
    return out
def shop_row(kind, l):
    x = next(x for x in l if x['names']['M'] not in OTHER_PRICE); one = x['cls'] in ('TShopItem', 'THeroSkillShopItem')
    what = lambda s: {'THeroSkillShopItem': x['names'][s], 'THeroArchetypeShopItem': '"X"', 'THeroEquipmentShopItem': '"X" Mount', 'TRaceTraitShopItem': '"X" Mounts'}.get(x['cls'], '')
    odd = [y['names']['M'] for y in l if (y['cost'], y['text']) != (x['cost'], x['text']) and y['names']['M'] not in OTHER_PRICE]
    if odd: warn.append(f'Shops: {kind}: not all alike: {odd}')
    def figures(s):
        c = {r: n for n, r in x['cost'][s]}
        if set(c) - {'Gold', 'Mana', 'Imperium'}: warn.append(f'Shops: {kind}: a cost without a column: {c}')
        return [c.get(k, 0) for k in ('Gold', 'Mana', 'Imperium')]
    a, b = figures('V'), figures('M'); t, w = (ended(x['text'][s].format(what(s))) for s in 'VM')
    p, q = line_diff(worded(t, w), w); p, q = (packed([[k if f else '', y] for f, y in r], 568, True) for k, r in (('r', p), ('a', q)))    # of 576 px
    return {'rid': x['id'], 'key': kind, 'n': [[['', x['names'][s] if one else kind]] for s in 'VM'], 'h': 'h-grey', 'c': [[str(n or '-') for n in y] for y in (a, b)], 'k': [level([i], [j]) for i, j in zip(a, b)], 'v': p, 'm': q}
def shop_groups():
    """[[shop, [rows]]] in the sheet's order, with what it lacks behind"""
    have = {SHOP_NAMES.get(shop, shop): shop_kinds(l) for shop, l in SHOPS}; out = []
    for g, l in ORDER['shops']:
        rows, kinds = [], have.pop(g)
        by = {low(k): k for k in kinds}
        for new, old, *_ in l:
            k = by.get(low(new)) or by.get(low(old))
            if k in kinds: rows.append(shop_row(k, kinds.pop(k)))
            else: warn.append(f'Shops: of the sheet, not sold in the game: {new}')
        for k, x in kinds.items(): rows.append(shop_row(k, x)); added.append('shop item ' + k)
        out.append([g, rows])
    for g, kinds in have.items(): out.append([g, [shop_row(k, x) for k, x in kinds.items()]]); added.append('shop ' + g)
    return out

# ------------------------------------------------------------------ the item forge
# not as the sheet, which has a grid of the items with notes: an infusion of every weapon stood in it nine times. One row for each that changed, under the item it goes
# on (the maintainer, 2026-12-27: "I am wondering if the Item Forge tab can be improved/reworked. I struggled with making it simplistic like the other ones.")
FORGE = J(HERE + '/cache/forge.json')    # forge.py: from the files, so of the newest copy of the mod
INFUSIONS = {s: {str(x['resid']): x for x in J(d + '/ItemForgeUpgrades.json')} for s, d in (('V', args.vanilla), ('M', SITE + '/Data/EN'))}
FORGE_WEAR = {'Shield', 'Head', 'Torso', 'Legs', 'Ring', 'Trinket'}
RANGED = {'Light Ranged', 'Heavy Ranged', 'Other Weapons'}    # the game's Other Weapons: a pistol or a net beside the sword
def forge_places(fits):
    """[(the group an infusion belongs in, what it goes on of that alone)] of the kinds of item it goes on: the staff and the grimoire are one group, a wand has infusions of its own"""
    out, on = [], set(fits)
    if on & {'Staff', 'Grimoire'} and on <= {'Staff', 'Grimoire', 'Wand'}: out.append(('Staff, Grimoire', '' if {'Staff', 'Grimoire'} <= on else ' (' + ' '.join(on - {'Wand'}) + ')'))
    if 'Wand' in on: out.append(('Wand', ''))
    out += [('Trinkets' if c == 'Trinket' else c, '') for c in sorted(on & FORGE_WEAR)]
    if out or not on: return out
    kinds = 'Ranged' if on == RANGED else ', '.join(c if l is True else ', '.join(l) for c, l in sorted(fits.items(), key=lambda x: (x[1] is not True, x[0])))
    return [('Weapons', '' if len(on) > 9 else f' ({kinds})')]
def infusion(s, rid):
    """An infusion as told() has an ability, {n, c its action, cd, t text}: that ability where it grants one"""
    x = INFUSIONS[s].get(rid)
    if not x: return None
    l = [told(s, a['slug']) for a in x.get('abilities') or [] if a['slug'] in ABIL[s]]; use = next((a for a in l if a['c'] != '-'), None); own = clean(x['description'])
    return {**(use or {'c': '-', 'cd': '-', 'f': {}}), 'n': clean(x['name']), 't': flow(compact(use['t'] if use else own or ' '.join(a['t'] for a in l))), 'of': [a['n'] for a in l]}
def forge_row(rid, group):
    f, v, m = FORGE[rid], infusion('V', rid), infusion('M', rid) if FORGE[rid]['on']['M'] else None
    sides = [(dict(forge_places(f['fits'][s])).get(group, ''), {'V': v, 'M': m}[s]) for s in 'VM']
    needs = lambda s: ',\n'.join(f'{n} {t}' for n, t in f['needs'][s]) or '-'
    row = {'rid': rid, 'key': (m or v)['n'], 'h': 'h-grey', 'c': [[str(f['points']['V']), needs('V'), v['c'], v['cd']]], 'passive': v['c'] == '-'}
    if not m: return {**row, 'n': [[['r', v['n'] + sides[0][0]]]] * 2, 'c': row['c'] + [['-'] * 4], 'k': [''] * 4, 'v': packed([['r', v['t']]], 568, True), 'm': [['r', 'Removed.']]}
    a, b = ({t: n for n, t in f['needs'][s]} for s in 'VM'); turns = lambda x: [int(x['cd']) if x['cd'].isdigit() else 0]
    kinds = level([a.get(t, 0) for t in sorted({*a, *b})], [b.get(t, 0) for t in sorted({*a, *b})]) if set(a) <= set(b) or set(b) <= set(a) else 'e'    # another material: neither more nor less
    p, q = line_diff(v['t'], m['t']); p, q = (packed([[k if g else '', y] for g, y in l], 568, True) for k, l in (('r', p), ('a', q)))    # of 576 px
    names = [[['', x['n']], ['' if sides[0][0] == sides[1][0] else 'ra'[i], w]] for i, (w, x) in enumerate(sides)]
    return {**row, 'n': [[y for y in n if y[1]] for n in names], 'c': row['c'] + [[str(f['points']['M']), needs('M'), m['c'], m['cd']]],
            'k': [level([f['points']['V']], [f['points']['M']]), kinds, 'e' if v['c'] != m['c'] else '', level(turns(v), turns(m))], 'v': p, 'm': q}
def forge_groups():
    """[[item, [rows]]] of the infusions that differ, abilities before passives as in the sheet, by name; not those whose ability alone changed where another tab tells it"""
    elsewhere = {low(x['n']) for l in ([r['m'] or r['v'] for _, l in ability_groups for r in l], [r['m'] or r['v'] for *_, l in hero_sections for r in l if 'v' in r]) for x in l} | {low(x) for x in ELSEWHERE}
    there = re.compile('|'.join(re.escape(x).replace('"x"', '.+').replace(low('"X"'), '.+') for x in elsewhere))    # Summon Primal "X"
    groups = {g: [] for g in ('Weapons', 'Staff, Grimoire', 'Wand', 'Shield', 'Head', 'Torso', 'Legs', 'Ring', 'Trinkets')}
    for rid, f in FORGE.items():
        v, m = infusion('V', rid), infusion('M', rid)
        own = any(f[k]['V'] != f[k]['M'] for k in ('on', 'points', 'needs', 'fits'))
        if not own:
            if not m or all(v[k] == m[k] for k in ('n', 'c', 'cd', 't')): continue
            if any(there.fullmatch(low(n)) for n in (*m['of'], m['n'])): continue
        for g in dict.fromkeys(g for s in 'VM' for g, _ in forge_places(f['fits'][s])): groups[g].append(forge_row(rid, g))
    return [[g, sorted(l, key=lambda r: (r['passive'], r['key']))] for g, l in groups.items() if l]

# ------------------------------------------------------------------ the page
BOLD = ImageFont.truetype('C:/Windows/Fonts/calibrib.ttf', 1000)
wide = lambda s: BOLD.getlength(s) * 14.667 / 1000
ROOM = 740    # of the Effect columns' 751 px in Tomes
def lay(l, said, room=ROOM, own_lines=True, joints=()):
    """An effect's runs with their lines broken as in the sheet's text of that spell; without one, or where a line is still too long,
    after the sentence, colon or comma that fills the line best; own_lines: the text's own breaks first; joints: words a line may well begin with where it has none of those"""
    text = ''.join(t for _, t in l); flat = text.replace('\n', ' ')
    words = [(m.start(), m.group()) for m in re.finditer(r'\S+', flat)]
    if not words: return l
    norm = lambda w: re.sub(r'[^a-z0-9+%]', '', w.lower()) or w
    ours, best, cuts = [norm(w) for _, w in words], .6, set()
    own = {next((i for i, (p, _) in enumerate(words) if p > n), 0) for n, c in enumerate(text) if c == '\n'}
    model = None
    for s in said:
        theirs = [norm(w) for w in s.split()]
        m = difflib.SequenceMatcher(None, theirs, ours, autojunk=False)
        if theirs and m.ratio() > best: best, model = m.ratio(), (s, m)
    if model:
        to = {a + i: b + i for a, b, n in model[1].get_matching_blocks() for i in range(n)}; n = 0
        for line in model[0].split('\n')[:-1]:
            n += len(line.split()); c = to[n] if n in to else to.get(n - 1, -1) + 1
            # not where the sheet's line ends a sentence or opens a list and ours runs on: "Target enemy army:", "Target enemy army loses"
            if not (line.rstrip()[-1:] in '.:!?' and 0 < c < len(words) and words[c - 1][1][-1] not in '.:!?,)'): cuts.add(c)
    elif wide(flat) > room and own_lines: cuts |= own
    cuts = {c for c in cuts | {c for c in own if words[c - 1][1][-1] not in '.:!?,'} if 0 < c < len(words)}
    lines, start = [], 0
    for c in sorted(cuts) + [len(words)]:
        while start < c:
            size = lambda e: wide(' '.join(w for _, w in words[start:e]))
            if size(c) <= room: lines.append((start, c)); break
            fits = [e for e in range(start + 1, c) if size(e) <= room]
            joint = [e for e in fits if words[e][1] in joints]
            end = next((e for marks, least in (('.!', .12), (':', .12), (',', .3)) for e in reversed(fits) if words[e - 1][1][-1] in marks and size(e) > least * room
                        and not (marks == ':' and any(w[-1] in '.:' for _, w in words[max(start, e - 4):e - 1]))), None) \
                or (min(joint or fits, key=lambda e: abs(size(e) - size(c) / 2)) if size(c) < 1.8 * room else fits[-1])
            lines.append((start, end)); start = end
        start = c
    at = {words[a][0] - 1 for a, _ in lines[1:]}
    out, n = [], 0
    for k, t in l:
        out.append([k, ''.join('\n' if n + i in at else ' ' if c == '\n' else c for i, c in enumerate(t))]); n += len(t)
    return out
for _, l in tome_groups:
    for t in l:
        for r in t['l']:
            said = [s for s in r.get('s', []) if s and not s.startswith('Same effect')]
            for k, first in (('v', said), ('m', said[::-1])):
                if r[k]: r[k][-1] = (lay(r[k][-1][0], first), r[k][-1][1])
esc = lambda s: html.escape(str(s), quote=False).replace('\n', '<br>')
def runs(l):
    out = ''
    for m, t in l:
        lead, core, tail = re.match(r'(\s*)(.*?)(\s*)$', t, re.S).groups()
        out += esc(lead) + (f'<i class={m}>{esc(core)}</i>' if m and core else esc(core)) + esc(tail)
    return out
def td(x, k='', tag='td'):
    k = k.strip(); t = runs(x) if isinstance(x, list) else esc(x)
    return f'<{tag}' + (f' class="{k}"' if ' ' in k else f' class={k}' if k else '') + f'>{t}'
KEY = {'Feudal': 'green', 'Culture': 'green', 'Primal': 'green', 'Nature': 'green', 'High': 'yellow', 'Order': 'yellow', 'Barbarian': 'red', 'Chaos': 'red', 'Industrious': 'orange',
       'Materium': 'orange', 'Dark': 'purple', 'Shadow': 'purple', 'Mercantile': 'purple', 'Mystic': 'blue', 'Astral': 'blue', 'Reaver': 'brick', 'Oathsworn': 'pink',
       'Architect': 'white', 'Nomad': 'teal'}
hue = lambda g: 'h-' + KEY.get(g, 'grey')
anchor = lambda p, g: p + '-' + g.lower().replace(' ', '-')
GAP = '<td class=g>'
def table(groups, p, n, rows, hue=hue):
    """A tab's rows: rows(group, its list) gives (whether a tome begins, the cells after the group's own column) of each"""
    out = []
    for g, l in groups:
        for i, (top, cells) in enumerate(rows(g, l)):
            k = 'f' if not i else 'p' if top else ''
            out.append('<tr' + (f' class={k}' if k else '') + (f' id={anchor(p, g)}' if not i else '') + '>'
                       + (f'<th class={hue(g)} scope=row>{esc(g.upper())}' if not i else '<td>') + cells)
        out.append('<tr class=s>' + '<td>' * n)
    return '\n'.join(out)
def unit_rows(g, l):
    for r in l:
        a, b, abil, champ = unit_cells(r)
        plain = [m for m in abil if not m[1].startswith('(')] + [m for m in abil if m[1].startswith('(')]
        yield 0, ''.join(td(*c) for c in a) + GAP + ''.join(td(*c) for c in b) + GAP + '<td class=t>' + ', '.join(runs([m]) for m in plain) + td(champ)
TINT = {'Pirate Bond': 'h-teal'}    # tomes the sheet lacks, in the maintainer's choice of colour (Nomad's, as the sea's)
def tome_rows_(g, l):
    """A change shows in the text's colour, taken out blue on the left, put in red on the right, orange an edit the text doesn't tell. No
    orange fill (the maintainer, 2026-12-25; the sheet fills every changed cell), it is Materium's colour too. The data keep the 'e'"""
    def marked(v, m):
        for z in (3, 4):
            if v and m[z][1]: v, m = [*v], [*m]; v[z], m[z] = ([['r', v[z][0]]], ''), ([['a', m[z][0]]], '')
        return v, [*m[:5], (m[5][0], '')]
    for t in l:
        h = t.get('h') or TINT.get(t['n']) or hue(t['c'] or t['g'])
        for i, r in enumerate(t['l']):
            tome = td(t['n'] if not i else '', 'n ' + h)
            side = lambda name, c, k: tome + td(name or '', 'n ' + k) + ''.join(td(x, y + (' t' if z == 5 else '')) for z, (x, y) in enumerate(c))
            blank = [('', '')] * 5 + [([], '')]
            v, m = marked(r['v'], r['m'])
            old, new = r['n'][0] or '', r['n'][1] or r['n'][0]
            if old and old != new: old, new = ([[k if f else '', s] for f, s in q] for k, q in zip('ra', word_diff(old, new)))
            yield not i, side(old, v or blank, h if old else '') + GAP + side(new, m, h)
def ability_rows(g, l):
    """The marks as in Tomes: the texts in the text's colour, no orange fill but for a cost that changed its kind"""
    for r in l:
        v, m = ability_cells(r)
        said = [s for s in r['s'] if s and not s.startswith('Same effect')]
        if v: v[-1] = (lay(v[-1][0], said, 610, False), '')    # of 621 px
        m[-1] = (lay(m[-1][0], said[::-1], 610, False), '')
        side = lambda c: ''.join(td(x, ('n ' if not i else 't ' if i == 5 else '') + y) for i, (x, y) in enumerate(c))
        r['cells'] = [v, m]
        yield 0, side(v or [('', '')] * 5 + [([], '')]) + GAP + side(m)
def trait_rows(g, l):
    """No orange fill on a changed effect, as in Tomes; the sheet's on a changed cost"""
    for r in l:
        side = lambda i, x, k: td(r['n'][i], 'n ' + r['h']) + td(r['c'][i], k) + td(x, 't')
        yield 0, side(0, r['v'], '') + GAP + side(1, r['m'], 'e' if r['c'][0] != r['c'][1] else '')
def empire_rows(g, l):
    """No orange fill on a changed effect, as in Tomes; red and blue on a cost"""
    for r in l:
        names = [[['r' if r['one'] == 'V' else '', r['n'][0]]], [[{'V': 'r', 'M': 'a'}.get(r['one'], ''), r['n'][1]]]]
        side = lambda i, x, marks: td(names[i], 'n ' + hue(g)) + ''.join(td(c, k) for c, k in zip(r['c'][i], marks)) + td(x, 't')
        yield 0, (side(0, r['v'], [''] * 4) if r['one'] != 'M' else '<td>' * 6) + GAP + side(1, r['m'], r['k'])
def governance_rows(g, l):
    """No orange fill on a changed effect, as in Tomes"""
    for r in l: yield 0, td(r['n'][0], 'n h-grey') + td(r['v'], 't') + GAP + td(r['n'][1], 'n h-grey') + td(r['m'], 't')
def misc_rows(g, l):
    """No orange fill on a changed effect, as in Tomes"""
    for r in l:
        side = lambda i, x: td(r['n'][i], 'n ' + (r['h'] if r['n'][i] else '')) + td(x, 't')
        yield 0, side(0, r['v']) + GAP + side(1, r['m'])
def structure_rows(g, l):
    """No orange fill on a changed effect, as in Tomes; red and blue on a cost; the SPIs' too"""
    for r in l:
        side = lambda i, x, marks: td(r['n'][i], 'n ' + r['h']) + ''.join(td(c, k) for c, k in zip(r['c'][i], marks)) + td(x, 't')
        yield 0, side(0, r['v'], [''] * len(r['k'])) + GAP + side(1, r['m'], r['k'])
def hero_table():
    """The sections, each with its own row of column names, as in the sheet; the base stats' Movement takes the first of the Effect's seven columns"""
    out = []
    for title, heads, l in hero_sections:
        base = title == 'BASE STATS'
        names = [*heads, *(('DEF', 'RES', 'STATUS', 'HP', 'MV') if base else ('Cost', 'CD', 'DMG', 'Range'))]
        head = lambda n: f'<th class=n>{n}' + ''.join(f'<th>{x}' for x in names) + ('<th class=t>Abilities' if base else '<th class=t colspan=2>Effect')
        out.append(f'<tr class=h id={anchor("h", title)}><th class=n>{title}' + head('Triumph Studios') + GAP + head('Evolved'))
        for r in l:
            said, cells = [s for s in r['s'] if s and not s.startswith('Same effect')], []
            if base:
                p, q = ([[k if f else '', t] for f, t in x] for k, x in zip('ra', line_diff(*r['t'])))
                v, m = [(r['n'], ''), *((c, '') for c in r['c'][0]), (p, '')], [(r['n'], ''), *zip(r['c'][1], r['k']), (q, '')]
            else: v, m = hero_cells(r)
            room = 570 if base else 641    # of 581 and 652 px
            for x, first in ((v, said), (m, said[::-1])):
                if x: x[-1] = (fill(lay(x[-1][0], first, room, False, JOINTS), first, room), '')
            r['cells'] = [v, m]
            side = lambda c: ''.join(td(x, 'n ' + r['h'] if not i else 't ' + k if i == len(c) - 1 else k) if i < len(c) - 1 or base else td(x, 't').replace('<td', '<td colspan=2') for i, (x, k) in enumerate(c)) if c else td('', 'n') + '<td>' * 6 + '<td colspan=2>'
            out.append('<tr><td>' + side(v) + GAP + side(m))
        out.append('<tr class=s>' + '<td>' * 20)
    return '\n'.join(out)
race_groups, tree_groups, hero_sections, governance, structures, spis = trait_groups(), empire_groups(), hero_groups(), governance_groups(), city_groups(), spi_groups(); hidden_changes()
siege, shops, forge = siege_groups(), shop_groups(), forge_groups()
world, mechanics = misc_groups('World Map'), misc_groups('Mechanics')
world_table = lambda: table(world, 'w', 6, misc_rows)
mechanics_table = lambda: table(mechanics, 'm', 6, misc_rows)
forge_table = lambda: table(forge, 'c', 14, structure_rows)
shop_table = lambda: table(shops, 'o', 12, structure_rows)
siege_hue = lambda g: 'h-grey' if g == 'Culture' else hue(g)
siege_table = lambda: table(siege, 'b', 12, structure_rows, siege_hue)
spi_table = lambda: table(spis, 'i', 10, structure_rows)
structure_table = lambda: table(structures, 's', 14, structure_rows)
governance_table = lambda: table(governance, 'g', 6, governance_rows)
empire_table = lambda: table(tree_groups, 'e', 14, empire_rows)
trait_table = lambda: table(race_groups, 'r', 8, trait_rows)
ability_table = lambda: table(ability_groups, 'a', 14, ability_rows)
unit_table = lambda: table(unit_groups, 'u', 25, unit_rows)
tome_table = lambda: table(tome_groups, 't', 18, tome_rows_)
links = lambda p, l, hue=hue: ''.join(f'<a href=#{anchor(p, g)} class={hue(g)}>{esc(g)}</a>' for g, x in l if x)
page = open(HERE + '/template.html', encoding='utf-8').read()
for k, v in {'{{UNITLINKS}}': links('u', unit_groups), '{{TOMELINKS}}': links('t', tome_groups), '{{UNITS}}': unit_table(), '{{TOMES}}': tome_table(), '{{ABILITYLINKS}}': links('a', ability_groups), '{{ABILITIES}}': ability_table(),
             '{{TRAITLINKS}}': links('r', race_groups), '{{TRAITS}}': trait_table(), '{{EMPIRELINKS}}': links('e', tree_groups), '{{EMPIRE}}': empire_table(),
             '{{HEROLINKS}}': ''.join(f'<a href=#{anchor("h", g)} class=h-grey>{esc(g.title())}</a>' for g, _, _ in hero_sections), '{{HEROES}}': hero_table(),
             '{{GOVERNANCELINKS}}': links('g', governance), '{{GOVERNANCE}}': governance_table(), '{{STRUCTURELINKS}}': links('s', structures), '{{STRUCTURES}}': structure_table(), '{{SPILINKS}}': links('i', spis), '{{SPIS}}': spi_table(), '{{SIEGELINKS}}': links('b', siege, siege_hue), '{{SIEGE}}': siege_table(), '{{SHOPLINKS}}': links('o', shops), '{{SHOPS}}': shop_table(), '{{FORGELINKS}}': links('c', forge), '{{FORGE}}': forge_table(),
             '{{WORLDLINKS}}': links('w', world), '{{WORLD}}': world_table(), '{{MECHANICSLINKS}}': links('m', mechanics), '{{MECHANICS}}': mechanics_table()}.items():
    assert page.count(k) == 1, k; page = page.replace(k, v)
open(SITE + '/HTML/Changes.html', 'w', encoding='utf-8', newline='\n').write(page)
json.dump({'units': [[g, [[r['n'], r['nv'], r['x'], *unit_cells(r)] for r in l]] for g, l in unit_groups], 'tomes': tome_groups,
           'abilities': [[g, [r['cells'] for r in l]] for g, l in ability_groups], 'traits': race_groups, 'empire': tree_groups, 'governance': governance, 'structures': structures, 'spis': spis, 'siege': siege, 'shops': shops, 'forge': forge, 'world': world, 'mechanics': mechanics, 'heroes': [[g, [[r['cells'], r['h']] for r in l]] for g, _, l in hero_sections]},
          open(HERE + '/cache/built.json', 'w', encoding='utf-8'), ensure_ascii=False)
print(sum(len(l) for _, l in unit_groups), 'units,', sum(len(l) for _, l in ability_groups), 'abilities,', sum(len(t['l']) for _, l in tome_groups for t in l), 'tome rows,', sum(len(l) for _, l in race_groups), 'traits,', sum(len(l) for _, l in tree_groups), 'empire skills,', sum(len(l) for *_, l in hero_sections), 'rows of rulers and heroes,', sum(len(l) for _, l in governance), 'governors\' levels and ambitions,', sum(len(l) for _, l in structures), 'structures,', sum(len(l) for _, l in spis), 'improvements,', sum(len(l) for _, l in siege), 'siege projects,', sum(len(l) for _, l in shops), 'shop items,', sum(len(l) for _, l in forge), 'infusions,', sum(len(l) for _, l in world), 'rows of the world map,', sum(len(l) for _, l in mechanics), 'of mechanics,', len(page) // 1024, 'KB')
more = sorted({r['n'][1] for r in more} - {clean(n) for n in RITUALS})
if more: print('changed, but no tome or ruler gives them:', ', '.join(more))
print('added to the sheet\'s:', '; '.join(added))
for w in dict.fromkeys(warn): print('  warning:', w)
