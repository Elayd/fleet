"""Run only in the evidence image. See EVIDENCE.md."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading
from PIL import Image
from evidence import capture


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        if self.path == "/after":
            self.wfile.write(b"""<button onclick="this.remove();document.body.style.background='lime'">Go</button>""")
        else:
            self.wfile.write(b"<body style='background:blue'></body>")


with TemporaryDirectory() as tmp:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    dest = Path(tmp)
    ref = dest / "frame.png"
    Image.new("RGB", (480, 320), "lime").save(ref)
    cfg = dict(before=url, after=url + "/after", actions={"after": [["click", "button"]]})
    assert capture(cfg, ref, dest)["different_pixels"] == 0
    assert Image.open(dest / "before.png").getpixel((0, 0)) == (0, 0, 255)
    info = json.loads(subprocess.check_output(
        ["ffprobe", "-loglevel", "error", "-show_streams", "-of", "json", str(dest / "flow.mp4")]))
    stream = info["streams"][0]
    assert stream["codec_name"] == "h264" and stream["pix_fmt"] == "yuv420p"
    print("OK", stream["codec_name"], stream["duration"])
    server.shutdown()
