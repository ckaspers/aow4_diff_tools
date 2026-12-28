"""The Pantheon's trees as the game lays them out, for the Pantheon Tree page of an aow4db-style website, read from the
live game with a mod on top if one is given.

    python pantheon.py --site PATH [--acp MOD.acp | --no-mod]

Writes Data/GEN/PantheonTree.json, the pictures missing from Icons/PantheonTree/ (an unlock's Icon Link, named by its
id; a picture already there is kept), and those of the Pantheon screen's background missing from Icons/Interface/MagicFX/
(BACKDROP):

    pages   the Pantheon's pages, in the game's order: [{trees: [tree]}]
    tree    {name, dlc, nodes: [node]}: a TPantheonProgressionItemTreeR, the game's name for it ("Pantheon Progression
            Item Tree Page 0", "Pantheon Tree - Dragon Lords"); its DLC (worldmap.dlc_of)
    node    one unlock, a TPlayerEmpireItem the tree's node links (GetSkillLink):
            id        its resource's name as a key ("knight_head", "item_forge_godir_sword")
            kind      what it unlocks, by the links it holds: trait (a Race Trait: a society trait), mount (a Faction Mount
                      Upgrade; two have a Race Trait too, the mount's own), realm (a World Template), origin (Loadouts: a
                      ruler's origin, with an Item Forge blueprint), infusion (an Equipment Base Upgrade that is a
                      TEquipmentUpgradeR), weapon, armor or trinket (one that is an Item Forge type, a TEquipmentTypeR, by
                      its Slot Type: Primary or Secondary, Head, Torso or Legs, Ring or Misc), banner (Type: Banner
                      Customization), else outfit (its Customization Items: a ruler's appearance)
            name, text  its Screen Name and Screen Description, the game's tooltip, the values the game fills in filled:
                      the society trait's name, the origin's loadout and blueprint, the Item Forge type
            icon      its picture's file in Icons/PantheonTree/
            x, y      its Position on the tree, in the game's units (y down: a tree starts at its top)
            next      the ids of the nodes it connects to (Connections): the ones it opens, the game's lines. An item's Required
                      Items are the nodes connecting to it, all but 9: those have more (a line the other way, or none)
            dlc       its DLC (worldmap.dlc_of): the DLC trees' outfits only
            level     the Pantheon level it needs (Required Empire Level: the realms')
            trait     the society trait's id in the dump (Data/EN/Traits.json), found by its icon (the dump has no resid)
            infusion  the infusion's id in the dump (Data/EN/ItemForgeUpgrades.json), by resid; none for an infusion the dump
                      lacks (Innate Spell Jammer)
            item      the mount's hero item's id in the dump (Data/EN/HeroItems.json): its Mount Hero Item Link, by resid
            forge_type  the Item Forge type's id in the dump (Data/EN/ItemForgeTypes.json), by resid; slot its Slot Type
            origin    {name, text}: the origin's loadout (a TLoadoutLordPerk) as the Faction Creator names it ("Tyrant's
                      Sword and Shield"), and its text (what the ruler starts with)

The game's Pantheon screen (PantheonOverviewScreen.xaml) shows a page's trees and the buttons of its pages; the trees name
no page. The two of the base game do ("Page 0", "Page 1"), and the DLC trees are put on DLC_PAGE, where the game shows
them (its screen, 2026-12-28: Page 1 with them counts 190 rewards, 173 + 17), after the base game's tree and in the order
it shows them, by their DLCs' names (Dragon Lords, Eldritch Realms, Giant Kings). Nothing gives an unlock in no tree (the story realms' items, "Frozen Realm - Frost Queen"; Overgrown
Realm, Astral Deserts, Dead Realm): it isn't written.
"""
import argparse, collections, datetime, json, os, re, sys

import aow4diff, alltexts, bc7, clbicons, hudimages, tmlicons, tooltips
from ancientwonders import GameIcons, text_of
from citytree import Game, fields, refs, value
from empiretree import points
from worldmap import dlc_of, key_of

# the page the DLC trees are on (their names have none): the game's first, as its screen shows them
DLC_PAGE = 0
SLOT_KINDS = {'Primary': 'weapon', 'Secondary': 'weapon', 'Head': 'armor', 'Torso': 'armor', 'Legs': 'armor', 'Ring': 'trinket', 'Misc': 'trinket'}


# the pictures the Pantheon screen's background (MagicBackgroundV, UI/Game/CustomElements/MagicBackgroundView.xaml) draws:
# its two swirls and its ember, out of the interface's atlas (hudimages.py), their neighbours' edges cleared
# (tmlicons.clear_margins). The site's page draws the background with them as the game does (Data/empire.js)
BACKDROP = ('MagicFX_Swirl_A', 'MagicFX_Swirl_B', 'MagicFX_Ember')


def straight(rgba):
    """a picture's colour as a PNG keeps it: the game's has it multiplied by its alpha (premultiplied, as Noesis, the game's
    interface, takes its pictures: the swirls' colour falls with their alpha, never above it)"""
    out = bytearray(rgba)
    for i in range(3, len(out), 4):
        a = out[i]
        if 0 < a < 255:
            for c in range(i - 3, i): out[c] = min(255, (out[c] * 255 + a // 2) // a)
    return bytes(out)


def backdrop(game_dir, folder):
    """BACKDROP's pictures as <folder>/<name>.png, those missing, their colour as a PNG keeps it (straight); the names
    written"""
    missing = [n for n in BACKDROP if not os.path.exists(os.path.join(folder, n + '.png'))]
    if not missing: return []
    os.makedirs(folder, exist_ok=True)
    want = [l for l in hudimages.links(game_dir) if l[0] in missing]
    found = tmlicons.atlases(game_dir, {l[1] for l in want})
    written = []
    for name, lib, number, ident, xaml in want:
        a = found.get((lib, number))
        if not a or ident not in a['images']: continue
        tex_lib, tex = a['texture']
        if a['data'] is None: a['data'] = tex_lib.pixels(tex)
        _, x, y, w, h = a['images'][ident]
        if tex['format'] == clbicons.RGBA:
            row = tex['width'] * 4
            rgba = b''.join(a['data'][(y + r) * row + x * 4:(y + r) * row + (x + w) * 4] for r in range(h))
        else:
            rgba = bc7.decode(a['data'], tex['width'], tex['height'], x, y, w, h)
        clbicons.write_png(os.path.join(folder, name + '.png'), w, h, straight(tmlicons.clear_margins(rgba, w, h, a['margins'][ident])))
        written.append(name)
    return written


def first(f, name):
    r = refs(f.get(name) or ('l', []))
    return r[0][1] if r else None


def plain(T, rid, *field):
    """a name, marked up as the site's texts are (the mod's Bannerlords is "[Pantheon/] Bannerlords [goodact/]")"""
    t = T.link_text(rid, *field) if rid else None
    return alltexts.site_markup(t).strip() if t else None


def filled(text, values, name, warn):
    """a text with the values the game fills in in play (<eventColor>SocietyTrait</eventColor>) filled: values {name: value}"""
    left = [k for k in re.findall(r'<eventColor>([A-Za-z]+)</eventColor>', text) if not values.get(k)]
    if left: warn.append('%s: a value the game fills in is left: %s' % (name, ', '.join(left)))
    return re.sub(r'<eventColor>([A-Za-z]+)</eventColor>', lambda m: '<eventColor>%s</eventColor>' % (values.get(m.group(1)) or m.group(1)), text)


def node_of(game, T, rid, lookups, icons, folder, warn):
    """a node's unlock: what the module's docstring says, less its place"""
    traits, upgrades, items, types = lookups
    f = fields(game.node(rid))
    key = key_of(re.sub(r'\s*-\s*Player Empire.*$', '', game.name(rid)))
    out = {'id': key, 'kind': None, 'name': plain(T, rid, 'Screen Name'), 'text': text_of(T, rid, 'Screen Description')}
    fill = {}
    trait, mount, upgrade, world, loadout = (first(f, k) for k in ('Race Trait', 'Faction Mount Upgrade', 'Equipment Base Upgrade',
                                                                  'World Template', 'Loadouts'))
    if trait:
        out['kind'] = 'trait'
        fill['SocietyTrait'] = plain(T, trait, 'Screen Name')
        out['trait'] = traits.get(first(fields(game.node(trait)), 'Icon Link'))
    if mount:
        out['kind'] = 'mount'
        hero_item = first(fields(game.node(mount)), 'Mount Hero Item Link')
        out['item'] = items.get(int(hero_item, 16), {}).get('id') if hero_item else None
        out.pop('trait', None)
    if upgrade and game.cls(upgrade) == 'TEquipmentTypeR':
        slot = value(fields(game.node(upgrade)).get('Slot Type'))
        out['kind'] = SLOT_KINDS.get(slot)
        out['forge_type'], out['slot'] = types.get(int(upgrade, 16)), slot
        fill['EquipmentBaseUpgrade'] = plain(T, first(fields(game.node(upgrade)), 'Base Resource Link'), 'Screen Name Link')
    elif upgrade:
        out['kind'] = 'infusion'
        out['infusion'] = upgrades.get(int(upgrade, 16))
    if world:
        out['kind'] = 'realm'
    if loadout:
        out['kind'] = 'origin'
        fill['BackgroundTrait'] = plain(T, loadout, 'Screen Name')
        fill['EquipmentTemplate'] = plain(T, first(f, 'Item Forge Template'), 'Screen Name Link')
        # a loadout's text may name its items by their slots, as the game fills it in ("starts with: {Primary}", the
        # Fractured Orb's): the names of the items in its Equipment
        gear = {}
        for r in re.findall(r"'([0-9A-F]{16})'", str(fields(game.node(loadout)).get('Equipment'))):
            item = items.get(int(r, 16))
            if item: gear.setdefault(item['slot'], item['name'])
        out['origin'] = {'name': fill['BackgroundTrait'],
                         'text': filled(text_of(T, loadout, 'Screen Description', 'Screen Description Link'), gear, game.name(loadout), warn)}
    if not out['kind']:
        out['kind'] = 'banner' if value(f.get('Type')) == 'Banner Customization' else 'outfit'
    out['text'] = filled(out['text'], fill, game.name(rid), warn)
    for k in ('trait', 'infusion', 'item', 'forge_type'):
        if k in out and not out[k]:
            warn.append('%s: its %s is not in the dump' % (game.name(rid), k.replace('_', ' ')))
            del out[k]
    out['icon'] = icons.write(refs(f.get('Icon Link') or ('l', [])), folder, key)
    if not out['icon']: warn.append('%s: its icon can\'t be read' % game.name(rid))
    level = value(f.get('Required Empire Level'))
    if level and int(level): out['level'] = int(level)
    dlc = dlc_of(game, rid)
    if dlc: out['dlc'] = dlc
    return out


def build(game, T, site, icons):
    load = lambda name: json.load(open(os.path.join(site, 'Data', 'EN', name), encoding='utf-8-sig'))
    lookups = ({t['icon']: t['id'] for t in load('Traits.json') if t.get('icon')},
               {e['resid']: e['id'] for e in load('ItemForgeUpgrades.json')},
               {e['resid']: e for e in load('HeroItems.json')},
               {e['resid']: e['id'] for e in load('ItemForgeTypes.json')})
    folder = os.path.join(site, 'Icons', 'PantheonTree')
    os.makedirs(folder, exist_ok=True)
    warn, pages = [], collections.defaultdict(list)
    for t in sorted(game.of_class('TPantheonProgressionItemTreeR')):
        name = game.name(t)
        page = re.search(r'Page (\d+)$', name)
        nodes, rids = [], []
        listed = fields(game.node(t))['Nodes'][1]
        for n in listed:
            nf = fields(n)
            rid = first(nf, 'GetSkillLink')
            node = node_of(game, T, rid, lookups, icons, folder, warn)
            (node['x'], node['y']), = points(('l', [nf['Position']]))
            nodes.append(node)
            rids.append(rid)
        for n, node in zip(listed, nodes):
            node['next'] = [nodes[int(value(fields(c)['NodeIndex']))]['id'] for c in (fields(n).get('Connections') or ('l', []))[1]]
        pages[int(page.group(1)) if page else DLC_PAGE].append({'name': name, 'dlc': dlc_of(game, t), 'nodes': nodes})
    ids = collections.Counter(n['id'] for p in pages.values() for t in p for n in t['nodes'])
    warn += ['two nodes are %s' % k for k, c in ids.items() if c > 1]
    # the base game's tree first on its page, the DLC trees after it, as the game's screen has them: by their DLCs' names
    return [{'trees': sorted(pages[p], key=lambda t: (t['dlc'] is not None, t['dlc'] or ''))} for p in sorted(pages)], warn


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    game.cfg = cfg
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    T = alltexts.Texts(game, texts)
    pages, warn = build(game, T, site, GameIcons(game))
    art = backdrop(cfg['game'], os.path.join(site, 'Icons', 'Interface', 'MagicFX'))
    warn += ['the background\'s %s is not in the interface\'s atlas' % n for n in BACKDROP
             if not os.path.exists(os.path.join(site, 'Icons', 'Interface', 'MagicFX', n + '.png'))]
    for w in warn: print('warning:', w)
    out = os.path.join(site, 'Data', 'GEN', 'PantheonTree.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, 'pages': pages}, f, indent=1, ensure_ascii=False)
        f.write('\n')
    nodes = [n for p in pages for t in p['trees'] for n in t['nodes']]
    print('%d pages, %d trees, %d unlocks (%s) -> %s' % (len(pages), sum(len(p['trees']) for p in pages), len(nodes),
          ', '.join('%d %s' % (c, k) for k, c in collections.Counter(n['kind'] for n in nodes).most_common()), out))
    if art: print('the background\'s pictures written: %s' % ', '.join(art))


if __name__ == '__main__':
    main()
