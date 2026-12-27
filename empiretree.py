"""The Empire Tree as the game lays it out, for the Empire Tree page of an aow4db-style website, read from the live game
with a mod on top if one is given.

    python empiretree.py --site PATH [--acp MOD.acp | --no-mod]

Writes Data/GEN/EmpireTree.json: the game's Skill Tree (TEmpireProgressionSkillTreeR, the one the Empire Progression
Global Settings name):
- its paths, in the game's order round the tree (their Sorting index: TotalAffinity, the General skills' path, at the
  bottom, then clockwise Materium, Chaos, Shadow, Astral, Order, Nature), each with the skill at its start (tier 0, an
  "Affinity Dummy", the path's emblem) and its skills by the tier each hangs on (a node's Connection: the point of the
  path it joins). A skill's tier is the affinity it needs (its requirement's Affinity Points).
- the side of its path each skill is on, left or right as one walks the path away from the tree's middle (a node's
  Position against its path's direction there): the page runs each path down, so a skill on the walker's left is on the
  page's right, as the game's General skills, whose path runs down, are on the right of it
- the skills each is mutually exclusive with (the game's tooltip: "Mutually exclusive with:"): its requirements of the
  second kind (the schema names it after a diplomacy enum: "Relation Value"), whose Empire Progression Skills always
  name its partner on the same tier, both ways; a requirement of the first kind is its affinity
- the experience each tier needs (the Global Settings' XP Per Tier: 15 for tier 1, ... 600 for tier 11)
A skill is named by its id in the dump (Data/EN/EmpireProgression.json), found by its icon. What the dump has and the
tree doesn't, the game has no place for in the tree: Wizard King, Advanced Seafaring.
"""
import argparse, datetime, json, os, re, sys

import aow4diff
from citytree import Game, fields, refs, value


def points(node):
    """[(x, y)] of a list of vector values"""
    return [tuple(float(v) for v in re.findall(r'-?[\d.]+(?:e[+-]?\d+)?', value(p))) for p in (node or ('l', []))[1]]


def build(game, dump):
    by_icon = {e['icon']: e['id'] for e in dump if e.get('icon')}
    settings = fields(game.node(game.of_class('TEmpireProgressionGlobalSettings')[0]))
    xp = [int(value(v)) for v in settings['XP Per Tier'][1]]
    tree = fields(game.node(refs(settings['Skill tree'])[0][1]))
    paths = []
    for i, p in enumerate(tree['Paths'][1]):
        f = fields(p)
        paths.append({'index': i, 'order': int(value(f['Sorting index'])), 'name': value(f['Name']), 'points': points(f['Positions']),
                      'head': None, 'skills': []})
    warn = []
    for n in tree['Nodes'][1]:
        f = fields(n)
        name, rid = refs(f['GetSkillLink'])[0]
        skill = fields(game.node(rid))
        icon = refs(skill.get('Icon'))
        sid = by_icon.get(icon[0][1]) if icon else None
        if not sid:
            warn.append('%s: no skill of the dump has its icon' % name)
            continue
        con = fields(f['Connections'][1][0])
        path = paths[int(value(con.get('PathIndex')) or 0)]
        tier = int(value(con.get('PositionIndex')) or 0)
        if tier == 0:
            path['head'] = sid
            continue
        x, y = points(('l', [f['Position']]))[0]
        pts = path['points']
        px, py = pts[tier]
        # the path's way there, from the point before to the one after (the last point: from the one before)
        (ax, ay), (bx, by) = pts[tier - 1], pts[min(tier + 1, len(pts) - 1)]
        cross = (bx - ax) * (y - py) - (by - ay) * (x - px)
        excludes = []
        for r in (skill.get('Requirements') or ('l', []))[1]:
            rf = fields(r)
            if value(rf.get('RequirementType')) == 'Relation Value':
                excludes += [rid for _, rid in refs(rf.get('Empire Progression Skills'))]
        path['skills'].append({'id': sid, 'rid': rid, 'tier': tier, 'side': 'right' if cross < 0 else 'left', 'excludes': excludes})
    ids = {s['rid']: s['id'] for p in paths for s in p['skills']}
    for p in paths:
        for s in p['skills']:
            s['excludes'] = [ids[r] for r in s['excludes'] if r in ids]
            del s['rid']
        p['skills'].sort(key=lambda s: (s['tier'], s['side'] == 'right'))
        sides = [(s['tier'], s['side']) for s in p['skills']]
        if len(sides) != len(set(sides)): warn.append('%s: two skills on one side of a tier' % p['name'])
    paths.sort(key=lambda p: p['order'])
    return xp, [{'name': p['name'], 'head': p['head'], 'skills': p['skills']} for p in paths], warn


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
    dump = json.load(open(os.path.join(site, 'Data', 'EN', 'EmpireProgression.json'), encoding='utf-8-sig'))
    xp, paths, warn = build(game, dump)
    for w in warn: print('warning:', w)
    out = os.path.join(site, 'Data', 'GEN', 'EmpireTree.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, 'xp_per_tier': xp, 'paths': paths},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d paths, %d skills -> %s' % (len(paths), sum(len(p['skills']) for p in paths), out))


if __name__ == '__main__':
    main()
