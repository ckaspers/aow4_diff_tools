"""What the dump lacks of the city structures, Special Province Improvements and siege projects, for the Structures, SPIs and Siege tabs; game_extras.py writes cache/structures.json:
  {roots: {V, M: [[name, [[resource, value]], Fortification Health]]}    the Throne and Town Hall I, which the dump leaves out
   cultures: {key: name}    those of CityTreeLinks.json: feudal_monarchy: Feudal Monarchy, as the sheet has them in brackets
   structures: {resid: {affinity: [V, M]        how much of its affinity it needs (the Bolstering Matrices)
                        alone: [V, M]           its description is all the game shows, without the effects it predicts (Show Prediction)
                        needs: [resid]          structures it needs in the mod only; the Town Hall its Tier needs is the Misc tab's
                        removed: true           the mod switched it off (the Rooms of Recall)
                        text: "..."             its description where the mod changed it after its dump
                        income: {resource: [the dump's, now]}    the same of what it yields (the Collector's City Stability)
                        silent: [resource]}}}   what differs beneath one whose texts and costs are the same, for build.py to warn of
   siege: {resid: {text, silent}}               the same two of the siege projects
What players can build, and which culture's or tome's it is, is in the site's Data/GEN/CityTreeLinks.json, and which improvement nobody can build in
StructurePredictions.json (both citytree.py).

  python -X utf8 structures.py "<folder of a DUMPALL without the mod>"    that file alone, in some 15 seconds"""
import json, os, re, sys
if __name__ == '__main__':
    HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path[:0] = [TOOLS, HERE]; os.chdir(TOOLS)
import citytree, empiretree, heroskills, alltexts
from affinityattacks import Game, fields, refs, hexid
from ancientwonders import text_of
from citytree import value
from heroes import plain, ELSEWHERE
from governance import beneath

GIVEN = ('Structure Properties', 'Colony Properties', 'Sector Properties', 'Side Properties')
RESOURCE = {'Structure Production': 'Production', 'Unit Production': 'Draft', 'Happiness': 'City Stability', 'Influence': 'Imperium'}
NEEDED = ('MustHaveStructureProperties', 'RequiredStructureProperties', 'RequiredSideProperties')
def build(games, T, dumps, links, out_of_reach=(), warn=print):
    """games, their texts (alltexts.Texts), StructureUpgrades.json of both sides, CityTreeLinks.json and the improvements nobody can build"""
    V, M = games['V'], games['M']; out = {'roots': {}, 'structures': {}}
    ids = lambda g, r, keys: {i for k in keys for _, i in refs(fields(g.node(r)).get(k))}
    def more(r):
        """{resource: how much more the mod gives of it}, by the properties both sides have"""
        found = {}
        for i in ids(V, r, GIVEN) & ids(M, r, GIVEN):
            for g, sign in ((V, -1), (M, 1)):
                for n, v in citytree.income(g, i) if i in g.raw else (): found[RESOURCE.get(n, n)] = found.get(RESOURCE.get(n, n), 0) + sign * v
        return found
    told = lambda e: {n: int(v) for v, n in re.findall(r'([+-]\d+) ([\w ]+?) income(?=\n|$)', re.sub(' +', ' ', re.sub(r'<[^>]*>', '', e['prediction_description'].replace('<bullet>', '\n'))))}
    for s, g in games.items():
        out['roots'][s] = []
        for x in sorted(citytree.roots(g), key=lambda x: x['section'] == 'city'):
            given = ids(g, x['rid'], GIVEN)
            walls = [int(value(fields(g.node(i)).get('field_1'))) for i in given if g.name(i).strip().endswith('Fortification Health')]
            out['roots'][s].append([text_of(T[s], x['rid'], 'Screen Name'), [y for i in given for y in citytree.income(g, i)], sum(walls)])
    dump = {s: {str(e['resid']): e for e in dumps[s]} for s in games}
    tree = {x['resid']: x for x in links['structures']}
    halls = {i for r in M.of_class('TStructureUpgradeR') if value(fields(M.node(r)).get('IsCityTierUpgrade')) == 'true' for i in ids(M, r, GIVEN)}
    # a structure the mod switched off needs a property nothing gives; without the mod it doesn't need it
    given = {i for r in M.of_class('TStructureUpgradeR') for i in ids(M, r, GIVEN)}
    for rid, e in dump['V'].items():
        r = hexid(rid)
        if rid in tree or e.get('is_sector_upgrade') or r not in V.raw or r not in M.raw: continue
        if any('Unreachable' in M.name(i) for i in ids(M, r, NEEDED) - ids(V, r, NEEDED)): out['structures'][rid] = {'removed': True}
    for rid in [*tree, *(k for k, e in dump['M'].items() if e.get('is_sector_upgrade') and k not in out_of_reach)]:
        r, x = hexid(rid), out['structures'].setdefault(rid, {})
        if r not in V.raw: warn('  a structure only the mod has:', M.name(r)); continue
        a, b = (fields(g.node(r)) for g in (V, M))
        level = [int(value(f.get('RequiredHeroAttributeLevel')) or 0) for f in (a, b)]
        if any(level) and tree.get(rid, {}).get('line') == 'affinity': x['affinity'] = level
        alone = [value(f.get('Show Prediction')) == 'false' for f in (a, b)]
        if any(alone): x['alone'] = alone
        new = ids(M, r, NEEDED) - ids(V, r, NEEDED) - halls
        needs = [o for o in tree if rid in tree and o != rid and tree[o].get('variant') == tree[rid].get('variant') and new & ids(M, hexid(o), GIVEN)
                 and not ids(V, r, NEEDED) & ids(V, hexid(o), GIVEN)]    # the Bathhouse needs the Tavern on both sides, by another property
        if needs: x['needs'] = needs
        elif [i for i in new if not any(i in ids(M, hexid(o), GIVEN) for o in tree)]: warn('  needs what no structure gives:', M.name(r), [M.name(i) for i in new])
        # its description after the mod's dump: only where the files give vanilla's as vanilla's dump has it
        files = {s: alltexts.site_markup(heroskills.node_text(T[s], games[s], fields(games[s].node(r)).get('Screen Description')) or '') for s in games}
        if plain(files['V']) != plain(dump['V'][rid]['description']): x['odd'] = True
        elif plain(files['M']) != plain(dump['M'][rid]['description']): x['text'] = files['M']; print('  newer than the mod\'s dump:', M.name(r))
        was, now = (told(dump[s][rid]) for s in 'VM')
        newer = {n: [now[n], was[n] + v] for n, v in more(r).items() if v and was.get(n) == now.get(n) and n in now
                 and not any(re.search(re.escape(n) + '( income)? per', re.sub(' +', ' ', re.sub(r'<[^>]*>', '', dump[s][rid][k] or ''))) for s in 'VM' for k in ('description', 'prediction_description'))}
        if newer: x['income'] = newer; print('  newer than the mod\'s dump:', M.name(r), newer)
        same = all(dump['V'][rid].get(k) == dump['M'][rid].get(k) for k in ('description', 'prediction_description', 'cost', 'boost_requirements')) and 'text' not in x
        if not same: continue
        own = [y for y in empiretree.effect(M, r) if y not in empiretree.effect(V, r) and not y[0].startswith(('/Script', '/Help')) and y[0][1:] not in NEEDED
               and y[0] != '/RequiredHeroAttributeLevel' and y[1] not in halls]
        under = [q for q in sorted(beneath(M, r, 3) - {r}) if q not in ELSEWHERE and not (newer and citytree.income(M, q)) and M.cls(q) != 'TStructureUpgradeR' and (q not in V.raw or V.raw[q] != M.raw[q] and empiretree.effect(V, q) != empiretree.effect(M, q))]
        found = [' '.join(y) for y in own] + [f'{q} {M.name(q)}' for q in under]
        if found: x['silent'] = found
    odd = [M.name(hexid(k)) for k, x in out['structures'].items() if x.pop('odd', None)]
    if odd: warn(f'  the files give another description than the dump for {len(odd)}:', *odd[:12])
    out['structures'] = {k: x for k, x in out['structures'].items() if x}
    return out

SPELLS = {'000003E300006696'}    # what a project casts, told of in Tomes: Ice Coffin's damage
def siege(games, T, dumps, warn=print):
    """The siege projects whose text the mod changed after its dump, and what differs beneath one whose texts, costs and damage are the same"""
    V, M = games['V'], games['M']; out, was = {}, {e['resid']: e for e in dumps['V']}
    for e in dumps['M']:
        r, o = hexid(e['resid']), was.get(e['resid'])
        if not o: warn('  a siege project only the mod has:', M.name(r)); continue
        files = {s: alltexts.site_markup(heroskills.node_text(T[s], games[s], fields(games[s].node(r)).get('Screen Description')) or '') for s in games}
        x = {}
        if plain(files['V']) != plain(o['description']): warn('  the files give another description than the dump:', M.name(r))
        elif plain(files['M']) != plain(e['description']): x['text'] = files['M']; print('  newer than the mod\'s dump:', M.name(r))
        if 'text' not in x and all(o.get(k) == e.get(k) for k in ('description', 'cost', 'siege_health_damage')):
            differs = [q for q in sorted(beneath(M, r, 8)) if q not in ELSEWHERE | SPELLS and (q not in V.raw or V.raw[q] != M.raw[q] and empiretree.effect(V, q) != empiretree.effect(M, q))]
            if differs: x['silent'] = [f'{q} {M.name(q)}' for q in differs]
        if x: out[str(e['resid'])] = x
    return out

def with_dumps(games, texts, folders, links_path, T=None):
    """build() with what it reads: the games, their texts by id, the folders of both dumps and CityTreeLinks.json; T: those texts indexed already"""
    T = T or {s: alltexts.Texts(games[s], texts[s]) for s in 'VM'}
    load = lambda p: json.load(open(p, encoding='utf-8-sig'))
    links = load(links_path); out = build(games, T, {s: load(f'{folders[s]}/StructureUpgrades.json') for s in 'VM'}, links, load(links_path.replace('CityTreeLinks', 'StructurePredictions'))['unobtainable'])
    out['siege'] = siege(games, T, {s: load(f'{folders[s]}/SiegeProjects.json') for s in 'VM'}, warn=print)
    names = {c['key']: re.sub('^(Cult|School) of ', '', plain(texts['M'][c['name']])) for c in links['cultures']}
    out['cultures'] = {c['key']: (names[c['parent']] + ' ' if c['parent'] else '') + names[c['key']] for c in links['cultures']}
    return out

if __name__ == '__main__':
    import aow4diff, tooltips
    cfg = aow4diff.load_config(); acp = empiretree.live_mod(cfg); print('the mod:', acp)
    games = {'V': Game(cfg, None), 'M': Game(cfg, acp)}
    for g in games.values(): g.cfg = cfg
    found = with_dumps(games, {'V': tooltips.load_texts(cfg['game'], ''), 'M': tooltips.load_texts(cfg['game'], os.path.dirname(acp))},
                       {'V': sys.argv[1], 'M': cfg['site'] + '/Data/EN'}, cfg['site'] + '/Data/GEN/CityTreeLinks.json')
    json.dump(found, open(HERE + '/cache/structures.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(found['roots']); print(*found['structures'].items(), *found['siege'].items(), sep='\n')
