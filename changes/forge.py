"""The Item Forge's infusions for the Item Forge tab; game_extras.py writes cache/forge.json:
  {infusion's id: {on: {V, M}, points: {V, M}, needs: {V, M: [[amount, material]]}, kind: Damage/Ability/Passive, fits: {V, M: {category: whether all its types, or the names of those}}}}
on: whether the forge has it. From the files, so of the newest copy of the mod; its name and text are in the dump (ItemForgeUpgrades.json).

  python -X utf8 forge.py "<folder of a DUMPALL without the mod>"    that file alone, in some seconds"""
import json, os, re, sys
if __name__ == '__main__':
    HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path[:0] = [TOOLS, HERE]; os.chdir(TOOLS)
import empiretree
from affinityattacks import Game, fields, refs
from citytree import hexid, value

def lets_in(n, tags):
    """A tag filter as the game reads it, of the dump's words: "Contains inherited X" holds for X and the tags under it (Data/heroes.js, HbTagFilter)"""
    t = ' '.join(re.sub('<[^>]*>', '', n['condition']).split())
    if t.startswith('All of'): return all(lets_in(x, tags) for x in n['children'])
    if t.startswith('One or More'): return any(lets_in(x, tags) for x in n['children'])
    not_, below, tag = re.fullmatch(r'(Contains|Does not contain)( inherited)? (\S+)', t).groups()
    return any(x == tag or below and x.startswith(tag + '.') for x in tags) == (not_ == 'Contains')

def build(games, dumps, site, warn=print):
    """games: both sides; dumps: the folders of their DUMPALLs"""
    J = lambda p: json.load(open(p, encoding='utf-8-sig')); F = {s: lambda r, g=g: fields(g.node(r)) for s, g in games.items()}
    of = J(site + '/Data/GEN/HeroItemSources.json'); G = games['V']    # heroitems.py: an item type's category, what the forge never offers
    types = [(t['name'], {x['tag'] for x in t['tags']}, t['upgrade_tag_filter'], of['forge_types'][t['id']]['category']) for t in J(dumps['V'] + '/ItemForgeTypes.json') if t['id'] in of['forge_types']]
    every = {c: {t[0] for t in types if t[3] == c} for c in {t[3] for t in types}}
    told = {s: {hexid(u['resid']): u for u in J(d + '/ItemForgeUpgrades.json')} for s, d in dumps.items()}
    link = lambda s, r: (F[s](r).get('TagFilterLink') or ('f', ('',)))[1][0]
    filters = {}    # {the filter's name: its words, from the dump}
    for s in 'MV':
        for r, u in told[s].items(): filters[link(s, r)] = u['tag_filter']
    def needs(s, r):
        g, out, q = games[s], [], fields(F[s](r).get('Unlock Requirements') or ('o', '', []))    # a resource's, or its own
        l = [fields(g.node(i))['Settings'] for _, i in refs(q.get('UnlockSettingsResourceLink'))] or [q[k] for k in ('field_1',) if k in q]
        for x in (x for n in l for x in (fields(n).get('field_1') or ('l', []))[1] or ()):
            x = fields(x); token = refs(x.get('Token Definition'))
            if token: out.append([int(value(x['Required Value'])), re.sub(' ?- Token Definition$', '', g.name(token[0][1]))])
        return out
    def fits(s, r):
        tags, words = set((F[s](r).get('Tags') or ('t', ()))[1]), filters.get(link(s, r))
        if words is None: warn('  an infusion with a filter no dump has:', games[s].name(r), link(s, r)); return {}
        found = {}
        for name, own, takes, c in types:
            if lets_in(words, own) and lets_in(takes, tags): found.setdefault(c, set()).add(name)
        return {c: True if l == every[c] else sorted(l) for c, l in found.items()}
    out = {}
    for r, u in told['V'].items():
        if r not in games['M'].raw or of['infusions'].get(u['id'], {}).get('kind') == 'None': continue
        x = {'on': {}, 'points': {}, 'needs': {}, 'fits': {}, 'kind': {'DamageChannel': 'Damage'}.get(value(F['V'](r).get('Type')), value(F['V'](r).get('Type')))}
        for s in 'VM': x['on'][s], x['points'][s], x['needs'][s], x['fits'][s] = value(F[s](r).get('Is Enabled')) in ('true', 't'), int(value(F[s](r).get('Point Cost')) or 0), needs(s, r), fits(s, r)
        d = {s: (told[s][r]['point_cost'], sorted([y['num_required'], y['token_name']] for y in told[s][r].get('unlock_requirements', []))) for s in 'VM' if r in told[s]}
        if d['V'] != (x['points']['V'], sorted(x['needs']['V'])): warn('  an infusion the dump tells otherwise:', u['name'], d['V'], x['points']['V'], x['needs']['V'])
        if ('M' in d) != x['on']['M'] or 'M' in d and d['M'] != (x['points']['M'], sorted(x['needs']['M'])): warn('  an infusion changed since the mod\'s dump:', u['name'], d.get('M'), '->', x['on']['M'], x['points']['M'], x['needs']['M'])
        rest = lambda s: [y for y in empiretree.effect(games[s], r) if not re.match(r'/(Unlock Requirements|TagFilterLink|Tags|Allow For LordPlayers)', y[0])]
        if rest('V') != rest('M'): warn('  an infusion that differs in more than its points, materials and items:', u['name'], *({*rest('V')} ^ {*rest('M')}))
        out[str(u['resid'])] = x
    new = [r for r in games['M'].of_class('TEquipmentUpgradeR') if r not in G.raw]
    if new: warn('  infusions only the mod has:', [games['M'].name(r) for r in new])
    return out

if __name__ == '__main__':
    import aow4diff
    cfg = aow4diff.load_config(); acp = empiretree.live_mod(cfg); print('the mod:', acp)
    found = build({'V': Game(cfg, None), 'M': Game(cfg, acp)}, {'V': sys.argv[1], 'M': cfg['site'] + '/Data/EN'}, cfg['site'])
    json.dump(found, open(HERE + '/cache/forge.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(len(found), 'infusions,', sum(any(x[k]['V'] != x[k]['M'] for k in ('on', 'points', 'needs', 'fits')) for x in found.values()), 'differ')
