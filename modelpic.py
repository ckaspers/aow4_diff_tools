"""A structure's picture rendered from its 3D model in the game's content libraries, in the look of upstream's
StructurePics (310x310, the model seen from above at an angle, lit softly, on a dark red glow). worldmap.py renders
the Infestations' pictures with it (structure(), write()); this is the same by hand. Standard library only; reads the
game folder from config.json.

    python modelpic.py --structure NAME -o OUT.png [--sea] [--azimuth 35] [--elevation 40] [--size 310]
    python modelpic.py REF [REF ...] [--component NAME] -o OUT.png [--sea] ...
    without -o: what would be drawn

--structure NAME is a structure (TStructureR) by its editor name, read from the game with the mod ("Graveyard
Spawner", "Mistwalker Camp - Summer - Infestation"): its Model link, its own ground decals (its TGCDecalCR entries)
and the architecture components its ModularityProviders unlock (the Crusader Host, which has no Model of its own,
is its "Component: Crusader Host - Neutral"). REF is a Model link ("[SPAWNER_SPAWNINGSHOAL_STRATEGIC_SILVERSEAS]MODEL\\5",
its meshes with the materials the model gives them) or a mesh ("[LIB]MESH\\n", with its own material), found in the
library of that name (Spawner_SpawningShoal_Strategic_SilverSeas.clb); --component NAME adds an architecture
component's meshes and ground decals. A decal is its TGCDecalSettings' image (a texture array, "[FX_SET_TACTICAL]TXA\\20",
its first layer) laid on the ground at its Scale times the placing entry's, turned by its Rotation, moved by its
Offset, as strong as its Color's alpha; one with a Type shapes the terrain (the CircleHold and stream cut-outs) and is
left out. --azimuth turns the camera round the model, --elevation raises it. --sea: the structure stands in the sea,
its surface at y = 0: what lies below fades into the water, a haze lies on the surface round it, and a mesh that does
not rise above the surface (a coast strip, a flat fade quad) is left out (worldmap.py: a den on water).

The camera is centred on the den's body and frames it whole (frame()): the bones, gravel and barrels strewn round it
(strewn()) run off the picture's edges, as on upstream's pictures, and its land (a terrain mesh) fades out there.

The format, beyond clbicons.py's (as found in these libraries):
    definition  a resource's own record: its source file's path, user, user, dates, then its name ("[LIB]MESH\\5");
                the string before the name is a date. A mesh's name is followed by its own material's
    mesh        after its definition, a vertex declaration 04 14 00 15 04 16 08 17 0c: u32 stride, u32 element
                count, u32 1, per element (u32 semantic, u16 format, u16 offset), u32 vertex count, a data
                descriptor (clbicons' 0x16); semantics 0x10 position (float3), 0x40 normal (float3), 0x30 uv
                (float2), 0x20 colour (ubyte4), 0x70 tangent (float4), 0x11 a billboard's anchor (float3: the point
                its card stands on, the same for its four corners; its positions and normals are then the card's, x
                across, y up, z towards the camera). Then an index declaration 03 14 00 15 01 16 05: u8 index size
                (1 = u16), u32 index count, a data descriptor; a triangle list. Positions are in the model's space,
                y up
    material    "[LIB]MAT\\n", its name, "[SYSTEM_EFFECTS]EFFECT\\k", the effect's name (Default, BillBoard,
                Vegetation, Unlit, TerrainMesh), then its parameters by name, each followed by its value: 16 bytes
                (four floats, or an int), a texture's "[LIB]TX\\k" and its file. Read here (look()): BlendMode 1 cuts
                out by the diffuse texture's alpha (leaves), 2 blends by it (banners, glows), 0 is solid (its alpha
                means something else: the Shoal's rock); the Vegetation effect cuts out; BlendAdditive is how much a
                blend adds light rather than covering what lies behind (1: the Lithorine crystals' glow, the Astral
                Rift's nebula); AlphaRangeStart..End is the alpha's range that maps to 0..1; VertexAlphaMeaning 3
                takes the vertex colour's alpha as the alpha's too (the Fractured glow's streaks: most of its
                vertices are 0); Colorize's first three tint the texture; an Unlit effect is not shaded, its Strength
                brightens it; EmissiveStrength times the MaskTexture's alpha glows (the Mistwalker totem's eyes and
                runes, a banner whole); a TerrainMesh effect's mesh is land (the Fractured plate, the Lithorine
                leylines), which in play blends into the land round it: here it fades out towards its outline; a
                BillBoard effect's mesh is cards (the Spawning Shoal's coral fronds), turned to face the camera
                (KeepAxisY: round the vertical only) and cut out as leaves are
    model       its definition, then its meshes and their materials in turn
    texture     its definition, its file's name, then clbicons' texture record; format 151 is BC3 (DXT5), 131
                BC1, 191 BC7, 83 RGBA, 172 a normal map. A texture array (TXA): its layers' records in turn, each
                with its smaller copies
What else a material's shader does (normal maps, bloom, a second texture, scrolling, vertex colours' rgb) is not read:
the picture takes the diffuse texture, lit from the upper left. Particle effects (the Astral Rift's beam, a den's
TGCFXSpawnerCR) are left out.
"""
import argparse, math, os, re, struct, sys

import aow4diff, bc7, clbicons
from clbicons import lz4_block

VDECL = b'\x04\x14\x00\x15\x04\x16\x08\x17\x0c'
IDECL = b'\x03\x14\x00\x15\x01\x16\x05'
SEM = {0x10: 'pos', 0x40: 'normal', 0x30: 'uv', 0x20: 'color', 0x70: 'tangent', 0x11: 'anchor'}
DATE = re.compile(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d')
KIND = re.compile(r'\[(\w+)\](MODEL|MESH|MAT|TX|TXA)\\\d+')

# the look
BACKGROUND = 115, 0.22, 0.9, 0.75  # the red glow (as upstream's: 75 at the top's middle, 30 in its corners): its
                                   # brightness, its centre's height in the picture, its reach across and down
FILL, TRIM = 0.85, 0.03            # frame(): the outline, less TRIM of its surface on each side, fills this at most
BODY, STRAY = 0.85, 0.005          # frame(): the den's body, less STRAY of its points on each side, fits in this
STREWN = 0.75, 0.5, 0.1, 5         # strewn(): low and sparse, or spread sparse and wide
FALLEN = 0.2, 1.5, 1.3             # flat_pieces(): no higher, no wider than this; fallen(): this far beyond the den
AMBIENT, DIFFUSE = 0.44, 0.9       # the light
CUTOUT = 128                       # a cut-out texture's alpha below this is a hole
WATER, DEPTH = (14, 58, 60), 0.8   # --sea: the colour what lies deeper than DEPTH fades to
MIST = (32, 72, 74), 0.72, 3.0, 7.5     # --sea: the surface's haze: colour, strength, full to this radius, gone at this
LAND_FADE = 0.6, 0.92              # a terrain mesh fades out from this share of its reach to this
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
        self.lib, self.path = lib, path
        self.cache = {}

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
        """{mesh: {verts [(position, normal, uv, the vertex colour's alpha 0..1)], tris, anchors}}: a billboard's
        positions and normals are its cards' corners round their anchors (each vertex's, or None)"""
        if 'meshes' in self.cache: return self.cache['meshes']
        out = self.cache['meshes'] = {}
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
                              struct.unpack_from('<2f', vdata, base + elems['uv']) if 'uv' in elems else (0, 0),
                              vdata[base + elems['color'] + 3] / 255 if 'color' in elems else 1.0))
            anchors = [struct.unpack_from('<3f', vdata, k * stride + elems['anchor']) for k in range(nverts)] \
                if 'anchor' in elems else None
            out[name] = {'verts': verts, 'tris': [idx[k:k + 3] for k in range(0, len(idx) - 2, 3)], 'anchors': anchors}
        return out

    def first_texture(self, at, end):
        """the first texture record between at and end: {width, height, format, at}"""
        for mt in clbicons.TABLE.finditer(self.recs, at, end):
            k = mt.group(1)[0]
            pairs = mt.group(2)[:2 * k]
            fids, offs = pairs[0::2], pairs[1::2]
            if not {0x14, 0x15, 0x16} <= set(fids) or offs[0] != 0: continue
            body = mt.end(1) + 2 * k
            f = dict(zip(fids, offs))
            u32 = lambda fid: struct.unpack_from('<I', self.recs, body + f[fid])[0]
            return {'width': u32(0x14), 'height': u32(0x15), 'format': u32(0x17) if 0x17 in f else None, 'at': body + f[0x16]}

    def textures(self):
        """{texture: (its file, {width, height, format, at})}; a texture array's (TXA) is its first layer's"""
        if 'textures' in self.cache: return self.cache['textures']
        out = self.cache['textures'] = {}
        for kind in ('TX', 'TXA'):
            for name, at, end in self.spans(kind):
                tex = self.first_texture(at, end)
                if tex: out[name] = (next((s for i, s in self.refs if at < i < at + 16), '?'), tex)
        return out

    def materials(self):
        """{material: {'effect': ..., 'textures': {parameter: (texture, its file)}, 'values': {parameter: 16 bytes}}}"""
        if 'materials' in self.cache: return self.cache['materials']
        out = self.cache['materials'] = {}
        cur, after = None, 0
        for k, (i, s) in enumerate(self.refs):
            if re.fullmatch(r'\[\w+\]MAT\\\d+', s) and k + 3 < len(self.refs) and 'EFFECT' in self.refs[k + 2][1]:
                cur, after = out.setdefault(s, {'effect': self.refs[k + 3][1], 'textures': {}, 'values': {}}), k + 3
            elif KIND.fullmatch(s) and k and DATE.fullmatch(self.refs[k - 1][1]):
                cur = None
            elif cur is not None and k > after and re.fullmatch(r'[A-Za-z]\w*', s):
                if k + 2 < len(self.refs) and re.fullmatch(r'\[\w+\]TX\\\d+', self.refs[k + 1][1]):
                    cur['textures'].setdefault(s, (self.refs[k + 1][1], self.refs[k + 2][1]))
                else: cur['values'].setdefault(s, self.recs[i + 8:i + 24])
        return out

    def own_material(self, mesh):
        """the material a mesh's own record names after its name"""
        at = self.definitions('MESH')[mesh]
        k = next(k for k, (i, s) in enumerate(self.refs) if i == at)
        return next((s for i, s in self.refs[k + 2:k + 3] if re.fullmatch(r'\[\w+\]MAT\\\d+', s)), None)

    def instances(self, model):
        """[(mesh, material)] of a model"""
        if model not in self.definitions('MODEL'): sys.exit('no model %s in %s' % (model, self.lib))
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
        self.path = model.path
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




class Libraries:
    """the game's content libraries by name, each read once"""
    def __init__(self, game):
        self.game, self.open = game, {}
        self.paths = {os.path.splitext(os.path.basename(p))[0].lower(): p for p in clbicons.libraries(game)}

    def of(self, ref):
        lib = KIND.fullmatch(ref).group(1) if KIND.fullmatch(ref) else sys.exit('not a model, mesh or texture: %s' % ref)
        if lib not in self.open:
            if lib.lower() not in self.paths: sys.exit('no library %s under %s' % (lib, os.path.join(self.game, 'Content')))
            self.open[lib] = Model(self.paths[lib.lower()], lib)
        return self.open[lib]


def look(m):
    """how a material draws: mode (BlendMode 1 or a Vegetation effect cuts out by the diffuse texture's alpha, 2
    blends by it, else solid), additive (BlendAdditive: how much a blend adds light rather than covering what lies
    behind: the Lithorine crystals' glow, the Astral Rift's beam), tint (Colorize), gain (an Unlit effect's Strength),
    unlit (an Unlit effect is not shaded), emissive (EmissiveStrength), its alpha remapped from AlphaRangeStart..End
    to 0..1, and times the vertex colour's alpha where VertexAlphaMeaning is 3 (the Fractured glow's streaks); a
    TerrainMesh effect's mesh is land (the Fractured plate, the Lithorine leylines), blending into the land round it;
    a BillBoard effect's mesh is cards turned to face the camera (billboard: 'upright' where KeepAxisY turns them
    round the vertical only, else 'facing'), cut out as leaves are (the Spawning Shoal's coral fronds)"""
    v = m.get('values', {})
    f = lambda name, n=1: struct.unpack('<%df' % n, v[name][:4 * n]) if len(v.get(name, b'')) >= 4 * n else None
    i = lambda name: struct.unpack('<I', v[name][:4])[0] if len(v.get(name, b'')) >= 4 else 0
    blend, unlit, board = i('BlendMode'), m.get('effect') == 'Unlit', m.get('effect') == 'BillBoard'
    return {'mode': 'cutout' if blend == 1 or m.get('effect') == 'Vegetation' or board else 'blend' if blend == 2 else 'solid',
            'additive': (f('BlendAdditive') or (0,))[0] if blend == 2 else 0, 'tint': f('Colorize', 3) or (1.0, 1.0, 1.0),
            'gain': (f('Strength') or (1,))[0] if unlit else 1.0, 'unlit': unlit,
            'emissive': (f('EmissiveStrength') or (0,))[0],
            'range': ((f('AlphaRangeStart') or (0,))[0], (f('AlphaRangeEnd') or (1,))[0]),
            'vertex_alpha': i('VertexAlphaMeaning') == 3, 'terrain': m.get('effect') == 'TerrainMesh',
            'billboard': ('upright' if (f('KeepAxisY') or (0,))[0] else 'facing') if board else None}


def parts_of(libs, refs, sea=False):
    """what to draw of models and meshes: [{name, verts, tris, tex, glow (the mask texture), look()'s, strength (an
    alpha's factor), anchors (a billboard's: its cards' corners are round them, turned to the camera by faced()),
    sources, material, file}]; a flat mesh lies on the ground (mode 'ground'), drawn first and blended"""
    out = []
    for ref in refs:
        M = libs.of(ref)
        pairs = M.instances(ref) if ']MODEL\\' in ref else [(ref, M.own_material(ref))]
        for mesh, mat in pairs:
            me = M.meshes().get(mesh) or sys.exit('no mesh %s' % mesh)
            m = libs.of(mat).materials().get(mat, {}) if mat and KIND.fullmatch(mat) and \
                KIND.fullmatch(mat).group(1).lower() in libs.paths else {}
            how = look(m)
            anchors = me['anchors'] if how['billboard'] and me['anchors'] else None
            if how['billboard'] and not anchors: continue
            ys = [v[0][1] + (anchors[k][1] if anchors else 0) for k, v in enumerate(me['verts'])]
            if sea and max(ys) <= SURFACE: continue
            def texture(param):
                ref = m.get('textures', {}).get(param)
                texs = libs.of(ref[0]).textures() if ref and KIND.fullmatch(ref[0]).group(1).lower() in libs.paths else {}
                return Texture(libs.of(ref[0]), texs[ref[0]][1]) if ref and ref[0] in texs else None
            diff = m.get('textures', {}).get('DiffuseTexture')
            if max(ys) - min(ys) < 1e-3: how['mode'] = 'ground'
            # what glows: the mask's alpha (sparse on the Mistwalker totem's and Wild Hunt's, whole on a banner's)
            tex, glow = texture('DiffuseTexture'), texture('MaskTexture') if how['emissive'] > 0 else None
            out.append({'name': mesh, 'verts': me['verts'], 'tris': me['tris'], 'tex': tex, **how, 'strength': 1.0,
                        'glow': glow, 'anchors': anchors,
                        'sources': {M.path} | {t.path for t in (tex, glow) if t},
                        'material': '%s (%s)' % (mat, m.get('effect')), 'file': diff[1] if diff else None})
    return out


def numbers(v):
    return [float(x) for x in re.findall(r'-?[\d.]+(?:e[+-]?\d+)?', v or '')]


def game_with_mod():
    from citytree import Game
    cfg = aow4diff.load_config()
    return Game(cfg, (aow4diff.mod_acps(cfg) or [None])[0])


def decal(game, libs, settings, f):
    """a ground decal: its TGCDecalSettings' image (a texture array's first layer) at its Scale times the placing
    entry's (f: a structure's TGCDecalCR, a component's TGCMComponentDecal), turned by its Rotation, moved by its
    Offset, as strong as its Color's alpha. None for one that shapes the terrain (a Type: the CircleHold and stream
    cut-outs, TerrainMasking) or has no image"""
    from citytree import fields
    sf = fields(game.node(settings))
    if 'Type' in sf: return None
    image = re.search(rb'\[\w+\]TXA?\\\d+', game.raw[settings])
    if not image or KIND.fullmatch(image.group().decode()).group(1).lower() not in libs.paths: return None
    image = image.group().decode()
    v = lambda fs, name, default: numbers(fs.get(name, ('v', default))[1]) or numbers(default)
    sx, _, sz = v(sf, 'Scale', '(1, 1, 1)')
    kx, _, kz = v(f, 'Scale', '(1, 1, 1)')
    ox, _, oz = v(f, 'Offset', '(0, 0, 0)')
    turn = math.radians(v(f, 'Rotation', '0')[0])
    colour = f.get('Color', ('v', ''))[1] or ''
    strength = int(colour[1:3], 16) / 255 if re.fullmatch(r'#[0-9A-Fa-f]{8}', colour) else 1.0
    hx, hz = sx * kx / 2, sz * kz / 2
    verts = []
    for (x, z), uv in zip(((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)), ((0, 0), (1, 0), (1, 1), (0, 1))):
        verts.append(((x * math.cos(turn) - z * math.sin(turn) + ox, 0.0, x * math.sin(turn) + z * math.cos(turn) + oz),
                      (0, 1, 0), uv, 1.0))
    M = libs.of(image)
    texs = M.textures()
    return {'name': '%s %s' % (game.name(settings), image), 'verts': verts, 'tris': [(0, 1, 2), (0, 2, 3)],
            'tex': Texture(M, texs[image][1]) if image in texs else None, **look({}), 'mode': 'ground',
            'strength': strength, 'glow': None, 'anchors': None, 'sources': {M.path},
            'material': 'decal %.1f x %.1f, %.0f degrees' % (abs(2 * hx), abs(2 * hz), math.degrees(turn)),
            'file': texs.get(image, ('?',))[0]}


def component(game, libs, rid):
    """an architecture component's (TGCMComponentResource) mesh refs and ground decals"""
    from citytree import fields
    meshes, decals = [], []
    for c in fields(game.node(rid))['ComponentList'][1]:
        f = fields(c)
        if c[1] == 'TGCMComponentMesh': meshes.append(f['Mesh'][2])
        elif c[1] == 'TGCMComponentDecal' and f.get('Decal', ('', '', None))[2] in game.raw:
            d = decal(game, libs, f['Decal'][2], f)
            if d: decals.append(d)
    return meshes, decals


def structure(game, libs, rid, sea=False):
    """what a structure (TStructureR) looks like: its Model, its own ground decals (its TGCDecalCR entries), and the
    architecture components its ModularityProviders unlock (the Crusader Host, which has no Model); [] if nothing.
    Each part's sources include the files the structure, its decals and components were read from (game.file)"""
    from citytree import fields, refs
    f = fields(game.node(rid))
    model = f.get('Model')
    meshes = [model[2]] if model and model[0] == 'r' and model[2] and KIND.fullmatch(model[2]) else []
    decals, read = [], {rid}
    for e in f.get('Entries', ('l', []))[1]:
        ef = fields(e)
        if e[1] == 'TGCDecalCR' and ef.get('Decal Link', ('', '', None))[2] in game.raw:
            read.add(ef['Decal Link'][2])
            d = decal(game, libs, ef['Decal Link'][2], ef)
            if d: decals.append(d)
    providers = {p for n, p in refs(f.get('ModularityProviders')) if p}
    if providers:
        for c in game.of_class('TGCMComponentResource'):
            if providers & {p for n, p in refs(fields(game.node(c)).get('Unlocked By Providers'))}:
                read.add(c)
                read |= {d[2] for d in (fields(x).get('Decal') for x in fields(game.node(c))['ComponentList'][1]) if d and d[2]}
                m, d = component(game, libs, c)
                meshes += m
                decals += d
    standing = parts_of(libs, meshes, sea) if meshes else []
    files = {game.file[r] for r in read if r in game.file}
    for p in decals + standing: p['sources'] = p['sources'] | files
    return decals + standing if standing else []


def write(parts, out, sea=False, force=False, **look):
    """the picture of parts at out, unless it is newer than this script and every library the parts come from; True
    if written"""
    sources = {os.path.abspath(__file__)} | {s for p in parts for s in p['sources']}
    if not force and os.path.exists(out) and os.path.getmtime(out) > max(map(os.path.getmtime, sources)): return False
    size = look.pop('size', 310)
    clbicons.write_png(out, size, size, render(parts, size=size, sea=sea, **look))
    return True


def area(p):
    """a part's surface"""
    total = 0.0
    for t in p['tris']:
        A, B, C = (p['verts'][k][0] for k in t)
        u, w = [B[i] - A[i] for i in range(3)], [C[i] - A[i] for i in range(3)]
        total += math.hypot(u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]) / 2
    return total


def strewn(p):
    """a part strewn round a den: bones, gravel, rocks, barrels lying low (no higher than STREWN[0], covering under
    STREWN[1] of its footprint: the Small Monster Den's bone ring), or pieces spread sparse over a wide footprint (under
    STREWN[2] of it, at least STREWN[3] across: the Graveyard's broken fences). A land mesh, lying as low, covers its
    footprint whole (the Fractured plate); the Crusader Host's beacon chains, as sparse, are narrow"""
    xs, ys, zs = zip(*(v[0] for v in p['verts']))
    w, d = max(xs) - min(xs), max(zs) - min(zs)
    cover = area(p) / ((w * d) or 1)
    return max(ys) <= STREWN[0] and cover < STREWN[1] or cover < STREWN[2] and max(w, d) >= STREWN[3]


def flat_pieces(p):
    """a part's pieces (its triangles joined by shared corners) that lie flat on the ground, small, no higher than
    FALLEN[0] and no wider than FALLEN[1]: [(their points, their middle (x, z))]"""
    parent = {}
    def root(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    corner = [tuple(round(c, 3) for c in v[0]) for v in p['verts']]
    for t in p['tris']:
        r = root(corner[t[0]])
        for k in t[1:]: parent[root(corner[k])] = r
    pieces = {}
    for k in range(len(p['verts'])): pieces.setdefault(root(corner[k]), []).append(k)
    out = []
    for ks in pieces.values():
        xs, ys, zs = zip(*(p['verts'][k][0] for k in ks))
        if max(ys) <= FALLEN[0] and max(max(xs) - min(xs), max(zs) - min(zs)) <= FALLEN[1]:
            out.append((set(ks), ((min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2)))
    return out


def fallen(body):
    """{id(part): its points} of the flat pieces (flat_pieces()) lying further out than FALLEN[2] times the reach of
    the rest of the den's body from its middle: the Brigand Camp's barricade's fallen stakes, to 5.1 where its standing
    ones reach 2.9. Flat pieces within the den are the den (the Ritual Circle's flagstones)"""
    flat = {id(p): flat_pieces(p) for p in body if not p['terrain']}
    rest = [v[0] for p in body if not p['terrain'] for k, v in enumerate(p['verts'])
            if not any(k in ks for ks, _ in flat[id(p)])]
    if not rest: return {}
    cx = (min(v[0] for v in rest) + max(v[0] for v in rest)) / 2
    cz = (min(v[2] for v in rest) + max(v[2] for v in rest)) / 2
    reach = max(math.hypot(v[0] - cx, v[2] - cz) for v in rest)
    return {i: set().union(*(ks for ks, (x, z) in pieces if math.hypot(x - cx, z - cz) > FALLEN[2] * reach))
            for i, pieces in flat.items()}


def frame(parts, azimuth=35, elevation=40, sea=False):
    """the camera: {eye, right, up, fwd, centre (of what it frames, in the model's space), ox, oy (the picture's centre
    as camera() sees it), focal, body, surface (the two focal lengths it is the smaller of)}. The picture is centred on
    the den's body: its parts but light (an additive blend), billboards (they turn with the camera: the Shoal's coral
    fronds, which stand at its back), the ground, what is strewn round it (strewn(): bones,
    gravel, barrels, which run off the picture's edges, as on upstream's pictures; fallen(): the flat pieces lying
    beyond the rest, the Brigand Camp's fallen stakes) and its land (a TerrainMesh: the
    Graveyard's mound, the Dragon's Lair's carcass, the Fractured plate) beyond where it starts fading (LAND_FADE[0]),
    as it blends into the ground anyway; the outermost STRAY of its points on each side left out, a stray point or two.
    The body fits whole within BODY of the picture, and the outline of all the parts, less on each side the outermost
    TRIM of their surface (each point weighing its triangles' areas, so that the bones and gravel round a den, many
    points and little surface, count little), fills at most FILL of it: a den mostly of land, which fades out at the
    picture's edges (the Fractured ones, the Astral Rift, the Dragon's Lair, the Graveyard), is framed by its surface;
    one with a hard outline (the Brigand Camp's barricade, the Lithorine crystals, the Mistwalker tree, the Crusader
    Host's banners) by its body, so that nothing of it is cut off and ground shows round it (2026-12-24, the
    maintainer: "you have zoomed in too much on most Bronze and Silver pictures")"""
    framed = [p for p in parts if p['mode'] != 'ground' and p['additive'] <= 0.5 and not p['billboard']]
    core = [p for p in framed if not strewn(p)] or framed
    pts = [v[0] for p in framed for v in p['verts'] if not sea or v[0][1] > FRAME_FROM]
    lo, hi = [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]
    centre = [(a + b) / 2 for a, b in zip(lo, hi)]
    radius = max(math.dist(p, centre) for p in pts)
    az, el = math.radians(azimuth), math.radians(elevation)
    fwd = (-math.cos(el) * math.sin(az), -math.sin(el), -math.cos(el) * math.cos(az))
    right = norm((-fwd[2], 0, fwd[0]))
    up = (right[1] * fwd[2] - right[2] * fwd[1], right[2] * fwd[0] - right[0] * fwd[2], right[0] * fwd[1] - right[1] * fwd[0])
    eye = [c - f * radius * 4 for c, f in zip(centre, fwd)]
    cam = camera(eye, right, up, fwd)
    def outline(ps, weigh=False, land_to=LAND_FADE[0]):
        """the points of ps as the camera sees them, [(across, weight)], [(up, weight)]: a land mesh's out to land_to
        of its reach; each weighing its triangles' areas, or 1"""
        sx, sy = [], []
        for p in ps:
            weight = [0.0 if weigh else 1.0] * len(p['verts'])
            if weigh:
                for t in p['tris']:
                    A, B, C = (p['verts'][k][0] for k in t)
                    u, w = [B[i] - A[i] for i in range(3)], [C[i] - A[i] for i in range(3)]
                    area = math.hypot(u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
                    for k in t: weight[k] += area
            if p['terrain']: cx, cz, reach = land(p)
            down = set() if weigh else strewn_out.get(id(p), set())
            for k, (v, wt) in enumerate(zip(p['verts'], weight)):
                if not wt or sea and v[0][1] <= FRAME_FROM or k in down: continue
                if p['terrain'] and math.hypot(v[0][0] - cx, v[0][2] - cz) > reach * land_to: continue
                x, y, z = cam(v[0])
                sx.append((x / z, wt))
                sy.append((y / z, wt))
        return sx, sy
    def span(vals, trim):
        vals.sort()
        cut = sum(w for _, w in vals) * trim
        ends = []
        for side in (vals, vals[::-1]):
            acc = 0
            for x, w in side:
                acc += w
                if acc > cut: break
            ends.append(x)
        return ends
    strewn_out = fallen(core)
    (x0, x1), (y0, y1) = (span(v, STRAY) for v in outline(core))
    body = BODY / max(x1 - x0, y1 - y0)
    (a0, a1), (b0, b1) = (span(v, TRIM) for v in outline(framed, weigh=True, land_to=99))
    surface = FILL / max(a1 - a0, b1 - b0)
    return {'eye': eye, 'right': right, 'up': up, 'fwd': fwd, 'centre': centre, 'ox': (x0 + x1) / 2, 'oy': (y0 + y1) / 2,
            'focal': min(body, surface), 'body': body, 'surface': surface}


def land(p):
    """a land mesh's middle (x, z) and reach from it, by which it fades out towards its outline"""
    xs, zs = [v[0][0] for v in p['verts']], [v[0][2] for v in p['verts']]
    cx, cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
    return cx, cz, max(math.hypot(x - cx, z - cz) for x, z in zip(xs, zs))


def faced(p, right, up, fwd):
    """a billboard's vertices turned to face the camera: each corner's x across the picture, y up (the vertical where
    'upright': KeepAxisY), z towards the camera (the Shoal's fronds lean back, their tops away from it), round its
    anchor; its normals turned with them"""
    if p['billboard'] == 'upright':
        up, back = (0.0, 1.0, 0.0), norm((-fwd[0], 0.0, -fwd[2]))
    else: back = tuple(-c for c in fwd)
    turn = lambda v: tuple(v[0] * right[i] + v[1] * up[i] + v[2] * back[i] for i in range(3))
    return [(tuple(a + b for a, b in zip(anchor, turn(v[0]))), turn(v[1]), v[2], v[3])
            for v, anchor in zip(p['verts'], p['anchors'])]


def camera(eye, right, up, fwd):
    """a point as the camera sees it: (across, up, along its axis)"""
    def cam(p):
        d = (p[0] - eye[0], p[1] - eye[1], p[2] - eye[2])
        return (d[0] * right[0] + d[1] * right[1] + d[2] * right[2], d[0] * up[0] + d[1] * up[1] + d[2] * up[2],
                d[0] * fwd[0] + d[1] * fwd[1] + d[2] * fwd[2])
    return cam


def render(parts, azimuth=35, elevation=40, size=310, sea=False, scale=2):
    """RGBA bytes, size x size: the ground first, blended in turn, then the solid and cut-out parts, then the
    blended ones over them"""
    f = frame(parts, azimuth, elevation, sea)
    eye, right, up, fwd, centre, ox, oy, focal = (f[k] for k in ('eye', 'right', 'up', 'fwd', 'centre', 'ox', 'oy', 'focal'))
    cam = camera(eye, right, up, fwd)
    W = H = size * scale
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
    order = {'ground': 0, 'solid': 1, 'cutout': 1, 'blend': 2}
    for part in sorted(parts, key=lambda p: order[p['mode']]):
        verts, tex, mode, (tr, tg, tb), strength = part['verts'], part['tex'], part['mode'], part['tint'], part['strength']
        if part['billboard']: verts = faced(part, right, up, fwd)
        glow, emissive, unlit, cover = part['glow'], part['emissive'], part['unlit'], 1 - part['additive']
        tr, tg, tb = tr * part['gain'], tg * part['gain'], tb * part['gain']
        (a0, a1), valpha = part['range'], part['vertex_alpha']
        if part['terrain']:     # land fades out towards its outline, from LAND_FADE of its reach
            cx, cz, reach = land(part)
            fade_from, fade_to = reach * LAND_FADE[0], reach * LAND_FADE[1]
        P = [project(cam(v[0])) for v in verts]
        for a, b, c in part['tris']:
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
                    if mode != 'ground' and z >= zbuf[k]: continue
                    q0, q1, q2 = q0 * z, q1 * z, q2 * z
                    u = q0 * va[2][0] + q1 * vb[2][0] + q2 * vc[2][0]
                    v = q0 * va[2][1] + q1 * vb[2][1] + q2 * vc[2][1]
                    r, g, bl, al = tex.sample(u, v) if tex else (200, 200, 200, 255)
                    if mode == 'cutout' and al < CUTOUT: continue
                    n = norm((q0 * va[1][0] + q1 * vb[1][0] + q2 * vc[1][0], q0 * va[1][1] + q1 * vb[1][1] + q2 * vc[1][1],
                              q0 * va[1][2] + q1 * vb[1][2] + q2 * vc[1][2]))
                    lam = n[0] * light[0] + n[1] * light[1] + n[2] * light[2]
                    shade = 1.0 if unlit else AMBIENT + DIFFUSE * (lam if lam >= 0 else -lam * 0.25)   # a leaf's back lit a little
                    if glow: shade += emissive * glow.sample(u, v)[3] / 255
                    col = [r * tr * shade, g * tg * shade, bl * tb * shade]
                    wy = q0 * va[0][1] + q1 * vb[0][1] + q2 * vc[0][1]
                    if sea and wy < 0:
                        f = min(1.0, -wy / DEPTH) ** 0.8 * 0.93
                        col = [col[i] * (1 - f) + WATER[i] * f for i in range(3)]
                    if mode in ('ground', 'blend'):
                        f = al / 255
                        if valpha: f *= q0 * va[3] + q1 * vb[3] + q2 * vc[3]
                        if (a0, a1) != (0, 1): f = min(1.0, max(0.0, (f - a0) / ((a1 - a0) or 1)))
                        f *= strength
                        o, keep = img[k], 1 - f * cover          # light adds to what lies behind, a surface covers it
                        img[k] = [o[0] * keep + col[0] * f, o[1] * keep + col[1] * f, o[2] * keep + col[2] * f]
                        continue
                    zbuf[k] = z
                    if part['terrain']:
                        r = math.hypot(q0 * va[0][0] + q1 * vb[0][0] + q2 * vc[0][0] - cx,
                                       q0 * va[0][2] + q1 * vb[0][2] + q2 * vc[0][2] - cz)
                        f = 1 - min(1.0, max(0.0, (r - fade_from) / (fade_to - fade_from)))
                        o = img[k]
                        col = [o[0] * (1 - f) + col[0] * f, o[1] * (1 - f) + col[1] * f, o[2] * (1 - f) + col[2] * f]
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
    ap.add_argument('refs', nargs='*', help='Model links ("[LIB]MODEL\\\\n") and meshes ("[LIB]MESH\\\\n")')
    ap.add_argument('--component', help='an architecture component by name: its meshes and ground decals')
    ap.add_argument('--structure', help="a structure (TStructureR) by its editor name: its model, decals and components")
    ap.add_argument('-o', '--out', help='OUT.png; without it, what would be drawn')
    ap.add_argument('--azimuth', type=float, default=35)
    ap.add_argument('--elevation', type=float, default=40)
    ap.add_argument('--size', type=int, default=310)
    ap.add_argument('--sea', action='store_true', help='the structure stands in the sea, its surface at y = 0')
    args = ap.parse_args()
    if not args.refs and not args.component and not args.structure: ap.error('give a model, a mesh, --component or --structure')
    libs = Libraries(aow4diff.load_config()['game'])
    parts = []
    if args.component or args.structure:
        game = game_with_mod()
        for cls, name in (('TGCMComponentResource', args.component), ('TStructureR', args.structure)):
            if not name: continue
            rid = next((r for r in game.of_class(cls) if game.name(r) == name), None) or sys.exit('no %s %r' % (cls, name))
            if cls == 'TStructureR': parts += structure(game, libs, rid, args.sea)
            else:
                refs, decals = component(game, libs, rid)
                parts += decals + parts_of(libs, refs, args.sea)
    parts += parts_of(libs, args.refs, args.sea)
    if not args.out:
        for p in parts:
            ys = [v[0][1] + (p['anchors'][k][1] if p['anchors'] else 0) for k, v in enumerate(p['verts'])]
            print('%s  %d triangles, y %.2f..%.2f  %s  %s, tint %s%s%s%s%s%s  %s' % (p['name'], len(p['tris']), min(ys), max(ys),
                  p['material'], p['mode'], '/'.join('%.2f' % t for t in p['tint']),
                  ', strength %.2f' % p['strength'] if p['strength'] != 1 else '',
                  ', emissive %g' % p['emissive'] if p['glow'] else '',
                  ', light %.2f' % p['additive'] if p['additive'] else '',
                  ', unlit' if p['unlit'] else ', land' if p['terrain'] else '',
                  ', billboard (%s)' % p['billboard'] if p['billboard'] else '', p['file'] or 'no texture'))
        return
    rgba = render(parts, args.azimuth, args.elevation, args.size, args.sea)
    clbicons.write_png(args.out, args.size, args.size, rgba)
    print('-> %s (%dx%d)' % (args.out, args.size, args.size))


if __name__ == '__main__':
    main()
