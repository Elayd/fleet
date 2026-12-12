#!/usr/bin/env python3
"""Save Fleet UI evidence from two running test services and a 1x Figma PNG."""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlparse


def label(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", value):
        raise argparse.ArgumentTypeError("expected a repository name or ticket ID")
    return value


def service(value):
    u = urlparse(value)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise argparse.ArgumentTypeError("expected an HTTP(S) URL without credentials")
    return value


def actions(path):
    if not path:
        return {}
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or set(data) - {"before", "after"}:
        raise ValueError("actions must contain before and/or after")
    for steps in data.values():
        if not isinstance(steps, list):
            raise ValueError("expected action list")
        for a in steps:
            if (not isinstance(a, list) or not a or a[0] not in ("click", "fill", "press", "wait")
                    or len(a) != (3 if a[0] in ("fill", "press") else 2)
                    or not all(isinstance(part, str) for part in a)):
                raise ValueError("invalid action, see EVIDENCE.md")
    return data


def visit(browser, cfg, name, size, dest):
    options = dict(viewport=size, device_scale_factor=1, reduced_motion="reduce")
    if name == "after":
        options.update(record_video_dir="/tmp/video", record_video_size=size)
    context = browser.new_context(**options)
    page = context.new_page()
    page.set_default_timeout(20000)
    try:
        response = page.goto(cfg[name], wait_until="load")
        if not response or not response.ok:
            raise RuntimeError(f"{name} service failed to load")
        for action, selector, *args in cfg["actions"].get(name, []):
            page.wait_for_timeout(400)
            target = page.locator(selector)
            if action == "wait":
                target.wait_for(state="visible")
            else:
                getattr(target, action)(*args)
        page.evaluate("""async () => {
          await Promise.race([
            Promise.all([document.fonts.ready,
              ...Array.from(document.images).filter(i => i.loading !== 'lazy').map(i => i.decode())]),
            new Promise((_, reject) => setTimeout(() => reject(Error('assets timed out')), 15000))
          ])
        }""")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(dest / f"{name}.png"), animations="disabled")
    finally:
        context.close()
    if name == "after":
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(page.video.path()),
                        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(dest / "flow.mp4")], check=True)


def capture(cfg, reference, dest):
    from PIL import Image, ImageChops
    from playwright.sync_api import sync_playwright
    with Image.open(reference, formats=["PNG"]) as source:
        w, h = source.size
        if not (32 <= w <= 5000 and 32 <= h <= 5000):
            raise ValueError("expected 1x frame dimensions between 32 and 5000")
        frame = source.convert("RGBA")
        ref = Image.new("RGB", source.size, "white")
        ref.paste(frame, mask=frame.getchannel("A"))
    ref.save(dest / "figma.png")
    viewport = {"width": w, "height": h}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/chromium")
        try:
            for name in ("before", "after"):
                visit(browser, cfg, name, viewport, dest)
        finally:
            browser.close()
    with Image.open(dest / "after.png") as actual:
        if actual.size != ref.size:
            raise ValueError("frame and browser dimensions differ")
        diff = ImageChops.difference(actual.convert("RGB"), ref)
    red, green, blue = diff.split()
    mask = ImageChops.lighter(ImageChops.lighter(red, green), blue).point([0] + [255]*255)
    mismatch = mask.histogram()[255]
    Image.composite(Image.new("RGB", ref.size, "magenta"), ref, mask).save(dest / "diff.png")
    result = {"viewport": viewport, "different_pixels": mismatch,
              "percent": 100 * mismatch / (w*h)}
    (dest / "comparison.json").write_text(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "ticket"):
        parser.add_argument("--" + name, type=label, required=True)
    for name in ("before", "after"):
        parser.add_argument("--" + name, type=service, required=True)
    parser.add_argument("--figma", type=Path, required=True)
    parser.add_argument("--actions", type=Path)
    parser.add_argument("--step", action="append", required=True, help="manual check, repeat as needed")
    parser.add_argument("--network", type=label, default="bridge")
    parser.add_argument("--accept-diff", action="store_true", help="only after explicit approval")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    if args.network == "host":
        parser.error("use a dedicated test network")
    if not args.figma.is_file():
        parser.error("export the approved Figma frame as a PNG first")
    cfg = dict(before=args.before, after=args.after, actions=actions(args.actions))
    root = Path.home() / "Documents" / "Fleet" / args.repo / args.ticket
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        out = stage / "output"
        out.mkdir()
        shutil.copyfile(args.figma, stage / "reference.png")
        shutil.copyfile(Path(__file__).resolve(), stage / "evidence.py")
        (stage / "input.json").write_text(json.dumps(cfg))
        from lane import external_slot
        with external_slot():
            subprocess.run(["docker", "run", "--pull=never", "--rm", "--init", "--read-only",
                            "--tmpfs", "/tmp:rw,exec,nosuid,size=768m", "--shm-size=256m",
                            "--cap-drop=ALL", "--security-opt=no-new-privileges",
                            "--cpus=2", "--memory=2g", "--network", args.network,
                            "--user", f"{os.getuid()}:{os.getgid()}",
                            "-v", f"{stage}:/input:ro", "-v", f"{out}:/output:rw",
                            "fleet-evidence:local", "python", "/input/evidence.py", "_capture"], check=True)
        for name in ("before.png", "after.png", "figma.png", "diff.png", "flow.mp4", "comparison.json"):
            file = out / name
            if file.is_symlink() or not file.is_file() or file.stat().st_size == 0:
                raise RuntimeError(f"missing evidence: {name}")
        result = json.loads((out / "comparison.json").read_text())
        delta = result["different_pixels"]
        status = ("accepted by user" if args.accept_diff else "needs review") if delta else "exact match"
        guide = [f"# Manual checks for {args.ticket}", "",
                 f"Use Chromium at {result['viewport']['width']} × {result['viewport']['height']} pixels.",
                 "", *[f"{i}. {step}" for i, step in enumerate(args.step, 1)], "",
                 f"Figma comparison — {delta} differing pixels ({result['percent']:.5f}%), {status}.",
                 "Magenta marks differences in diff.png. Inspect flow.mp4 and compare before.png with after.png."]
        (out / "manual.md").write_text("\n".join(guide) + "\n")
        dest = root / datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        out.rename(dest)
    print(f"{dest} — {status}")
    if sys.platform == "darwin" and not args.no_open:
        subprocess.run(["open", str(dest)], check=True)
    return 2 if delta and not args.accept_diff else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["_capture"] and Path("/.dockerenv").exists():
        capture(json.loads(Path("/input/input.json").read_text()), Path("/input/reference.png"), Path("/output"))
    else:
        try:
            sys.exit(main())
        except (ValueError, OSError, subprocess.CalledProcessError, RuntimeError) as error:
            sys.exit(f"Fleet evidence failed: {error}")
