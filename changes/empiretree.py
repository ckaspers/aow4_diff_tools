"""The Empire Tree as the game has it, for the Empire Tree tab; game_extras.py writes cache/empire.json:
  {tree: {V, M: [skill]}        the skills the tree shows (EmpireProgression.json also has some it doesn't: Wizard King, Advanced Seafaring)
   hidden: {skill: sentence}    changes the skill's text doesn't tell, with the values of both sides
   same: [skill]}               the mod words it otherwise, its effect is the same

  python -X utf8 empiretree.py "<folder of a DUMPALL without the mod>"    that file alone, in some seconds"""
import glob, json, os, re, sys
if __name__ == '__main__':
    HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path.insert(0, TOOLS); os.chdir(TOOLS)
import aow4diff, traits
from affinityattacks import Game, fields, refs
from citytree import value
from unitextras import screen_text

# what a skill gives too but changed as a thing of its own, told of in its own tab: Sundered Resistance's stacks, Low Maintenance's part of the upkeep
ELSEWHERE = {'000003E100001403', '000003E100001404', '0000045E0000063A'}
percent = lambda n: [v for x in (fields(fields(n).get('Screen Description')).get('replacements') or ('l', []))[1]
                     for v in [value(fields(x).get('value'))] if re.search(r'\d', v or '')]
effect = lambda g, r: sorted(x for x in traits.leaves(g.node(r)) if not x[0].startswith('/Cost Data'))    # its cost stands in a column of its own

def live_mod(cfg):
    """The mod's .acp as players have it: Steam's Workshop copy, so that an edit not released yet isn't listed. Without one, that in the Mods folder"""
    acp = aow4diff.mod_acps(cfg)[0]    # Steam's folders: steamapps/common/<game>, steamapps/workshop/content/<game's number>/<item's>
    live = glob.glob(glob.escape(os.path.dirname(os.path.dirname(cfg['game']))) + '/workshop/content/1669000/*/' + glob.escape(os.path.basename(acp)))
    return live[0] if live else acp
def beneath(game, r, back, others):
    """What a skill leads to: its links, the data of its dynamic groups, and what looks for a property of its (Utopian Society's is a mere marker)"""
    seen, todo = {r}, [(r, 0)]
    while todo:
        q, d = todo.pop(0)
        for x in dict.fromkeys([i for _, i in traits.prophecies_links(game.node(q))] + back.get(q, [])) if d < 5 else ():
            if x in game.raw and x not in seen and x not in others and not traits.STOP.search(game.cls(x) or ''): seen.add(x); todo.append((x, d + 1))
    return seen

def build(games, texts, dumps, warn=print):
    """games, texts and EmpireProgression.json of both sides"""
    V, M = games['V'], games['M']
    tree, names = {}, {}
    for s, g in games.items():
        inside = {i for r in g.of_class('TEmpireProgressionSkillTreeR') for _, i in traits.prophecies_links(g.node(r))}
        names[s] = {r: traits.bare(screen_text(g, texts[s], r)) for r in g.of_class('TEmpireProgressionSkillR') if r in inside}
        tree[s] = [e['name'] for e in dumps[s] if e.get('category') and traits.bare(e['name']) in set(names[s].values())]
    skills = {r for g in games.values() for r in g.of_class('TEmpireProgressionSkillR')}
    back = {}
    for r in M.of_class('TUnitDynamicPropertyGroupData'):
        for _, i in refs(fields(M.node(r)).get('Dynamic Group Link')): back.setdefault(i, []).append(r)
    given = {i for r in names['M'] for _, i in refs(fields(M.node(r)).get('Side Properties'))}
    for r in M.raw:
        if r in skills or r in V.raw and V.raw[r] == M.raw[r] or not (M.cls(r) or '').endswith('Property'): continue
        for i in {i for _, i in traits.prophecies_links(M.node(r))} & given: back.setdefault(i, []).append(r)
    said = {s: {traits.bare(e['name']): traits.bare(e['description']) for e in dumps[s]} for s in 'VM'}
    hidden, same = {}, []
    for r, n in names['M'].items():
        if r not in names['V']: continue
        differs = [q for q in beneath(M, r, back, skills | ELSEWHERE) if q not in V.raw or V.raw[q] != M.raw[q] and effect(V, q) != effect(M, q)]
        text = said['V'].get(names['V'][r]) != said['M'].get(n)
        if text and not differs: same.append(n); warn('  the mod words this skill otherwise, its effect is the same:', n)
        if text or not differs: continue
        told = []
        for q in differs:    # a property with a text of its own, whose number changed: Order of the Thunderer
            a, b = (percent(g.node(q)) if q in g.raw else [] for g in (V, M)); called = traits.bare(screen_text(M, texts['M'], q) or '')
            if called and len(a) == len(b) == 1 and a != b:
                more = int(re.sub(r'\D', '', b[0])) > int(re.sub(r'\D', '', a[0]))
                told.append(f"{called} {'increased' if more else 'reduced'} from {a[0]} to {b[0]}.")
            else: warn('  a skill that differs in more than its text tells:', n, q, M.name(q))
        if told: hidden[n] = f"Same effect{'s' * (len(told) > 1)}, " + ' '.join(sorted(told))
    return {'tree': tree, 'hidden': hidden, 'same': same}

if __name__ == '__main__':
    import tooltips
    cfg = aow4diff.load_config(); acp = live_mod(cfg)
    dump = lambda d: json.load(open(d + '/EmpireProgression.json', encoding='utf-8-sig'))
    found = build({'V': Game(cfg, None), 'M': Game(cfg, acp)}, {'V': tooltips.load_texts(cfg['game'], ''), 'M': tooltips.load_texts(cfg['game'], os.path.dirname(acp))},
                  {'V': dump(sys.argv[1]), 'M': dump(cfg['site'] + '/Data/EN')})
    json.dump(found, open(HERE + '/cache/empire.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print({s: len(l) for s, l in found['tree'].items()}, found['hidden'], found['same'])
