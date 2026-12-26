from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.request import Request, urlopen

from server import make_server


class ServerStatusTest(unittest.TestCase):
    def test_replayed_snapshot_expires_but_keeps_telemetry(self):
        with TemporaryDirectory() as directory, make_server(0, Path(directory) / 'test.sqlite3') as server:
            worker = Thread(target=server.serve_forever)
            worker.start()
            url = f'http://127.0.0.1:{server.server_port}/api/v1/'

            def request(path, body=None):
                payload = json.dumps(body).encode('utf-8') if body is not None else None
                req = Request(url + path, data=payload, headers={'Content-Type': 'application/json'})
                with urlopen(req, timeout=2) as response:
                    return json.load(response)

            try:
                now = datetime.now(timezone.utc)
                old = (now - timedelta(minutes=1)).isoformat()
                snapshot = {
                    'event_id': 'old', 'gateway_id': 'gateway-1', 'timestamp': old, 'type': 'snapshot',
                    'data': {'nodes': {'2': {'online': True, 'joining': False, 'role': 1}}},
                }
                request('events', snapshot)
                request('events', dict(snapshot, event_id='telemetry', type='telemetry',
                                       data={'node': 2, 'die_temp_c': 22.14}))

                gateway, = request('topology')['gateways']
                node, = request('nodes')['nodes']
                self.assertFalse(gateway['fresh'])
                self.assertFalse(node['status_fresh'])
                self.assertIsNone(node['state']['online'])
                self.assertEqual(node['telemetry']['die_temp_c'], 22.14)

                request('events', dict(snapshot, event_id='fresh', timestamp=now.isoformat()))
                self.assertEqual(request('mode')['mode'], 'live')
                (sample,) = request('events?type=telemetry&limit=1')['events']
                self.assertEqual(sample['event_id'], 'telemetry')
                gateway, = request('topology')['gateways']
                node, = request('nodes')['nodes']
                self.assertTrue(gateway['fresh'])
                self.assertTrue(node['status_fresh'])
                self.assertTrue(node['state']['online'])
            finally:
                server.shutdown()
                worker.join(timeout=2)


if __name__ == '__main__':
    unittest.main()
