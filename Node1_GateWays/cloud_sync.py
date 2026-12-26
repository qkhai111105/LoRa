"""Durable HTTP outbox and command inbox for the LoRa gateway."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from threading import Thread
import time
from urllib.parse import quote
from urllib.request import Request, urlopen


class LocalStore:
    """A SQLite connection owned by exactly one thread."""

    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=2)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS outbox (
                key TEXT PRIMARY KEY, path TEXT NOT NULL, body TEXT NOT NULL,
                priority INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                due REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS commands (
                id TEXT PRIMARY KEY, body TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('claimed', 'running', 'done'))
            );
        ''')

    def _enqueue(self, key, path, body, priority, replace=False):
        sql = '''INSERT INTO outbox(key, path, body, priority) VALUES(?, ?, ?, ?)'''
        if replace:
            # Keep the latest snapshot during an outage. Acknowledgement and retry
            # match the exact body so an in-flight snapshot cannot delete its successor.
            sql += ''' ON CONFLICT(key) DO UPDATE SET body=excluded.body'''
        else:
            sql += ''' ON CONFLICT(key) DO NOTHING'''
        self.db.execute(sql, (key, path, json.dumps(body, ensure_ascii=False), priority))

    def event(self, envelope):
        snapshot = envelope['type'] == 'snapshot'
        key = 'snapshot:' + envelope['gateway_id'] if snapshot else 'event:' + envelope['event_id']
        with self.db:
            self._enqueue(key, '/api/v1/events', envelope, 2 if snapshot else 1, replace=snapshot)

    def claim(self, command):
        with self.db:
            self.db.execute('''INSERT OR IGNORE INTO commands VALUES(?, ?, 'claimed')''',
                            (str(command['id']), json.dumps(command, ensure_ascii=False)))

    def can_claim(self):
        active = self.db.execute("SELECT 1 FROM commands WHERE state != 'done' LIMIT 1").fetchone()
        unsent = self.db.execute('SELECT 1 FROM outbox WHERE priority = 0 LIMIT 1').fetchone()
        return active is None and unsent is None

    def next_command(self):
        row = self.db.execute("SELECT body FROM commands WHERE state = 'claimed' ORDER BY rowid LIMIT 1").fetchone()
        return json.loads(row['body']) if row else None

    def begin(self, command_id):
        with self.db:
            cursor = self.db.execute("UPDATE commands SET state='running' WHERE id=? AND state='claimed'", (command_id,))
        return cursor.rowcount == 1

    def finish(self, command_id, gateway_id, result):
        response = dict(gateway_id=gateway_id, success=result['success'], stage=result['stage'], result=result)
        path = '/api/v1/commands/' + quote(command_id, safe='') + '/result'
        with self.db:
            self._enqueue('command:' + command_id, path, response, priority=0)
            self.db.execute("UPDATE commands SET state='done' WHERE id=?", (command_id,))

    def recover_interrupted(self, gateway_id):
        # An interrupted command may have reached the node before its result was
        # saved. Keep the outcome explicit and let the operator decide whether to retry.
        rows = self.db.execute("SELECT id FROM commands WHERE state='running'").fetchall()
        for row in rows:
            self.finish(row['id'], gateway_id, dict(success=False, stage='delivery_unknown',
                        error='Gateway stopped before the RF result was persisted'))
        return len(rows)

    def due(self):
        return self.db.execute('''SELECT * FROM outbox WHERE due <= ?
                                  ORDER BY priority, rowid LIMIT 1''', (time.time(),)).fetchone()

    def sent(self, entry):
        with self.db:
            self.db.execute('DELETE FROM outbox WHERE key = ? AND body = ?', (entry['key'], entry['body']))

    def retry(self, entry):
        delay = min(30, 2 ** min(5, entry['attempts']))
        with self.db:
            self.db.execute('''UPDATE outbox SET attempts = attempts + 1, due = ?
                               WHERE key = ? AND body = ?''', (time.time() + delay, entry['key'], entry['body']))

    def pending(self):
        return self.db.execute('SELECT count(*) FROM outbox').fetchone()[0]

    def close(self):
        self.db.close()


class CloudSync(Thread):
    """Perform timely HTTP requests without blocking the radio event loop."""

    def __init__(self, db, server, gateway_id, stop, log):
        super().__init__(name='lora-http-sync', daemon=True)
        self.db, self.server = db, server.rstrip('/')
        self.gateway_id, self.stop, self.log = gateway_id, stop, log

    def post(self, route, body):
        request = Request(self.server + route, data=body.encode('utf-8'),
                          headers={'Content-Type': 'application/json'}, method='POST')
        with urlopen(request, timeout=1.5) as response:
            payload = response.read()
            return json.loads(payload) if payload else {}

    def run(self):
        store = None
        try:
            store = LocalStore(self.db)
            next_claim = 0.0
            offline = False
            while not self.stop.is_set():
                entry = store.due()
                if entry is not None:
                    try:
                        self.post(entry['path'], entry['body'])
                    except (OSError, ValueError) as exc:
                        store.retry(entry)
                        if not offline:
                            self.log('server_unreachable', error=str(exc), queued=store.pending())
                        offline = True
                    else:
                        store.sent(entry)
                        self.log('server_uploaded', outbox_key=entry['key'], queued=store.pending())
                        if offline:
                            self.log('server_reconnected')
                        offline = False
                    continue
                if time.monotonic() >= next_claim and store.can_claim():
                    next_claim = time.monotonic() + 1
                    try:
                        value = self.post('/api/v1/commands/claim', json.dumps(dict(gateway_id=self.gateway_id, limit=1)))
                        for row in value['commands']:
                            if not isinstance(row, dict) or 'id' not in row:
                                raise ValueError('Invalid command response')
                            store.claim(row)
                            self.log('server_command_claimed', command_id=str(row['id']), node_id=row.get('node_id'))
                    except (KeyError, TypeError, OSError, ValueError) as exc:
                        if not offline:
                            self.log('server_unreachable', error=str(exc), queued=store.pending())
                        offline = True
                    else:
                        if offline:
                            self.log('server_reconnected')
                        offline = False
                self.stop.wait(.1)
        except sqlite3.Error as exc:
            self.log('cloud_sync_stopped', error=str(exc))
        finally:
            if store is not None:
                store.close()
