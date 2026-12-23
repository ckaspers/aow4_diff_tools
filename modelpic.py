"""A structure's picture rendered from its 3D model in the game's content library, in the look of upstream's
StructurePics (310x310, the model seen from above at an angle, lit softly, on a dark red glow), for a structure
upstream has no picture of: the Spawning Shoal (Silver Seas). Standard library only; reads the game folder from
config.json.

    python modelpic.py MODEL OUT.png [--azimuth 35] [--elevation 40] [--size 310] [--sea]
    python modelpic.py MODEL --list                  its meshes, materials and textures

MODEL is a structure's Model link (its TStructureR's "Model": "[SPAWNER_SPAWNINGSHOAL_STRATEGIC_SILVERSEAS]MODEL\\5"),
found in the library of that name (Spawner_SpawningShoal_Strategic_SilverSeas.clb). --azimuth turns the camera
round the model, --elevation raises it. --sea: the structure stands in the sea, its surface at y = 0: what lies
below fades into the water, a haze lies on the surface round it, and a mesh that does not rise above the surface
(a coast strip, a flat fade quad) is left out. The Spawning Shoal's picture:

    python modelpic.py "[SPAWNER_SPAWNINGSHOAL_STRATEGIC_SILVERSEAS]MODEL\\5" E:\\Repositories\\evolved\\Icons\\StructurePics\\spawning_shoal.png --sea

The format, beyond clbicons.py's (as found in the Spawning Shoal's library):
    definition  a resource's own record: its source file's path, user, user, dates, then its name ("[LIB]MESH\\5");
                the string before the name is a date
    mesh        after its definition, a vertex declaration 04 14 00 15 04 16 08 17 0c: u32 stride, u32 element
                count, u32 1, per element (u32 semantic, u16 format, u16 offset), u32 vertex count, a data
                descriptor (clbicons' 0x16); semantics 0x10 position (float3), 0x40 normal (float3), 0x30 uv
                (float2), 0x20 colour (ubyte4), 0x70 tangent (float4). Then an index declaration 03 14 00 15 01 16
                05: u8 index size (1 = u16), u32 index count, a data descriptor; a triangle list. Positions are in
                the model's space, y up
    material    "[LIB]MAT\\n", its name, "[SYSTEM_EFFECTS]EFFECT\\k", the effect's name (Default, BillBoard), then
                its parameters by name; a texture's as "DiffuseTexture", "[LIB]TX\\k", the texture's file
    model       its definition, then its meshes and their materials in turn
    texture     its definition, its file's name, then clbicons' texture record; format 151 is BC3 (DXT5), 131
                BC1, 83 RGBA, 172 a normal map
What a material's shader does (Colorize, vertex colours as fog strength, normal maps) is not read: the picture
takes the diffuse texture, lit from the upper left. Billboard meshes (kelp leaves) are left out.
"""
import argparse, math, os, re, struct, sys

import aow4diff, bc7, clbicons
from clbicons import lz4_block

VDECL = b'\x04\x14\x00\x15\x04\x16\x08\x17\x0c'
IDECL = b'\x03\x14\x00\x15\x01\x16\x05'
SEM = {0x10: 'pos', 0x40: 'normal', 0x30: 'uv', 0x20: 'color', 0x70: 'tangent'}
DATE = re.compile(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d')

# the look
BACKGROUND = 115, 0.22, 0.9, 0.75  # the red glow (as upstream's: 75 at the top's middle, 30 in its corners): its
                                   # brightness, its centre's height in the picture, its reach across and down
FILL = 0.9                         # of the picture the model's outline fills
AMBIENT, DIFFUSE = 0.44, 0.9       # the light
WATER, DEPTH = (14, 58, 60), 0.8   # --sea: the colour what lies deeper than DEPTH fades to
MIST = (32, 72, 74), 0.72, 3.0, 7.5     # --sea: the surface's haze: colour, strength, full to this radius, gone at this
SURFACE = 0.05                     # --sea: a mesh no higher than this lies under the surface
FRAME_FROM = -0.25                 # --sea: the camera frames what stands above this


class Model:
    """a content library's models, meshes, materials and textures"""
    def __init__(self, path, lib):
        self.b = b = open(path, 'rb').read()
        h = struct.unpack_from('<6I', b)
        self.R0 = 0x20 + h[3]
        self.D0 = (self.R0 + h[4] + 15) & ~15
        self.recs = b[self.R0:self.R0 + h[4]]
        strings = {m.start(): m.group().decode('latin1') for m in re.finditer(rb'[^\x00]+', b[0x20:self.R0])}
        self.refs = []      # (position in the records, string)
        for i in range(len(self.recs) - 8):
            n, o = struct.unpack_from('<II', self.recs, i)
            if o in strings and len(strings[o]) == n and n > 1: self.refs.append((i, strings[o]))
        self.lib = lib

    def blob(self, at):
        off, st, size, stored = struct.unpack_from('<4I', self.recs, at)
        raw = self.b[self.D0 + off:self.D0 + off + stored + 16]
        return lz4_block(raw, size) if st == 2 else raw[:size]

    def definitions(self, kind):
        """{'[LIB]KIND\\n': position of its own record}"""
        out = {}
        for k, (i, s) in enumerate(self.refs):
            if re.fullmatch(r'\[%s\]%s\\\d+' % (re.escape(self.lib), kind), s) and s not in out and k \
                    and DATE.fullmatch(self.refs[k - 1][1]):
                out[s] = i
        return out

    def spans(self, kind):
        defs = sorted(self.definitions(kind).items(), key=lambda x: x[1])
        for n, (name, at) in enumerate(defs):
            yield name, at, defs[n + 1][1] if n + 1 < len(defs) else len(self.recs)

    def meshes(self):
        """{mesh: {verts [(position, normal, uv)], tris}}"""
        out = {}
        for name, at, end in self.spans('MESH'):
            span = self.recs[at:end]
            vi, ii = span.find(VDECL), span.find(IDECL)
            if vi < 0 or ii < 0: continue
            v = at + vi + len(VDECL)
            stride, count = struct.unpack_from('<II', self.recs, v)
            elems = {}
            for e in range(count):
                sem, fmt, off = struct.unpack_from('<IHH', self.recs, v + 12 + 8 * e)
                elems[SEM.get(sem, sem)] = off
            nverts = struct.unpack_from('<I', self.recs, v + 12 + 8 * count)[0]
            vdata = self.blob(v + 16 + 8 * count)
            i = at + ii + len(IDECL)
            isize, icount = self.recs[i], struct.unpack_from('<I', self.recs, i + 1)[0]
            idx = struct.unpack_from(('<%dH' if isize == 1 else '<%dI') % icount, self.blob(i + 5))
            verts = []
            for k in range(nverts):
                base = k * stride
                verts.append((struct.unpack_from('<3f', vdata, base + elems['pos']),
                              struct.unpack_from('<3f', vdata, base + elems['normal']) if 'normal' in elems else (0, 1, 0),
                              struct.unpack_from('<2f', vdata, base + elems['uv']) if 'uv' in elems else (0, 0)))
            out[name] = {'verts': verts, 'tris': [idx[k:k + 3] for k in range(0, len(idx) - 2, 3)]}
        return out

    def textures(self):
        """{texture: (its file, {width, height, format, at})}"""
        out = {}
        for name, at, end in self.spans('TX'):
            short = next((s for i, s in self.refs if at < i < at + 16), '?')
            for mt in clbicons.TABLE.finditer(self.recs, at, end):
                k = mt.group(1)[0]
                pairs = mt.group(2)[:2 * k]
                fids, offs = pairs[0::2], pairs[1::2]
                if not {0x14, 0x15, 0x16} <= set(fids) or offs[0] != 0: continue
                body = mt.end(1) + 2 * k
                f = dict(zip(fids, offs))
                u32 = lambda fid: struct.unpack_from('<I', self.recs, body + f[fid])[0]
                out[name] = (short, {'width': u32(0x14), 'height': u32(0x15), 'format': u32(0x17) if 0x17 in f else None,
                                     'at': body + f[0x16]})
                break
        return out

    def materials(self):
        """{material: {'effect': ..., parameter: (texture, its file)}}"""
        out, cur = {}, None
        for k, (i, s) in enumerate(self.refs):
            if re.fullmatch(r'\[\w+\]MAT\\\d+', s) and k + 3 < len(self.refs) and 'EFFECT' in self.refs[k + 2][1]:
                cur = out.setdefault(s, {'effect': self.refs[k + 3][1]})
            elif re.fullmatch(r'\[\w+\](MODEL|MESH|TX)\\\d+', s) and k and DATE.fullmatch(self.refs[k - 1][1]):
                cur = None
            elif cur is not None and s.endswith('Texture') and k + 2 < len(self.refs) and 'TX' in self.refs[k + 1][1]:
                cur.setdefault(s, (self.refs[k + 1][1], self.refs[k + 2][1]))
        return out

    def instances(self, model):
        """[(mesh, material)] of a model"""
        at = self.definitions('MODEL')[model]
        later = sorted(i for kind in ('MODEL', 'MESH') for i in self.definitions(kind).values() if i > at)
        end = later[0] if later else len(self.recs)
        pairs, mesh = [], None
        for i, s in self.refs:
            if not at < i < end: continue
            if re.fullmatch(r'\[%s\]MESH\\\d+' % re.escape(self.lib), s): mesh = s
            elif mesh and re.fullmatch(r'\[\w+\]MAT\\\d+', s):
                pairs.append((mesh, s))
                mesh = None
        return pairs


class Texture:
    """a texture sampled block by block, each block decoded once"""
    def __init__(self, model, tex):
        self.w, self.h, self.fmt = tex['width'], tex['height'], tex['format']
        self.data = model.blob(tex['at'])
        self.bw = (self.w + 3) // 4
        self.cache = {}

    def block(self, bx, by):
        key = by * self.bw + bx
        px = self.cache.get(key)
        if px is None:
            if self.fmt == bc7.BC3: px = bc7.block_bc3(self.data[key * 16:key * 16 + 16])
            elif self.fmt == bc7.BC1:
                rgba = bc7.decode_bc1(self.data[key * 8:key * 8 + 8], 4, 4)
                px = [tuple(rgba[i * 4:i * 4 + 4]) for i in range(16)]
            elif self.fmt == clbicons.RGBA:
                px = [tuple(self.data[((by * 4 + (i >> 2)) * self.w + bx * 4 + (i & 3)) * 4:][:4]) for i in range(16)]
            else: px = bc7.block(self.data[key * 16:key * 16 + 16])
            self.cache[key] = px
        return px

    def sample(self, u, v):
        x, y = int(u * self.w) % self.w, int(v * self.h) % self.h
        return self.block(x >> 2, y >> 2)[(y & 3) * 4 + (x & 3)]


def norm(v):
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1
    return (v[0] / l, v[1] / l, v[2] / l)


def library(game, model_ref):
    lib = re.match(r'\[(\w+)\]', model_ref).group(1)
    for p in clbicons.libraries(game):
        if os.path.splitext(os.path.basename(p))[0].lower() == lib.lower(): return Model(p, lib)
    sys.exit('no library %s under %s' % (lib, os.path.join(game, 'Content')))


def render(M, model, azimuth=35, elevation=40, size=310, sea=False, scale=2):
    """RGBA bytes, size x size"""
    meshes, mats, texs = M.meshes(), M.materials(), M.textures()
    parts = []
    for mesh, mat in M.instances(model):
        if mesh not in meshes: sys.exit('%s: no mesh %s' % (model, mesh))
        m = mats.get(mat, {})
        if 'Billboard' in m.get('effect', '') or 'BillBoard' in m.get('effect', ''): continue
        ys = [v[0][1] for v in meshes[mesh]['verts']]
        if sea and max(ys) <= SURFACE: continue
        diff = m.get('DiffuseTexture')
        tex = Texture(M, texs[diff[0]][1]) if diff and diff[0] in texs else None
        # a flat mesh (a fade quad round the structure) is drawn first and blended, as the ground
        parts.append((meshes[mesh], tex, max(ys) - min(ys) < 1e-3))

    # the camera orbits the centre of what it frames
    pts = [v[0] for me, _, flat in parts if not flat for v in me['verts'] if not sea or v[0][1] > FRAME_FROM]
    lo, hi = [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]
    centre = [(a + b) / 2 for a, b in zip(lo, hi)]
    radius = max(math.dist(p, centre) for p in pts)
    az, el = math.radians(azimuth), math.radians(elevation)
    fwd = (-math.cos(el) * math.sin(az), -math.sin(el), -math.cos(el) * math.cos(az))
    right = norm((-fwd[2], 0, fwd[0]))
    up = (right[1] * fwd[2] - right[2] * fwd[1], right[2] * fwd[0] - right[0] * fwd[2], right[0] * fwd[1] - right[1] * fwd[0])
    eye = [c - f * radius * 4 for c, f in zip(centre, fwd)]
    W = H = size * scale
    def cam(p):
        d = (p[0] - eye[0], p[1] - eye[1], p[2] - eye[2])
        return (d[0] * right[0] + d[1] * right[1] + d[2] * right[2], d[0] * up[0] + d[1] * up[1] + d[2] * up[2],
                d[0] * fwd[0] + d[1] * fwd[1] + d[2] * fwd[2])
    cs = [cam(p) for p in pts]
    sx, sy = [x / z for x, y, z in cs], [y / z for x, y, z in cs]
    ox, oy = (min(sx) + max(sx)) / 2, (min(sy) + max(sy)) / 2      # the outline's centre: the picture's
    focal = FILL / max(max(sx) - min(sx), max(sy) - min(sy))
    def project(c):
        x, y, z = c
        return (W / 2 + (x / z - ox) * focal * W, H / 2 - (y / z - oy) * focal * H, z)

    glow, at, across, down = BACKGROUND
    img = []
    for j in range(H):
        for i in range(W):
            g = max(0.0, 1 - math.hypot((i / W - 0.5) / across, (j / H - at) / down)) ** 1.3
            img.append([glow * g, 0, 0])
    zbuf = [1e30] * (W * H)
    # towards the light: above, the picture's upper left, a little from the camera's side
    light = norm(tuple(-0.45 * r + w - 0.35 * f for r, w, f in zip(right, (0, 1, 0), fwd)))
    for me, tex, flat in sorted(parts, key=lambda p: not p[2]):
        verts = me['verts']
        P = [project(cam(v[0])) for v in verts]
        for a, b, c in me['tris']:
            (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = P[a], P[b], P[c]
            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if area == 0: continue
            minx, maxx = max(0, int(min(x0, x1, x2))), min(W - 1, int(max(x0, x1, x2)) + 1)
            miny, maxy = max(0, int(min(y0, y1, y2))), min(H - 1, int(max(y0, y1, y2)) + 1)
            va, vb, vc = verts[a], verts[b], verts[c]
            iz0, iz1, iz2 = 1 / z0, 1 / z1, 1 / z2
            for py in range(miny, maxy + 1):
                fy = py + 0.5
                for px in range(minx, maxx + 1):
                    fx = px + 0.5
                    w0 = ((x1 - fx) * (y2 - fy) - (x2 - fx) * (y1 - fy)) / area
                    w1 = ((x2 - fx) * (y0 - fy) - (x0 - fx) * (y2 - fy)) / area
                    w2 = 1 - w0 - w1
                    if w0 < 0 or w1 < 0 or w2 < 0: continue
                    q0, q1, q2 = w0 * iz0, w1 * iz1, w2 * iz2      # perspective-correct weights
                    z = 1 / (q0 + q1 + q2)
                    k = py * W + px
                    if not flat and z >= zbuf[k]: continue
                    q0, q1, q2 = q0 * z, q1 * z, q2 * z
                    u = q0 * va[2][0] + q1 * vb[2][0] + q2 * vc[2][0]
                    v = q0 * va[2][1] + q1 * vb[2][1] + q2 * vc[2][1]
                    r, g, bl, al = tex.sample(u, v) if tex else (200, 200, 200, 255)
                    o = img[k]
                    if flat:
                        f = al / 255 * 0.8
                        img[k] = [o[0] * (1 - f) + r * f, o[1] * (1 - f) + g * f, o[2] * (1 - f) + bl * f]
                        continue
                    n = norm((q0 * va[1][0] + q1 * vb[1][0] + q2 * vc[1][0], q0 * va[1][1] + q1 * vb[1][1] + q2 * vc[1][1],
                              q0 * va[1][2] + q1 * vb[1][2] + q2 * vc[1][2]))
                    lam = n[0] * light[0] + n[1] * light[1] + n[2] * light[2]
                    shade = AMBIENT + DIFFUSE * (lam if lam >= 0 else -lam * 0.25)     # a leaf's back lit a little
                    zbuf[k] = z
                    col = [r * shade, g * shade, bl * shade]
                    wy = q0 * va[0][1] + q1 * vb[0][1] + q2 * vc[0][1]
                    if sea and wy < 0:
                        f = min(1.0, -wy / DEPTH) ** 0.8 * 0.93
                        col = [col[i] * (1 - f) + WATER[i] * f for i in range(3)]
                    img[k] = col
    if sea:
        (mr, mg, mb), strength, full, gone = MIST
        for py in range(H):
            for px in range(W):
                x = (px + 0.5 - W / 2) / (focal * W) + ox
                y = -(py + 0.5 - H / 2) / (focal * H) + oy
                d = [right[i] * x + up[i] * y + fwd[i] for i in range(3)]
                if d[1] >= 0: continue
                t = -eye[1] / d[1]                    # the ray meets the surface t along the camera's axis
                k = py * W + px
                if t >= zbuf[k]: continue
                r = math.hypot(eye[0] + t * d[0] - centre[0], eye[2] + t * d[2] - centre[2])
                if r >= gone: continue
                f = strength * (1 if r <= full else (1 - (r - full) / (gone - full)) ** 1.5)
                o = img[k]
                img[k] = [o[0] * (1 - f) + mr * f, o[1] * (1 - f) + mg * f, o[2] * (1 - f) + mb * f]
    out = bytearray(size * size * 4)
    n = scale * scale
    for j in range(size):
        for i in range(size):
            acc = [0, 0, 0]
            for dy in range(scale):
                row = (j * scale + dy) * W + i * scale
                for dx in range(scale):
                    p = img[row + dx]
                    acc[0] += p[0]; acc[1] += p[1]; acc[2] += p[2]
            o = (j * size + i) * 4
            out[o:o + 4] = bytes([max(0, min(255, int(c / n))) for c in acc] + [255])
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('model', help='a Model link: "[LIB]MODEL\\\\n"')
    ap.add_argument('out', nargs='?', help='OUT.png')
    ap.add_argument('--azimuth', type=float, default=35)
    ap.add_argument('--elevation', type=float, default=40)
    ap.add_argument('--size', type=int, default=310)
    ap.add_argument('--sea', action='store_true', help='the structure stands in the sea, its surface at y = 0')
    ap.add_argument('--list', action='store_true', help="the model's meshes, materials and textures")
    args = ap.parse_args()
    M = library(aow4diff.load_config()['game'], args.model)
    if args.list or not args.out:
        meshes, mats, texs = M.meshes(), M.materials(), M.textures()
        for mesh, mat in M.instances(args.model):
            me = meshes.get(mesh, {'verts': [], 'tris': []})
            ys = [v[0][1] for v in me['verts']] or [0]
            m = mats.get(mat, {})
            print('%s  %d triangles, y %.2f..%.2f  %s (%s)  %s' % (mesh, len(me['tris']), min(ys), max(ys), mat,
                  m.get('effect'), texs.get(m.get('DiffuseTexture', ('',))[0], ('no texture',))[0]))
        return
    rgba = render(M, args.model, args.azimuth, args.elevation, args.size, args.sea)
    clbicons.write_png(args.out, args.size, args.size, rgba)
    print('%s -> %s (%dx%d)' % (args.model, args.out, args.size, args.size))


if __name__ == '__main__':
    main()
