"""The game's text icons ([casusbelli/], [unitHero/], [badRelation/], ...) for an aow4db-style website: an image and a
style for each the site's own stylesheets lack, read from the live game with a mod on top if one is given.

    python tmlicons.py --site PATH [--acp MOD.acp | --no-mod]

Writes <site>/Style/tmlicons.css, a rule for each of the game's icon tags no other stylesheet of the site styles (a page
shows a tag without a rule as nothing), and <site>/Icons/TML/<tag>.png for each of those and for one a page or script of
the site names by its path (Icons/TML/mod.png). A tag the site already styles by hand keeps its own look, and gets no
image (all of them did until 2026-12-29: 119 pictures no page asked for).

Where the game keeps them: a text icon is a TGCNoesisTMLIconTag, its tag and an Image: "[<LIBRARY>]TXA\\<n>", the
atlas's name and the image's id in it. LIBRARY is a content library's own name, the first string of its table
(TML_ICONS is Libraries/Interface/TML_Icons.clb; DIPLOMACY_ICONS and UNITYPEICONS hold the relation and unit type
icons). An atlas is one texture (BC7, or plain RGBA) with a record per image: field 1 its id, 2 its position and 3
its size as fractions of the atlas (2 is left out at 0,0), 6 and 7 its size in pixels, 14 and 15 its empty margins
(left and top, right and bottom; left out at 0): an atlas packs its images by outline, so a box can hold its
neighbours' edges, and those margins are cleared (clear_margins). A tag's id counts the atlas's
own two entries before its images (Food.png is image 141, [food/] asks for 143). An atlas with no image records is
one image (TML_ICONS TXA\\3, the Eldritch Realms Void Stones icon).
"""
import argparse, glob, os, re, struct, sys

import aow4diff, bc7, clbicons
from citytree import Game, fields, value

BC7 = (191, 192)    # BC7 sRGB, BC7
# a tag's id is its image's id plus this, as checked against the images' names: [food/] asks for 143, Food.png is
# TML_ICONS image 141; [unitRuler/] asks for 40, UnitType_Leader is UNITYPEICONS image 39; [awfulDeal/] 10 is
# Trade_AwfulDeal, DIPLOMACY_ICONS image 9. Where the difference comes from is not known.
SHIFT = {'TML_ICONS': 2}
# tags the texts use that the game does not define, and the icon they clearly mean (typos and old names; the game
# shows nothing for them)
ALIAS = {'bindingfragment': 'bindingfragments', 'imperium': 'influence', 'damageshock': 'damagelightning',
         'firedefense': 'defensefire', 'frostdefense': 'defensefrost', 'movewalk': 'movementwalk', 'thrall': 'thralls',
         'popualtion': 'population', 'soul': 'souls', 'war': 'rs_war', 'relation': 'neutralrelation',
         'relation5': 'relationlvl2', 'fortification': 'garrison'}
TXA = re.compile(rb'\[([A-Z0-9_]+)\]TXA\\(\d+)')


def library_name(path):
    """a content library's own name, the first string of its table ("TML_ICONS")"""
    with open(path, 'rb') as f: head = f.read(0x60)
    m = re.match(rb'[A-Z0-9_]+', head[0x20:])
    return m.group(0).decode() if m else None


def atlases(game_dir, wanted):
    """{(library, atlas number): {'texture': (library, tex), 'images': {id: (name, x, y, w, h)}}} for the libraries
    named in wanted"""
    out = {}
    for path in clbicons.libraries(game_dir):
        libname = library_name(path)
        if libname not in wanted: continue
        lib = clbicons.Library(path)
        h = struct.unpack_from('<6I', lib.head)
        strings = lib.head[0x20:0x20 + h[3]]
        base = 0x20 + h[3]
        recs = lib.head[base:base + h[4]]
        starts = []
        for m in TXA.finditer(strings):
            if m.group(1).decode() != libname: continue
            at = recs.find(struct.pack('<II', len(m.group(0)), m.start()))
            if at >= 0: starts.append((at, int(m.group(2))))
        starts.sort()
        if not starts: continue
        names = {m.start(): m.group(0) for m in re.finditer(rb'[^\x00]+', strings)}
        images = []
        for i in range(len(recs) - 9):
            length, off = struct.unpack_from('<II', recs, i)
            name = names.get(off)
            if not name or len(name) != length or length < 2 or b'\\' in name: continue    # "XP" has two letters
            n = recs[i + 8]
            if not 1 <= n <= 16: continue
            pairs = recs[i + 9:i + 9 + 2 * n]
            fo = dict(zip(pairs[0::2], pairs[1::2]))
            if not all(k in fo for k in (3, 6, 7)): continue
            body = i + 9 + 2 * n
            u, v = struct.unpack_from('<2f', recs, body + fo[2]) if 2 in fo else (0.0, 0.0)
            ident = struct.unpack_from('<I', recs, body + fo[1])[0] if 1 in fo else 0    # id 0 is not written
            # the image's empty margins, left and top (14), right and bottom (15), each as minus twice its fraction of
            # the box; left out at 0
            near = struct.unpack_from('<2f', recs, body + fo[14]) if 14 in fo else (0.0, 0.0)
            far = struct.unpack_from('<2f', recs, body + fo[15]) if 15 in fo else (0.0, 0.0)
            images.append((i, name.decode(), ident, u, v,
                           struct.unpack_from('<I', recs, body + fo[6])[0], struct.unpack_from('<I', recs, body + fo[7])[0],
                           near + far))
        textures = []
        for mt in clbicons.TABLE.finditer(lib.head, 0, lib.data):
            k = mt.group(1)[0]
            pairs = mt.group(2)[:2 * k]
            fids, offs = pairs[0::2], pairs[1::2]
            if not {0x14, 0x15, 0x16} <= set(fids) or offs[0] != 0: continue
            body = mt.end(1) + 2 * k
            f = dict(zip(fids, offs))
            w, hh = struct.unpack_from('<II', lib.head, body)
            fmt = struct.unpack_from('<I', lib.head, body + f[0x17])[0] if 0x17 in f else None
            o, storage, size, stored = struct.unpack_from('<4I', lib.head, body + f[0x16])
            textures.append({'at': mt.start() - base, 'width': w, 'height': hh, 'format': fmt,
                             'offset': o, 'storage': storage, 'size': size, 'stored': stored})
        ends = [s[0] for s in starts[1:]] + [len(recs)]
        for (at, number), end in zip(starts, ends):
            texs = [t for t in textures if at <= t['at'] < end and t['format'] in BC7 + (clbicons.RGBA,)]
            if not texs: continue
            tex = max(texs, key=lambda t: t['width'] * t['height'])    # the atlas itself, not its smaller copies
            ims, margins = {}, {}
            for i, name, ident, u, v, w, hh, (left, top, right, bottom) in images:
                if at <= i < end:
                    ims[ident] = (name, round(u * tex['width']), round(v * tex['height']), w, hh)
                    margins[ident] = (round(-left / 2 * w), round(-top / 2 * hh), round(-right / 2 * w), round(-bottom / 2 * hh))
            out.setdefault((libname, number), {'texture': (lib, tex), 'images': ims, 'margins': margins, 'data': None})
    return out


def clear_margins(rgba, w, h, margins):
    """an image's pixels with its empty margins (left, top, right, bottom) cleared: an atlas packs its images by outline,
    so their boxes overlap and a box holds the edges of its neighbours (the unit banner's arrows, [warningPositive/]).
    The margins can stop a few pixels short of a neighbour: a small piece apart from the image that lies against them
    goes too (a sliver of the disc beside [warningPositive/])"""
    left, top, right, bottom = (max(0, m) for m in margins)
    if not (left or top or right or bottom): return rgba
    out = bytearray(rgba)
    for y in range(h):
        for x in range(w):
            if x < left or x >= w - right or y < top or y >= h - bottom: out[(y * w + x) * 4 + 3] = 0
    pieces, seen = [], set()
    for start in range(w * h):
        if out[start * 4 + 3] <= 8 or start in seen: continue
        seen.add(start)
        piece, todo, edge = [], [start], False
        while todo:
            p = todo.pop()
            piece.append(p)
            x, y = p % w, p // w
            if x in (left, w - right - 1) or y in (top, h - bottom - 1): edge = True
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    q = ny * w + nx
                    if 0 <= nx < w and 0 <= ny < h and q not in seen and out[q * 4 + 3] > 8:
                        seen.add(q)
                        todo.append(q)
        pieces.append((piece, edge))
    if len(pieces) > 1:
        largest = max(len(p) for p, e in pieces)
        for piece, edge in pieces:
            if edge and len(piece) < largest / 10:
                for p in piece: out[p * 4 + 3] = 0
    return bytes(out)


def straight(rgba):
    """a picture's colour as a PNG keeps it. The interface's block-compressed atlases have it multiplied by its alpha
    (premultiplied): in every one of them no half-transparent pixel's colour is above its alpha, and MagicFX_CosmicCloud_01,
    a grey cloud, has its alpha for its grey. The icon libraries' single images, 8-bit RGBA (clbicons.py), have it as it is"""
    out = bytearray(rgba)
    for i in range(3, len(out), 4):
        a = out[i]
        if 0 < a < 255:
            for c in range(i - 3, i): out[c] = min(255, (out[c] * 255 + a // 2) // a)
    return bytes(out)


def cut(atlas, x, y, w, h, margins=(0, 0, 0, 0)):
    """the pixels of an image of one of atlases()' atlases, for a PNG: its margins cleared, its colour straight"""
    lib, tex = atlas['texture']
    if atlas['data'] is None: atlas['data'] = lib.pixels(tex)
    if tex['format'] == clbicons.RGBA:
        row = tex['width'] * 4
        return clear_margins(b''.join(atlas['data'][(y + r) * row + x * 4:(y + r) * row + (x + w) * 4] for r in range(h)), w, h, margins)
    return straight(clear_margins(bc7.decode(atlas['data'], tex['width'], tex['height'], x, y, w, h), w, h, margins))


def icon_tags(game):
    """[(tag, library, atlas number, image id)] of the game's text icons"""
    out = []
    for rid in game.of_class('TGCNoesisTMLIconTag'):
        tag = value(fields(game.node(rid)).get('field_3'))
        raw = game.raw[rid]
        m = TXA.search(raw)
        if not tag or not m: continue
        at = m.end()
        length = struct.unpack_from('<I', raw, at)[0]          # the atlas's name, then the image's id
        # an id of 0, the default, is not written (the Void Stones icon, alone in its atlas)
        ident = struct.unpack_from('<I', raw, at + 4 + length)[0] if at + 8 + length <= len(raw) else 0
        out.append((tag, m.group(1).decode(), int(m.group(2)), ident))
    return out


def styled_tags(site):
    """the tags the site's own stylesheets style"""
    css = ''
    for p in glob.glob(os.path.join(site, 'Style', '*.css')):
        if os.path.basename(p).lower() != 'tmlicons.css': css += open(p, encoding='utf-8', errors='replace').read()
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    tags = set()
    for sel in re.findall(r'([^{}]+)\{', css):
        for part in sel.split(','):
            m = re.fullmatch(r'\s*([A-Za-z_][\w-]*)\s*', part)
            if m: tags.add(m.group(1).lower())
    return tags


def named_images(site):
    """the tags whose image the site's pages, scripts or stylesheets name by its path (Icons/TML/rs_crystal.png)"""
    names = set()
    for part in ('Data/*.js', 'Data/src/*.js', 'HTML/*.html', '*.html', 'Style/*.css'):
        for p in glob.glob(os.path.join(site, part)):
            if os.path.basename(p).lower() == 'tmlicons.css': continue
            names |= {m.lower() for m in re.findall(r'Icons/TML/([\w-]+)\.png', open(p, encoding='utf-8', errors='replace').read())}
    return names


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
    tags = icon_tags(game)
    found = atlases(cfg['game'], {lib for t, lib, n, i in tags})
    folder = os.path.join(site, 'Icons', 'TML')
    os.makedirs(folder, exist_ok=True)
    own = styled_tags(site)
    # the images shown: a tag's that gets its rule here, one a misspelt tag's rule shows, one named by its path
    shown = named_images(site) | {tag for alias, tag in ALIAS.items() if alias not in own}
    saved, missing, written = [], [], 0
    for tag, libname, number, ident in sorted(tags):
        a = found.get((libname, number))
        if not a: missing.append('%s (%s atlas %d)' % (tag, libname, number)); continue
        tex = a['texture'][1]
        shift = SHIFT.get(libname, 1)
        margins = (0, 0, 0, 0)
        if len(a['images']) == 1:                                  # an atlas of one image (Void Stones)
            name, x, y, w, h = next(iter(a['images'].values()))
        elif a['images']:
            if ident - shift not in a['images']: missing.append('%s (image %d of %s atlas %d)' % (tag, ident, libname, number)); continue
            name, x, y, w, h = a['images'][ident - shift]
            margins = a['margins'][ident - shift]
        elif tex['width'] <= 128 and tex['height'] <= 128:
            x, y, w, h = 0, 0, tex['width'], tex['height']      # an atlas of one image
        else:
            missing.append('%s (%s atlas %d has no image records)' % (tag, libname, number)); continue
        saved.append(tag.lower())
        if tag.lower() in own and tag.lower() not in shown: continue
        clbicons.write_png(os.path.join(folder, tag.lower() + '.png'), w, h, cut(a, x, y, w, h, margins))
        written += 1
    rules = ['/* The game\'s text icons the site\'s own stylesheets do not style. Written by aow4_diff_tools/tmlicons.py:',
             '   do not edit, a rule in another stylesheet takes a tag over. */']
    styles = {tag: tag for tag in set(saved) - own}
    styles.update({alias: tag for alias, tag in ALIAS.items() if alias not in own and alias not in saved and tag in saved})
    for tag in sorted(styles):
        rules.append('%s {\n    max-height: 20px;\n    top: 3px;\n    content: url(/evolved/Icons/TML/%s.png);\n    position: relative;\n}' % (tag, styles[tag]))
    with open(os.path.join(site, 'Style', 'tmlicons.css'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(rules) + '\n')
    print('%d of %d icons -> %s; %d styled in Style/tmlicons.css, %d by the site itself' % (
        written, len(saved), folder, len(set(saved) - own), len(set(saved) & own)))
    if missing: print('  %d tags whose image the game no longer has: %s' % (len(missing), ', '.join(missing)))


if __name__ == '__main__':
    main()
