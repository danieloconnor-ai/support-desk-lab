import http.client
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlencode
from web import make_server


class HTTPFixture:
    def start_server(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = make_server(Path(self.tmp.name) / "http.sqlite3", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        def stop():
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=5)
        self.addCleanup(stop)
        self.port = self.server.server_address[1]

    def request(self, method, path, data=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            body = urlencode(data) if data is not None else None
            hdr = {"Content-Type": "application/x-www-form-urlencoded"} if data is not None else {}
            hdr.update(headers or {})
            conn.request(method, path, body=body, headers=hdr)
            response = conn.getresponse()
            return response.status, response.read().decode(), dict(response.getheaders())
        finally:
            conn.close()
