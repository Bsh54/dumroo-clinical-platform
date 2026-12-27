#!/usr/bin/env python3
"""Tiny HTTP query API over the SQLite store (standard library only).

    python api_server.py --db out/store.db --port 8080

Examples:
    curl 'http://127.0.0.1:8080/research'
    curl 'http://127.0.0.1:8080/research/count?gender=F'
    curl 'http://127.0.0.1:8080/research/by?dimension=ethnicity'
    curl 'http://127.0.0.1:8080/count?condition=44054006&drug=metformin&lab=4548-4&lab_min=5.7'
    curl 'http://127.0.0.1:8080/log'
"""

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from pipeline.query import BudgetExceeded, QueryAPI


def _opt_float(qs: dict, key: str):
    v = qs.get(key, [None])[0]
    return None if v in (None, "") else float(v)


def _opt_int(qs: dict, key: str):
    v = qs.get(key, [None])[0]
    return None if v in (None, "") else int(v)


def make_handler(api: QueryAPI):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

        def _send(self, code: int, payload) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            researcher = qs.get("researcher", [None])[0]
            try:
                if parsed.path == "/health":
                    return self._send(200, {"ok": True})
                if parsed.path == "/research":
                    return self._send(200, {"answer": api.research_answer()})
                if parsed.path == "/research/count":
                    return self._send(
                        200,
                        api.research_count(
                            gender=qs.get("gender", [None])[0],
                            age_min=_opt_int(qs, "age_min"),
                            age_max=_opt_int(qs, "age_max"),
                            researcher=researcher,
                        ),
                    )
                if parsed.path == "/research/by":
                    dim = qs.get("dimension", ["gender"])[0]
                    return self._send(200, api.research_counts_by(dim))
                if parsed.path == "/count":
                    return self._send(
                        200,
                        api.count_patients(
                            condition=qs.get("condition", [None])[0],
                            drug=qs.get("drug", [None])[0],
                            lab=qs.get("lab", [None])[0],
                            lab_min=_opt_float(qs, "lab_min"),
                            lab_max=_opt_float(qs, "lab_max"),
                            age_min=_opt_int(qs, "age_min"),
                            age_max=_opt_int(qs, "age_max"),
                            gender=qs.get("gender", [None])[0],
                            researcher=researcher,
                        ),
                    )
                if parsed.path == "/log":
                    return self._send(200, api.query_log())
                return self._send(404, {"error": "not found"})
            except BudgetExceeded as e:
                return self._send(429, {"error": str(e)})
            except (ValueError, TypeError) as e:
                return self._send(400, {"error": str(e)})

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="out/store.db")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--min-cell", type=int, default=10)
    parser.add_argument("--budget", type=int, default=100)
    args = parser.parse_args()
    api = QueryAPI(args.db, min_cell=args.min_cell, budget=args.budget)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(api))
    print(f"Query API on http://127.0.0.1:{args.port} (db={args.db})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        api.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
