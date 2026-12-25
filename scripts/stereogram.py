#!/usr/bin/env python3
"""Animated and still stereograms (autostereograms) for parallel viewing.

  python3 stereogram.py make --demo knot --style gem --color synthwave
  python3 stereogram.py make --depth depth.png --style foil --color sunset
  python3 stereogram.py make --demo ball --video
  python3 stereogram.py make --scene my_scene.py --video
  python3 stereogram.py check stereogram-out/<name>
  python3 stereogram.py list | chart | doctor
"""
import os
import sys

sys.dont_write_bytecode = True                      # never write into the skill folder
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import argparse
import glob
import importlib.util
import json
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
except ImportError as e:
    sys.exit(f"missing Python package: {e.name}. This skill needs numpy and Pillow.")

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)

import checks
import engine
import palettes
import sources
import textures

# glare tuning already measured for the built-in pairs (None = the palette's own tone spread)
TUNED = {("gem", "synthwave"): None, ("gem", "sunset"): None, ("gem", "night"): None, ("gem", "jewel"): None,
         ("crystal", "synthwave"): 0.2081, ("crystal", "sunset"): None, ("crystal", "night"): 0.2081,
         ("crystal", "jewel"): 0.201,
         ("foil", "synthwave"): None, ("foil", "sunset"): None, ("foil", "night"): None, ("foil", "jewel"): None}
SHADE_DEFAULT = {("crystal", "sunset"): 0.47}      # fine grain + warm colours: full light shows bands
DEFAULT_LOOP = 150                                 # 150 frames at 60 fps = a 2.5 s loop


def texture_function(style):
    """A built-in style name, or a path to a .py file that defines make(h, w, seed)."""
    if style in textures.STYLES:
        return textures.STYLES[style][0]
    if style.endswith(".py") and os.path.isfile(style):
        name = "custom_texture_" + os.path.splitext(os.path.basename(style))[0]
        spec = importlib.util.spec_from_file_location(name, style)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.make
    sys.exit(f"unknown style '{style}'. Built in: {', '.join(textures.STYLES)} (or a path to a .py file)")


def one_frame(job):
    """Worker: depth + texture + palette -> one stereogram, saved without any overlay."""
    index, number, src, opt, pal = job
    z, light = sources.load_frame(src, index, opt["shade"], opt["invert"], opt["strength"])
    zz = engine.prepare_depth(z, opt["cross"])
    tex = texture_function(opt["style"])(engine.HEIGHT, engine.P_FAR, opt["seed"] * 1000 + index % opt["loop"])
    img = engine.render(zz, light, tex, pal, opt["shade_strength"], opt["cross"])
    Image.fromarray(img).save(os.path.join(opt["out"], "frames", f"s_{number:04d}.png"))
    truth = 1 - z if opt["cross"] else z
    Image.fromarray((np.clip(truth, 0, 1) * 65535 + 0.5).astype(np.uint16)).save(
        os.path.join(opt["out"], "depth", f"d_{number:04d}.png"))
    return number


def tune_frame(job):
    index, src, opt, pal = job
    z, light = sources.load_frame(src, 0, opt["shade"], opt["invert"], opt["strength"])
    tex = texture_function(opt["style"])(engine.HEIGHT, engine.P_FAR, opt["seed"] * 1000 + 15 + index)
    return engine.render(engine.prepare_depth(z, opt["cross"]), light, tex, pal, opt["shade_strength"], opt["cross"])


def palette_for(args, src, opt, root, pool):
    """Build the colour table, with the tone spread tuned so that the glare hits its target."""
    custom = None
    if args.colors:
        custom = [c.strip() for c in args.colors.split(",") if c.strip()]
        if not custom or not all(palettes.HEX.fullmatch(c) for c in custom):
            sys.exit('--colors expects "#RRGGBB,#RRGGBB,..." (top to bottom; optional position: #RRGGBB@0.5)')
    elif args.color not in palettes.PALETTES:
        sys.exit(f"unknown colour '{args.color}'. Built in: {', '.join(palettes.PALETTES)} (or use --colors)")
    tone, rows, spread = palettes.definition(args.color, custom, args.tone)
    if args.spread:
        return palettes.build(tone, rows, args.spread)
    pair = (args.style, None if custom else args.color)
    if pair in TUNED and not args.retune:
        return palettes.build(tone, rows, TUNED[pair] or spread)
    cache_file = os.path.join(root, ".tuning.json")
    cache = json.load(open(cache_file)) if os.path.exists(cache_file) else {}
    style_id = args.style if args.style in textures.STYLES else f"{os.path.abspath(args.style)}@{os.path.getmtime(args.style)}"
    key = f"{style_id}|{','.join(custom) + '|' + tone if custom else args.color}"
    if key not in cache or args.retune:
        pal = palettes.build(tone, rows, spread)
        imgs = list(pool.map(tune_frame, [(i, src, opt, pal) for i in range(4)]))
        measured = float(np.mean([checks.glare(a, b) for a, b in zip(imgs, imgs[1:])]))
        cache[key] = spread if abs(measured - palettes.TARGET) <= 1.5 else round(spread * palettes.TARGET / measured, 4)
        print(f"glare tuning: measured {measured:.1f}, target {palettes.TARGET}, tone spread {cache[key]}", flush=True)
        os.makedirs(root, exist_ok=True)
        json.dump(cache, open(cache_file, "w"), indent=1)
    return palettes.build(tone, rows, cache[key])


def overlay(signature, dots, cross):
    """Transparent 1920x1080 layer: optional signature band and fixation dots."""
    w, h = engine.WIDTH, engine.HEIGHT
    period = round(engine.P_FAR * (engine.RATIO if cross else 1))
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if signature:
        band = round(h * 0.041)
        size = round(band * 0.55)
        while True:
            try:
                font = ImageFont.load_default(size)
            except TypeError:                       # very old Pillow
                font = ImageFont.load_default()
                break
            if font.getlength(signature) <= period * 0.86 or size <= 6:
                break
            size -= 1
        d.rectangle((0, h - band, w, h), fill=(10, 9, 13, 255))
        half = font.getlength(signature) / 2
        n = w // period + 2
        for k in range(-n, n):                      # repeated at the far period so it never looks doubled
            x = w / 2 + (k + 0.5) * period
            if x - half >= 4 and x + half <= w - 4:
                d.text((x, h - band / 2), signature, font=font, fill=(232, 228, 238, 255), anchor="mm")
    if dots:
        for cx in (w // 2 - period // 2, w // 2 + period - period // 2):
            d.rectangle((cx - 7, 28, cx + 6, 41), fill=(0, 0, 0, 255))
            d.rectangle((cx - 4, 31, cx + 3, 38), fill=(255, 255, 255, 255))
    return im


def blender_path():
    for c in (os.environ.get("BLENDER"), shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender"):
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def render_scene(blender, scene, passes, loop, frames):
    runner = os.path.join(SCRIPTS, "blender", "run_scene.py")
    if scene == "suzanne":
        scene = os.path.join(SCRIPTS, "blender", "demo_scene.py")
    if not os.path.isfile(scene):
        sys.exit(f"scene script not found: {scene}")
    cmd = [blender, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1", "-P", runner, "--",
           "--scene", os.path.abspath(scene), "--out", passes, "--loop", str(loop), "--frames", ",".join(map(str, frames))]
    print(f"rendering {len(frames)} frame(s) x 3 passes in Blender ...", flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("Blender failed:\n" + "\n".join((r.stdout + r.stderr).splitlines()[-30:]))


def default_workers():
    """Each worker needs about 1.3 GB."""
    n = max(1, min(6, (os.cpu_count() or 4) - 2))
    try:
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
        n = max(1, min(n, int(ram // 3)))
    except (AttributeError, ValueError, OSError):
        n = min(n, 2)
    return n


def measure(out, numbers, cross):
    results = []
    for n in numbers:
        img = np.asarray(Image.open(os.path.join(out, "frames", f"s_{n:04d}.png")).convert("RGB"))
        depth = engine.load_gray(os.path.join(out, "depth", f"d_{n:04d}.png"))
        r = checks.accuracy(img, depth, cross)
        results.append(r)
        print(f"  frame {n}: correct depth whole {r['whole']:.1f}% | subject {r['subject']:.1f}% | "
              f"left/middle/right {' / '.join(f'{t:.1f}' for t in r['thirds'])}")
    whole = min(r["whole"] for r in results)
    subject = min(r["subject"] for r in results)
    ok = whole >= checks.GATE and not subject < checks.GATE
    print(f"decode check: {'PASS' if ok else 'BELOW GATE'} (worst whole {whole:.1f}%, worst subject {subject:.1f}%, "
          f"gate {checks.GATE:.0f}%)")
    if not ok:
        print("hint: errors usually sit at steep depth steps, thin parts and spiky outlines. Try --depth-strength 0.8, "
              "a softer depth map, or a bigger and rounder subject (references/troubleshooting.md).")
    return ok


def check(out):
    frames = sorted(glob.glob(os.path.join(out, "frames", "s_*.png")))
    if not frames:
        sys.exit(f"no frames in {out}/frames")
    info = os.path.join(out, "info.json")
    cross = json.load(open(info)).get("cross", False) if os.path.exists(info) else False
    nums = [int(os.path.basename(f)[2:-4]) for f in frames]
    picks = sorted({nums[0], nums[len(nums) // 3], nums[2 * len(nums) // 3]})
    measure(out, picks, cross)
    if len(frames) > 1:
        load = lambda f: np.asarray(Image.open(f).convert("RGB"))
        step = max(1, len(frames) // 12)
        normal = np.mean([checks.glare(load(frames[i]), load(frames[i + 1])) for i in range(0, len(frames) - 1, step)])
        seam = checks.glare(load(frames[-1]), load(frames[0]))
        print(f"glare between frames {normal:.1f} (tuned for about {palettes.TARGET}) | loop seam {seam:.1f}")


def make(args):
    root = os.path.abspath(args.out)
    if os.path.commonpath([os.path.realpath(root), os.path.realpath(SKILL)]) == os.path.realpath(SKILL):
        sys.exit("refusing to write inside the skill folder: run from your own folder or pass --out")
    video = args.video
    if video and not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is needed for video. Install it, or make a still (leave out --video).")

    if args.scene and not blender_path():
        print("Blender was not found (PATH, /Applications, or the BLENDER variable). "
              "FALLING BACK to the built-in demo 'knot'; your scene was NOT rendered. "
              "Without Blender you can also use --depth with your own depth map.", flush=True)
        args.scene, args.demo = None, "knot"

    label = args.demo or os.path.splitext(os.path.basename(os.path.normpath(args.scene or args.depth)))[0]
    color_id = args.color if not args.colors else "custom-" + "".join(
        c.strip()[1:4].lower() for c in args.colors.split(","))
    style_id = os.path.splitext(os.path.basename(args.style))[0]
    name = args.name or f"{label}-{style_id}-{color_id}" + ("-cross" if args.cross else "")
    out = os.path.join(root, name)

    loop = args.loop or DEFAULT_LOOP
    if args.demo:
        src = {"kind": "demo", "name": args.demo, "loop": loop}
        if args.demo not in sources.DEMOS:
            sys.exit(f"unknown demo '{args.demo}'. Available: {', '.join(sources.DEMOS)}")
        count = loop
    elif args.depth:
        src = sources.open_source(args.depth)
        count = len(src["files"])
        if video and count == 1:
            count = loop                            # one depth map, fresh texture every frame
        loop = args.loop or count
    else:
        passes = os.path.join(out, "passes")
        wanted = list(range(1, loop + 1)) if video else [args.frame]
        if not args.reuse_passes:
            shutil.rmtree(passes, ignore_errors=True)
            render_scene(blender_path(), args.scene, passes, loop, wanted)
        src = sources.open_source(passes)
        count = loop

    if video:
        indices = list(range(count))
    else:
        if not 1 <= args.frame <= count:
            sys.exit(f"--frame must be between 1 and {count}")
        indices = [args.frame - 1]
    src = sources.prepare(src)

    # Rendered light passes are used by default. Without them the picture stays flat (cleanest);
    # --shade asks for a light derived from the depth.
    if args.shade is not None:
        shade_strength = args.shade
    elif src["kind"] == "passes":
        shade_strength = SHADE_DEFAULT.get((args.style, None if args.colors else args.color), 1.0)
    else:
        shade_strength = 0.0
    opt = dict(style=args.style, seed=args.seed, loop=loop, cross=args.cross, shade=shade_strength > 0,
               shade_strength=shade_strength, invert=args.invert_depth, strength=args.depth_strength, out=out)
    texture_function(args.style)                    # fail early on a bad style
    for sub in ("frames", "depth"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
        for old in glob.glob(os.path.join(out, sub, "[sd]_[0-9]*.png")):
            os.remove(old)
    json.dump({"cross": args.cross}, open(os.path.join(out, "info.json"), "w"))

    workers = args.workers or default_workers()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pal = palette_for(args, src, opt, root, pool)
        z_job = [(i, i + 1, src, opt, pal) for i in indices]     # a lone rendered frame is found by modulo
        done = 0
        for _ in pool.map(one_frame, z_job):
            done += 1
            if done % 25 == 0 or done == len(z_job):
                print(f"  {done}/{len(z_job)} frames", flush=True)

    layer = overlay(args.signature, args.dots, args.cross) if args.signature or args.dots else None
    numbers = sorted(int(os.path.basename(f)[2:-4]) for f in glob.glob(os.path.join(out, "frames", "s_*.png")))
    if video:
        one = os.path.join(out, f"{name}.mp4")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(args.fps), "-start_number", "1",
               "-i", os.path.join(out, "frames", "s_%04d.png")]
        if layer:
            layer.save(os.path.join(out, "overlay.png"))
            cmd += ["-i", os.path.join(out, "overlay.png"), "-filter_complex", "[0][1]overlay"]
        cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", one]
        subprocess.run(cmd, check=True)
        print(f"loop video: {one}  ({len(numbers) / args.fps:.2f} s at {args.fps} fps)")
        if args.repeat > 1:
            long = os.path.join(out, f"{name}-x{args.repeat}.mp4")
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-stream_loop", str(args.repeat - 1),
                            "-i", one, "-c", "copy", "-movflags", "+faststart", long], check=True)
            print(f"repeated:   {long}")
    else:
        img = Image.open(os.path.join(out, "frames", f"s_{numbers[0]:04d}.png")).convert("RGBA")
        if layer:
            img = Image.alpha_composite(img, layer)
        png, jpg = os.path.join(out, f"{name}.png"), os.path.join(out, f"{name}.jpg")
        img.convert("RGB").save(png)
        img.convert("RGB").save(jpg, quality=95, subsampling=0)
        print(f"still: {png}\n       {jpg}")
        print("note: show it at full size. Downscaling or heavy JPEG compression can destroy the hidden depth.")
    if not args.no_check:
        picks = sorted({numbers[0], numbers[len(numbers) // 3], numbers[2 * len(numbers) // 3]})
        measure(out, picks, args.cross)


def listing():
    print("styles (texture)")
    for k, v in textures.STYLES.items():
        print(f"  {k:10s} {v[1]}")
    print("colours (palette)")
    for k in palettes.PALETTES:
        print(f"  {k:10s} {palettes.DESCRIPTIONS[k]}")
    print('  or any:    --colors "#RRGGBB,#RRGGBB,..." (top to bottom) with --tone dark|medium|bright')
    print("built-in demos (no Blender needed)")
    for k, v in sources.DEMOS.items():
        print(f"  {k:10s} {v}")


def doctor():
    print(f"python  {sys.version.split()[0]}\nnumpy   {np.__version__}\nPillow  {Image.__version__}")
    print(f"ffmpeg  {shutil.which('ffmpeg') or 'not found (needed for video only)'}")
    print(f"Blender {blender_path() or 'not found (needed for --scene only; --demo and --depth work without it)'}")


def chart(path):
    """Styles x colours, cut from real 1:1 output of the knot demo."""
    z, light = sources.load_frame({"kind": "demo", "name": "knot", "loop": DEFAULT_LOOP}, 0, shade=False)
    zz = engine.prepare_depth(z)
    cw, ch, left, head = 456, 300, 150, 56
    styles, colors = list(textures.STYLES), list(palettes.PALETTES)
    sheet = Image.new("RGB", (left + cw * len(colors), head + ch * len(styles)), (18, 16, 22))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(28)
    except TypeError:
        font = ImageFont.load_default()
    for j, c in enumerate(colors):
        d.text((left + cw * j + cw / 2, head / 2), c, font=font, fill=(235, 232, 240), anchor="mm")
    for i, s in enumerate(styles):
        d.text((left / 2, head + ch * i + ch / 2), s, font=font, fill=(235, 232, 240), anchor="mm")
        tex = textures.STYLES[s][0](engine.HEIGHT, engine.P_FAR, 7000)
        for j, c in enumerate(colors):
            tone, rows, spread = palettes.definition(c)
            img = engine.render(zz, light, tex, palettes.build(tone, rows, TUNED[(s, c)] or spread))
            sheet.paste(Image.fromarray(img[330:330 + ch, 620:620 + cw - 6]), (left + cw * j, head + ch * i + 3))
    sheet.save(path, quality=90)
    print(f"chart: {os.path.abspath(path)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    m = sub.add_parser("make", help="make a still or a looping video")
    g = m.add_mutually_exclusive_group(required=True)
    g.add_argument("--demo", help="built-in depth: " + ", ".join(sources.DEMOS))
    g.add_argument("--depth", help="depth image (white = near), folder of depth frames, or folder with depth/ shade/ rim/")
    g.add_argument("--scene", help="Blender scene script, or 'suzanne' for the bundled one")
    m.add_argument("--style", default="gem", help="gem, crystal, foil, or a .py file with make(h, w, seed)")
    m.add_argument("--color", default="synthwave", help=", ".join(palettes.PALETTES))
    m.add_argument("--colors", help='custom hex colours, top to bottom: "#5B2EC0,#F43F8E,#FF9F1C"')
    m.add_argument("--tone", default="medium", choices=list(palettes.TONES), help="brightness of --colors")
    m.add_argument("--video", action="store_true", help="looping video instead of a still")
    m.add_argument("--loop", type=int, help=f"frames per loop (default {DEFAULT_LOOP}; for frame folders: their count)")
    m.add_argument("--frame", type=int, default=1, help="which frame of the sequence a still shows")
    m.add_argument("--fps", type=int, default=60)
    m.add_argument("--repeat", type=int, default=1, help="also write a file with the loop repeated N times")
    m.add_argument("--crf", type=int, default=21, help="video quality (lower = better and bigger)")
    m.add_argument("--cross", action="store_true", help="for cross-eyed viewing (depth inverted)")
    m.add_argument("--dots", action="store_true", help="two fixation dots near the top")
    m.add_argument("--signature", default="", help="text repeated in a band along the bottom (off by default)")
    m.add_argument("--shade", type=float, help="light strength 0..1. Default: full for rendered passes (--scene), off for --demo/--depth")
    m.add_argument("--invert-depth", action="store_true", help="the depth map has black = near")
    m.add_argument("--depth-strength", type=float, default=1.0, help="multiply the depth (0.8 = flatter)")
    m.add_argument("--seed", type=int, default=7)
    m.add_argument("--spread", type=float, help="set the tone spread by hand (skips glare tuning)")
    m.add_argument("--retune", action="store_true", help="measure the glare again for this style + colour")
    m.add_argument("--reuse-passes", action="store_true", help="--scene: keep the passes already rendered")
    m.add_argument("--no-check", action="store_true", help="skip the decode check")
    m.add_argument("--workers", type=int)
    m.add_argument("--name", help="name of the output folder and files")
    m.add_argument("--out", default="stereogram-out", help="output root (default ./stereogram-out)")
    c = sub.add_parser("check", help="decode check of an output folder")
    c.add_argument("folder")
    sub.add_parser("list", help="styles, colours, demos")
    sub.add_parser("doctor", help="what is installed")
    h = sub.add_parser("chart", help="picture of every style x colour")
    h.add_argument("--out", default="stereogram-styles.jpg")
    a = ap.parse_args()
    if a.command == "make":
        make(a)
    elif a.command == "check":
        check(a.folder)
    elif a.command == "list":
        listing()
    elif a.command == "doctor":
        doctor()
    else:
        chart(a.out)


if __name__ == "__main__":
    main()
