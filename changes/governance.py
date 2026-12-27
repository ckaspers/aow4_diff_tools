"""The governors and the ambitions as the game has them, for the Governance tab; game_extras.py writes cache/governance.json:
  {governors: {V, M: [[id, name, [its text at each level]]]}, ambitions: {V, M: [[name, [{type, text, renown, repeatable, rewards [[name, text]]}]]]}
   silent: {governor or ambition: [resource]}    what differs beneath one whose texts are the same, for build.py to warn of}
The dumps' texts, but where the mod was edited since its dump the mod itself: a text or value the game's files give as the dump does for vanilla.
An ambition no hero is offered (Necromancer, Martyr) is left out.

  python -X utf8 governance.py "<folder of a DUMPALL without the mod>"    that file alone, in some 20 seconds"""
import json, os, re, sys
if __name__ == '__main__':
    HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path[:0] = [TOOLS, HERE]; os.chdir(TOOLS)
import traits, empiretree
import alltexts, heroskills
from affinityattacks import Game, fields, refs, hexid
from ancientwonders import text_of
from citytree import value
from heroes import plain, ELSEWHERE

STOP = re.compile('TBaseUnitR|TGameIcon|Tome|TUnitRequisite|TMagicSpell|TCombatBehavior|TGCM|TRMG|Concept|TResourceStatic|TPlayerAttribute|TUnitTag|Culture')
def beneath(g, r, depth=4):
    seen, todo = {r}, [(r, 0)]
    while todo:
        q, d = todo.pop(0)
        for _, i in traits.prophecies_links(g.node(q)) if d < depth else ():
            if i in g.raw and i not in seen and not STOP.search(g.cls(i) or ''): seen.add(i); todo.append((i, d + 1))
    return seen

def build(games, T, dumps, warn=print):
    """games, their texts (alltexts.Texts) and {file: dump} of both sides"""
    out, newer = {'governors': {}, 'ambitions': {}, 'silent': {}}, []
    # what the files say: {governor: {level: text}}, {ambition: {field: value}}
    levels, single, under = {s: {} for s in games}, {s: {} for s in games}, {}
    entries = lambda g, r: (fields(fields(g.node(r)).get('Governor Level Settings') or ('o', '', [])).get('Entries') or ('l', []))[1]
    for s, g in games.items():
        for r in g.of_class('THeroTraitProperty'):
            if value(fields(g.node(r)).get('Category')) != 'Governance': continue
            texts = [alltexts.site_markup(heroskills.node_text(T[s], g, fields(e).get('Effect Description'))) for e in entries(g, r)]
            levels[s].setdefault(text_of(T[s], r, 'Screen Name').strip(), []).append((r, texts))
        for r in g.of_class('THeroDestinyR'):
            for _, i in refs(fields(g.node(r)).get('Ambitions')):
                f = fields(g.node(i))
                renown = next((value(fields(x).get('Value')) for x in (f.get('Reward Hero Attributes') or ('l', []))[1]), None)
                props = [p for _, p in refs(f.get('Reward Hero Properties')) + refs(f.get('Reward Unit Properties'))]
                single[s][text_of(T[s], r, 'Screen Name').strip(), (value(f.get('Type')) or 'Minor').lower()] = \
                    (i, {'text': text_of(T[s], i, 'Screen Description'), 'renown': int(renown or 0), 'rewards': [[text_of(T[s], p, 'Screen Name'), text_of(T[s], p, 'Screen Description')] for p in props]})
    for s in games:
        out['governors'][s] = [[e['id'], e['name'], [x['effect_description'] for x in sorted(e['level_data'], key=lambda x: x['level'])]] for e in dumps[s]['Governance']]
        out['ambitions'][s] = [[e['name'], [{'type': a['type'], 'text': a['screen_description'], 'renown': a['reward_renown'], 'repeatable': a['repeatable'],
                                             'rewards': [[p['name'], p['screen_description']] for p in a['reward_properties']]} for a in e['ambitions']]]
                               for e in dumps[s]['Destinies'] if e['available_to_rulers'] or e['available_to_non_rulers']]
    # what the mod changed after its dump: only where the files give vanilla's text just as vanilla's dump has it
    was = {(i, n): l for i, n, l in out['governors']['V']}
    for i, n, l in out['governors']['M']:
        v, a, b = was.get((i, n)), levels['V'].get(n), levels['M'].get(n)
        if not (v and a and b): warn(f'  a governor of one side only: {n}'); continue
        if len(b) > 1: continue    # the Giant King's four, one for each clan
        for k, t in enumerate(l):
            if plain(v[k]) == plain(a[0][1][k]) and plain(t) != plain(b[0][1][k]): l[k] = b[0][1][k]; newer.append(f'{n} {k + 1}')
            elif plain(v[k]) != plain(a[0][1][k]): warn(f'  the files give another text than the dump: {n} {k + 1}: {plain(a[0][1][k])} / {plain(v[k])}')
    was = {(n, a['type']): a for n, l in out['ambitions']['V'] for a in l}
    for n, l in out['ambitions']['M']:
        for a in l:
            v, (_, x), (_, y) = was[n, a['type']], single['V'][n, a['type']], single['M'][n, a['type']]
            for f in ('text', 'renown', 'rewards'):
                same = lambda p, q: p == q if f == 'renown' else plain(str(p)) == plain(str(q))
                if same(v[f], x[f]) and not same(a[f], y[f]): a[f] = y[f]; newer.append(f"{n} {a['type']} ({f})")
                elif not same(v[f], x[f]): warn(f"  the files give another {f} than the dump: {n} {a['type']}: {x[f]} / {v[f]}")
    if newer: print('  newer than the mod\'s dump:', ', '.join(dict.fromkeys(newer)))
    # what no text tells
    V, M = games['V'], games['M']
    texts = {s: {**{(n, k): plain(t) for _, n, l in out['governors'][s] for k, t in enumerate(l)}, **{(n, a['type']): plain(str([a['text'], a['renown'], a['rewards']])) for n, l in out['ambitions'][s] for a in l}} for s in 'VM'}
    changed = lambda q: q not in ELSEWHERE and (q not in V.raw or V.raw[q] != M.raw[q] and empiretree.effect(V, q) != empiretree.effect(M, q))
    colony = lambda e: {i for f in ('Colony Properties', 'Side Properties') for _, i in refs(fields(e).get(f))}
    first = lambda g, r, k: {i for _, i in refs(fields(g.node(r)).get('Governor Colony Properties'))} if not k else set()    # the first level's is the governor's own
    for n, l in levels['M'].items():
        for r, _ in l:
            for k, (a, b) in enumerate(zip(entries(V, r), entries(M, r))):
                a, b = colony(a) | first(V, r, k), colony(b) | first(M, r, k)
                found = sorted((a ^ b) | {q for i in b for q in beneath(M, i, 2) if changed(q)})
                gone = texts['V'][n, k] == texts['M'][n, k]
                new = [q for q in found if q not in V.raw]    # one the mod made counts even beside a changed text
                for q in found if gone else []: out['silent'].setdefault(f'{n} {k + 1}', []).append(f'{q} {M.name(q)}' + (' (new)' if q in new else ''))
    for (n, t), (i, _) in single['M'].items():
        if (n, t) not in texts['M']: continue
        for q in sorted(beneath(M, i)):
            if changed(q) and (texts['V'][n, t] == texts['M'][n, t] or q == i and [x for x in empiretree.effect(M, q) if x not in empiretree.effect(V, q) and 'Reward Hero' not in x[0]]):
                out['silent'].setdefault(f'{n} {t}', []).append(f'{q} {M.name(q)}')
    return out

def with_dumps(games, texts, folders, T=None):
    """build() with what it reads: the games, their texts by id and the folders of both dumps; T: those texts indexed already"""
    T = T or {s: alltexts.Texts(games[s], texts[s]) for s in 'VM'}
    return build(games, T, {s: {f: json.load(open(f'{folders[s]}/{f}.json', encoding='utf-8-sig')) for f in ('Governance', 'Destinies')} for s in 'VM'})

if __name__ == '__main__':
    import aow4diff, tooltips
    cfg = aow4diff.load_config(); acp = empiretree.live_mod(cfg); print('the mod:', acp)
    games = {'V': Game(cfg, None), 'M': Game(cfg, acp)}
    for g in games.values(): g.cfg = cfg
    found = with_dumps(games, {'V': tooltips.load_texts(cfg['game'], ''), 'M': tooltips.load_texts(cfg['game'], os.path.dirname(acp))}, {'V': sys.argv[1], 'M': cfg['site'] + '/Data/EN'})
    json.dump(found, open(HERE + '/cache/governance.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print({k: len(v['M']) if k != 'silent' else v for k, v in found.items()})
