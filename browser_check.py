"""Check local layouts using an isolated Chrome and its debugging protocol."""
import argparse
import base64
import json
import os
import secrets
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit


class ChromeSocket:
    """Minimal local WebSocket client for Chrome's text protocol."""
    def __init__(self, url):
        parts = urlsplit(url)
        if parts.hostname != "127.0.0.1":
            raise ValueError("Expected a loopback debugger")
        self.sock = socket.create_connection((parts.hostname, parts.port), timeout=10)
        self.reader = self.sock.makefile("rb")
        key = base64.b64encode(secrets.token_bytes(16)).decode()
        request = (f"GET {parts.path} HTTP/1.1\r\nHost: {parts.netloc}\r\n"
                   f"Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                   "Sec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(request.encode())
        status = self.reader.readline()
        if b" 101 " not in status:
            raise RuntimeError("Chrome debugger refused connection")
        while self.reader.readline() not in (b"\r\n", b""):
            pass
        self.sequence = 0

    def send(self, payload, opcode=1):
        mask = secrets.token_bytes(4)
        length = len(payload)
        header = bytes([0x80 | opcode])
        if length < 126:
            header += bytes([0x80 | length])
        elif length < 65536:
            header += bytes([0x80 | 126]) + struct.pack("!H", length)
        else:
            header += bytes([0x80 | 127]) + struct.pack("!Q", length)
        masked = bytes(value ^ mask[i % 4] for i, value in enumerate(payload))
        self.sock.sendall(header + mask + masked)

    def receive(self):
        chunks = []
        while True:
            header = self.reader.read(2)
            if len(header) != 2:
                raise EOFError("Debugger disconnected")
            final, opcode = bool(header[0] & 128), header[0] & 15
            size = header[1] & 127
            if header[1] & 128:
                raise RuntimeError("Unexpected masked debugger frame")
            if size == 126:
                size = struct.unpack("!H", self.reader.read(2))[0]
            elif size == 127:
                size = struct.unpack("!Q", self.reader.read(8))[0]
            if size > 32 * 1024 * 1024:
                raise ValueError("Debugger frame too large")
            payload = self.reader.read(size)
            if len(payload) != size:
                raise EOFError("Incomplete debugger frame")
            if opcode == 8:
                raise EOFError("Debugger closed")
            if opcode == 9:
                self.send(payload, 10)
                continue
            if opcode == 10:
                continue
            chunks.append(payload)
            if final:
                return json.loads(b"".join(chunks))

    def command(self, method, params=None):
        self.sequence += 1
        ident = self.sequence
        self.send(json.dumps(dict(id=ident, method=method, params=params or {})).encode())
        while True:
            reply = self.receive()
            if reply.get("id") == ident:
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["result"]

    def evaluate(self, expression):
        result = self.command("Runtime.evaluate", dict(expression=expression, returnByValue=True))
        if "exceptionDetails" in result:
            raise RuntimeError("Browser evaluation failed")
        return result["result"].get("value")

    def close(self):
        self.reader.close()
        self.sock.close()


def wait_for(fn, description):
    for _ in range(150):
        try:
            result = fn()
            if result:
                return result
        except (OSError, ValueError, IndexError):
            pass
        time.sleep(0.1)
    raise TimeoutError(description)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    chrome_bin = os.environ.get("CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    with tempfile.TemporaryDirectory(prefix="support-lab-browser-", ignore_cleanup_errors=True) as temp:
        root = Path(temp)
        server = chrome = client = None
        try:
            server = subprocess.Popen(["python3", "-B", "web.py", "--port", "0", "--db", str(root / "demo.sqlite3")],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            line = server.stdout.readline()
            base = line.strip().split()[-1]
            if not base.startswith("http://127.0.0.1:"):
                raise RuntimeError("Local server failed to start")
            chrome = subprocess.Popen([chrome_bin, "--headless=new", "--disable-background-networking",
                                       "--disable-extensions", "--no-first-run", "--no-default-browser-check",
                                       "--remote-debugging-port=0", "--user-data-dir=" + str(root / "chrome"),
                                       "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            port = wait_for(lambda: (root / "chrome/DevToolsActivePort").read_text().splitlines()[0], "Chrome startup")
            with urllib.request.urlopen("http://127.0.0.1:" + port + "/json/list", timeout=5) as response:
                targets = json.load(response)
            client = ChromeSocket(next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page"))
            client.command("Page.enable")
            for width in (320, 390, 768, 1440):
                client.command("Emulation.setDeviceMetricsOverride", dict(width=width, height=1000, deviceScaleFactor=1, mobile=False))
                for route, heading in (("/", "Support queue"), ("/guide", "Demo guide"), ("/ticket/1", "Booking confirmation delayed"),
                                       ("/ticket/1?view=customer", "Booking confirmation delayed")):
                    client.command("Page.navigate", dict(url=base + route))
                    wait_for(lambda: client.evaluate("document.readyState === 'complete' && document.querySelector('h1')?.textContent === " + json.dumps(heading)), "page load")
                    audit = client.evaluate("""({
                      width: document.documentElement.scrollWidth, viewport: innerWidth,
                      headings: document.querySelectorAll('h1').length,
                      unlabelled: [...document.querySelectorAll('input:not([type=hidden]),textarea,select')].filter(x => !x.labels?.length).length,
                      emptyButtons: [...document.querySelectorAll('button')].filter(x => !x.textContent.trim()).length
                    })""")
                    assert audit["width"] <= audit["viewport"], (width, route, audit)
                    assert audit["headings"] == 1 and audit["unlabelled"] == 0 and audit["emptyButtons"] == 0, audit
                    if width == 320:
                        client.evaluate("document.documentElement.style.fontSize = '200%'")
                        enlarged = client.evaluate("({width: document.documentElement.scrollWidth, viewport: innerWidth})")
                        assert enlarged["width"] <= enlarged["viewport"], (route, enlarged)
                        client.evaluate("document.documentElement.style.fontSize = ''")
                    if args.capture and width == 1440 and route in ("/", "/ticket/1"):
                        shot = client.command("Page.captureScreenshot", dict(format="png", captureBeyondViewport=False))
                        filename = "support-queue.png" if route == "/" else "ticket-workspace.png"
                        Path("docs", filename).write_bytes(base64.b64decode(shot["data"]))
                    for event in ("keyDown", "keyUp"):
                        client.command("Input.dispatchKeyEvent", dict(type=event, key="Tab", code="Tab", windowsVirtualKeyCode=9))
                    assert client.evaluate("document.activeElement?.tagName !== 'BODY'")
                print(f"PASS viewport {width} · queue, agent and customer views")
        finally:
            if client:
                client.close()
            for process in (chrome, server):
                if process:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    main()
