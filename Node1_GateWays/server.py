"""Local HTTP dashboard and durable SQLite storage for the LoRa platform."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
import webbrowser

from common import normalize_command


DEFAULT_DB = Path(__file__).resolve().parent / "data" / "server.sqlite3"
DASHBOARD = Path(__file__).with_name("dashboard.html")
MAX_BODY_BYTES = 128 * 1024
COMMAND_ROUTE = re.compile(r"/api/v1/commands/([0-9a-f]{32})(/result)?")
SNAPSHOT_MAX_AGE = timedelta(seconds=25)


class RequestError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def identifier(value, field):
    if not isinstance(value, str) or not value or len(value) > 160 or not value.isprintable():
        raise ValueError(f"{field} must be a nonempty printable string of up to 160 characters")
    return value


def recorded_at(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be an ISO 8601 date with its time zone")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamp requires a time zone")
    return parsed.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def bounded(value, minimum, maximum, field):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{field} must be an integer from {minimum} to {maximum}")
    return value


class Store:
    def __init__(self, database):
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY, gateway_id TEXT NOT NULL, type TEXT NOT NULL,
                    timestamp TEXT NOT NULL, received_at TEXT NOT NULL, node_id INTEGER, data TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS event_lookup
                    ON events(type, gateway_id, node_id, timestamp DESC);
                CREATE TABLE IF NOT EXISTS commands (
                    id TEXT PRIMARY KEY, request_id TEXT UNIQUE, node_id INTEGER NOT NULL,
                    command TEXT NOT NULL, value INTEGER, code INTEGER NOT NULL,
                    status TEXT NOT NULL, gateway_id TEXT, stage TEXT, result TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS command_queue ON commands(status, created_at, id);
            """)

    def connect(self):
        db = sqlite3.connect(self.database, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def put_event(self, event):
        event_id = identifier(event.get("event_id"), "event_id")
        gateway = identifier(event.get("gateway_id"), "gateway_id")
        kind = identifier(event.get("type"), "type")
        time = recorded_at(event.get("timestamp"))
        data = event.get("data")
        if not isinstance(data, dict):
            raise ValueError("data must be a JSON object")
        node = bounded(data.get("node"), 2, 15, "data.node") if kind == "telemetry" else None
        values = (gateway, kind, time, node, json_text(data))
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT gateway_id,type,timestamp,node_id,data FROM events WHERE event_id=?",
                                  (event_id,)).fetchone()
            if previous is not None:
                if tuple(previous) != values:
                    raise RequestError(HTTPStatus.CONFLICT, "event_id has different content")
                return {"event_id": event_id, "duplicate": True}
            db.execute("INSERT INTO events (event_id,gateway_id,type,timestamp,node_id,data,received_at) "
                       "VALUES (?,?,?,?,?,?,?)", (event_id, *values, utc_now()))
        return {"event_id": event_id, "duplicate": False}

    @staticmethod
    def load_event(row):
        event = dict(row)
        event["data"] = json.loads(event["data"])
        return event

    def events(self, limit, kind=None):
        statement = "SELECT * FROM events"
        values = (limit,)
        if kind is not None:
            statement += " WHERE type=?"
            values = (kind, limit)
        with closing(self.connect()) as db:
            rows = db.execute(statement + " ORDER BY timestamp DESC, rowid DESC LIMIT ?", values)
            return [self.load_event(row) for row in rows]

    def topology(self):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT e.* FROM events e WHERE e.rowid IN (
                SELECT rowid FROM (SELECT rowid, row_number() OVER (
                    PARTITION BY gateway_id ORDER BY timestamp DESC, rowid DESC) AS rank
                    FROM events WHERE type='snapshot') WHERE rank=1
                ) ORDER BY e.gateway_id""")
            snapshots = [self.load_event(row) for row in rows]
        now = datetime.now(timezone.utc)
        for snapshot in snapshots:
            age = now - datetime.fromisoformat(snapshot["timestamp"])
            snapshot["fresh"] = timedelta(0) <= age < SNAPSHOT_MAX_AGE
        return snapshots

    def nodes(self):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT e.* FROM events e WHERE e.rowid IN (
                SELECT rowid FROM (SELECT rowid, row_number() OVER (
                    PARTITION BY gateway_id,node_id ORDER BY timestamp DESC, rowid DESC) AS rank
                    FROM events WHERE type='telemetry') WHERE rank=1
                )""")
            nodes = {(row["gateway_id"], row["node_id"]): {
                "gateway_id": row["gateway_id"], "node_id": row["node_id"],
                "last_sample_at": row["timestamp"], "telemetry": json.loads(row["data"]),
            } for row in rows}
        for snapshot in self.topology():
            states = snapshot["data"].get("nodes")
            if not isinstance(states, dict):
                continue
            gateway = snapshot["gateway_id"]
            for key, state in states.items():
                if not isinstance(state, dict) or not re.fullmatch(r"[0-9]{1,2}", key) or not 2 <= int(key) <= 15:
                    continue
                node_id = int(key)
                entry = nodes.setdefault((gateway, node_id), {"gateway_id": gateway, "node_id": node_id})
                if not snapshot["fresh"]:
                    state = dict(state, online=None, joining=None)
                entry.update(state=state, status_at=snapshot["timestamp"], status_fresh=snapshot["fresh"])
        return [nodes[key] for key in sorted(nodes)]

    @staticmethod
    def load_command(row):
        command = dict(row)
        command["result"] = json.loads(command["result"]) if command["result"] is not None else None
        return command

    def put_command(self, payload):
        command = normalize_command(payload.get("node_id"), payload.get("command"), payload.get("value"))
        request = payload.get("request_id")
        if request is not None:
            identifier(request, "request_id")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT * FROM commands WHERE request_id=?", (request,)).fetchone()
            if previous is not None:
                if any(previous[key] != command[key] for key in command):
                    raise RequestError(HTTPStatus.CONFLICT, "request_id has different command content")
                return self.load_command(previous), False
            command_id = uuid4().hex
            stamp = utc_now()
            db.execute("INSERT INTO commands (id,request_id,node_id,command,value,code,status,created_at,updated_at) "
                       "VALUES (?,?,?,?,?,?,'queued',?,?)",
                       (command_id, request, command["node_id"], command["command"], command["value"],
                        command["code"], stamp, stamp))
            row = db.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
            return self.load_command(row), True

    def commands(self, limit):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT * FROM commands ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))
            return [self.load_command(row) for row in rows]

    def command(self, command_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
            if row is None:
                raise RequestError(HTTPStatus.NOT_FOUND, "command not found")
            return self.load_command(row)

    def claim(self, payload):
        gateway = identifier(payload.get("gateway_id"), "gateway_id")
        limit = bounded(payload.get("limit", 1), 1, 10, "limit")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM commands WHERE gateway_id=? AND status='running' "
                                  "ORDER BY updated_at, rowid LIMIT ?", (gateway, limit)).fetchall()
            if existing:
                return [self.load_command(row) for row in existing]
            queued = db.execute("SELECT id FROM commands WHERE status='queued' "
                                "ORDER BY created_at, rowid LIMIT ?", (limit,)).fetchall()
            db.executemany("UPDATE commands SET status='running',gateway_id=?,updated_at=? WHERE id=?",
                           [(gateway, utc_now(), row["id"]) for row in queued])
            return [self.load_command(db.execute("SELECT * FROM commands WHERE id=?", (row["id"],)).fetchone())
                    for row in queued]

    def finish(self, command_id, payload):
        gateway = identifier(payload.get("gateway_id"), "gateway_id")
        success = payload.get("success")
        if type(success) is not bool:
            raise ValueError("success must be a boolean")
        status = "succeeded" if success else "failed"
        stage = identifier(payload.get("stage"), "stage")
        result = json_text(payload.get("result"))
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
            if row is None:
                raise RequestError(HTTPStatus.NOT_FOUND, "command not found")
            if row["gateway_id"] != gateway:
                raise RequestError(HTTPStatus.CONFLICT, "command is not assigned to this gateway")
            if row["status"] != "running":
                if (row["status"], row["stage"], row["result"]) != (status, stage, result):
                    raise RequestError(HTTPStatus.CONFLICT, "command already has a different outcome")
                return self.load_command(row)
            db.execute("UPDATE commands SET status=?,stage=?,result=?,updated_at=? WHERE id=?",
                       (status, stage, result, utc_now(), command_id))
            return self.load_command(db.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone())


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, media="application/json; charset=utf-8"):
        if not isinstance(content, bytes):
            content = json_text(content).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def body(self):
        if self.headers.get_content_type() != "application/json":
            raise RequestError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Content-Type must be application/json")
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= MAX_BODY_BYTES:
            raise RequestError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "invalid request body size")
        data = json.loads(self.rfile.read(size).decode("utf-8"), parse_constant=lambda _: None)
        if not isinstance(data, dict):
            raise ValueError("request body must be a JSON object")
        return data

    @staticmethod
    def limit(query):
        values = parse_qs(query).get("limit", ["50"])
        return bounded(int(values[0]), 1, 200, "limit")

    def dispatch(self, method):
        url = urlsplit(self.path)
        path = url.path
        store = self.server.store
        command = COMMAND_ROUTE.fullmatch(path)
        if method == "GET":
            if path == "/":
                return self.reply(HTTPStatus.OK, self.server.dashboard, "text/html; charset=utf-8")
            if path == "/health":
                return self.reply(HTTPStatus.OK, {"ok": True})
            if path == "/api/v1/mode":
                return self.reply(HTTPStatus.OK, self.server.mode)
            if path == "/api/v1/events":
                kind = parse_qs(url.query).get("type", [None])[0]
                return self.reply(HTTPStatus.OK, {"events": store.events(self.limit(url.query), kind)})
            if path == "/api/v1/nodes":
                return self.reply(HTTPStatus.OK, {"nodes": store.nodes()})
            if path == "/api/v1/topology":
                return self.reply(HTTPStatus.OK, {"gateways": store.topology()})
            if path == "/api/v1/commands":
                return self.reply(HTTPStatus.OK, {"commands": store.commands(self.limit(url.query))})
            if command and command[2] is None:
                row = store.command(command[1])
                if row is not None:
                    return self.reply(HTTPStatus.OK, row)
        if method == "POST":
            if self.server.mode["mode"] == "replay":
                raise RequestError(HTTPStatus.METHOD_NOT_ALLOWED, "Recorded demo is read-only")
            if path == "/api/v1/events":
                return self.reply(HTTPStatus.OK, store.put_event(self.body()))
            if path == "/api/v1/commands":
                row, created = store.put_command(self.body())
                return self.reply(HTTPStatus.CREATED if created else HTTPStatus.OK, row)
            if path == "/api/v1/commands/claim":
                return self.reply(HTTPStatus.OK, {"commands": store.claim(self.body())})
            if command and command[2] is not None:
                return self.reply(HTTPStatus.OK, store.finish(command[1], self.body()))
        raise RequestError(HTTPStatus.NOT_FOUND, "route not found")

    def handle_request(self, method):
        try:
            self.dispatch(method)
        except RequestError as exc:
            self.reply(exc.status, {"error": str(exc)})
        except (ValueError, OverflowError) as exc:
            self.reply(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except sqlite3.Error:
            self.reply(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "SQLite is temporarily unavailable"})

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def log_message(self, format_string, *args):
        if len(args) >= 2 and str(args[1]).startswith(("4", "5")):
            super().log_message(format_string, *args)


def make_server(port=8765, database=DEFAULT_DB, *, replay=False):
    if replay:
        from replay import ReplayStore

        store = ReplayStore()
        mode = store.mode
    else:
        store = Store(database)
        mode = {"mode": "live"}
    dashboard = DASHBOARD.read_bytes()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.store = store
    server.mode = mode
    server.dashboard = dashboard
    return server


def main():
    cli = argparse.ArgumentParser(description="LoRa IoT server and dashboard on this PC")
    cli.add_argument("--port", type=int, default=8765)
    cli.add_argument("--db", type=Path, default=DEFAULT_DB)
    cli.add_argument("--replay", action="store_true", help="View recorded RF test results without a radio")
    cli.add_argument("--open-browser", action="store_true", help="Open the dashboard after binding the port")
    args = cli.parse_args()
    with make_server(args.port, args.db, replay=args.replay) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"LoRa dashboard: {url}", flush=True)
        if args.open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
