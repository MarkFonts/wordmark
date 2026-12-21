"""Cut the flat grey ground out of the Anthropic head GIF: one mask (the outline never moves, only the spark),
found by flooding the ground in from the picture's edge, so the cream head inside the orange stays solid.
    python cutout.py IN.gif OUTDIR [WIDTH]
Writes OUTDIR/loop.webp (animated, alpha), still.webp (frame 1), and a check sheet on dark and on light."""
import sys, numpy as np
from pathlib import Path
from PIL import Image, ImageSequence
from scipy import ndimage

src, out, W = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 800
im = Image.open(src)
dur = im.info.get('duration', 100)
frames = [np.asarray(f.convert('RGB')) for f in ImageSequence.Iterator(im)]
a = frames[0].astype(np.int16)
ground = np.round(a[:200, :200].reshape(-1, 3).mean(0))
near = np.abs(a - ground).max(2) < 45                    # under half way from ground to orange
lab, _ = ndimage.label(near)
edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])); edge = edge[edge > 0]
solid = ~np.isin(lab, edge)
solid = ndimage.binary_erosion(solid, iterations=1)       # drop the one-pixel rim that is part ground
ys, xs = np.where(solid); pad = 6
x0, x1, y0, y1 = xs.min() - pad, xs.max() + pad + 1, ys.min() - pad, ys.max() + pad + 1
alpha = (solid[y0:y1, x0:x1] * 255).astype(np.uint8)
H = round(W * (y1 - y0) / (x1 - x0))
outs = []
for f in frames:
    rgba = np.dstack([f[y0:y1, x0:x1], alpha])
    small = Image.fromarray(rgba, 'RGBA').convert('RGBa').resize((W, H), Image.LANCZOS).convert('RGBA')   # scaled premultiplied: no grey halo
    outs.append(small)
out.mkdir(parents=True, exist_ok=True)
for name, kw in [('loop-lossless.webp', dict(lossless=True, quality=100, method=6)), ('loop-q90.webp', dict(quality=90, method=6, alpha_quality=100)), ('loop-q80.webp', dict(quality=80, method=6, alpha_quality=100))]:
    outs[0].save(out / name, save_all=True, append_images=outs[1:], duration=dur, loop=0, minimize_size=True, **kw)
outs[0].save(out / 'still.webp', quality=90, method=6, alpha_quality=100)
sheet = Image.new('RGB', (2 * W + 120, H + 80), '#0f0f0f'); sheet.paste('#f4f4f4', (W + 60, 0, 2 * W + 120, H + 80))
sheet.paste(outs[0], (40, 40), outs[0]); sheet.paste(outs[0], (W + 80, 40), outs[0])
sheet.save(out / 'check.png')
print('ground', ground, 'crop', (x0, y0, x1, y1), 'out', (W, H), 'frames', len(outs), 'ms', dur)
