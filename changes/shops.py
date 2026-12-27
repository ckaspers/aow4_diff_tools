"""What the world map's shops sell, for the Shops tab; game_extras.py writes cache/shops.json:
  [[shop, [{id, key, cls, group, names: {V, M}, text: {V, M}, cost: {V, M: [[amount, resource]]}}]]]
key: the name the files have for it, which the changes sheet uses (Reveal Throne; the game: Reveal Throne City); text: {} where the game puts what is sold.
The dump has none of it. An item in a group no shop lists is left out: the Beast Wrangler's Tier 1 mounts (heroskills.shop_groups).

  python -X utf8 shops.py    that file alone, in some 15 seconds"""
import json, os, re, sys
if __name__ == '__main__':
    HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path[:0] = [TOOLS, HERE]; os.chdir(TOOLS)
import alltexts, empiretree, heroskills
from affinityattacks import Game, fields, refs
from ancientwonders import text_of
from citytree import value

SOLD = {'THeroSkillShopItem': 'Hero Skill', 'THeroArchetypeShopItem': 'Hero Archetype', 'TRaceTraitShopItem': 'Race Trait', 'THeroEquipmentShopItem': 'Hero Equipment'}
def key(name):
    """Mystic Seer - Reveals - Reveal Throne - Item: Reveal Throne; Mystic Seer - Knowledge - 200 - Item: 200 Knowledge"""
    l = [x.strip() for x in re.sub(r' - Item$', '', name).split(' - ')]
    return f'{l[-1]} {l[-2]}' if l[-1].isdigit() else l[-1]
def build(games, T, warn=print):
    """games and their texts (alltexts.Texts)"""
    V, M = games['V'], games['M']; sells = {s: heroskills.shop_groups(g) for s, g in games.items()}; out = {}
    plain = lambda s: ' '.join(re.sub(r'<[^>]*>|\[/?hyperlink[^\]]*\]', '', s or '').split())
    text = lambda s, r, k: plain(re.sub('\x00[^\x01]*\x01', '{}', alltexts.site_markup(heroskills.node_text(T[s], games[s], fields(games[s].node(r)).get(k))) or ''))
    cost = lambda g, r: [[int(float(value(fields(x)['Value']))), g.name(i)] for x in fields(fields(g.node(r))['Cost'])['Entries'][1] for _, i in refs(fields(x)['Resource'])]
    rest = lambda g, r: sorted(x for x in empiretree.effect(g, r) if not x[0].startswith('/Cost/'))
    if sells['V'] != sells['M']: warn('  the shops sell other groups with the mod:', {k: (sells['V'].get(k), sells['M'].get(k)) for k in {*sells['V'], *sells['M']} if sells['V'].get(k) != sells['M'].get(k)})
    for r in {i for s in sells.values() for l in s.values() for i in l} | set(V.of_class('TShopItemGroup')):    # how long it stays, how many it offers
        if rest(V, r) != rest(M, r): warn('  a shop or its stock that differs beneath:', M.name(r))
    for cls in ('TShopItem', 'THeroArchetypeShopItem', 'THeroSkillShopItem', 'THeroEquipmentShopItem', 'TRaceTraitShopItem'):
        for r in M.of_class(cls):
            group = value(fields(M.node(r)).get('Group ID')); shops = sorted(sells['M'].get(group, ()))
            if not shops: continue
            if r not in V.raw: warn('  a shop item only the mod has:', M.name(r)); continue
            sold = {s: [i for _, i in refs(fields(g.node(r)).get(SOLD.get(cls)))] for s, g in games.items()}
            names = {s: plain(text_of(T[s], sold[s][0], 'Screen Name')) if cls == 'THeroSkillShopItem' else text(s, r, 'ScreenNameLink') for s in games}
            if rest(V, r) != rest(M, r): warn('  a shop item that differs in more than its price:', M.name(r))
            out.setdefault(text_of(T['M'], shops[0], 'Screen Name'), []).append({'id': str(int(r, 16)), 'key': key(M.name(r)), 'cls': cls, 'group': group, 'names': names,
                       'text': {s: text(s, r, 'ScreenDescriptionLink') for s in games}, 'cost': {s: cost(g, r) for s, g in games.items()}})
    return [[k, l] for k, l in out.items()]

if __name__ == '__main__':
    import aow4diff, tooltips
    cfg = aow4diff.load_config(); acp = empiretree.live_mod(cfg); print('the mod:', acp)
    games = {'V': Game(cfg, None), 'M': Game(cfg, acp)}
    for g in games.values(): g.cfg = cfg
    found = build(games, {s: alltexts.Texts(games[s], tooltips.load_texts(cfg['game'], d)) for s, d in (('V', ''), ('M', os.path.dirname(acp)))})
    json.dump(found, open(HERE + '/cache/shops.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    for shop, l in found: print(shop, len(l)); print(*((x['key'], x['names']['M'], x['cost'], x['text']['M']) for x in l), sep='\n')
