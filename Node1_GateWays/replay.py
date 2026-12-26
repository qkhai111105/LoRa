"""Read-only dashboard data from the recorded RF acceptance run."""

from datetime import datetime
import json
from pathlib import Path


RECORDING = Path(__file__).resolve().parents[1] / "demo" / "2026-12-23"


def read_result(directory, name):
    return json.loads((directory / name).read_text(encoding="utf-8-sig"))


def command_events(commands, log_path):
    """Match command results to the timestamps of their recorded RF telemetry."""
    expected = {
        (data["node"], data["boot"], data["seq"])
        for command in commands
        for data in (command["result"]["data"],)
    }
    with log_path.open(encoding="utf-8-sig") as log:
        for line in log:
            row = json.loads(line)
            if row.get("event") != "telemetry":
                continue
            key = (row["node"], row["boot"], row["seq"])
            if key in expected:
                expected.remove(key)
                yield {
                    "event_id": f"recorded:{row['node']}:{row['boot']}:{row['seq']}",
                    "type": "telemetry",
                    "timestamp": row["time"],
                    "node_id": row["node"],
                    "data": {field: value for field, value in row.items()
                             if field not in {"event", "time", "monotonic"}},
                }
    if expected:
        raise ValueError(f"Missing recorded telemetry in {log_path.name}")


class ReplayStore:
    def __init__(self, directory=RECORDING):
        direct_commands = read_result(directory, "Ket_qua_SAMPLE_2_node.json")["commands"]
        mesh = read_result(directory, "Ket_qua_Mesh_2_chang.json")["mesh"]
        self.gateway_id = mesh["command"]["gateway_id"]
        self._commands = sorted([*direct_commands, mesh["command"]],
                                key=lambda row: row["updated_at"], reverse=True)
        events = [
            *command_events(direct_commands, directory / "RF_SAMPLE_2_node.jsonl"),
            *command_events([mesh["command"]], directory / "RF_Mesh_2_chang.jsonl"),
        ]
        self._events = sorted(events, key=lambda row: datetime.fromisoformat(row["timestamp"]),
                              reverse=True)
        for event in self._events:
            event["gateway_id"] = self.gateway_id

        frame = mesh["gateway_rf"]
        self._topology = {
            "gateway_id": self.gateway_id,
            "timestamp": frame["timestamp"],
            "fresh": False,
            "data": {"links": [
                {"a": frame["src"], "b": frame["tx"]},
                {"a": frame["tx"], "b": frame["dst"]},
            ]},
        }
        day = datetime.fromisoformat(frame["timestamp"]).strftime("%d/%m/%Y")
        self.mode = {
            "mode": "replay",
            "date": day,
            "title": f"Phiên thử {day}",
            "mesh": {
                "seq": frame["seq"],
                "src": frame["src"],
                "relay": frame["tx"],
                "dst": frame["dst"],
                "hops": mesh["command"]["result"]["data"]["hops"],
            },
            "samples": [{
                "node_id": event["node_id"],
                "seq": event["data"]["seq"],
                "temp_c": event["data"]["die_temp_c"],
                "time": event["timestamp"],
                "hops": event["data"]["hops"],
            } for event in reversed(self._events)],
        }

    def events(self, limit, kind=None):
        return self._events[:limit] if kind in (None, "telemetry") else []

    def commands(self, limit):
        return self._commands[:limit]

    def command(self, command_id):
        return next((command for command in self._commands if command["id"] == command_id), None)

    def topology(self):
        return [self._topology]

    def nodes(self):
        latest = {}
        for event in self._events:
            latest.setdefault(event["node_id"], event)
        return [{
            "node_id": node_id,
            "gateway_id": self.gateway_id,
            "last_sample_at": event["timestamp"],
            "status_fresh": False,
            "telemetry": event["data"],
        } for node_id, event in sorted(latest.items())]
