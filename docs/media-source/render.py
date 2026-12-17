"""Renders the stills, the video and its preview from stage.html. Needs ffmpeg, and build/ filled by states.py."""
import functools
import http.server
import subprocess
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

HERE = Path(__file__).resolve().parent
IMAGES, VIDEO = HERE.parent / "images", HERE.parent / "video" / "agent-ops-tour.mp4"
FPS = 30


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def frame(page):
    for attempt in range(10):  # Chrome refuses a picture when the computer is short of memory for a moment
        try:
            return page.screenshot(type="jpeg", quality=95)
        except Error:
            if attempt == 9:
                raise
            time.sleep(2)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(HERE)))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/stage.html"

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")

    def open_stage(**kw):
        page = browser.new_page(**kw)
        page.on("pageerror", lambda e: sys.exit(f"stage.html: {e}"))
        page.goto(url)
        page.evaluate("ready")
        return page

    if "video" not in sys.argv:
        for what, name in (("banner", "agent-ops-banner"), ("diagram", "how-it-works"), ("terminal", "setup-terminal")):
            page = open_stage(viewport={"width": 1920, "height": 1080}, device_scale_factor=1.5)
            w, h = page.evaluate(f"still('{what}')")
            page.set_viewport_size({"width": w, "height": h})
            page.screenshot(path=IMAGES / f"{name}.png")
    page = open_stage(viewport={"width": 1920, "height": 1080})
    total = page.evaluate("total")
    print("seconds", total, "scenes start", page.evaluate("starts"))
    if "check" in sys.argv:  # a few frames to look at, instead of the whole video
        for t in map(float, sys.argv[sys.argv.index("check") + 1:]):
            page.evaluate(f"render({t})")
            page.screenshot(path=HERE / "build" / f"check-{t:g}.jpg", type="jpeg")
    if "video" in sys.argv:
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-",
                               "-c:v", "libx264", "-crf", "21", "-preset", "medium", "-threads", "4", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(VIDEO)],
                              stdin=subprocess.PIPE)
        for n in range(int(total * FPS)):
            page.evaluate(f"render({n / FPS})")
            ff.stdin.write(frame(page))
        ff.stdin.close()
        if ff.wait():
            sys.exit("ffmpeg failed")
        # The README shows this short loop, because GitHub does not play a video that sits in the repository.
        clips = [(0.8, 3.6, 1), (23, 43, 5), (47, 52.8, 2), (56, 61, 2), (66, 72, 2), (76, 81.5, 2)]
        cut = "".join(f"[0:v]trim={a}:{b},setpts=(PTS-STARTPTS)/{speed}[c{i}];" for i, (a, b, speed) in enumerate(clips))
        joined = "".join(f"[c{i}]" for i in range(len(clips)))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(VIDEO), "-filter_complex",
                        f"{cut}{joined}concat=n={len(clips)},fps=10,scale=960:-1:flags=lanczos,split[a][b];"
                        "[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
                        str(IMAGES / "agent-ops-tour.gif")], check=True)
