"""BC7 texture blocks to RGBA, standard library only: the game's text icon atlases (TML_Icons.clb) are BC7.

    rgba = bc7.decode(data, width, height, x, y, w, h)    the w x h pixels at x, y, 4 bytes each
    rgba = bc7.decode_bc1(data, width, height)            a whole BC1 (DXT1, format 131) texture: the event pictures
    pixels = bc7.block_bc3(data16)                        one BC3 (DXT5, format 151) block: models' textures

Only the 4x4 blocks under the asked area are decoded, so a small icon out of a large atlas is quick. A block is 16
bytes, least significant bit first; the lowest set bit of its first byte is its mode (0-7). The mode decides how
many subsets the block's pixels fall into (partition tables below), how its endpoints are stored and how many bits
an index has. Values are as stored (format 191 is BC7 sRGB: the bytes are the sRGB colours, as a PNG wants them).
"""

# per mode: subsets, partition bits, rotation bits, index selection bit, colour bits, alpha bits,
# a p-bit per endpoint, a p-bit per subset, index bits, second index bits
MODES = [(3, 4, 0, 0, 4, 0, 1, 0, 3, 0), (2, 6, 0, 0, 6, 0, 0, 1, 3, 0), (3, 6, 0, 0, 5, 0, 0, 0, 2, 0),
         (2, 6, 0, 0, 7, 0, 1, 0, 2, 0), (1, 0, 2, 1, 5, 6, 0, 0, 2, 3), (1, 0, 2, 0, 7, 8, 0, 0, 2, 2),
         (1, 0, 0, 0, 7, 7, 1, 0, 4, 0), (2, 6, 0, 0, 5, 5, 1, 0, 2, 0)]
WEIGHTS = {2: [0, 21, 43, 64], 3: [0, 9, 18, 27, 37, 46, 55, 64],
           4: [0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64]}

# which subset each of a block's 16 pixels is in, for the 64 two- and three-subset partitions
P2 = [[int(c) for c in r] for r in """
0011001100110011 0001000100010001 0111011101110111 0001001100110111 0000000100010011 0011011101111111 0001001101111111 0000000100110111
0000000000010011 0011011111111111 0000000101111111 0000000000010111 0001011111111111 0000000011111111 0000111111111111 0000000000001111
0000100011101111 0111000100000000 0000000010001110 0111001100010000 0011000100000000 0000100011001110 0000000010001100 0111001100110001
0011000100010000 0000100010001100 0110011001100110 0011011001101100 0001011111101000 0000111111110000 0111000110001110 0011100110011100
0101010101010101 0000111100001111 0101101001011010 0011001111001100 0011110000111100 0101010110101010 0110100101101001 0101101010100101
0111001111001110 0001001111001000 0011001001001100 0011101111011100 0110100110010110 0011110011000011 0110011010011001 0000011001100000
0100111001000000 0010011100100000 0000001001110010 0000010011100100 0110110010010011 0011011011001001 0110001110011100 0011100111000110
0110110011001001 0110001100111001 0111111010000001 0001100011100111 0000111100110011 0011001111110000 0010001011101110 0100010001110111
""".split()]
P3 = [[int(c) for c in r] for r in """
0011001102212222 0001001122112221 0000200122112211 0222002200110111 0000000011221122 0011001100220022 0022002211111111 0011001122112211
0000000011112222 0000111111112222 0000111122222222 0012001200120012 0112011201120112 0122012201220122 0011011211221222 0011200122002220
0001001101121122 0111001120012200 0000112211221122 0022002200221111 0111011102220222 0001000122212221 0000001101220122 0000110022102210
0122012200110000 0012001211222222 0110122112210110 0000011012211221 0022110211020022 0110011020022222 0011012201220011 0000200022112221
0000000211221222 0222002200120011 0011001200220222 0120012001200120 0000111122220000 0120120120120120 0120201212010120 0011220011220011
0011112222000011 0101010122222222 0000000021212121 0022112200221122 0022001100220011 0220122102201221 0101222222220101 0000212121212121
0101010101012222 0222011102220111 0002111200021112 0000211221122112 0222011101110222 0002111211120002 0110011001102222 0000000021122112
0110011022222222 0022001100110022 0022112211220022 0000000000002112 0002000100020001 0222122202221222 0101222222222222 0111201122012220
""".split()]
# the pixel whose index has one bit less ("anchor") for the second subset, and the third
A2 = [15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 2, 8, 2, 2, 8, 8, 15, 2, 8, 2, 2, 8, 8, 2, 2,
      15, 15, 6, 8, 2, 8, 15, 15, 2, 8, 2, 2, 2, 15, 15, 6, 6, 2, 6, 8, 15, 15, 2, 2, 15, 15, 15, 15, 15, 2, 2, 15]
A3A = [3, 3, 15, 15, 8, 3, 15, 15, 8, 8, 6, 6, 6, 5, 3, 3, 3, 3, 8, 15, 3, 3, 6, 10, 5, 8, 8, 6, 8, 5, 15, 15,
       8, 15, 3, 5, 6, 10, 8, 15, 15, 3, 15, 5, 15, 15, 15, 15, 3, 15, 5, 5, 5, 8, 5, 10, 5, 10, 8, 13, 15, 12, 3, 3]
A3B = [15, 8, 8, 3, 15, 15, 3, 8, 15, 15, 15, 15, 15, 15, 15, 8, 15, 8, 15, 3, 15, 8, 15, 8, 3, 15, 6, 10, 15, 15, 10, 8,
       15, 3, 15, 10, 10, 8, 9, 10, 6, 15, 8, 15, 3, 6, 6, 8, 15, 3, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 3, 15, 15, 8]


def block(b):
    """one 16-byte block: 16 pixels of (r, g, b, a), row by row"""
    v = int.from_bytes(b, 'little')
    mode = next((m for m in range(8) if v >> m & 1), None)
    if mode is None: return [(0, 0, 0, 0)] * 16
    ns, pb, rb, isb, cb, ab, epb, spb, ib, ib2 = MODES[mode]
    pos = mode + 1
    def read(n):
        nonlocal pos
        x = v >> pos & ((1 << n) - 1)
        pos += n
        return x
    part, rot, sel = read(pb), read(rb), read(isb)
    ne = 2 * ns
    ends = [[0, 0, 0, 255] for _ in range(ne)]
    for c in range(3):
        for e in range(ne): ends[e][c] = read(cb)
    if ab:
        for e in range(ne): ends[e][3] = read(ab)
    if epb: pbits = [read(1) for _ in range(ne)]
    elif spb:                                    # one p-bit a subset, for both its endpoints
        shared = [read(1) for _ in range(ns)]
        pbits = [shared[e // 2] for e in range(ne)]
    else: pbits = None
    for e in range(ne):
        for c in range(4 if ab else 3):
            n = cb if c < 3 else ab
            x = ends[e][c]
            if pbits: x, n = x << 1 | pbits[e], n + 1
            ends[e][c] = (x << (8 - n)) | (x >> (2 * n - 8))
    subsets = P2[part] if ns == 2 else P3[part] if ns == 3 else [0] * 16
    anchors = {0} | ({A2[part]} if ns == 2 else {A3A[part], A3B[part]} if ns == 3 else set())
    first = [read(ib - (i in anchors)) for i in range(16)]
    second = [read(ib2 - (i == 0)) for i in range(16)] if ib2 else None
    if second is not None and sel: first, second, cbits, abits = second, first, ib2, ib
    else: cbits, abits = ib, ib2 or ib
    cw, aw = WEIGHTS[cbits], WEIGHTS[abits]
    out = []
    for i in range(16):
        s = subsets[i]
        e0, e1 = ends[2 * s], ends[2 * s + 1]
        wc = cw[first[i]]
        wa = aw[second[i]] if second is not None else wc
        px = [((64 - wc) * e0[c] + wc * e1[c] + 32) >> 6 for c in range(3)]
        px.append(((64 - wa) * e0[3] + wa * e1[3] + 32) >> 6)
        if rot: px[rot - 1], px[3] = px[3], px[rot - 1]
        out.append(tuple(px))
    return out


BC1 = 131    # the texture format number of BC1 (DXT1)


def decode_bc1(data, width, height):
    """RGBA bytes of a BC1 (DXT1) texture: 8 bytes a 4x4 block, two RGB565 colours and 2 bits a pixel. The first colour
    greater than the second: two more at 1/3 and 2/3 between; else one halfway and transparent black"""
    out = bytearray(width * height * 4)
    bw = (width + 3) // 4
    rgb = lambda c: ((c >> 11 & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)
    for k in range(0, min(len(data), bw * ((height + 3) // 4) * 8), 8):
        c0, c1 = data[k] | data[k + 1] << 8, data[k + 2] | data[k + 3] << 8
        a, b = rgb(c0), rgb(c1)
        if c0 > c1:
            pal = [a + (255,), b + (255,), tuple((2 * x + y) // 3 for x, y in zip(a, b)) + (255,),
                   tuple((x + 2 * y) // 3 for x, y in zip(a, b)) + (255,)]
        else:
            pal = [a + (255,), b + (255,), tuple((x + y) // 2 for x, y in zip(a, b)) + (255,), (0, 0, 0, 0)]
        bits = data[k + 4] | data[k + 5] << 8 | data[k + 6] << 16 | data[k + 7] << 24
        bx, by = (k // 8) % bw * 4, (k // 8) // bw * 4
        for i in range(16):
            ix, iy = bx + (i & 3), by + (i >> 2)
            if ix < width and iy < height:
                o = (iy * width + ix) * 4
                out[o:o + 4] = bytes(pal[bits >> 2 * i & 3])
    return bytes(out)


BC3 = 151    # the texture format number of BC3 (DXT5): a model's textures (the files' names say DXT5)


def block_bc3(b):
    """the 16 pixels (r, g, b, a), row by row, of a BC3 block: 8 bytes of alpha (two 8-bit endpoints, 3 bits a
    pixel: the first greater, six more between; else four between, then 0 and 255), then a BC1 colour block, always
    its four-colour form"""
    a0, a1 = b[0], b[1]
    if a0 > a1: al = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    else: al = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
    abits = int.from_bytes(b[2:8], 'little')
    rgb = lambda c: ((c >> 11 & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)
    x, y = rgb(b[8] | b[9] << 8), rgb(b[10] | b[11] << 8)
    pal = [x, y, tuple((2 * p + q) // 3 for p, q in zip(x, y)), tuple((p + 2 * q) // 3 for p, q in zip(x, y))]
    cbits = int.from_bytes(b[12:16], 'little')
    return [pal[cbits >> 2 * i & 3] + (al[abits >> 3 * i & 7],) for i in range(16)]


def decode(data, width, height, x=0, y=0, w=None, h=None):
    """RGBA bytes of the w x h area at x, y of a BC7 texture width x height (data: its blocks, row by row)"""
    w = width - x if w is None else w
    h = height - y if h is None else h
    bw = (width + 3) // 4
    out = bytearray(w * h * 4)
    for by in range(y // 4, (y + h + 3) // 4):
        for bx in range(x // 4, (x + w + 3) // 4):
            k = (by * bw + bx) * 16
            px = block(data[k:k + 16])
            for i, p in enumerate(px):
                ix, iy = bx * 4 + (i & 3) - x, by * 4 + (i >> 2) - y
                if 0 <= ix < w and 0 <= iy < h:
                    o = (iy * w + ix) * 4
                    out[o:o + 4] = bytes(p)
    return bytes(out)
