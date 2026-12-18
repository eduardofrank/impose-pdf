"""Render one of the install films to an MP4, or to one still per scene.

The film is an HTML page whose every frame is a function of time:
`render(t)` lays out what is on screen at t seconds, and `window.ready`
resolves to the film's length once its fonts are in. This drives the page
in headless Chrome, screenshots it thirty times a simulated second, and
pipes the frames to ffmpeg -- so a slow machine renders slowly, but never
drops or doubles a frame.

Not part of impose and not in its gate's dependencies. It needs Google
Chrome installed, and, in a virtual environment of its own:

    python -m venv .venv && .venv/bin/pip install playwright imageio-ffmpeg
    .venv/bin/python render.py film.html installing-impose-on-linux.mp4
    .venv/bin/python render.py film-gentoo.html --stills stills/

imageio-ffmpeg brings its own ffmpeg binary, so nothing is installed
system-wide; playwright drives the Chrome already on the machine, so no
browser is downloaded either.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

FPS = 30


def open_film(playwright, film):
    """The film loaded at 1920x1080, its fonts in, and its length in seconds."""
    browser = playwright.chromium.launch(channel="chrome")
    page = browser.new_page(
        viewport={"width": 1920, "height": 1080}, device_scale_factor=1
    )
    page.goto(film.resolve().as_uri())
    return browser, page, page.evaluate("window.ready")


def stills(film, out_dir):
    """One PNG per scene, taken just before it fades: what to check layout on."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser, page, total = open_film(playwright, film)
        ends = page.evaluate(
            "[...document.querySelectorAll('.scene')].map(s => s._t0 + s._dur - 0.6)"
        )
        for number, moment in enumerate(ends, start=1):
            page.evaluate(f"render({moment})")
            page.screenshot(path=str(out_dir / f"scene{number:02d}.png"))
        browser.close()
    print(f"{len(ends)} scenes, {total:.1f} s, stills in {out_dir}")
    return 0


def video(film, out_path):
    """Every frame, in order, encoded as H.264 at constant quality."""
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-y",
        "-loglevel",
        "error",
        "-f",
        "image2pipe",
        "-framerate",
        str(FPS),
        "-c:v",
        "png",
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    with sync_playwright() as playwright:
        browser, page, total = open_film(playwright, film)
        frames = int(total * FPS) + 1
        started = time.monotonic()
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            assert encoder.stdin is not None
            for frame in range(frames):
                page.evaluate(f"render({frame / FPS})")
                encoder.stdin.write(page.screenshot(type="png"))
                if frame % 900 == 0:
                    print(f"frame {frame} of {frames}", flush=True)
            encoder.stdin.close()
            encoder.wait()
        browser.close()
    print(
        f"{frames} frames, {total:.1f} s of film, "
        f"rendered in {time.monotonic() - started:.0f} s"
    )
    return encoder.returncode


def main():
    """Stills or a video, from the command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("film", type=Path, help="the film's HTML page")
    parser.add_argument("out", type=Path, nargs="?", help="the MP4 to write")
    parser.add_argument("--stills", type=Path, metavar="DIR", help="stills instead")
    args = parser.parse_args()
    if args.stills:
        return stills(args.film, args.stills)
    if not args.out:
        parser.error("say where the MP4 goes, or ask for --stills")
    return video(args.film, args.out)


if __name__ == "__main__":
    sys.exit(main())
