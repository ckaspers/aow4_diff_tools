"""The status effects of an aow4db-style website, with what the game says of each, read from the live game with a mod on top
if one is given.

    python statuseffects.py --site PATH [--acp MOD.acp | --no-mod]

Writes Data/GEN/StatusEffects.json: the dump's status effects (Data/EN/StatusEffects.json, its order), each

    slug         the dump's ability slug (Data/EN/Abilities.json)
    name         its name, to read the file by
    tags         the DataStoreTags by which the game's texts link it ([hyperlink,GLOBAL.PROPERTIES.STUNNED]): its
                 property's, and those of the properties in it (a property group's List, its groups' in turn) and of its
                 descriptions; and those of the property groups that hold nothing it doesn't, which give its effect for
                 good (Hyper-Awareness's passive, HYPER_AWARE_UNIT_PASSIVE: its awareness, without the status's count).
                 A link to another property by the same name is no link to the status: Vision of Destiny's "All owned
                 units gain Mark of Shadow" links the auto spell the units keep (PROPHECY_MARK_OF_SHADOW_AUTOSPELL),
                 which gives them the status, Slippery and Flanker for a turn, when an enemy dies
    kinds        ["Negative"], ["Positive"], or both: what the game counts it as
    stacks       how many times it stacks, or null
    counters     the slugs of the status effects it counters (and is countered by)
    dispellable  whether a dispel or cleanse can remove it
    emblem       whether its picture (the dump's icon of its ability, the site's Icons/UnitIcons) is a bare emblem in the
                 passives' gold or silver, as Charge Resistance's gold shield, Holy Aura's wings and Aimed's sights, and
                 not a status's badge: a dark disc in a teal ring (Burning, Frozen, Steadfast's round one), a coloured
                 square or hexagon (Drained, Haunted) or a picture (Blizzard). An emblem has under 3% of its shown pixels
                 in another colour than its gold (a hue of 20 to 55 degrees, not deeply saturated), a badge 4.5% and
                 more; 62 of the 259 icons are emblems. The website gives a status its icon in texts, but none for an
                 emblem, which stood large and loose on its line (the maintainer, 2026-12-22: "Charge Resistance does
                 not show an icon in-game and it is too large on the website, which looks off")

The game applies a status effect through a status effect description (TMagicStatusEffectDescription, "Magic - Status Effect
Description"), which names the property (Property Link) and says how it applies: AI Is Positive (the dispels' Positive
Filter reads it: "Negative Only", "Positive Only"), Allow Stacking and Max Stacks, its Opposing Status Effect Descriptions
(the effects it counters, "Strengthened counters Weakened"), and its Type Link List, where "Status Effect - Dispelable" is
what the game's dispels and cleanses remove. A property can have several descriptions (one per duration): a fact holds if
one of them says so, and a property some describe as positive and others as negative is both (Refuged, Gilded). The dump's
mind control effects (Dominated, Possessed, Final Ultimatum...) have no description: the game's mind control effects apply
them. They are negative.

And halos, the status effects a halo gives that the dump leaves out, as no description applies them: a unit with the Hideous
Stench form trait has a halo (TUnitHaloProperty) whose Property Link is what adjacent enemies have, "Unit has: -2 Resistance,
-2 Status Resistance", named and drawn as a status. Each as above, and its description and icon (exported to
Icons/UnitIcons/<icon>.png), which no ability of the dump has. Positive or negative is the halo's own flag (Is Positive).
A halo's effect is a status where the game draws it with a status's badge, an image of its status effect atlas
(STATUS_ATLAS), as it does Burning and Weakened, and Static Charge, a halo's that the dump does list; or where the halo is
negative, a debuff whatever its icon (Uncooperative's Fumble chance, drawn as its trait: the maintainer, 2026-12-30: "add
Uncooperative too"). The other positive ones have the icon of the passive or skill that gives them (Hold your Ground,
Paladin), and stay on its card. They are a list of their
own, not among the effects: a text's link by such a name opens what has the halo (the Hideous Stench a dish gives), not
what it does to others.
"""
import argparse, collections, colorsys, datetime, json, os, re, struct, sys, zlib

import aow4diff, alltexts, tooltips
from abilities import Abilities
from ancientwonders import GameIcons
from citytree import Game, fields, refs, names, value

DESCRIPTION = 'TMagicStatusEffectDescription'
DISPELABLE = 'Status Effect - Dispelable'
STATUS_ATLAS = re.compile(rb'Status[ _]Effects')    # the name of the atlas an icon's image is in


def tags_of(game, rid, descs, groups):
    lst = groups.get(rid)
    alike = [g for g, held in groups.items() if g != rid and held and lst and held <= lst]
    tags, seen, todo = [], set(), [rid, *descs, *alike]
    while todo:
        r = todo.pop(0)
        if r in seen or r not in game.raw: continue
        seen.add(r)
        f = fields(game.node(r))
        tag = value(f.get('DataStoreTag'))
        if tag and tag not in tags: tags.append(tag)
        if r == rid or (r in groups and r not in alike): todo += [i for _, i in refs(f.get('List'))]
    return tags


def png_rgba(path):
    """An 8-bit RGBA PNG, not interlaced, as all the site's icons are: its width, height and rows of RGBA bytes."""
    data = open(path, 'rb').read()
    if data[:8] != b'\x89PNG\r\n\x1a\n': raise ValueError('not a PNG: ' + path)
    pos, idat, head = 8, [], None
    while pos < len(data):
        n, kind = struct.unpack('>I4s', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b'IHDR': head = struct.unpack('>IIBBBBB', body)
        elif kind == b'IDAT': idat.append(body)
        elif kind == b'IEND': break
        pos += 12 + n
    w, h, depth, ctype, _, _, interlace = head
    if (depth, ctype, interlace) != (8, 6, 0): raise ValueError('not 8-bit RGBA: ' + path)
    raw, stride, rows, prev = zlib.decompress(b''.join(idat)), w * 4, [], bytes(w * 4)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 1:    # Sub
            for i in range(4, stride): line[i] = (line[i] + line[i - 4]) & 255
        elif f == 2:  # Up
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif f == 3:  # Average
            for i in range(stride): line[i] = (line[i] + ((line[i - 4] if i >= 4 else 0) + prev[i]) // 2) & 255
        elif f == 4:  # Paeth
            for i in range(stride):
                a, b, c = (line[i - 4] if i >= 4 else 0), prev[i], (prev[i - 4] if i >= 4 else 0)
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return w, h, rows


def is_emblem(path):
    """Whether an icon is a bare emblem in the passives' gold or silver (the docstring's emblem): under 3% of its shown
    pixels, on a grid of about 64 by 64, in another colour; a pixel is coloured when it isn't dark, is saturated, and is
    not of the gold's hue or is deeply saturated (Burning's orange flame)."""
    if not os.path.exists(path): return False
    w, h, rows = png_rgba(path)
    shown = coloured = 0
    for y in range(0, h, max(1, h // 64)):
        line = rows[y]
        for x in range(0, w, max(1, w // 64)):
            r, g, b, a = line[x * 4:x * 4 + 4]
            if a < 200: continue
            shown += 1
            hue, sat, val = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if val >= 0.22 and sat > 0.35 and (sat > 0.75 or not 20 / 360 <= hue <= 55 / 360): coloured += 1
    return bool(shown) and coloured / shown < 0.03


def build(game, site):
    read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
    listed = [e['slug'] for e in read('Data', 'EN', 'StatusEffects.json')]
    abilities = {a['slug']: a for a in read('Data', 'EN', 'Abilities.json')}
    of_property = collections.defaultdict(list)
    for d in game.of_class(DESCRIPTION):
        f = fields(game.node(d))
        link = refs(f.get('Property Link'))
        if link: of_property[link[0][1]].append(d)
    # a description's own property, to name what it counters
    property_of = {d: p for p, ds in of_property.items() for d in ds}
    groups = {g: {i for _, i in refs(fields(game.node(g)).get('List'))} for g in game.of_class('TUnitPropertyGroup')}
    slug_of = {s.upper(): s for s in listed}

    out, missing, emblems = [], [], {}
    for slug in listed:
        rid = slug.upper()
        descs = of_property.get(rid, [])
        kinds, stacks, counters, dispellable = set(), None, [], False
        for d in descs:
            f = fields(game.node(d))
            # AI Is Positive is true unless written (the schema's default)
            kinds.add('Negative' if value(f.get('AI Is Positive')) == 'false' else 'Positive')
            if value(f.get('Allow Stacking')) == 'true':
                n = int(value(f.get('Max Stacks')) or 0)
                if n > 1: stacks = max(stacks or 0, n)
            for _, o in refs(f.get('Opposing Status Effect Descriptions')):
                s = slug_of.get(property_of.get(o, ''))
                if s and s != slug and s not in counters: counters.append(s)
            if DISPELABLE in names(f.get('Type Link List')): dispellable = True
        if not descs:
            # mind control: applied by the game's mind control effects, not by a description
            kinds.add('Negative')
            missing.append(abilities.get(slug, {}).get('name', slug))
        icon = abilities.get(slug, {}).get('icon')
        if icon and icon not in emblems:
            emblems[icon] = is_emblem(os.path.join(site, 'Icons', 'UnitIcons', icon + '.png'))
        out.append({'slug': slug, 'name': abilities.get(slug, {}).get('name', ''), 'tags': tags_of(game, rid, descs, groups),
                    'kinds': [k for k in ('Negative', 'Positive') if k in kinds],
                    'stacks': stacks, 'counters': counters, 'dispellable': dispellable,
                    'emblem': bool(icon) and emblems[icon]})
    return out, missing


def halos(game, site, T, listed):
    """the status effects halos give, but for those the dump lists (the docstring)"""
    texts, icons, out = Abilities(game, T), GameIcons(game), {}
    for h in game.of_class('TUnitHaloProperty'):
        halo = fields(game.node(h))
        rid = next((i for _, i in refs(halo.get('Property Link')) if i in game.raw), None)
        if not rid or rid.lower() in listed: continue
        # Is Positive is true unless written (the schema's default)
        kind = 'Negative' if value(halo.get('Is Positive')) == 'false' else 'Positive'
        if rid in out:    # several halos can give one: Shield Wall, by three kinds of shield
            if kind not in out[rid]['kinds']: out[rid]['kinds'] = ['Negative', 'Positive']
            continue
        icon = refs(fields(game.node(rid)).get('Large Icon Link'))
        if not icon or kind == 'Positive' and not STATUS_ATLAS.search(game.raw.get(icon[0][1], b'')): continue
        name, text = alltexts.plain_name(texts.link(rid, 'Screen Name')), texts.link(rid, 'Screen Description')
        if not name or not text: continue
        if not icons.write(icon, os.path.join(site, 'Icons', 'UnitIcons'), icon[0][1]): print('  no icon for', name)
        out[rid] = {'slug': rid.lower(), 'name': name, 'description': text, 'icon': icon[0][1], 'kinds': [kind],
                    'stacks': None, 'counters': [], 'dispellable': False}
    return sorted(out.values(), key=lambda e: (e['name'], e['slug']))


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
    effects, missing = build(game, site)
    T = alltexts.Texts(game, tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else ''))
    given = halos(game, site, T, {e['slug'] for e in effects})
    out = os.path.join(site, 'Data', 'GEN', 'StatusEffects.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, 'effects': effects, 'halos': given},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')
    count = collections.Counter(' and '.join(e['kinds']) for e in effects)
    print('%d status effects (%s; %d with an emblem for a picture); with no description, taken as mind control: %s -> %s'
          % (len(effects), ', '.join('%d %s' % (n, k) for k, n in count.most_common()), sum(e['emblem'] for e in effects),
             ', '.join(missing) or 'none', out))
    print('%d more that halos give: %s' % (len(given), ', '.join('%s (%s)' % (e['name'], ' and '.join(e['kinds'])) for e in given)))


if __name__ == '__main__':
    main()
