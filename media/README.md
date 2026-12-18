# Media

Two animations of the Linux half of [INSTALL.md](../INSTALL.md), each about
four minutes long, 1920×1080, H.264, without sound:

| file | what |
|---|---|
| `installing-impose-on-linux.mp4` | Debian's `apt`, from a bare machine to a folder under systemd |
| `installing-impose-on-gentoo.mp4` | the same on Gentoo, with `emerge`, on a systemd profile |

The outputs they show are real, captured for INSTALL.md. The systemd steps,
and in the Gentoo film every Gentoo command, were not run on the machine
that made them; INSTALL.md says the same.

## Rebuilding them

`source/` is what they are made from:

- `film.html` and `film-gentoo.html`, one page per film. Every frame is a
  function of time: `render(t)` draws the scene on screen at `t` seconds.
  Open one in a browser to read it; the text on screen is in its HTML.
- `render.py`, which drives the page in headless Chrome, screenshots it 30
  times a simulated second, and encodes the frames with ffmpeg.

```bash
cd media/source
python -m venv .venv && .venv/bin/pip install playwright imageio-ffmpeg
.venv/bin/python render.py film.html --stills stills/        # check the layout first
.venv/bin/python render.py film.html ../installing-impose-on-linux.mp4
```

It needs Google Chrome installed. Nothing else is installed system-wide:
imageio-ffmpeg brings its own ffmpeg, and playwright drives the Chrome
already there. A full film took about six minutes to render here. None of
this is part of impose or its gate's dependencies.
