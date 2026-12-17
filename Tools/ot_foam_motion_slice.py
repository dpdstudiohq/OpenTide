"""OpenTide: measure how fast foam moves in a rendered shot (time-versus-distance slices). No Unreal needed: Python + Pillow + numpy.
python ot_foam_motion_slice.py FRAMES_DIR OUT.png --cam X,Y,Z --yaw D --pitch D [--focal 28] [--sensor 23.76] [--first 72] [--last 372] [--fps 24]
   [--drift VX,VY,VZ (cm/s, moving camera)] [--aim X,Y (cm, camera keeps turning toward this point)]
   [--lines 5,30] [--y -30,-17] [--front 0.85] [--ring 0.75 --centre 5,-10]      camera in cm, everything else in metres; frames = 0000.png ...
Left: straight lines up the beach (one slice per --lines x). Right (only with --centre): rays out from the boulder.
Time runs right, shoreward / outward runs DOWN. Bright diagonals = foam lines. Red dots = the speeds you passed in: change --front / --ring
until the dots run parallel to the bright diagonals, then set OT_FOAM_FRONT_SPEED / OT_FOAM_RING_SPEED to those numbers.
In the render with the right speeds the diagonals are long and unbroken; with wrong speeds patches show as short blobs."""
import argparse, math, os, numpy as np
from PIL import Image
a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("frames"); a.add_argument("out")
for n, d in (("cam", "-600,1100,900"), ("lines", "5,30"), ("y", "-30,-17"), ("centre", ""), ("drift", "0,0,0"), ("aim", "")): a.add_argument("--" + n, default=d)
for n, d in (("yaw", -63), ("pitch", -9), ("focal", 28), ("sensor", 23.76), ("fps", 24), ("front", .85), ("ring", .75), ("first", 72), ("last", 372), ("level", 5)): a.add_argument("--" + n, type=float, default=d)
import sys, re
o = a.parse_args([re.sub(r"^(--\w+)$", r"\1", s) for s in sys.argv[1:]]); L = lambda s: [float(v) for v in s.split(",")]
N = list(range(int(o.first), int(o.last), 2)); fr = [np.asarray(Image.open(os.path.join(o.frames, f"{n:04d}.png")).convert("L")).astype(float) for n in N]; H, W = fr[0].shape
cam0 = np.array(L(o.cam)); dr = np.array(L(o.drift)); pt = math.radians(o.pitch); k = W * o.focal / o.sensor


def view(n):
    cam = cam0 + dr * n / o.fps; y = math.radians(o.yaw)
    if o.aim: t = L(o.aim); y = math.atan2(t[1] - cam[1], t[0] - cam[0])
    F = np.array([math.cos(pt) * math.cos(y), math.cos(pt) * math.sin(y), math.sin(pt)]); R = np.array([-math.sin(y), math.cos(y), 0]); return cam, F, R, np.cross(F, R)


def sl(pts, v):
    im = np.zeros((len(pts), len(N))); q = np.array([[x * 100, yy * 100, o.level] for x, yy in pts])
    for c, (n, f) in enumerate(zip(N, fr)):
        cam, F, R, U = view(n); d = q - cam; w = np.maximum(d @ F, 1.0); u = (W / 2 + k * (d @ R) / w).astype(int); v_ = (H / 2 - k * (d @ U) / w).astype(int)
        ok = (d @ F > 1) & (u >= 0) & (u < W) & (v_ >= 0) & (v_ < H); im[ok, c] = f[v_[ok], u[ok]]
    g = np.clip((im - (im[im > 0].mean() if (im > 0).any() else 0)) * 1.6 + 110, 0, 255).astype(np.uint8); g = np.repeat(np.repeat(np.stack([g] * 3, -1), 2, 0), 4, 1)
    for s in range(-12, 24):
        for c in range(0, g.shape[1], 6):
            r = int((s * 3.0 + v * c / 2 / o.fps) / .1 * 2)
            if 0 <= r < g.shape[0]: g[r, c] = (255, 70, 70)
    return g


y0, y1 = L(o.y); cols = [np.vstack([sl([(x, v) for v in np.arange(y0, y1, .1)], o.front) for x in L(o.lines)])]
if o.centre:
    cx, cy = L(o.centre); cols.append(np.vstack([sl([(cx + r * math.sin(t), cy - r * math.cos(t)) for r in np.arange(1, 1 + y1 - y0, .1)], o.ring) for t in (-.6, .9)]))
h = max(c.shape[0] for c in cols); cols = [np.pad(c, ((0, h - c.shape[0]), (0, 0), (0, 0))) for c in cols]; Image.fromarray(np.hstack(cols)).save(o.out); print("saved", o.out)
