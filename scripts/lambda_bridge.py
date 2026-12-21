"""Turn plain HTTP into Lambda function-URL events, for running the real Lambda runtime locally.

    python3 scripts/lambda_bridge.py [--port 8080] [--lambda http://localhost:9000]

AWS's Lambda image (run by scripts/run_lambda_local.sh) has a runtime emulator that takes events on
/2015-03-31/functions/function/invocations. A browser or curl cannot speak that, so this listens like a function URL and
forwards each request as a payload-format-2.0 event, then turns the handler's answer back into an HTTP response.
CloudFront is not emulated: point Vite's /api proxy here. Standard library only.
"""
import argparse
import base64
import json
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

INVOKE = "/2015-03-31/functions/function/invocations"


def make_handler(lambda_url):
    class Bridge(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_any(self):
            parts = urlsplit(self.path)
            length = int(self.headers.get("content-length") or 0)
            raw = self.rfile.read(length) if length else b""
            headers = {k.lower(): v for k, v in self.headers.items()}
            event = {
                "version": "2.0",
                "rawPath": parts.path,
                "rawQueryString": parts.query,
                "headers": headers,
                "requestContext": {"http": {"method": self.command, "path": parts.path, "sourceIp": self.client_address[0]}},
                "isBase64Encoded": False,
            }
            if raw:
                try:
                    event["body"] = raw.decode("utf-8")
                except UnicodeDecodeError:
                    event["body"], event["isBase64Encoded"] = base64.b64encode(raw).decode(), True
            try:
                req = urllib.request.Request(lambda_url + INVOKE, data=json.dumps(event).encode(), method="POST")
                with urllib.request.urlopen(req, timeout=60) as r:
                    result = json.loads(r.read())
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                return self.send(502, {"content-type": "application/json"}, json.dumps({"error": "bridge", "type": type(e).__name__}))
            if "errorType" in result:  # the handler crashed: show the type only, as the real API would
                return self.send(502, {"content-type": "application/json"}, json.dumps({"error": "lambda_crash", "type": result["errorType"]}))
            body = result.get("body") or ""
            if result.get("isBase64Encoded"):
                body = base64.b64decode(body)
            self.send(result.get("statusCode", 200), result.get("headers") or {}, body)

        def send(self, status, headers, body):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = do_any

        def log_message(self, fmt, *args):
            print(f"bridge: {self.command} {urlsplit(self.path).path} -> {args[1] if len(args) > 1 else ''}", flush=True)

    return Bridge


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--lambda", dest="lambda_url", default="http://localhost:9000")
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.lambda_url.rstrip("/")))
    print(f"bridge: http://127.0.0.1:{args.port} -> {args.lambda_url}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
