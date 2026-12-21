"""Letter shapes for the WORDROW box on /articles/ (articles/cypher.js).

Shapes the word and a pool of scramble characters in the house Cal Sans at opsz 14, GEOM 0, wght 400 with
its A11Y set (ss18), removes overlaps, flattens the curves and cuts each face into triangles, then writes
the result between the glyph markers in cypher.js.

    python cypher_glyphs.py ../shared/fonts/CalSansVF.woff2 cypher.js
Needs: fonttools brotli uharfbuzz skia-pathops mapbox-earcut numpy
"""
import json, re, sys
from pathlib import Path
import numpy as np
import uharfbuzz as hb
import pathops
import mapbox_earcut as earcut
from fontTools.ttLib import TTFont
from fontTools.pens.basePen import decomposeQuadraticSegment

WORD = 'cypher'
POOL = 'J9b0g{$?' + 'ēẩỏẓŨưǖĝçñŘ' + '§‡∂ℓ¿₽∴Þß'
AXES = {'opsz': 14, 'GEOM': 0, 'wght': 400}
FEATURES = {'ss18': True}
TOL = 4            # flattening tolerance, font units (of 2000 to the em)

def flat_bytes(path):
    f = TTFont(path); f.flavor = None
    from io import BytesIO
    b = BytesIO(); f.save(b); return b.getvalue()

def quad(p0, p1, p2, out):
    n = max(1, int(np.ceil(np.sqrt(np.linalg.norm(np.add(p0, p2) - np.multiply(p1, 2)) / (4 * TOL)))))
    for i in range(1, n + 1):
        t = i / n; out.append(tuple((1 - t) ** 2 * np.array(p0) + 2 * t * (1 - t) * np.array(p1) + t * t * np.array(p2)))

def cubic(p0, p1, p2, p3, out):
    a = np.linalg.norm(np.array(p0) - 2 * np.array(p1) + np.array(p2)); b = np.linalg.norm(np.array(p1) - 2 * np.array(p2) + np.array(p3))
    n = max(1, int(np.ceil(np.sqrt(3 * max(a, b) / (4 * TOL)))))
    for i in range(1, n + 1):
        t = i / n; u = 1 - t
        out.append(tuple(u ** 3 * np.array(p0) + 3 * u * u * t * np.array(p1) + 3 * u * t * t * np.array(p2) + t ** 3 * np.array(p3)))

def area(c): x = np.array(c); return .5 * float(np.sum(x[:, 0] * np.roll(x[:, 1], -1) - np.roll(x[:, 0], -1) * x[:, 1]))
def inside(pt, c):
    x, y = pt; n = len(c); hit = False
    for i in range(n):
        (x0, y0), (x1, y1) = c[i], c[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0): hit = not hit
    return hit

def glyph(font, gid):
    path = pathops.Path(); font.draw_glyph_with_pen(gid, path.getPen()); path.simplify(fix_winding=True)
    contours = []
    for c in path.contours:
        pts = []
        for verb, seg in c.segments:
            if verb == 'moveTo': pts.append(seg[0])
            elif verb == 'lineTo': pts.append(seg[0])
            elif verb == 'qCurveTo':            # one segment can hold a run of curves with their on-curve points left out
                for off, on in decomposeQuadraticSegment(seg): quad(pts[-1], off, on, pts)
            elif verb == 'curveTo': cubic(pts[-1], seg[0], seg[1], seg[2], pts)
        pts = [(int(round(x)), int(round(y))) for x, y in pts]
        clean = [p for i, p in enumerate(pts) if p != pts[i - 1]]
        if len(clean) >= 3 and abs(area(clean)) > 4: contours.append(clean)
    # which contour is a hole of which: a contour inside an odd number of others is a hole of the smallest one around it
    depth = [sum(inside(c[0], o) for j, o in enumerate(contours) if j != i) for i, c in enumerate(contours)]
    order, tris = [], []
    for i, c in enumerate(contours):
        if depth[i] % 2: continue
        holes = [h for j, h in enumerate(contours) if depth[j] == depth[i] + 1 and inside(h[0], c)]
        rings = [c] + holes; base = sum(len(r) for r in order)
        verts = np.array([p for r in rings for p in r], dtype=np.float32)
        ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        tris += [int(k) + base for k in earcut.triangulate_float32(verts, ends)]
        # outer rings counter-clockwise and holes clockwise, so the solid is always on the left of an edge
        for k, r in enumerate(rings):
            if (area(r) > 0) != (k == 0):
                # reversing a ring renumbers its points: say where each one went
                start = base + sum(len(q) for q in rings[:k]); n = len(r)
                tris = [start + (n - 1 - (t - start)) if start <= t < start + n and t >= base else t for t in tris]
                rings[k] = r[::-1]
        order += rings
    return {'p': [v for r in order for p in r for v in p], 'c': [len(r) for r in order], 't': tris}

def main(font_path, js_path):
    face = hb.Face(flat_bytes(font_path)); font = hb.Font(face); font.set_variations(AXES)
    upem = face.upem
    def shape(text):
        buf = hb.Buffer(); buf.add_str(text); buf.guess_segment_properties(); hb.shape(font, buf, FEATURES)
        return buf.glyph_infos, buf.glyph_positions
    infos, pos = shape(WORD)
    glyphs, slots, x = {}, [], 0
    for ch, inf, p in zip(WORD, infos, pos):
        glyphs[ch] = dict(glyph(font, inf.codepoint), a=p.x_advance); slots.append(x + p.x_offset); x += p.x_advance
    widest = max(g['a'] for g in glyphs.values())
    kept = ''
    for ch in POOL:
        infos, pos = shape(ch)
        if len(infos) != 1 or infos[0].codepoint == 0: print('not in the font:', ch); continue
        if pos[0].x_advance > 1.12 * widest: print('too wide, left out:', ch, pos[0].x_advance); continue
        glyphs[ch] = dict(glyph(font, infos[0].codepoint), a=pos[0].x_advance); kept += ch
    data = {'upem': upem, 'word': WORD, 'slots': slots, 'width': x, 'pool': kept, 'glyphs': glyphs}
    block = '/* glyphs:begin (written by cypher_glyphs.py; do not edit by hand) */\n  var DATA = ' + json.dumps(data, ensure_ascii=True, separators=(',', ':')) + ';\n  /* glyphs:end */'
    js = Path(js_path); src = js.read_text()
    out, n = re.subn(r'/\* glyphs:begin.*?/\* glyphs:end \*/', lambda m: block, src, flags=re.S)
    assert n == 1, 'no glyph markers in ' + js_path
    js.write_text(out)
    print('upem', upem, '| word width', x, '| slots', slots, '| pool', len(kept), kept)
    print('points', sum(len(g['p']) // 2 for g in glyphs.values()), '| triangles', sum(len(g['t']) // 3 for g in glyphs.values()), '| block', len(block), 'bytes')

if __name__ == '__main__': main(*sys.argv[1:3])
