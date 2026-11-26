#!/usr/bin/env python3
"""glb2lmesh.py - convert a rigged humanoid .glb (VRM-style J_Bip_* skeleton) into a LingModeler .lmesh scene.

  python tools/glb2lmesh.py model.glb out.lmesh [--split bones|material|none] [--drop-alpha 0.35]

* every triangle is coloured from its material's base-colour texture (sampled at the triangle's UV centre), so hair,
  skin, clothes, seams and face details keep their real colours as per-face colours (fcol);
* triangles are split into body-part objects (Head, Neck, Torso, UpperArm.L, LowerArm.L, Hand.L, UpperLeg.L, LowerLeg.L,
  Foot.L ... and Hair, Face, Accessory) by the nearest bone segment of the rest-pose skeleton; materials named HAIR / FACE /
  EYE go to their own objects. Nearly transparent texels (eye lines, brows, alpha-masked hair edges) are dropped.
Needs numpy and Pillow. Output is LingModeler's native text .lmesh (open it with File > Open).
"""
import argparse, io, json, math, struct
import numpy as np
from PIL import Image


def load_glb(path):
    b = open(path, 'rb').read()
    jl = struct.unpack_from('<I', b, 12)[0]
    gltf = json.loads(b[20:20 + jl])
    o = 20 + jl
    binc = b''
    while o < len(b):
        cl, ct = struct.unpack_from('<II', b, o)
        if ct == 0x004E4942:
            binc = b[o + 8:o + 8 + cl]
        o += 8 + cl
    return gltf, binc


COMP = {5120: 'i1', 5121: 'u1', 5122: 'i2', 5123: 'u2', 5125: 'u4', 5126: 'f4'}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def accessor(g, binc, idx):
    a = g['accessors'][idx]
    bv = g['bufferViews'][a['bufferView']]
    n = NCOMP[a['type']]
    dt = np.dtype('<' + COMP[a['componentType']])
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride', 0)
    if stride and stride != dt.itemsize * n:
        raw = np.frombuffer(binc, dtype=np.uint8, count=a['count'] * stride, offset=bv.get('byteOffset', 0) + a.get('byteOffset', 0))
        raw = raw.reshape(a['count'], stride)[:, :dt.itemsize * n].copy()
        arr = raw.view(dt).reshape(a['count'], n)
    else:
        arr = np.frombuffer(binc, dtype=dt, count=a['count'] * n, offset=off).reshape(a['count'], n)
    return arr.astype(np.float64) if dt.kind == 'f' else arr.astype(np.int64)


def trs(n):
    if 'matrix' in n:
        return np.array(n['matrix'], dtype=np.float64).reshape(4, 4).T
    t = n.get('translation', [0, 0, 0]); r = n.get('rotation', [0, 0, 0, 1]); s = n.get('scale', [1, 1, 1])
    x, y, z, w = r
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M = np.eye(4)
    M[:3, :3] = R * np.array(s)[None, :]
    M[:3, 3] = t
    return M


def world_matrices(g):
    N = g['nodes']
    parent = {}
    for i, n in enumerate(N):
        for c in n.get('children', []):
            parent[c] = i
    cache = {}

    def w(i):
        if i in cache:
            return cache[i]
        m = trs(N[i])
        if i in parent:
            m = w(parent[i]) @ m
        cache[i] = m
        return m
    return [w(i) for i in range(len(N))], parent


class Tex:
    def __init__(self, g, binc):
        self.g, self.binc, self.cache = g, binc, {}

    def image(self, tex_index, blur=0.0):
        """RGBA float image; blur > 0 low-passes it (so a woven fabric averages to its colour instead of sampling one thread)."""
        key = (tex_index, blur)
        if key in self.cache:
            return self.cache[key]
        src = self.g['textures'][tex_index]['source']
        im = self.g['images'][src]
        bv = self.g['bufferViews'][im['bufferView']]
        data = self.binc[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']]
        pil = Image.open(io.BytesIO(data)).convert('RGBA')
        if blur > 0:
            from PIL import ImageFilter
            pil = pil.filter(ImageFilter.GaussianBlur(blur))
        arr = np.asarray(pil, dtype=np.float64) / 255.0
        self.cache[key] = arr
        return arr


def subdivide(P, UV, n):
    """split every triangle into n*n smaller ones (same winding): positions (T,3,3) and uvs (T,3,2) -> (T*n*n,3,3), (T*n*n,3,2)"""
    cells = []
    for i in range(n):
        for j in range(n - i):
            cells.append(((i, j), (i + 1, j), (i, j + 1)))
            if i + j < n - 1:
                cells.append(((i + 1, j), (i + 1, j + 1), (i, j + 1)))
    W = np.array([[[1 - a / n - b / n, a / n, b / n] for (a, b) in cell] for cell in cells])  # (cells, corner, weight)
    Ps = np.einsum('mcw,twd->tmcd', W, P).reshape(-1, 3, 3)
    Us = np.einsum('mcw,twd->tmcd', W, UV).reshape(-1, 3, 2)
    return Ps, Us


# material name (substring, upper case) -> object name; first match wins. Skin of the body is left to the bone split.
DEFAULT_MAP = [('HAIR', 'Hair'), ('BROW', 'Brows'), ('EYELINE', 'Brows'), ('MOUTH', 'Mouth'), ('EYE', 'Eyes'),
               ('FACE', 'Face'), ('SHOES', 'Shoes'), ('PETAL', 'Accessory')]


def sample(arr, uv):
    h, w = arr.shape[:2]
    x = (np.mod(uv[:, 0], 1.0) * (w - 1)).round().astype(int)
    y = (np.mod(uv[:, 1], 1.0) * (h - 1)).round().astype(int)
    return arr[y, x]


def seg_dist(P, a, b):
    ab = b - a
    t = np.clip(((P - a) @ ab) / max(float(ab @ ab), 1e-12), 0.0, 1.0)
    return np.linalg.norm(P - (a + t[:, None] * ab[None, :]), axis=1)


def build_segments(g, W):
    N = g['nodes']
    pos = {}
    for i, n in enumerate(N):
        nm = n.get('name', '')
        if nm.startswith('J_Bip_') or nm == 'Root':
            pos[nm] = W[i][:3, 3]

    def p(name):
        return pos.get(name)
    segs = []  # (part name, a, b)

    def add(part, a, b):
        if a is not None and b is not None:
            segs.append((part, np.array(a), np.array(b)))
    neck, head = p('J_Bip_C_Neck'), p('J_Bip_C_Head')
    if head is not None and neck is not None:
        add('Head', head, head + (head - neck) * 2.6)
        add('Neck', neck, head)
    chain = ['J_Bip_C_Hips', 'J_Bip_C_Spine', 'J_Bip_C_Chest', 'J_Bip_C_UpperChest', 'J_Bip_C_Neck']
    for a, b in zip(chain, chain[1:]):
        add('Torso', p(a), p(b))
    for s in 'LR':
        pre = 'J_Bip_%s_' % s
        add('UpperArm.' + s, p(pre + 'Shoulder'), p(pre + 'UpperArm'))
        add('UpperArm.' + s, p(pre + 'UpperArm'), p(pre + 'LowerArm'))
        add('LowerArm.' + s, p(pre + 'LowerArm'), p(pre + 'Hand'))
        hand, mid = p(pre + 'Hand'), p(pre + 'Middle3') if p(pre + 'Middle3') is not None else p(pre + 'Middle1')
        if hand is not None and mid is not None:
            add('Hand.' + s, hand, mid + (mid - hand) * 0.25)
        add('UpperLeg.' + s, p(pre + 'UpperLeg'), p(pre + 'LowerLeg'))
        add('LowerLeg.' + s, p(pre + 'LowerLeg'), p(pre + 'Foot'))
        foot, toe = p(pre + 'Foot'), p(pre + 'ToeBase')
        if foot is not None and toe is not None:
            add('Foot.' + s, foot, toe + (toe - foot) * 0.6)
        # hips -> hip joint keeps the pelvis with the torso
        add('Torso', p('J_Bip_C_Hips'), p(pre + 'UpperLeg'))
    return segs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('glb'); ap.add_argument('out')
    ap.add_argument('--split', default='bones', choices=['bones', 'material', 'none'])
    ap.add_argument('--drop-alpha', type=float, default=0.35)
    ap.add_argument('--map', default='', help='MATERIAL=Object,... substring of the material name -> object name (before the built-in hair/face/eyes rules)')
    ap.add_argument('--fine', default='', help='MATERIAL=n:blur,... split each triangle of the material into n*n and sample a texture blurred by `blur` px (so a print or weave shows as many small coloured faces)')
    ap.add_argument('--uv', default='', help='comma list of object names that also get their texture coordinates saved')
    args = ap.parse_args()

    def parse_rules(txt):
        out = []
        for item in [t for t in txt.split(',') if t.strip()]:
            k, v = item.split('=', 1)
            out.append((k.strip().upper(), v.strip()))
        return out
    user_map = parse_rules(args.map) + DEFAULT_MAP
    fine_rules = parse_rules(args.fine)

    def lookup(rules, name, default=None):
        up = str(name).upper()
        for k, v in rules:
            if k.upper() in up:
                return v
        return default
    g, binc = load_glb(args.glb)
    W, parent = world_matrices(g)
    tex = Tex(g, binc)
    segs = build_segments(g, W)
    names = sorted({s[0] for s in segs})

    # collect triangles: positions (T,3,3), uv (T,3,2), colour (T,3), alpha, material name
    tris, tuvs, cols, mats, accessory, groups = [], [], [], [], [], []
    for ni, n in enumerate(g['nodes']):
        if 'mesh' not in n:
            continue
        M = np.eye(4) if n.get('skin') is not None else W[ni]
        # nodes hanging off the armature (not under it) such as the rose / flower are accessories
        is_acc = n.get('name', '') in ('Cube', 'Red Rose') or n.get('name', '').startswith('flower')
        for prim in g['meshes'][n['mesh']]['primitives']:
            P = accessor(g, binc, prim['attributes']['POSITION'])
            P = (np.c_[P, np.ones(len(P))] @ M.T)[:, :3]
            UV = accessor(g, binc, prim['attributes']['TEXCOORD_0']) if 'TEXCOORD_0' in prim['attributes'] else np.zeros((len(P), 2))
            idx = accessor(g, binc, prim['indices']).reshape(-1) if 'indices' in prim else np.arange(len(P))
            idx = idx[:len(idx) // 3 * 3].reshape(-1, 3)
            mat = g['materials'][prim['material']] if 'material' in prim else {}
            pbr = mat.get('pbrMetallicRoughness', {})
            factor = np.array(pbr.get('baseColorFactor', [1, 1, 1, 1]))
            tri_uv = UV[idx]
            tri_p = P[idx]
            mname = mat.get('name', 'mat')
            blur = 0.0
            fr = lookup(fine_rules, mname)
            if fr is not None and 'baseColorTexture' in pbr:
                nsub, _, bl = fr.partition(':')
                nsub = int(nsub)
                blur = float(bl) if bl else 0.0
                if nsub > 1:
                    tri_p, tri_uv = subdivide(tri_p, tri_uv, nsub)
            c_uv = tri_uv.mean(axis=1)
            if 'baseColorTexture' in pbr:
                s = sample(tex.image(pbr['baseColorTexture']['index'], blur), c_uv) * factor[None, :]
            elif 'COLOR_0' in prim['attributes']:
                cv = accessor(g, binc, prim['attributes']['COLOR_0'])
                s = np.c_[cv[idx].mean(axis=1)[:, :3], np.ones(len(idx))] * factor[None, :]
                if s.max() <= 0:
                    s = np.tile(factor, (len(idx), 1))
            else:
                s = np.tile(factor, (len(idx), 1))
            keep = s[:, 3] >= args.drop_alpha
            if mat.get('alphaMode', 'OPAQUE') == 'OPAQUE':
                keep[:] = True
            tris.append(tri_p[keep]); cols.append(s[keep][:, :3]); tuvs.append(tri_uv[keep])
            nk = int(keep.sum())
            mats += [mname] * nk
            accessory += [is_acc] * nk
            # object this material goes to ('' = a skin material: split by the nearest bone)
            groups += [lookup(user_map, mname, '')] * nk
    T = np.concatenate(tris); C = np.concatenate(cols); TUV = np.concatenate(tuvs)
    mats = np.array(mats); accessory = np.array(accessory)
    print('triangles', len(T))

    # normalise: feet on y=0 (glTF is already y-up)
    shift = np.array([0.0, T[:, :, 1].min(), 0.0])
    T = T - shift
    segs = [(nm, a - shift, b - shift) for (nm, a, b) in segs]

    # part assignment
    cen = T.mean(axis=1)
    part = np.full(len(T), '', dtype=object)
    if args.split == 'bones':
        d = np.stack([seg_dist(cen, a, b) for (_, a, b) in segs], axis=1)
        # segments were built in world space before the foot shift: shift them the same way
        raise_shift = 0.0
        best = d.argmin(axis=1)
        part = np.array([segs[i][0] for i in best], dtype=object)
    else:
        part[:] = 'Body'
    for i in range(len(part)):
        if accessory[i]:
            part[i] = 'Accessory'
        elif groups[i]:
            part[i] = groups[i]
    if args.split == 'material':
        for i, m in enumerate(mats):
            part[i] = str(m).split('(')[0].strip()

    def pack(rgb):
        r, gg, b = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(int)
        return int(r) * 65536 + int(gg) * 256 + int(b)

    def fmt(v):
        return ('%.5f' % v).rstrip('0').rstrip('.') if abs(v) > 1e-9 else '0'

    objs = []
    for name in sorted(set(part.tolist())):
        sel = np.where(part == name)[0]
        tt = T[sel]
        flat = tt.reshape(-1, 3)
        key = np.round(flat * 1e5).astype(np.int64)
        uniq, inv = np.unique(key, axis=0, return_inverse=True)
        first = np.zeros(len(uniq), dtype=int)
        first[inv[::-1]] = np.arange(len(inv))[::-1]
        verts = flat[first]
        fi = inv.reshape(-1)
        cc = np.array([pack(c) for c in C[sel]])
        uvc = TUV[sel].reshape(-1, 2).copy()
        uvc[:, 1] = 1.0 - uvc[:, 1]  # LingModeler's v grows upward
        objs.append((name, verts, fi, cc, uvc))
        print('%-14s %6d tris %6d verts' % (name, len(sel), len(verts)))

    out = ['# LingModeler scene (.lmesh) converted from %s by tools/glb2lmesh.py' % args.glb.split('/')[-1].split('\\')[-1],
           'fn lm_format() { return "lmesh" }', 'fn lm_version() { return 1 }', 'fn lm_app() { return "glb2lmesh" }',
           'fn lm_object_count() { return %d }' % len(objs), 'fn lm_cursor() { return lm_nums("0,0,0") }',
           'fn lm_timeline() { return lm_nums("0,24,24") }']
    uv_names = [t.strip() for t in args.uv.split(',') if t.strip()]
    for j, (name, verts, fi, cc, uvc) in enumerate(objs):
        pre = 'lm_o%d_' % j
        nt = len(cc)
        L = lambda key, txt: out.append('fn %s%s() { return %s }' % (pre, key, txt))
        L('name', '"%s"' % name)
        for k in ('px', 'py', 'pz', 'rx', 'ry', 'rz'):
            L(k, '0')
        for k in ('sx', 'sy', 'sz'):
            L(k, '1')
        L('col', str(int(pack(np.array([0.8, 0.8, 0.8])))))
        L('vis', '1'); L('tex', '-1'); L('smooth', '0')
        # bare-skin body parts paint first, so the face, eyes and clothes always draw over the skin under them
        if name in names and args.split == 'bones':
            L('layer', '-1')
        nums = lambda arr: 'lm_nums("%s")' % ','.join(arr)
        L('vx', nums(fmt(v) for v in verts[:, 0])); L('vy', nums(fmt(v) for v in verts[:, 1])); L('vz', nums(fmt(v) for v in verts[:, 2]))
        L('fi', nums(str(int(i)) for i in fi))
        L('fs', nums(str(i * 3) for i in range(nt)))
        L('fc', nums('3' for _ in range(nt)))
        L('fcol', nums(str(int(c)) for c in cc))
        if name in uv_names:
            L('uv', nums(fmt(v) for v in uvc.reshape(-1)))
    open(args.out, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print('wrote', args.out)


if __name__ == '__main__':
    main()
