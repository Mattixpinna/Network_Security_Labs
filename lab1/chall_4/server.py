import argparse
import asyncio
import json
import logging
import ssl
from typing import Dict, Optional, Tuple
from hashlib import sha256
from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import DataReceived, H3Event, HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import ProtocolNegotiated, QuicEvent
import http.server
from threading import Thread

LOG = logging.getLogger("server")
ALT_SVC = b'h3=":4433"; ma=3600' 


class Http3ServerProtocol(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._http: Optional[H3Connection] = None
        self._requests: Dict[int, Tuple[str, str, bytearray]] = {}

    def quic_event_received(self, event: QuicEvent) -> None:
        if isinstance(event, ProtocolNegotiated) and event.alpn_protocol in H3_ALPN:
            self._http = H3Connection(self._quic)
        if self._http is not None:
            for h3_event in self._http.handle_event(event):
                self.handle_h3_event(h3_event)

    def handle_h3_event(self, event: H3Event) -> None:
        if isinstance(event, HeadersReceived):
            headers = {k.lower(): v for k, v in event.headers}
            self._requests[event.stream_id] = (
                headers.get(b":method", b"").decode(),
                headers.get(b":path", b"/").decode(),
                bytearray(),
            )
        elif isinstance(event, DataReceived) and event.stream_id in self._requests:
            self._requests[event.stream_id][2].extend(event.data)
        else:
            return

        if event.stream_ended:
            method, path, body = self._requests.pop(event.stream_id)
            self._respond(event.stream_id, method, path, bytes(body))

    def _respond(self, stream_id: int, method: str, path: str, body: bytes) -> None:
        if method == "GET":
            status, ctype, payload = self.do_GET(path)
        elif method == "POST":
            status, ctype, payload = self.do_POST(path, body)
        else:
            status, ctype, payload = 200, "text/plain", b"ok\n"

        headers = [
            (b":status", str(status).encode()),
            (b"server", b"aioquic-tutorial"),
            (b"content-type", ctype.encode()),
            (b"content-length", str(len(payload)).encode()),
            (b"alt-svc", ALT_SVC),
            (b"x-protocol", b"h3"),
        ]
        self._http.send_headers(stream_id, headers)
        self._http.send_data(stream_id, payload, end_stream=True)
        self.transmit()
        LOG.info("[h3] %s %s -> %d", method, path, status)

    def do_GET(self, path: str):
        if path == "/":
            return 200, "text/plain", b"OK\n"
        if path == "/proto":
            return 200, "text/plain", b"HTTP/3\n"
        return 200, "text/plain", b"ok\n"

    def do_POST(self, path: str, body: bytes):
        if path == "/echo":
            obj = json.loads(body.decode() or "{}")
            return 200, "application/json", (json.dumps(obj, indent=2) + "\n").encode()
        if path == "/hash":
            return 200, "text/plain", sha256(body).hexdigest().encode()
        return 200, "text/plain", b"ok\n"


class H1Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if self.path == "/":
            self._send(200, "text/plain", b"OK\n")
        elif self.path == "/proto":
            self._send(200, "text/plain", f"{self.request_version}\n".encode())
        else:
            self._send(200, "text/plain", b"ok\n")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        if self.path == "/echo":
            obj = json.loads(body.decode() or "{}")
            self._send(200, "application/json", (json.dumps(obj, indent=2) + "\n").encode())
        elif self.path == "/hash":
            self._send(200, "text/plain", sha256(body).hexdigest().encode())
        else:
            self._send(200, "text/plain", b"ok\n")

    def _send(self, status: int, ctype: str, payload: bytes):
        self.send_response(status)
        self.send_header("server", "aioquic-tutorial")
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(payload)))
        self.send_header("alt-svc", ALT_SVC.decode())
        self.send_header("x-protocol", "http/1.1")
        self.end_headers()
        self.wfile.write(payload)


async def main():
    global ALT_SVC
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=4433)
    parser.add_argument("--certificate", default="cert.pem")
    parser.add_argument("--private-key", dest="private_key", default="key.pem")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    ALT_SVC = f'h3=":{args.port}"; ma=3600'.encode()

    # UDP: QUIC / HTTP/3
    quic_config = QuicConfiguration(is_client=False, alpn_protocols=H3_ALPN)
    quic_config.load_cert_chain(args.certificate, args.private_key)
    quic_server = await serve(args.host, args.port, configuration=quic_config,
                              create_protocol=Http3ServerProtocol)

    # TCP: TLS con http/1.1
    tls_ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    tls_ctx.load_cert_chain(args.certificate, args.private_key)
    tls_ctx.set_alpn_protocols(["http/1.1"])
    httpd = http.server.ThreadingHTTPServer((args.host, args.port), H1Handler)
    httpd.socket = tls_ctx.wrap_socket(httpd.socket, server_side=True)
    Thread(target=httpd.serve_forever, daemon=True).start()

    LOG.info("HTTP/3 su udp/%d, HTTP/1.1 su tcp/%d", args.port, args.port)
    try:
        await asyncio.Future()
    finally:
        quic_server.close()
        httpd.shutdown()      
        httpd.server_close()  


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass