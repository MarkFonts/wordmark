"""The looping mark for /articles: a toy claw hand in a grey sleeve inscribes Mark's own
sketched "a" (articles/og-a.png, a photo of the drawing) on a sheet of paper.

    /Applications/Blender.app/Contents/MacOS/Blender -b -P articles/og_blender.py -- [options]

    --still N        render frame N only (0 to 89), to --out (PNG, transparent ground)
    --frames DIR     render the whole 3 s loop (90 frames at 30 fps) as PNGs into DIR
    --samples N      Cycles samples (default 96; 24 to 32 is enough for a draft)
    --out PATH       where the still goes
    --size N         the square's side in pixels (default 1080)
    --hdr NAME       one of Blender's own studio lights (default studio)
    --view X,Y,Z     the direction from the scene to the camera
    --streaks        acid-green trails behind the pen cap at each change of direction
    --glow N         the trails' emission strength (default 1.15; several times that with --pq)
    --sharp          no motion blur (for a still that stands on its own)
    --pq             high dynamic range: 16-bit PNGs encoded as Rec.2100 PQ instead of sRGB

Square, no ground: the film is transparent, the light is an HDR picture the camera never sees.
The plastic is procedural: fine scratches and a moulded grain as bump, mould marks as geometry.

The loop: the sheet turns in from edge-on, the hand comes in and scribbles the letter in two
strokes (the drawing is revealed along the pen's route), the hand leaves and the sheet turns on
to edge-on again, so the last frame leads into the first.

What is made from it (ffmpeg and avifenc, from the frames):
    loop.webm        --streaks --frames DIR           VP9 with alpha
    loop.mov         the same frames                  HEVC with alpha, for Safari
    loop.png         frame 68 of those frames         the loop's poster
    loop-hdr.avif    --streaks --pq --glow 8          animated AVIF, 10 bit PQ with alpha
    loop-still.png   --sharp --still 68 --samples 128 the still that stands on its own
"""
import argparse
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = Path(__file__).resolve().parent
DRAWING = HERE / "og-a.png"
YELLOW, GREY, PEN_GREY, PEN_DARK, PAPER, INK = "#f5b700", "#9b9d9e", "#8b8d90", "#3a3b3d", "#e4dfd2", "#26272a"
STREAK = "#9be000"   # between the dark and light themes' --signal, to read on black and on white


def lin(hexs):
    def c(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    h = hexs.lstrip("#")
    return (c(int(h[0:2], 16)), c(int(h[2:4], 16)), c(int(h[4:6], 16)), 1.0)


def plastic(name, colour, sss=0.0, rough=0.24, scratch=1.0, grain_bump=0.035):
    """Moulded plastic that has been played with: scratches in two directions and a fine grain,
    both as bump, the scratches duller than the rest."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(colour)
    for key, val in (("Subsurface Weight", sss), ("Subsurface Scale", 0.08), ("Coat Weight", 0.25), ("Coat Roughness", 0.12)):
        if key in b.inputs:
            b.inputs[key].default_value = val
    if sss and "Subsurface Radius" in b.inputs:
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.55, 0.15)
    co = N.new("ShaderNodeTexCoord")
    lines = None
    for turn, stretch, scale in ((0.5, 30, 14.0), (2.0, 22, 18.0), (1.1, 40, 11.0)):
        mp = N.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (turn, turn * 0.7, turn * 1.3)
        mp.inputs["Scale"].default_value = (1, 1 / stretch, 1)   # long in one direction
        L.new(co.outputs["Object"], mp.inputs["Vector"])
        wob = N.new("ShaderNodeTexNoise")
        wob.inputs["Scale"].default_value = 1.5
        L.new(co.outputs["Object"], wob.inputs["Vector"])
        mixv = N.new("ShaderNodeMixRGB")
        mixv.inputs["Fac"].default_value = 0.06   # a scratch is not quite straight
        L.new(mp.outputs["Vector"], mixv.inputs["Color1"])
        L.new(wob.outputs["Color"], mixv.inputs["Color2"])
        v = N.new("ShaderNodeTexVoronoi")
        v.feature = "DISTANCE_TO_EDGE"
        v.inputs["Scale"].default_value = scale
        L.new(mixv.outputs["Color"], v.inputs["Vector"])
        r = N.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position, r.color_ramp.elements[0].color = 0.0, (1, 1, 1, 1)
        r.color_ramp.elements[1].position, r.color_ramp.elements[1].color = 0.035, (0, 0, 0, 1)
        L.new(v.outputs["Distance"], r.inputs["Fac"])
        if lines is None:
            lines = r.outputs["Color"]
        else:
            mx = N.new("ShaderNodeMath")
            mx.operation = "MAXIMUM"
            L.new(lines, mx.inputs[0])
            L.new(r.outputs["Color"], mx.inputs[1])
            lines = mx.outputs["Value"]
    grain = N.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 220
    grain.inputs["Detail"].default_value = 3
    L.new(co.outputs["Object"], grain.inputs["Vector"])
    b1 = N.new("ShaderNodeBump")
    b1.inputs["Strength"].default_value = grain_bump
    L.new(grain.outputs["Fac"], b1.inputs["Height"])
    b2 = N.new("ShaderNodeBump")
    b2.invert = True
    b2.inputs["Strength"].default_value = 0.16 * scratch
    b2.inputs["Distance"].default_value = 0.02
    L.new(lines, b2.inputs["Height"])
    L.new(b1.outputs["Normal"], b2.inputs["Normal"])
    L.new(b2.outputs["Normal"], b.inputs["Normal"])
    ro = N.new("ShaderNodeMath")
    ro.operation = "MULTIPLY_ADD"
    ro.inputs[1].default_value = 0.12 * scratch
    ro.inputs[2].default_value = rough
    L.new(lines, ro.inputs[0])
    L.new(ro.outputs["Value"], b.inputs["Roughness"])
    return m


def add(scene, name, bm, mat, parent=None, smooth=True, matrix=None):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.shade_smooth()
        try:
            me.set_sharp_from_angle(angle=math.radians(40))
        except Exception:
            pass
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.parent = parent
    if matrix is not None:
        ob.matrix_local = matrix
    return ob


def lathe(profile, steps=48):
    """Turn a profile of (radius, height) round the Z axis."""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / steps), r * math.sin(2 * math.pi * i / steps), z)) for i in range(steps)])
    for a, b in zip(rings, rings[1:]):
        for i in range(steps):
            j = (i + 1) % steps
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def claw(inner=0.2, thick=0.3, tall=0.78, gap=92):
    """The C of a toy hand: a band round the Z axis, open at -X, thinner towards its two tips,
    its section a rounded slab."""
    bm = bmesh.new()
    half = 180 - gap / 2
    n_arc, n_sec = 96, 28
    rings = []
    for i in range(n_arc + 1):
        ang = -half + 2 * half * i / n_arc
        t = abs(ang) / half
        end = min(1.0, (1 - t) * half / 16)                 # the last 16 degrees round off
        s = math.sqrt(max(0.0, 1 - (1 - end) ** 2))
        w = thick * (1 - 0.38 * t ** 1.5) * 0.5              # half the band's thickness here
        h = tall * 0.5 * (1 - 0.12 * t)
        mid = inner + w
        ring = []
        for k in range(n_sec):
            a = 2 * math.pi * k / n_sec
            ca, sa = math.cos(a), math.sin(a)
            # a squarer circle: the slab's corners are soft, its faces nearly flat
            ex = 0.5
            u = math.copysign(abs(ca) ** ex, ca) * w * s
            v = math.copysign(abs(sa) ** ex, sa) * h * (0.35 + 0.65 * s)
            r = mid + u
            ring.append(bm.verts.new((r * math.cos(math.radians(ang)), r * math.sin(math.radians(ang)), v)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(n_sec):
            j = (k + 1) % n_sec
            bm.faces.new((a[k], a[j], b[j], b[k]))
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def block(sx, sy, sz, bevel):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((sx, sy, sz, 1)), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=4, affect="EDGES")
    return bm


def tab(width, length, thick, steps=40):
    """The pen's clip: a slab with a soft outline, wider at its top end, and an eased top edge.
    It lies in XY (length along Y), its face at z = thick."""
    bm = bmesh.new()
    rings = []
    for z, k in ((0, 1.0), (thick * 0.6, 1.0), (thick * 0.88, 0.965), (thick, 0.88)):
        ring = []
        for i in range(steps):
            a = 2 * math.pi * i / steps
            ca, sa = math.cos(a), math.sin(a)
            x = math.copysign(abs(ca) ** 0.45, ca) * width / 2 * k
            y = math.copysign(abs(sa) ** 0.3, sa) * length / 2
            x *= 0.88 + 0.12 * (y / (length / 2) + 1) / 2        # a little wider at the top
            y = y * (1 - (1 - k) * width / length)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for i in range(steps):
            j = (i + 1) % steps
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def raised(scene, body, size, height):
    """Small raised lettering, the kind a mould leaves: a mesh lying in XY, reading along +Y."""
    cu = bpy.data.curves.new("t", "FONT")
    cu.body, cu.size, cu.extrude, cu.align_x = body, size, height, "CENTER"
    ob = bpy.data.objects.new("t", cu)
    scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi / 2, 4, "Z"), verts=bm.verts)
    return bm


def arm(steps=56):
    """A toy figure's arm: a cuff with a lipped, hollow mouth, a forearm along +X, an elbow that
    bends towards +Z, an upper arm, a rounded shoulder. The mouth's rim is at x = 0."""
    L1, R, bend, L2 = 0.7, 0.16, math.radians(52), 0.75
    total = L1 + R * bend + L2

    def at(d):
        """Centre and direction at distance d along the arm (d < 0 is inside the mouth)."""
        if d <= L1:
            return Vector((d, 0, 0)), Vector((1, 0, 0))
        if d <= L1 + R * bend:
            a = (d - L1) / R
            return Vector((L1 + R * math.sin(a), 0, R * (1 - math.cos(a)))), Vector((math.cos(a), 0, math.sin(a)))
        c, t = at(L1 + R * bend)
        return c + t * (d - L1 - R * bend), t

    prof = [(0.26, 0.0), (0.26, 0.33), (0.0, 0.34), (-0.02, 0.365), (0.0, 0.40), (0.04, 0.415), (0.3, 0.44)]
    n = 26
    for i in range(1, n + 1):
        d = 0.3 + (total - 0.3) * i / n
        prof.append((d, 0.44 + 0.08 * min(1.0, max(0.0, (d - L1) / 0.5))))
    for k in (0.25, 0.5, 0.72, 0.88, 0.97):    # the shoulder rounds off
        prof.append((total + 0.3 * math.sin(k * math.pi / 2), 0.52 * math.cos(k * math.pi / 2)))
    prof.append((total + 0.3, 0.0))
    bm = bmesh.new()
    rings = []
    B = Vector((0, 1, 0))
    for d, r in prof:
        c, t = at(d)
        N = B.cross(t)
        rings.append([bm.verts.new(c)] if r < 1e-6 else
                     [bm.verts.new(c + (N * math.cos(2 * math.pi * i / steps) + B * math.sin(2 * math.pi * i / steps)) * r) for i in range(steps)])
    for a, b in zip(rings, rings[1:]):
        for i in range(steps):
            j = (i + 1) % steps
            if len(a) == 1:
                bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    c, t = at(total - 0.12)
    return bm, c


def hand(scene, toward, up):
    """Hand, sleeve and pen round the pen's tip (the origin). Local Z runs up the pen; the wrist
    and the sleeve leave along local +X."""
    root = bpy.data.objects.new("hand", None)
    scene.collection.objects.link(root)
    yellow = plastic("yellow", YELLOW, sss=0.35)
    grey = plastic("sleeve", GREY, rough=0.3)
    hold = 1.15                                   # how far up the pen the hand grips
    T = Matrix.Translation
    RY = Matrix.Rotation(math.pi / 2, 4, "Y")     # a lathe's Z laid along X
    # the pen, as a toy's: a dark nose, a slim grey barrel, a clip with a mould's marks on it,
    # and a dark matt cap whose collar flares over the barrel
    matt = plastic("pen-dark", PEN_DARK, rough=0.55, scratch=0.25, grain_bump=0.3)
    silver = plastic("pen", PEN_GREY, rough=0.3, scratch=0.5, grain_bump=0.12)
    add(scene, "pen-nose", lathe([(0, 0), (0.03, 0.03), (0.12, 0.36), (0.155, 0.46), (0.165, 0.56), (0, 0.56)]), matt, root)
    add(scene, "pen-body", lathe([(0, 0.56), (0.15, 0.56), (0.17, 0.6), (0.17, 2.05), (0, 2.05)]), silver, root)
    add(scene, "pen-cap", lathe([(0, 1.98), (0.2, 1.98), (0.232, 2.0), (0.24, 2.05), (0.24, 2.14), (0.232, 2.22), (0.21, 2.31), (0.185, 2.38),
                                  (0.176, 2.44), (0.176, 2.72), (0.168, 2.76), (0.15, 2.78), (0, 2.785)], 64), matt, root)
    # the clip faces the camera
    az = math.atan2(toward.y, toward.x)
    t, r = Vector((-math.sin(az), math.cos(az), 0)), Vector((math.cos(az), math.sin(az), 0))
    def on_clip(x, y, z):
        return Matrix.Translation(r * 0.15 + Vector((0, 0, 1.92))) @ Matrix((t, Vector((0, 0, 1)), r)).transposed().to_4x4() @ Matrix.Translation((x, y, z))
    add(scene, "clip", tab(0.25, 0.66, 0.115), silver, root, matrix=on_clip(0, 0, 0))
    # the gate: a shallow ring with a nub in it; and the lettering down each side
    add(scene, "gate-ring", lathe([(0.022, 0.0), (0.03, 0.006), (0.04, 0.007), (0.048, 0.0)], 32), silver, root, matrix=on_clip(0, 0.17, 0.114))
    add(scene, "gate-nub", lathe([(0, 0.009), (0.008, 0.008), (0.014, 0.0)], 24), silver, root, matrix=on_clip(0, 0.17, 0.114))
    add(scene, "mark-a", raised(scene, "4-07 B", 0.045, 0.004), silver, root, smooth=False, matrix=on_clip(0.062, -0.06, 0.113))
    add(scene, "mark-b", raised(scene, "36 0912", 0.045, 0.004), silver, root, smooth=False, matrix=on_clip(-0.092, -0.06, 0.113))
    add(scene, "claw", claw(), yellow, root, matrix=T((0, 0, hold)))
    # the wrist: a short peg into the cuff
    add(scene, "wrist", lathe([(0, 0), (0.24, 0), (0.24, 0.5), (0, 0.5)], 40), yellow, root, matrix=T((0.4, 0, hold)) @ RY)
    # the arm bends straight up from the elbow: forearm, upper arm and shoulder stand in one
    # upright plane, as on a figure standing at the right of the sheet and facing it
    turn = math.atan2(-up.y, up.z)
    # then rolled 10 degrees about the forearm, the upper arm tipping away from the camera
    tip = Vector((0, -math.cos(turn), -math.sin(turn))).dot(toward)
    turn += math.radians(-10 if tip > 0 else 10)
    place = T((0.6, 0, hold)) @ Matrix.Rotation(turn, 4, "X")
    mesh, _ = arm()
    add(scene, "arm", mesh, grey, root, matrix=place)
    return root


# The way the pen goes over this particular a, in the photo's own square (0..1 across, 0..1 up):
# the hook, over the top and down the stem to its tail; then the thin diagonal, round the bowl
# and back to the stem.
ROUTE = [[(0.25, 0.75), (0.40, 0.84), (0.58, 0.86), (0.71, 0.78), (0.74, 0.60), (0.74, 0.40), (0.75, 0.22), (0.86, 0.17)],
         [(0.68, 0.52), (0.45, 0.42), (0.22, 0.33), (0.12, 0.24), (0.18, 0.14), (0.38, 0.13), (0.58, 0.20), (0.68, 0.28)]]
SPLIT = 0.5   # the first stroke takes this share of the drawing


def route(p):
    """The point of ROUTE at progress p (0..1), in the photo's square."""
    part, q = (ROUTE[0], p / SPLIT) if p < SPLIT else (ROUTE[1], (p - SPLIT) / (1 - SPLIT))
    lens = [math.dist(a, b) for a, b in zip(part, part[1:])]
    d = max(0.0, min(1.0, q)) * sum(lens)
    for (a, b), L in zip(zip(part, part[1:]), lens):
        if d <= L:
            return (a[0] + (b[0] - a[0]) * d / L, a[1] + (b[1] - a[1]) * d / L)
        d -= L
    return part[-1]


def arrival(n=256):
    """An image of when each point of the drawing is reached: the progress of the nearest point
    of ROUTE, with a slanted ripple so the edge of the reveal is hatched, not a clean cut."""
    v, u = np.mgrid[0:n, 0:n] / (n - 1)
    found = []
    for part, t0, t1 in ((ROUTE[0], 0.0, SPLIT), (ROUTE[1], SPLIT, 1.0)):
        best = np.full((n, n), 1e9)
        when = np.zeros((n, n))
        lens = [math.dist(a, b) for a, b in zip(part, part[1:])]
        done = 0.0
        for (a, b), L in zip(zip(part, part[1:]), lens):
            k = np.clip(((u - a[0]) * (b[0] - a[0]) + (v - a[1]) * (b[1] - a[1])) / (L * L), 0, 1)
            d = np.hypot(u - a[0] - k * (b[0] - a[0]), v - a[1] - k * (b[1] - a[1]))
            t = t0 + (t1 - t0) * (done + k * L) / sum(lens)
            when = np.where(d < best, t, when)
            best = np.minimum(d, best)
            done += L
        found.append((best, when))
    (d1, w1), (d2, w2) = found
    # the first stroke owns everything within its own width, so the stem comes whole, with no
    # bites left for the second stroke where the bowl meets it
    when = np.where((d1 < 0.11) | (d1 <= d2), w1, w2)
    ripple = np.abs(((u * 0.6 - v * 0.8) * 34) % 1.0 - 0.5)
    when = np.clip(when * 0.94 + ripple * 0.05, 0, 1)
    img = bpy.data.images.new("arrival", n, n, float_buffer=True, is_data=True)
    img.pixels.foreach_set(np.repeat(when.astype(np.float32).ravel(), 4))
    return img


def paper(scene):
    m = bpy.data.materials.new("paper")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(PAPER)
    b.inputs["Roughness"].default_value = 0.7
    tooth = m.node_tree.nodes.new("ShaderNodeTexNoise")
    tooth.inputs["Scale"].default_value = 180
    bump = m.node_tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.05
    m.node_tree.links.new(tooth.outputs["Fac"], bump.inputs["Height"])
    m.node_tree.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    sheet = add(scene, "paper", block(2.7, 3.3, 0.03, 0.004), m, smooth=False, matrix=Matrix.Translation((0, 0, -0.015)))

    # the drawing: the photo's dark is ink, its paper is nothing
    img = bpy.data.images.load(str(DRAWING))
    d = bpy.data.materials.new("drawing")
    d.use_nodes = True
    nt = d.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image, tex.interpolation, tex.extension = img, "Cubic", "EXTEND"
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.10, (1, 1, 1, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.26, (0, 0, 0, 1)
    nt.links.new(tex.outputs["Color"], bw.inputs["Color"])
    nt.links.new(bw.outputs["Val"], ramp.inputs["Fac"])
    pb = nt.nodes["Principled BSDF"]
    # graphite, not print: a dark metal sheen laid down in slanted pencil strokes. Most strokes
    # catch the light; some, at random, are dull straight lines; and the paper's tooth shows
    # through as specks, so it never reads as a flat printed black
    pb.inputs["Base Color"].default_value = lin(INK)
    pb.inputs["Metallic"].default_value = 0.75
    uvn = nt.nodes.new("ShaderNodeTexCoord")
    # the strokes lie at the angle of the letter's own thin diagonal (the hairline from the stem
    # down to the bowl, as it runs in the photo)
    hair = math.atan2(0.52 - 0.33, 0.68 - 0.22)
    slant = nt.nodes.new("ShaderNodeMapping")
    slant.inputs["Rotation"].default_value = (0, 0, math.pi / 2 - hair)
    nt.links.new(uvn.outputs["UV"], slant.inputs["Vector"])

    def strokes(across, along, lo, hi, shift):
        """Noise pulled out long in the strokes' direction: lines of every width and length,
        no two alike and none evenly spaced."""
        pull = nt.nodes.new("ShaderNodeMapping")
        pull.inputs["Scale"].default_value = (across, along, 1)
        pull.inputs["Location"].default_value = (shift, shift * 1.7, 0)
        nt.links.new(slant.outputs["Vector"], pull.inputs["Vector"])
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 1.0
        ns.inputs["Detail"].default_value = 3
        nt.links.new(pull.outputs["Vector"], ns.inputs["Vector"])
        rp = nt.nodes.new("ShaderNodeValToRGB")
        rp.color_ramp.elements[0].position, rp.color_ramp.elements[1].position = lo, hi
        nt.links.new(ns.outputs["Fac"], rp.inputs["Fac"])
        return rp.outputs["Color"]

    thin_ = strokes(150, 3.0, 0.42, 0.6, 0.0)     # hair-fine strokes
    wide_ = strokes(38, 1.2, 0.45, 0.58, 7.3)     # and broad passes of the pencil's side
    blend = nt.nodes.new("ShaderNodeMath")
    blend.operation, blend.use_clamp = "MULTIPLY", True
    nt.links.new(thin_, blend.inputs[0])
    nt.links.new(wide_, blend.inputs[1])
    more = nt.nodes.new("ShaderNodeMath")
    more.operation, more.use_clamp = "MAXIMUM", True
    more.inputs[1].default_value = 0.0
    nt.links.new(blend.outputs["Value"], more.inputs[0])
    fine = more.outputs["Value"]
    dull = strokes(60, 0.5, 0.63, 0.66, 3.1)      # now and then, a long straight line that does not shine
    rough = nt.nodes.new("ShaderNodeMath")
    rough.operation, rough.use_clamp = "MULTIPLY_ADD", True
    rough.inputs[1].default_value, rough.inputs[2].default_value = -0.4, 0.68
    nt.links.new(fine, rough.inputs[0])
    rough2 = nt.nodes.new("ShaderNodeMath")
    rough2.operation, rough2.use_clamp = "MULTIPLY_ADD", True
    rough2.inputs[1].default_value = 0.6
    nt.links.new(dull, rough2.inputs[0])
    nt.links.new(rough.outputs["Value"], rough2.inputs[2])
    nt.links.new(rough2.outputs["Value"], pb.inputs["Roughness"])
    # where a stroke shines it is also paler, as graphite is; a dull line stays dark
    shine = nt.nodes.new("ShaderNodeMath")
    shine.operation, shine.use_clamp = "SUBTRACT", True
    nt.links.new(fine, shine.inputs[1])
    shine.inputs[0].default_value = 1.0
    keep = nt.nodes.new("ShaderNodeMath")
    keep.operation, keep.use_clamp = "SUBTRACT", True
    nt.links.new(shine.outputs["Value"], keep.inputs[0])
    nt.links.new(dull, keep.inputs[1])
    tone = nt.nodes.new("ShaderNodeMixRGB")
    tone.inputs["Color1"].default_value = lin(INK)
    tone.inputs["Color2"].default_value = lin("#6d7077")
    nt.links.new(keep.outputs["Value"], tone.inputs["Fac"])
    nt.links.new(tone.outputs["Color"], pb.inputs["Base Color"])
    lay = nt.nodes.new("ShaderNodeBump")
    lay.inputs["Strength"].default_value = 0.9
    # only the strokes that shine are metal; the rest is matt, so when the sheet tips towards
    # the light the letter glints in streaks and never turns into one white mirror
    metal = nt.nodes.new("ShaderNodeMath")
    metal.operation, metal.use_clamp = "MULTIPLY_ADD", True
    metal.inputs[1].default_value, metal.inputs[2].default_value = 0.7, 0.05
    nt.links.new(keep.outputs["Value"], metal.inputs[0])
    nt.links.new(metal.outputs["Value"], pb.inputs["Metallic"])
    # the strokes are grooves: the sheen is pulled out across them, so which strokes light up
    # depends on how the sheet is turned to the lamp, and the glint sweeps over the letter
    pb.inputs["Anisotropic"].default_value = 0.85
    pb.inputs["Anisotropic Rotation"].default_value = (hair / (2 * math.pi)) % 1.0
    tan = nt.nodes.new("ShaderNodeTangent")
    tan.direction_type = "UV_MAP"
    nt.links.new(tan.outputs["Tangent"], pb.inputs["Tangent"])
    nt.links.new(fine, lay.inputs["Height"])
    # and the graphite does not lie flat: broad patches of it, a few across the letter, lean
    # this way and that, so as the sheet turns they catch the lamp one after another and the
    # letter never lights up all at once
    lump = nt.nodes.new("ShaderNodeMapping")
    lump.inputs["Scale"].default_value = (9, 9 * 0.35, 1)
    nt.links.new(slant.outputs["Vector"], lump.inputs["Vector"])
    hill = nt.nodes.new("ShaderNodeTexNoise")
    hill.inputs["Scale"].default_value = 1.0
    hill.inputs["Detail"].default_value = 1.5
    nt.links.new(lump.outputs["Vector"], hill.inputs["Vector"])
    lean = nt.nodes.new("ShaderNodeBump")
    lean.inputs["Strength"].default_value = 1.0
    lean.inputs["Distance"].default_value = 0.7
    nt.links.new(hill.outputs["Fac"], lean.inputs["Height"])
    nt.links.new(lay.outputs["Normal"], lean.inputs["Normal"])
    nt.links.new(lean.outputs["Normal"], pb.inputs["Normal"])
    tooth = nt.nodes.new("ShaderNodeTexNoise")
    tooth.inputs["Scale"].default_value = 260
    tooth.inputs["Detail"].default_value = 4
    nt.links.new(uvn.outputs["UV"], tooth.inputs["Vector"])
    specks = nt.nodes.new("ShaderNodeValToRGB")
    specks.color_ramp.elements[0].position, specks.color_ramp.elements[0].color = 0.30, (0.25, 0.25, 0.25, 1)
    specks.color_ramp.elements[1].position, specks.color_ramp.elements[1].color = 0.42, (1, 1, 1, 1)
    nt.links.new(tooth.outputs["Fac"], specks.inputs["Fac"])
    # the reveal: each point of the drawing has a moment it is reached (arrival(), 0 to 1);
    # the ink shows where that moment is behind "progress", which the animation drives
    arr = nt.nodes.new("ShaderNodeTexImage")
    arr.image, arr.interpolation, arr.extension = arrival(), "Linear", "EXTEND"
    prog = nt.nodes.new("ShaderNodeValue")
    prog.name = "progress"
    prog.outputs[0].default_value = 1.0
    gone = nt.nodes.new("ShaderNodeMath")
    gone.operation = "SUBTRACT"
    nt.links.new(prog.outputs[0], gone.inputs[0])
    nt.links.new(arr.outputs["Color"], gone.inputs[1])
    edge = nt.nodes.new("ShaderNodeMath")
    edge.operation, edge.use_clamp = "MULTIPLY", True
    edge.inputs[1].default_value = 120.0
    nt.links.new(gone.outputs["Value"], edge.inputs[0])
    both = nt.nodes.new("ShaderNodeMath")
    both.operation = "MULTIPLY"
    nt.links.new(ramp.outputs["Color"], both.inputs[0])
    nt.links.new(edge.outputs["Value"], both.inputs[1])
    thin = nt.nodes.new("ShaderNodeMath")
    thin.operation = "MULTIPLY"
    nt.links.new(both.outputs["Value"], thin.inputs[0])
    nt.links.new(specks.outputs["Color"], thin.inputs[1])
    nt.links.new(thin.outputs["Value"], pb.inputs["Alpha"])
    w = 1.9
    h = w * img.size[1] / img.size[0]
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    vs = [bm.verts.new(p) for p in ((-w / 2, -h / 2, 0.002), (w / 2, -h / 2, 0.002), (w / 2, h / 2, 0.002), (-w / 2, h / 2, 0.002))]
    f = bm.faces.new(vs)
    for loop, c in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop[uv].uv = c
    add(scene, "drawing", bm, d, sheet, smooth=False, matrix=Matrix.Translation((0, 0, 0.015)))
    return sheet, (w, h), prog


LOOK = Vector((0.85, -0.567, 0.915))   # the middle of everything that moves, so nothing leaves the square


def base(scene, samples, size, hdr, view, pq=False):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    r = scene.render
    r.engine = "CYCLES"
    r.resolution_x = r.resolution_y = size
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGBA"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = True
        scene.cycles.device = "GPU"
    except Exception:
        pass
    if pq:   # the same picture up to paper white; only what is brighter than white goes further
        scene.display_settings.display_device = "Rec.2100-PQ"
        r.image_settings.color_depth = "16"
    scene.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    env = w.node_tree.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(Path(bpy.utils.system_resource("DATAFILES")) / "studiolights" / "world" / f"{hdr}.exr"))
    w.node_tree.links.new(env.outputs["Color"], w.node_tree.nodes["Background"].inputs["Color"])
    scene.world = w
    # a key light for the highlights that show the scratches
    li = bpy.data.lights.new("key", "AREA")
    li.size, li.energy = 3, 500
    key = bpy.data.objects.new("key", li)
    key.location = (-2, -5, 6)
    key.rotation_euler = (Vector((1, 0, 0.8)) - key.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(key)
    # over the unseen figure's shoulder, a little from its left: the paper lies flat, the arm is on our right
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type, cam.data.ortho_scale = "ORTHO", 6.9
    look = LOOK
    cam.location = look + Vector(view).normalized() * 20
    cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam


FRAMES, FPS = 90, 30
# when things happen, in frames from 0: the sheet turns in, the hand arrives, the two strokes,
# the hand leaves, the sheet turns away
PAGE_IN, HAND_IN, STROKE_1, STROKE_2, HAND_OUT, PAGE_OUT = (0, 12), (7, 20), (20, 40), (45, 63), (63, 75), (72, 90)


def span(t, ab):
    return max(0.0, min(1.0, (t - ab[0]) / (ab[1] - ab[0])))


def ease(k):
    return k * k * (3 - 2 * k)


def animate(scene, sheet, size, prog, pen, view, streaks=False, power=1.15):
    """Key everything, four keys a frame, so that Cycles' own motion blur has movement to blur."""
    w, h = size
    c = Vector(view).normalized()
    # the sheet turns about its long axis and is edge-on to the camera at both ends of the loop;
    # it turns the same way throughout, so the last frame leads into the first
    edge = math.atan2(-c.z, c.x) % math.pi          # where its face is square to the camera's line
    start, end = (edge, edge - math.pi) if edge < math.pi / 2 else (edge - math.pi, edge)
    rest = Vector((1.15, -h / 2 - 0.75, 0.7))       # the pen's tip while the sheet turns: off its bottom edge

    def on_paper(p):
        u, v = route(p)
        return Vector(((u - 0.5) * w, (v - 0.5) * h, 0.02))

    hatch = Vector((0.5, 0.86, 0)) * 0.085           # the scribble: short strokes on one slant
    # and the pendulum: while it scribbles the whole hand rocks left and right about the pen's
    # tip, as we see it, a beat behind the tip so it swings and is not stiff
    held = pen.matrix_world.to_quaternion()
    pen.rotation_mode = "QUATERNION"
    SWING = math.radians(15)

    def rock(t):
        on = min(span(t, (STROKE_1[0] - 2, STROKE_1[0] + 3)), 1 - span(t, (STROKE_1[1] - 2, STROKE_1[1] + 3))) + \
             min(span(t, (STROKE_2[0] - 2, STROKE_2[0] + 3)), 1 - span(t, (STROKE_2[1] - 2, STROKE_2[1] + 3)))
        return Quaternion(c, SWING * ease(min(1.0, on)) * math.sin(t * 2.3 - 0.9)) @ held

    def state(t, wob=1.0):
        turn = start * (1 - span(t, PAGE_IN)) ** 2 + end * span(t, PAGE_OUT) ** 2
        if t < STROKE_1[0]:
            k = ease(span(t, HAND_IN))
            tip, p = rest.lerp(on_paper(0), k) + Vector((0, 0, 0.5 * math.sin(math.pi * k))), 0.0
        elif t <= STROKE_1[1]:
            p = SPLIT * span(t, STROKE_1)
            tip = on_paper(p) + hatch * math.sin(t * 2.3) * wob
        elif t < STROKE_2[0]:
            k = ease(span(t, (STROKE_1[1], STROKE_2[0])))
            tip, p = on_paper(SPLIT - 1e-6).lerp(on_paper(SPLIT), k) + Vector((0, 0, 0.3 * math.sin(math.pi * k))), SPLIT
        elif t <= STROKE_2[1]:
            p = SPLIT + (1 - SPLIT) * span(t, STROKE_2)
            tip = on_paper(p) + hatch * math.sin(t * 2.3) * wob
        else:
            k = ease(span(t, HAND_OUT))
            tip, p = on_paper(1).lerp(rest, k) + Vector((0, 0, 0.5 * math.sin(math.pi * k))), 1.0
        return turn, tip, (p if t < PAGE_OUT[1] else 0.0)

    for i in range(FRAMES * 4 + 1):
        t = i / 4
        turn, tip, p = state(min(t, FRAMES - 1e-3))
        f = 1 + t
        sheet.rotation_euler.y = turn
        sheet.keyframe_insert("rotation_euler", index=1, frame=f)
        pen.location = tip
        pen.keyframe_insert("location", frame=f)
        pen.rotation_quaternion = rock(t)
        pen.keyframe_insert("rotation_quaternion", frame=f)
        prog.outputs[0].default_value = p
        prog.outputs[0].keyframe_insert("default_value", frame=f)
    if streaks:
        # speed marks: each time the pen's travel changes direction (a stroke begins, or the
        # route turns a corner; not each swing of the pendulum), three bright lines trail the
        # pen's cap for a few frames, on the side it has just come from
        glow = bpy.data.materials.new("streak")
        glow.use_nodes = True
        em = glow.node_tree.nodes["Principled BSDF"]
        em.inputs["Base Color"].default_value = (0, 0, 0, 1)
        em.inputs["Emission Color"].default_value = lin(STREAK)
        em.inputs["Emission Strength"].default_value = power
        right = Vector((0, 0, 1)).cross(c).normalized()
        upward = c.cross(right)
        events = []
        for part, (t0, t1) in ((ROUTE[0], STROKE_1), (ROUTE[1], STROKE_2)):
            dirs = [Vector(((b[0] - a[0]) * w, (b[1] - a[1]) * h, 0)) for a, b in zip(part, part[1:])]
            lens = [d.length for d in dirs]
            events.append((t0, dirs[0].normalized()))
            last, done = dirs[0], 0.0
            for d, L in zip(dirs[1:], lens):
                done += L
                if last.angle(d) > math.radians(40):
                    events.append((t0 + (t1 - t0) * done / sum(lens), d.normalized()))
                    last = d
        # each mark is a short trail along what the cap really does (the tip's travel, the
        # scribble and the swing of the hand), smoothed: the cap's path is averaged over a few
        # frames either side, so the quick back-and-forth and the route's corners melt into one
        # flowing line, and a Bezier curve is laid through it. The mark comes out behind the cap
        # as it moves and is taken up again from its tail
        LIFE = 8
        STEP, SIGMA = 4, 3.0                             # samples a frame; the smoothing, in frames

        def cap(t):
            t = max(0.0, min(t, FRAMES - 1e-3))
            return state(t)[1] + rock(t) @ Vector((0, 0, 2.5))

        raw = [cap(i / STEP) for i in range(-6 * STEP * 3, (FRAMES + 18) * STEP + 1)]
        bell = [math.exp(-0.5 * (j / (SIGMA * STEP)) ** 2) for j in range(-int(3 * SIGMA * STEP), int(3 * SIGMA * STEP) + 1)]

        def smooth(t):
            i = round(t * STEP) + 6 * STEP * 3
            acc, tot = Vector((0, 0, 0)), 0.0
            for j, g in enumerate(bell):
                n = i + j - len(bell) // 2
                if 0 <= n < len(raw):
                    acc += raw[n] * g
                    tot += g
            return acc / tot
        for te, m in events:
            for k in (-1, 0, 1):
                # the middle one is twice as long: it also runs back along where the cap has been
                back = LIFE if k == 0 else 0
                way = [smooth(te + j) for j in range(-back, LIFE + 1)]
                cu = bpy.data.curves.new("streak", "CURVE")
                cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "3D", 0.028, 3, True
                cu.resolution_u = 16
                sp = cu.splines.new("BEZIER")
                sp.bezier_points.add(len(way) - 1)
                for pt, co in zip(sp.bezier_points, way):
                    pt.co = co + upward * (0.17 * k)
                    pt.handle_left_type = pt.handle_right_type = "AUTO"
                cu.materials.append(glow)
                rod = bpy.data.objects.new("streak", cu)
                scene.collection.objects.link(rod)
                rod.visible_diffuse = rod.visible_glossy = rod.visible_shadow = False   # marks, not lamps
                reach = 1.0 - 0.12 * abs(k) - 0.06 * (k + 1)       # the three are not the same length
                from_ = 0.5 if back else 0.0                        # where on the curve the cap is at the turn
                for dt, head in ((-0.25, from_), (LIFE, from_ + (1 - from_) * reach)):
                    cu.bevel_factor_end = head
                    cu.keyframe_insert("bevel_factor_end", frame=1 + te + dt)
                for dt, tail in ((-0.25, from_), (2.5, 0.0), (3.5 + 0.4 * k, 0.0), (LIFE + 3.0, from_ + (1 - from_) * reach)):
                    cu.bevel_factor_start = tail
                    cu.keyframe_insert("bevel_factor_start", frame=1 + te + dt)
    scene.frame_start, scene.frame_end = 1, FRAMES
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.7


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--still", type=int)
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--out", default=str(HERE / "og.png"))
    ap.add_argument("--frames", help="render the whole loop as PNGs into this folder")
    ap.add_argument("--size", type=int, default=1080)
    ap.add_argument("--hdr", default="studio")
    ap.add_argument("--streaks", action="store_true", help="speed marks at each change of direction")
    ap.add_argument("--view", default="-0.42,-1,0.85", help="the direction from the scene to the camera")
    ap.add_argument("--glow", type=float, default=1.15, help="the trails' emission strength")
    ap.add_argument("--pq", action="store_true", help="16-bit PNGs encoded as Rec.2100 PQ")
    ap.add_argument("--sharp", action="store_true", help="no motion blur")
    a = ap.parse_args(argv)
    scene = bpy.context.scene
    view = [float(v) for v in a.view.split(",")]
    base(scene, a.samples, a.size, a.hdr, view, a.pq)
    sheet, size, prog = paper(scene)
    # an unseen figure stands at the sheet's bottom edge, its back to us, looking upstage at the
    # letter the right way up, cheated 20 degrees away from the camera. Its right forearm reaches
    # forward and down to the paper
    rise = math.radians(14)
    x = Matrix.Rotation(math.radians(20), 3, "Z") @ Vector((0, -math.cos(rise), math.sin(rise)))   # from the pen back to the elbow
    # the pen as Mark drew it over the still: its top leaning to our right, towards the arm.
    # The forearm keeps its heading and stays square to the pen
    z = Vector((0.38, 0.13, 0.915)).normalized()
    x = (x - z * x.dot(z)).normalized()
    y = z.cross(x)
    cam = (scene.camera.location - LOOK).normalized()   # from the scene towards the camera
    up = Vector((0, 0, 1))
    pen = hand(scene, Vector((cam.dot(x), cam.dot(y), cam.dot(z))), Vector((up.dot(x), up.dot(y), up.dot(z))))
    pen.matrix_world = Matrix.Translation((0, 0, 0.02)) @ Matrix((x, y, z)).transposed().to_4x4()
    animate(scene, sheet, size, prog, pen, view, a.streaks, a.glow)
    if a.sharp:
        scene.render.use_motion_blur = False
    if a.frames:
        scene.render.use_persistent_data = True
        scene.render.filepath = str(Path(a.frames) / "f")
        bpy.ops.render.render(animation=True)
        return
    scene.frame_set(1 + (a.still if a.still is not None else 68))
    scene.render.filepath = a.out
    bpy.ops.render.render(write_still=True)


main()
