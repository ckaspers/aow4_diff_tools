"""The rulers' and heroes' skills as the game has them, for the Rulers & Heroes tab; game_extras.py writes cache/heroes.json:
  {skills: {V, M: {resid: {n name, id, d its own text, a [ability], u {affinity: needed}, s [spells it unlocks]}}}
   abilities: {V, M: {ability: as Abilities.json has it}}    the skills' and the items', and the spells of the Eldritch Sovereign's Forgotten Tomes (by name)
   trees: {resid: [Class or Ruler, its name, a Giant King's clan]}, signature: {resid: [kind, level, affinities]}, affinity: [resid], shop: [resid]
   breath: {V, M: {affinity: text}}    what a dragon's breath inflicts
   base: {V, M: {ruler: {def, res, prot, status, hp, mv, income}}}
   hidden: {resid: [sentence]}    changes no text tells, with the values of both sides; one in brackets goes behind the text
   silent: {resid: [resource]}    what else differs beneath a skill, for build.py to warn of where the page shows no change}
The dumps' texts, but where the mod was edited since its dump the mod itself: a text or value the game's files give as the dump does for vanilla.

  python -X utf8 heroes.py "<folder of a DUMPALL without the mod>"    that file alone, in some 20 seconds"""
import collections, json, os, re, shutil, sys, tempfile
if __name__ == '__main__':
    HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path.insert(0, TOOLS); os.chdir(TOOLS)
import traits, empiretree
import abilities, alltexts, heroskills
from spells import holders
from affinityattacks import Game, fields, refs, hexid
from ancientwonders import text_of
from citytree import value, snake

AFFINITIES = ('Nature', 'Chaos', 'Astral', 'Materium', 'Order', 'Shadow')
# what a signature skill's tag set says of when a ruler is offered it: the game's Signature Hero Skill Paths, a skill at 4, 8, 12 and 16
LEVELS = {'DragonSignatureSkill.Minor': '4', 'DragonSignatureSkill.Major': '8', 'DragonSignatureSkill.BreathWeapon': '12', 'DragonSignatureSkill.Elder': '16',
          'EldritchSignature.Minor': '4', 'EldritchSignature.Major': '12', 'EldritchSignature.ForgottenTome': '8/16',
          'HeroSkillArchetype.AffinityDedication.Initiate': '4', 'HeroSkillArchetype.AffinityDedication.Adept': '8',
          'HeroSkillArchetype.AffinityDedication.Master': '12', 'HeroSkillArchetype.AffinityDedication.Paragon': '16'}
KINDS = {'DragonSignatureSkill': 'Dragon Lord', 'EldritchSignature': 'Eldritch Sovereign', 'HeroSkillArchetype': 'Heroes'}
# a Forgotten Tome gives an ability of its own for each spell; none is in the dump
FORGOTTEN = {'Rot Away': '0000049700000B55', 'Mass Plague': '000003E300005786', 'Debilitation': '0000049700000B59', 'Arcfire Typhoon': '000003E300005775',
             'Blazing Chain Lightning': '0000049700000B6E', 'Arcfire Weapons': '0000049700000B72', 'Cosmic Barrage': '000003E300005741', 'Astral Storm': '000003E300005702',
             'Astral Rift': '000003E30000570A', 'Renew': '000003E300005753', 'Blessed Champion': '0000049700000B80', 'Blessed Judgment': '0000049700000B84',
             'Frost Hex': '0000049700000B27', 'Fire Hex': '0000049700000B31', 'Necro Hex': '0000049700000B3B', 'Eldritch Mind Control': '0000049700000A47'}
BREATH = {'Nature': ('000003E300006C58', '000003E300006C9B'), 'Chaos': ('000003E300006C52', '000003E300006C98'), 'Astral': ('000003E300006C5E', '000003E300006CA1'),
          'Materium': ('000003E300006C51', '000003E300006C95'), 'Order': ('000003E300006C55', '000003E300006CA4'), 'Shadow': ('000003E300006C5B', '000003E300006C9E')}    # of the lesser and of the cone breath
# changes no text tells: skill, the values, each (resource, path to the field), and what to say ({0} vanilla, {1} the mod)
WEAPONS = {'Sword': ('00000497000025F1', '000004970000172B', '0000049700001732', '0000049700001739'), 'Glaive': ('0000049700002892', '0000049700001740'),
           'Bow': ('00000497000025F8', '000004970000288B'), 'Hammer': ('0000049700002880', '000004970000174E'), 'Shield': ('0000049700002876', '0000049700001747')}
AP = {"'None'": 0, "'One'": 1, "'All'": 3}
HIDDEN = [(r'Conjure Animated .*', {v: [(v, 'Action Points')] for l in WEAPONS.values() for v in l}, 'now spawns with {1} AP'),
          (r'Awaken Corrupted Soul', [('000004C000000B61', 'Action Points')], 'now spawns with {1} AP'),
          (r'Fleshweaver|Puppeteer', [('0000049700000A7A', 'Num Turns')], '(Empower now lasts {1} Turns)'),
          (r'Fleshsculptor', [('0000049700000A84', 'Num Turns')], '(Greater Empower now lasts {1} Turns)'),
          (r'Willbreaker', [('0000048D0000102B', 'Effects#000003E1000013BD')], 'Willbreaker now inflicts {1}x instead of {0}x Weakened'),
          (r'Reaper', [('0000049700003532', 'Group Name')], '(No longer stacks with Kill Shot or Death Surge)'),
          (r'Reaper', [('0000049700003532', 'Friendly Fire Filter')], '(No longer triggers from friendly units)'),
          (r'Reaper', [('0000049700003598', 'Ability Filter/Forbidden Requisites?0000045E0000097A')], "(No longer works on abilities that Can't be Refreshed)"),
          (r'Kill Shot', [('0000048B000004DC', 'Group Name')], '(No longer stacks with Reaper or Death Surge)'),
          (r'Kill Shot', [('0000048B000004DD', 'Reset Once Per Battle')], '(No longer refreshes Once per Battle abilities)')]
ANIMALS = '000004C000000691', ('Polymorph', 'Reincarnate')    # the list of lists of the animals these two pick from
# changed as a thing of its own, told of in its own tab or row: Sundered Defense's and Resistance's stacks, Vicious Killer, how long Eldritch Mind Control lasts
ELSEWHERE = empiretree.ELSEWHERE | {'000003E1000013D2', '000003E3000049BF', '0000049700000F12'}

plain = lambda s: re.sub(r'\W+', ' ', re.sub(r'\[/?hyperlink[^\]]*\]|<[^>]*>', '', s or '')).strip()
def number(node, path):
    for k in path.split('/'): node = fields(node).get(k)
    return int(float(value(node))) if node is not None and value(node) is not None else 0

def base_stats(g):
    """Each ruler's own: the heroes' stats, what its kind adds, and its income's numbers"""
    stats = lambda r, at: [number(g.node(r), f'{at}/{k}') for k in ('Defenses/Armor', 'Defenses/Resistance', 'Hit Points')]
    base, status = stats('00000103000001C2', 'Base Stats'), number(g.node('000003EB00000487'), 'Resistance')
    fast, slow = int(re.search(r'\d+', str(value(fields(fields(fields(g.node('000003E300004F29')).get('Screen Description')).get('replacements')[1][0]).get('value')))).group()), \
        number(g.node('00000497000000ED'), 'Tactical Move Points')
    income = lambda r: [number(e, 'Value') for e in fields(fields(g.node(r)).get('Income Flat')).get('Entries')[1]]
    def giant(r, i):
        f = fields(g.node(r)); d = fields(f.get('Defense Modification')); more = stats('0000049700001A36', 'Bonus')
        prot = [[int(value(v)), k] for k, v in fields(f.get('Damage Reduction')).items() if v[0] == 'v']
        a = [int(value(d.get(k)) or 0) for k in ('Armor', 'Resistance')]
        return dict(zip(('def', 'res', 'hp'), [x + y + z for x, y, z in zip(base, more, a + [0])]), prot=prot, mv=fast, income=income(i))
    own = lambda bonus, mv, i=(): dict(zip(('def', 'res', 'hp'), [x + y for x, y in zip(base, bonus)]), prot=[], mv=mv, income=list(i))
    out = {'Wizard King': own([0] * 3, 4, income('0000048D00000FAE')), 'Champion': own([0] * 3, 4), 'Dragon Lord': own(stats('000003E300007121', 'Bonus'), fast),
           'Eldritch Sovereign': own([0] * 3, slow), 'Storm Giant King': giant('0000049700001680', '00000497000018F8'), 'Frost Giant King': giant('000004970000267B', '0000049700002665'),
           'Rock Giant King': giant('0000049700001681', '0000049700001A22'), 'Fire Giant King': giant('0000049700001682', '0000049700001A25'),
           'Elder Vampire': own(stats('00000497000048E5', 'Bonus'), 4), 'Heroes': own([0] * 3, 4)}
    for x in out.values(): x['status'] = status
    return out

def tags(g, r):
    n = fields(g.node(r)).get('Tag Set'); f = fields(n)
    link = refs(f.get('TagSetLink')) or refs(n)
    return ([g.name(i) for _, i in link] if link else list(f['field_1'][1]) if 'field_1' in f else [])

def kind_and_level(g, r, slug):
    """Whose signature skill, and at which level"""
    t = tags(g, r); at = next((LEVELS[k] for k in LEVELS if k in t), None)
    m = re.search(r'Tier (\d)', ' '.join(t)); rune = re.match(r'giant_signature_\w+?_rune_(\d)', slug)
    if rune: return 'Giant King', str(4 * int(rune.group(1)))
    if m: return 'Elder Vampire', str(4 * int(m.group(1)))
    return next((KINDS[x.split('.')[0]] for x in t if x.split('.')[0] in KINDS), None), at

def build(games, T, dumps, warn=print):
    """games, their texts (alltexts.Texts) and {file: dump} of both sides"""
    out = {'skills': {}, 'abilities': {}, 'breath': {}, 'base': {}, 'hidden': collections.defaultdict(list), 'silent': {}, 'signature': {}}
    V, M = games['V'], games['M']; own_texts, ability_of, shown = {}, {}, {}
    byid = {s: {hexid(e['resid']): e for e in dumps[s]['HeroSkills']} for s in games}
    slugs = {s: {a['slug']: a for a in dumps[s]['Abilities']} for s in games}
    _, _, trees = heroskills.hero_trees(M, T['M'])
    signature = heroskills.signature_affinities(M, T['M']); affinity = heroskills.affinity_skills(M)
    # what the Training Camp sells; the dump lacks one of them, Supreme Magic
    shop = [i for r in M.of_class('THeroSkillShopItem') for _, i in traits.prophecies_links(M.node(r)) if M.cls(i) == 'THeroSkill']
    for s, g in games.items():
        for r in shop:
            if r in g.raw and r not in byid[s]: byid[s][r] = {'resid': int(r, 16), 'id': snake(g.name(r)), 'name': text_of(T[s], r, 'Screen Name'), 'description': text_of(T[s], r, 'Screen Description')}
    wanted = {hexid(int(k)) for k in (*trees, *signature, *affinity)} | set(shop)
    live, live_abilities = {}, {}
    for s, g in games.items():
        A = abilities.Abilities(g, T[s])
        with tempfile.TemporaryDirectory() as site:    # heroskills.py reads the dump of a site
            os.makedirs(site + '/Data/EN'); json.dump(dumps[s]['HeroSkills'], open(site + '/Data/EN/HeroSkills.json', 'w', encoding='utf-8'))
            texts, needs = heroskills.signature_texts(g, T[s], site, []), heroskills.unlock_requirements(g, T[s], site)
        skills, found = out['skills'].setdefault(s, {}), {}
        rituals = {r: [i for _, i in traits.prophecies_links(g.node(r)) if g.cls(i) == 'TSideProperty'] for r in wanted if r in g.raw and 'Ritual' in g.name(r)}
        casts = holders(g, sorted({i for l in rituals.values() for i in l}))    # the spells that need what a skill gives
        for r in sorted(wanted, key=lambda r: int(r, 16)):
            e = byid[s].get(r)
            if r not in g.raw or not e: continue
            k = str(e['resid']); beneath = [i for _, i in traits.prophecies_links(g.node(r)) if i in g.raw]
            names = {**{re.sub(r'[\W_]+', '_', snake(g.name(i) or '')).strip('_'): i for i in beneath}, **{i.lower(): i for i in beneath}}
            for x in e.get('abilities') or []:
                short = re.sub(r'[\W_]+', '_', x['slug'][:-len(e['id']) - 1] if x['slug'].endswith('_' + e['id']) else x['slug']).strip('_')
                i = names.get(short) or next((q for n, q in names.items() if n.replace('_s_', 's_') == short), None)
                if i: found[x['slug']] = i
                else: warn(f"  {s}: an ability not found beneath its skill: {e['name']} {x['slug']}")
            own_texts[s, r] = text_of(T[s], r, 'Screen Description')
            needed = {}
            for q in needs.get(k, []):
                m = re.match(r'(\d+) .*?(\w+)(?: Affinity)?$', plain(q.get('text') or ''))
                if m: needed[m.group(2)] = int(m.group(1))
            spells = {text_of(T[s], q, 'Screen Name').strip() for i in rituals.get(r, ()) for q in casts.get(i, ()) if g.cls(q).endswith('OperationR')}
            skills[k] = {'n': e['name'], 'id': e['id'], 'd': e.get('description') or '', 't': texts.get(k, ''), 'a': [x['slug'] for x in e.get('abilities') or []],
                         'u': needed, 's': sorted(filter(None, spells))}
        for q in ('0000048d0000036a', '000003e3000049bf'):    # what the items give: Crowmaster, Vicious Killer
            if q in slugs[s]: found[q] = q.upper()
        live_abilities[s] = {k: A.entry(i) if g.cls(i) == 'TAbilityProperty' else {'name': text_of(T[s], i, 'Screen Name'), 'description': text_of(T[s], i, 'Screen Description')} for k, i in found.items()}
        ability_of[s] = found
        out['abilities'][s] = {k: slugs[s][k] for k in found if k in slugs[s]}
        for k in found:
            if k not in slugs[s]: warn(f'  {s}: an ability the dump lacks: {k}'); out['abilities'][s][k] = live_abilities[s][k]
        for n, i in FORGOTTEN.items(): out['abilities'][s][n] = A.entry(i)
        out['breath'][s] = {a: [text_of(T[s], next(i for _, i in traits.prophecies_links(g.node(p)) if g.cls(i) == 'TExtraEffectAbilityModifier'), 'Effect Description') for p in l] for a, l in BREATH.items()}
        out['base'][s] = base_stats(g)
    # what the mod changed after its dump: only where the files give vanilla's text just as vanilla's dump has it
    newer = []
    for k, e in out['skills']['M'].items():
        r = hexid(int(k)); o = out['skills']['V'].get(k)
        if e['d'] and o and plain(own_texts['V', r]) == plain(o['d']) and plain(own_texts['M', r]) != plain(e['d']): e['d'] = own_texts['M', r]; newer.append(e['n'])
    same = {'description': lambda t: re.sub(r'\bTurns\b', 'Turn', plain(t)),    # the dump has "3 Turn" where a text links to the concept
             'damage': str.split, 'actionPoints': str.strip, 'range': str, 'accuracy': str,
            'requisites': lambda l: sorted(plain(x['requisite']) for x in l), 'notes': lambda l: sorted(plain(x['note']) for x in l)}
    for k, a in out['abilities']['M'].items():
        v, lv, lm = out['abilities']['V'].get(k), live_abilities['V'].get(k), live_abilities['M'].get(k)
        if not (v and lv and lm) or k not in slugs['M'] or ability_of['V'][k] != ability_of['M'][k]: continue
        for f, how in same.items():
            get = lambda x: how(x.get(f) or ([] if f in ('requisites', 'notes') else ''))
            if f in lv and get(v) == get(lv) and get(a) != get(lm):
                a = out['abilities']['M'][k] = {**a, f: lm[f]}; newer.append(f"{a['name']} ({f})")
                if f == 'description': v = out['abilities']['V'][k] = {**v, f: lv[f]}    # both written the one way
    if newer: print('  newer than the mod\'s dump:', ', '.join(dict.fromkeys(newer)))
    # the trees, the signature skills
    out['trees'] = {k: [t['kind'], t['name'], t.get('type')] for k, t in trees.items()}
    for k, a in signature.items():
        kind, at = kind_and_level(M, hexid(int(k)), out['skills']['M'][k]['id'])
        if not kind or not at: warn(f"  a signature skill without its ruler or level: {out['skills']['M'][k]['n']} {tags(M, hexid(int(k)))}")
        out['signature'][k] = [kind, at, a.split('/')]
    out['affinity'], out['shop'] = affinity, [str(int(r, 16)) for r in shop]
    # what no text tells
    def say(k, sentence):
        if sentence not in out['hidden'][k]: out['hidden'][k].append(sentence)
    names = {k: re.sub(r'<[^>]*>', '', e['n']).strip() for k, e in out['skills']['M'].items()}
    back = {}
    for r in M.of_class('TUnitDynamicPropertyGroupData'):
        for _, i in refs(fields(M.node(r)).get('Dynamic Group Link')): back.setdefault(i, []).append(r)
    skills = {r for g in games.values() for c in ('THeroSkill', 'TSignatureHeroSkill') for r in g.of_class(c)}
    skip = skills | ELSEWHERE; under = {k: empiretree.beneath(M, hexid(int(k)), back, skip) for k in names}
    used = set()
    for n, vals, sentence in HIDDEN:
        at = [k for k in names if re.fullmatch(n, names[k])]
        if not at: warn(f'  no skill of this name any more: {n}')
        for k in at:
            mine = [v for r, v in vals.items() if r in under[k]][0] if isinstance(vals, dict) else vals
            told = told_of(games, mine); used |= {r for r, _ in mine}
            if told: say(k, sentence.format(*(AP.get(t, t) for t in told)))
            else: warn(f'  no longer different: {names[k]}, {sentence}')
    pool, who = ANIMALS
    sets = {s: {v[1].strip("'").removesuffix('_SET') for _, c in refs(fields(g.node(pool)).get('Sub Categories')) for v in (fields(g.node(c)).get('Sets') or ('l', []))[1]} for s, g in games.items()}
    bare, tiers = lambda x: x.strip("'").removesuffix('_SET'), {}    # {side: {set: the requisites its units' tiers give, 'Tier 1 Requisite'; an evolving unit has a tier resource of its own}}
    for s, g in games.items():
        t = tiers[s] = collections.defaultdict(set)
        for q in g.of_class('TUnitSet'):
            f = fields(g.node(q))
            for _, u in refs(f.get('Units')):
                if u in g.raw: t[bare(value(f.get('SetName')))] |= {q for _, i in refs(fields(g.node(u)).get('Tier Resource Link')) for _, q in refs(fields(g.node(i)).get('Requisites'))}
    def picks(s, k):
        """What a skill can pick: the animals of the tiers its effects ask for, Polymorph's the first only"""
        g, asked = games[s], set()
        for q in under[k]:
            if q in g.raw and pool in {i for _, i in refs(fields(g.node(q)).get('Unit Category Link'))}:
                asked |= {i for _, i in refs(fields(fields(g.node(q)).get('Summoned Requisite Filter')).get('Must Have Requisites'))}
        if not asked: warn(f'  no tier found of what {names[k]} picks')
        lost = [x for x in sets[s] if not tiers[s][x]]
        if lost: warn(f'  no tier found of {", ".join(lost)}')
        return {x for x in sets[s] if tiers[s][x] & asked}
    for k, n in names.items():
        if n not in who: continue
        new, gone = (sorted(picks(a, k) - picks(b, k)) for a, b in ('MV', 'VM'))
        if not new + gone: continue
        used |= {c for _, c in refs(fields(M.node(pool)).get('Sub Categories'))} | {pool}
        say(k, ' and '.join([f'{len(new)} animals added to the pool'] * bool(new) + [f"{', '.join(x.replace('_', ' ').title() for x in gone)} removed from it"] * bool(gone)))
    links = lambda g, r: {i for e in heroskills.unlock_entries(fields(g.node(r)).get('Unlock Requirements')) for _, i in refs(e.get('Base Hero Skill'))}
    no = lambda g, r: {i for _, i in refs(fields(g.node(r)).get('Excluded Skill Links'))}
    for k, n in names.items():
        r = hexid(int(k))
        if r not in V.raw: continue
        for q in links(M, r) - links(V, r):
            if str(int(q, 16)) in names: say(str(int(q, 16)), f'now links to {n}')
        for q in no(V, r) - no(M, r):
            if str(int(q, 16)) in names: say(k, f'(Can now be combined with {names[str(int(q, 16))]})')
        for q in no(M, r) - no(V, r):
            if str(int(q, 16)) in names: say(k, f'(Can no longer be combined with {names[str(int(q, 16))]})')
    differs = {}
    for k, l in under.items():
        for q in l:
            if q not in differs: differs[q] = q not in V.raw or V.raw[q] != M.raw[q] and empiretree.effect(V, q) != empiretree.effect(M, q)
        found = [f'{q} {M.name(q)}' for q in sorted(l) if differs[q] and q not in used and q != hexid(int(k))]
        if found: out['silent'][k] = found
    return out

def with_dumps(games, texts, folders, T=None):
    """build() with what it reads: the games, their texts by id and the folders of both dumps; T: those texts indexed already"""
    T = T or {s: alltexts.Texts(games[s], texts[s]) for s in 'VM'}
    dump = lambda s, f: (lambda d: d['Abilities'] if isinstance(d, dict) else d)(json.load(open(f'{folders[s]}/{f}.json', encoding='utf-8-sig')))
    return build(games, T, {s: {f: dump(s, f) for f in ('HeroSkills', 'Abilities')} for s in 'VM'})

def told_of(games, vals):
    """[vanilla, mod, vanilla, mod...] of the values, None when none of them differs any more; "Effects?<id>" asks whether a list has that one,
    "Effects#<id>" how often"""
    told = []
    for r, path in vals:
        found = []
        for s in 'VM':
            n = games[s].node(r); at, how, one = re.match(r'([^?#]*)([?#]?)(.*)', path).groups()
            for k in at.split('/'): n = fields(n).get(k)
            if how: found.append(([i for _, i in refs(n)].count(one) if how == '#' else one in [i for _, i in refs(n)], None)); continue
            found.append((None, None) if n is None else (n[1], n[2] if len(n) > 2 else None))
        (a, da), (b, db) = found
        told += [a if a is not None else db, b if b is not None else da]
    return told if any(told[i] != told[i + 1] for i in range(0, len(told), 2)) else None

if __name__ == '__main__':
    import aow4diff, tooltips
    cfg = aow4diff.load_config(); acp = empiretree.live_mod(cfg)
    games = {'V': Game(cfg, None), 'M': Game(cfg, acp)}
    found = with_dumps(games, {'V': tooltips.load_texts(cfg['game'], ''), 'M': tooltips.load_texts(cfg['game'], os.path.dirname(acp))},
                       {'V': sys.argv[1], 'M': cfg['site'] + '/Data/EN'})
    json.dump(found, open(HERE + '/cache/heroes.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    name = lambda k: found['skills']['M'][k]['n']
    print({k: len(v) for k, v in found.items()}); print('hidden:', *(f'{name(k)}: {v}' for k, v in found['hidden'].items()), sep='\n  ')
    print('base:', *found['base']['V'].items(), *((k, v) for k, v in found['base']['M'].items() if v != found['base']['V'][k]), sep='\n  ')
