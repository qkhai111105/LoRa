import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from server import make_server


class ReplayTest(unittest.TestCase):
    def test_recorded_dashboard_matches_samples_and_has_no_writes(self):
        with TemporaryDirectory() as directory:
            database = Path(directory) / "unused.sqlite3"
            with make_server(0, database, replay=True) as server:
                url = f"http://127.0.0.1:{server.server_port}/api/v1/"
                worker = Thread(target=server.serve_forever)
                worker.start()
                try:
                    def get(route):
                        with urlopen(url + route, timeout=2) as response:
                            return json.load(response)

                    mode = get("mode")
                    self.assertEqual(mode["mode"], "replay")
                    self.assertEqual(mode["date"], "23/12/2026")
                    self.assertEqual(
                        [(s["node_id"], s["seq"], s["temp_c"], s["hops"]) for s in mode["samples"]],
                        [(2, 200, 26.73, 1), (3, 566, 31.15, 1), (3, 588, 30.86, 2)],
                    )
                    self.assertEqual(mode["mesh"], {"seq": 588, "src": 3, "relay": 2, "dst": 1, "hops": 2})
                    self.assertEqual([n["telemetry"]["seq"] for n in get("nodes")["nodes"]], [200, 588])
                    self.assertEqual([s["result"]["ack"]["status"] for s in get("commands")["commands"]],
                                     [0, 0, 0])
                    gateway, = get("topology")["gateways"]
                    self.assertFalse(gateway["fresh"])
                    self.assertEqual(gateway["data"]["links"], [{"a": 3, "b": 2}, {"a": 2, "b": 1}])

                    request = Request(url + "commands", data=b"{}",
                                      headers={"Content-Type": "application/json"})
                    with self.assertRaises(HTTPError) as rejected:
                        urlopen(request, timeout=2)
                    self.assertEqual(rejected.exception.code, 405)
                    rejected.exception.close()
                finally:
                    server.shutdown()
                    worker.join(timeout=2)
            self.assertFalse(database.exists())
