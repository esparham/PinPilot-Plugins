from http.server import BaseHTTPRequestHandler


class FixtureHTTP(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(503 if self.path == "/unavailable" else 200)
        self.end_headers()
        self.wfile.write(b'{"enabled":true,"other":42}')

    def do_POST(self):
        record = {"url": self.path, "headers": dict(self.headers),
                  "body": self.rfile.read(int(self.headers.get("Content-Length", 0)))}
        self.server.requests.put(record)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"enabled":true}')

    def log_message(self, *args):
        pass
