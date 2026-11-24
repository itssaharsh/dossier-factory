"""S1-3 cross-review of the service shell: requests that must never answer 5xx (spec 5, R1.67).

Each test starts the service in-process on an ephemeral port and sends one hostile request.
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import app as appmod  # noqa: E402

FIX = {"now": "2026-03-01T09:00:00+00:00",
       "users": [{"id": "u_ada", "email": "ada@example.com", "password": "correct horse",
                  "display_name": "Ada"}]}


class ReviewHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.srv = appmod.make_server("127.0.0.1", 0, cls.tmp.name)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        c = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=10)
        c.request("POST", "/_test/reset", json.dumps(FIX), {"Content-Type": "application/json"})
        assert c.getresponse().status == 204
        c = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=10)
        c.request("POST", "/auth/login", json.dumps({"email": "ada@example.com", "password": "correct horse"}),
                  {"Content-Type": "application/json"})
        cls.auth = {"Authorization": "Bearer " + json.loads(c.getresponse().read())["token"]}

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", path, headers=self.auth)
        r = c.getresponse()
        r.read()
        return r.status

    def raw(self, data: bytes) -> int:
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        try:
            s.sendall(data)
            return int(s.recv(64).split(b" ")[1])
        finally:
            s.close()

    def test_huge_integer_query_params_never_5xx(self):
        # offset has no upper bound (spec 5: integer 0 or more) -> 200; limit is 1..200 -> 422
        self.assertEqual(self.get("/dossiers?offset=" + "9" * 5000), 200)
        for q in ("limit=" + "9" * 5000, "limit=1" + "0" * 4400):
            self.assertEqual(self.get("/dossiers?" + q), 422, q[:20])

    def test_bad_chunk_size_is_4xx(self):
        status = self.raw(b"POST /auth/login HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n"
                          b"ZZ\r\nabc\r\n0\r\n\r\n")
        self.assertLess(status, 500)

    def test_bad_content_length_is_4xx(self):
        status = self.raw(b"POST /auth/login HTTP/1.1\r\nHost: x\r\nContent-Length: abc\r\n\r\n")
        self.assertLess(status, 500)

    def test_import_rejects_malformed_field_objects(self):
        """F-S1-3-2: a field the API would later serve with a non-list `citations` is an invalid state."""
        def call(method, path, body=None):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.request(method, path, json.dumps(body) if body is not None else None,
                      {"Content-Type": "application/json"})
            r = c.getresponse()
            data = r.read()
            return r.status, (json.loads(data) if data else None)

        status, exp = call("GET", "/_test/export")
        self.assertEqual(status, 200)
        names = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total"]
        exp["state"]["dossiers"]["a.test"] = {
            "domain": "a.test", "dossier_id": "d_9", "outcome": "ready", "spent_units": 0,
            "researched_at": None, "builds": [],
            "fields": {n: {"value": 5, "status": "known", "citations": "oops"} for n in names}}
        status, _ = call("POST", "/_test/import", exp)
        self.assertEqual(status, 422)
        call("POST", "/_test/reset", FIX)


if __name__ == "__main__":
    unittest.main()
