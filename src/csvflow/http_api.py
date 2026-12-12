"""HTTP adapter for CSV import service."""
import base64, json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROUTES = [
 {"method": "GET", "path": "/healthz"}, {"method": "GET", "path": "/routes"},
 {"method": "GET", "path": "/v1/status"}, {"method": "GET", "path": "/v1/leases"},
 {"method": "POST", "path": "/v1/streams/start"}, {"method": "POST", "path": "/v1/streams/chunk"},
 {"method": "POST", "path": "/v1/streams/repair"}, {"method": "POST", "path": "/v1/streams/publish"},
 {"method": "POST", "path": "/v1/leases"}]


def handle_api(wb, method, target, payload=None):
    p = urlparse(target)
    path = p.path.rstrip("/") or "/"
    b = payload or {}
    try:
        if method == "GET" and path == "/healthz":
            return 200, {"status": "ok", "service": "csvflow"}
        if method == "GET" and path == "/routes":
            return 200, {"routes": ROUTES}
        if method == "GET" and path == "/v1/status":
            return 200, wb.status(parse_qs(p.query)["session_id"][0])
        if method == "GET" and path == "/v1/leases":
            return 200, wb.read_lease(parse_qs(p.query)["lease_id"][0])
        if method == "POST" and path == "/v1/streams/start":
            return 200, wb.start(str(b["session_id"]), str(b.get("strategy", "B")))
        if method == "POST" and path == "/v1/streams/chunk":
            data = base64.b64decode(str(b["data_b64"]), validate=True)
            return 200, wb.feed(str(b["session_id"]), data, int(b.get("chunk_width", len(data) or 1)))
        if method == "POST" and path == "/v1/streams/repair":
            return 200, wb.repair(
                str(b["session_id"]), int(b["start"]), int(b["end"]), str(b["data_b64"]),
            )
        if method == "POST" and path == "/v1/streams/publish":
            return 200, wb.publish(str(b["session_id"]))
        if method == "POST" and path == "/v1/leases":
            return 200, wb.lease(str(b["session_id"]))
        return 404, {"error": "route-not-found"}
    except KeyError as e:
        return 400, {"error": "missing-field", "field": str(e)}
    except (ValueError, TypeError) as e:
        return 400, {"error": "invalid-request", "detail": str(e)}


def make_server(wb, host="127.0.0.1", port=24545):
    class H(BaseHTTPRequestHandler):
        def do_GET(self): self._go("GET")
        def do_POST(self): self._go("POST")
        def _go(self, m):
            b = {}
            if m == "POST":
                n = int(self.headers.get("Content-Length", "0"))
                if n:
                    b = json.loads(self.rfile.read(n))
            st, obj = handle_api(wb, m, self.path, b)
            raw = json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()
            self.send_response(st)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        def log_message(self, *a): return
    return ThreadingHTTPServer((host, int(port)), H)
