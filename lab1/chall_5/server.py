import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

VPN_IP = "0.0.0.0"         

last_token = b""             

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            return self._send(200, b"OK")
        if path == "/claim":
            token = last_token
            return self._send(200, token)
        return self._send(404, b"Not found")

    def do_POST(self):
        global last_token
        path = urlparse(self.path).path
        if path != "/claim":
            return self._send(404, b"Not found")

        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        if not raw:
            return self._send(400, b"Empty body")

        last_token = raw          
        return self._send(200, b"OK")

    def _send(self, code, body: bytes, ctype="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(host, port):
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"http://{host}:{port} ON")
    srv.serve_forever()


if __name__ == "__main__":
    threading.Thread(target=serve, args=("127.0.0.1", 8080), daemon=True).start()
    serve(VPN_IP, 8090)