# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow", "numpy", "scipy"]
# ///
"""RimWorld creature sprites: finish a generated 3-view sheet, or check finished textures.

  uv run creature_tool.py finish SHEET.png --name Ashfang --out DIR [--size 256] [--outline 3.2] [--mirror auto|on|off] [--views south,east,north]
  uv run creature_tool.py check DIR_or_PNG...
  uv run creature_tool.py selftest
"""
import argparse, os, sys, glob, tempfile
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as N

VIEWS = ["south", "east", "north"]
UP = 3          # work at 3x so hard masks turn into smooth edges when scaled down
# middle range of 367 real creatures (vanilla, DLC, Poupun, Dark Ages, Kenshi, VAE), widened a little
RANGE = {"outline": (1.2, 5.6), "sat": (0.0, 0.55), "bright": (0.24, 0.88), "detail": (0.0, 0.48), "light_lr": (-0.03, 0.03), "symmetry": (0.90, 1.0)}
HINT = {"outline": "finish again with --outline 3.2 (1.6 for a boss drawn very large)", "sat": "ask for more muted, earthy colours",
        "bright": "ask for mid-dark colours (or lighter ones when too dark)", "detail": "ask for fewer, larger shapes and no fur strands",
        "light_lr": "light must come from straight above; or use --mirror on", "symmetry": "the view is probably turned sideways: generate again. Fine only for a creature that is lopsided on purpose"}


def bg_mask(rgb):
    """True where the pixel is the key colour, also when a ground shadow darkens it."""
    c = np.median(np.concatenate([rgb[:6].reshape(-1, 3), rgb[-6:].reshape(-1, 3)]), 0)
    mx = rgb.max(-1); unit = c / max(c.max(), 1)
    if c.max() - c.min() < 90:
        sys.exit("The background is not a flat strong colour. Generate again on flat magenta (or green for pink and purple creatures).")
    # same hue as the key at any brightness, but bright enough not to be the black outline
    return (np.abs(rgb / np.maximum(mx, 1)[..., None] - unit).max(-1) < 0.30) & (mx > 0.30 * c.max())


def width(mask, lum):
    """Dark ring width as % of the longest side."""
    ys, xs = np.where(mask); L = max(np.ptp(ys), np.ptp(xs)) + 1
    d = N.distance_transform_edt(np.pad(mask, 1))[1:-1, 1:-1]; inner = mask & (d > L * .05)
    thr = max(.10, .45 * np.median(lum[inner])) if inner.any() else .13
    k = 0
    while k < L * .09:
        ring = mask & (d > k) & (d <= k + 1)
        if not ring.any() or np.median(lum[ring]) >= thr: break
        k += 1
    return 100 * k / L


def despill(rgb, mask, green):
    """Take the background's tint out of a band along the edge and out of all dark areas, where it shows most."""
    r, g, b = (rgb[..., i] for i in range(3)); near = N.distance_transform_edt(mask) < 8 * UP; t = near | (rgb.max(-1) < 90)
    out = rgb.copy()
    if green: out[..., 1] = np.where(t, np.minimum(g, np.maximum(r, b)), g)
    else:
        over = np.where(t, np.maximum(np.minimum(r, b) - g, 0), 0); out[..., 0] = r - over; out[..., 2] = b - over
    return out


LUM = np.array([.2126, .7152, .0722])


def split(mask, n):
    """Column ranges of the n creatures: cut at the emptiest column near each expected border."""
    W = mask.shape[1]; cols = mask.sum(0); cuts = [0]
    for i in range(1, n):
        a, b = int(W * (i / n - .12)), int(W * (i / n + .12)); low = np.where(cols[a:b] == cols[a:b].min())[0]
        runs = np.split(low, np.where(np.diff(low) > 1)[0] + 1); best = max(runs, key=len)
        if cols[a:b].min() > 0: print(f"WARNING: views {i} and {i+1} touch each other; generate again with more space between them")
        cuts.append(a + int(best.mean()))
    return list(zip(cuts, cuts[1:] + [W]))


def mirror(rgb, mask, mode):
    ys, xs = np.where(mask); best = (0, 0)
    c0 = (xs.min() + xs.max()) / 2
    for c2 in range(int(2 * c0 - .06 * np.ptp(xs)), int(2 * c0 + .06 * np.ptp(xs)) + 1, 2):
        m = np.zeros_like(mask); r = c2 - xs; ok = (r >= 0) & (r < mask.shape[1]); m[ys[ok], r[ok]] = True
        s = (m & mask).sum() / (m | mask).sum()
        if s > best[0]: best = (s, c2)
    s, c2 = best
    if mode == "off" or (mode == "auto" and s < .88): return rgb, mask, s, False
    x = np.arange(mask.shape[1]); src = np.where(x * 2 > c2, np.clip(c2 - x, 0, mask.shape[1] - 1), x)
    out = mask[:, src].copy(); out[:, c2 - x < 0] = False
    return rgb[:, src], out, s, True


def flatten(rgb, passes, r=2 * UP):
    """Kuwahara filter: wipes grain and grime into flat colour areas, keeps edges hard. Black lines are left alone."""
    out = rgb.copy(); k = r + 1
    for _ in range(passes):
        lum = out @ LUM; f = lambda x, o: N.uniform_filter(x, k, origin=o); h = r // 2; best = None
        for o in ((h, h), (h, -h), (-h, h), (-h, -h)):
            var = f(lum * lum, o) - f(lum, o) ** 2; mean = np.stack([f(out[..., i], o) for i in range(3)], -1)
            if best is None: best, res = var, mean
            else: t = var < best; best = np.where(t, var, best); res = np.where(t[..., None], mean, res)
        keep = np.clip((60 - rgb @ LUM) / 25, 0, 1)[..., None]      # 1 on black lines, 0 on fills
        out = rgb * keep + res * (1 - keep)
    return out


def finish(a):
    im = Image.open(a.sheet).convert("RGB"); im = im.resize((im.width * UP, im.height * UP), Image.LANCZOS)
    rgb = np.asarray(im).astype(np.float32); mask = N.binary_opening(~bg_mask(rgb), iterations=UP)
    key = np.median(rgb[:6].reshape(-1, 3), 0); rgb = despill(rgb, mask, key[1] > key[0])
    big, _ = N.label(mask); rim = set(np.unique(np.concatenate([big[2 * UP], big[-2 * UP - 1], big[:, 2 * UP], big[:, -2 * UP - 1]]))) - {0}
    cut = any((big == i).sum() > .01 * mask.sum() for i in rim)
    if cut: print("FAIL the creature is cut off by the edge of the sheet; generate again with more empty margin")
    views = a.views.split(","); os.makedirs(a.out, exist_ok=True); parts = []
    for v, (x0, x1) in zip(views, split(mask, len(views))):
        m = mask[:, x0:x1].copy(); lab, n = N.label(m)
        if n == 0: sys.exit(f"No creature found for {v}")
        size = N.sum(m, lab, range(1, n + 1)); m = np.isin(lab, 1 + np.where(size > .01 * size.max())[0])
        c = rgb[:, x0:x1].copy(); note = ""
        c[~m] = 10       # black outside, so the key colour can't smear inward
        c = flatten(c, a.flatten)
        if v != "east":
            c, m, s, did = mirror(c, m, a.mirror); note = f"symmetry {s:.2f}" + (" -> mirrored" if did else "")
        ys, xs = np.where(m); L = max(np.ptp(ys), np.ptp(xs)) + 1; have = width(m, c @ LUM / 255)
        grow = max(0, (a.outline - have) / 100 * L); pad = int(grow) + 8
        m = np.pad(m, pad); c = np.pad(c, ((pad, pad), (pad, pad), (0, 0)))
        out = N.distance_transform_edt(~m) <= grow if grow >= 1 else m
        rim = out & (N.distance_transform_edt(m) <= 2 * UP)      # everything outside, plus the colour-stained edge
        c[rim] = (10, 10, 12)
        ys, xs = np.where(out); parts.append((v, c[ys.min():ys.max()+1, xs.min():xs.max()+1], out[ys.min():ys.max()+1, xs.min():xs.max()+1]))
        print(f"{v}: outline {have:.1f}% -> {max(have, a.outline):.1f}%  {note}")
    px = np.concatenate([c[m] for _, c, m in parts]); hi, lo = px.max(-1), px.min(-1); fill = hi > 45
    sat = float(((hi - lo) / np.maximum(hi, 1))[fill].mean())
    if sat > a.max_sat:         # same factor for all views, so they stay the same colour
        k = a.max_sat / sat; print(f"colour strength {sat:.2f} -> {a.max_sat:.2f}")
        parts = [(v, (c @ LUM)[..., None] * (1 - k) + c * k, m) for v, c, m in parts]
    # one shared scale, so the creature keeps its size when it turns
    f = a.size * a.fill / max(max(m.shape) for _, _, m in parts); files = []
    for v, c, m in parts:
        w, h = max(1, round(m.shape[1] * f)), max(1, round(m.shape[0] * f))
        # premultiplied, so no key colour bleeds in at the edge
        al = Image.fromarray((m * 255).astype("uint8")).resize((w, h), Image.LANCZOS)
        pm = np.stack([np.asarray(Image.fromarray(c[..., i] * m).resize((w, h), Image.LANCZOS)) for i in range(3)], -1)
        A = np.asarray(al).astype(np.float32); col = np.clip(pm / np.maximum(A, 1)[..., None] * 255, 0, 255) * (A > 0)[..., None]
        t = Image.fromarray(np.dstack([col, A]).round().astype("uint8"), "RGBA")
        cv = Image.new("RGBA", (a.size, a.size)); cv.paste(t, ((a.size - w) // 2, (a.size - h) // 2))
        p = os.path.join(a.out, f"{a.name}_{v}.png"); cv.save(p); files.append(p)
    ok = check(files) and not cut; preview(files, os.path.join(a.out, f"{a.name}_preview.jpg")); return ok


def stats(f):
    a = np.asarray(Image.open(f).convert("RGBA")).astype(float) / 255; m = a[..., 3] > .5
    if m.sum() < 100: return None
    rgb = a[..., :3]; lum = rgb @ LUM; mx = rgb.max(-1); ys, xs = np.where(m); L = max(np.ptp(ys), np.ptp(xs)) + 1
    d = N.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]; body = m & (d > L * .05) & (lum >= .13)
    if body.sum() < 50: body = m
    X = (np.where(body)[1] - xs.min()) / (np.ptp(xs) + 1); v = lum[body]
    g = np.hypot(N.sobel(lum, 0), N.sobel(lum, 1)) / 8; c = m[ys.min():ys.max()+1, xs.min():xs.max()+1]
    key = m & (np.minimum(rgb[..., 0], rgb[..., 2]) - rgb[..., 1] > .45) & (mx > .6)
    return {"outline": width(m, lum), "sat": float(((mx - rgb.min(-1)) / np.maximum(mx, 1e-6))[body].mean()), "bright": float(mx[body].mean()),
            "detail": float((g[body] > .03).mean()), "light_lr": float(v[X < .4].mean() - v[X > .6].mean()) if (X < .4).any() and (X > .6).any() else 0.,
            "symmetry": float((c & c[:, ::-1]).sum() / (c | c[:, ::-1]).sum()), "aspect": np.ptp(xs) / max(1, np.ptp(ys)),
            "touches_edge": bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any()), "key_left": int(key.sum())}


def check(files):
    ok = True
    for f in files:
        s = stats(f)
        if s is None: print("FAIL", f, "almost empty"); ok = False; continue
        side = "_east" in f.lower() or "_west" in f.lower()
        bad = [k for k, (lo, hi) in RANGE.items() if not (side and k in ("symmetry", "light_lr")) and not lo <= round(s[k], 3) <= hi]
        if s["touches_edge"]: bad.append("touches_edge")
        print(("FAIL " if bad else "ok   ") + os.path.basename(f), " ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in s.items()))
        for k in bad: print("     ->", k + ":", HINT.get(k, "leave a margin around the creature"))
        if s["key_left"] > 20: print("     -> look: some strong pink pixels; fine for a pink creature, else leftover background")
        ok &= not bad
    return ok


def preview(files, out):
    """Big view on three ground colours, then the real in-game sizes."""
    ims = [Image.open(f) for f in files]; n = len(ims); W = Image.new("RGB", (n * 256, 256 * 2 + 90), (112, 103, 80)); d = ImageDraw.Draw(W)
    d.rectangle([0, 256, n * 256, 512], fill=(196, 178, 134)); d.rectangle([0, 512, n * 256, 602], fill=(74, 84, 52))
    for i, im in enumerate(ims):
        b = im.resize((256, 256), Image.LANCZOS); W.paste(b, (i * 256, 0), b); W.paste(b, (i * 256, 256), b); x = i * 256 + 6
        for s in (80, 56, 36):
            t = im.resize((s, s), Image.LANCZOS); W.paste(t, (x, 512 + (90 - s) // 2), t); x += s + 8
    W.save(out, quality=92); print("preview:", out)


def selftest():
    with tempfile.TemporaryDirectory() as t:
        im = Image.new("RGB", (900, 300), (255, 0, 255)); d = ImageDraw.Draw(im)
        for i in range(3):
            x = i * 300; d.ellipse([x + 60, 215, x + 240, 262], fill=(150, 0, 150))            # ground shadow must vanish
            d.ellipse([x + 80, 50, x + 220, 240], fill=(10, 10, 10)); d.ellipse([x + 83, 53, x + 217, 237], fill=(120, 105, 90))
        im.save(t + "/s.png")
        a = argparse.Namespace(sheet=t + "/s.png", out=t, name="T", size=256, outline=3.2, fill=.92, flatten=2, max_sat=.42, mirror="auto", views="south,east,north")
        assert finish(a), "a clean sprite must pass"
        for v in VIEWS:
            s = stats(f"{t}/T_{v}.png"); assert 2.6 <= s["outline"] <= 4 and s["key_left"] == 0 and s["symmetry"] > .97 and .68 < s["aspect"] < .8, s
        z = np.zeros((128, 128, 4), "uint8"); z[20:100, 20:100] = (250, 20, 20, 255); Image.fromarray(z).save(t + "/bad_south.png")
        assert not check([t + "/bad_south.png"]), "no outline and full saturation must fail"
        im = Image.new("RGB", (900, 300), (0, 255, 0)); d = ImageDraw.Draw(im)
        for i in range(3): d.ellipse([i * 300 + 80, 50, i * 300 + 220, 240], fill=(10, 14, 10)); d.ellipse([i * 300 + 84, 54, i * 300 + 216, 236], fill=(50, 75, 52))
        im.save(t + "/g.png"); a.sheet, a.name, a.outline = t + "/g.png", "G", 2.7; finish(a)
        px = np.asarray(Image.open(t + "/G_south.png")).astype(int); px = px[px[..., 3] > 200]
        assert (px[:, 1] - px[:, [0, 2]].max(-1)).max() <= 3, "green background must not tint dark areas"
    print("selftest passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); q = p.add_subparsers(dest="cmd", required=True)
    f = q.add_parser("finish"); f.add_argument("sheet"); f.add_argument("--name", required=True); f.add_argument("--out", required=True)
    f.add_argument("--size", type=int, default=256); f.add_argument("--outline", type=float, default=2.7); f.add_argument("--fill", type=float, default=.92)
    f.add_argument("--flatten", type=int, default=2, help="0 = keep the surface as generated")
    f.add_argument("--max-sat", type=float, default=.42, help="colour strength cap; 1 = off")
    f.add_argument("--mirror", choices=["auto", "on", "off"], default="auto"); f.add_argument("--views", default=",".join(VIEWS))
    c = q.add_parser("check"); c.add_argument("paths", nargs="+"); q.add_parser("selftest"); a = p.parse_args()
    if a.cmd == "selftest": selftest()
    elif a.cmd == "finish": sys.exit(0 if finish(a) else 1)
    else: sys.exit(0 if check([f for x in a.paths for f in (sorted(glob.glob(x + "/*.png")) if os.path.isdir(x) else [x])]) else 1)
