"""Reduce one bench JSONL stream into packet- and signal-level evidence."""

import csv
import json
import re
from statistics import median


NODE_IDS = (2, 3)
TX = re.compile(r"^MESH_TX src=(\d+) dst=1 next=\d+ hop=0 ttl=\d+ attempt=(\d+) seq=(\d+) kind=5$")
BOOT = re.compile(r"^STATUS\b.*\bboot=([0-9a-fA-F]{16})\b")
RA_SIGNAL = re.compile(r"\brssi_x10=(-?\d+) snr_x10=(-?\d+)\b")
PACKET_COLUMNS = ("node", "boot", "sequence", "first_tx_time", "delivered", "receive_time",
                  "launch_to_receive_ms", "hops", "payload_bytes")
SIGNAL_COLUMNS = ("time", "receiver", "rssi_dbm", "snr_db")


def required_gap_limit(period_s):
    """Flag telemetry silence beyond three nominal reporting periods."""
    return period_s * 3


def write_json_atomic(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def largest_gap(arrivals, start, end):
    latest = start
    largest = 0.0
    for arrival in arrivals:
        if start <= arrival <= end:
            largest = max(largest, arrival - latest)
            latest = arrival
    return round(max(largest, end - latest), 3)


def summarize(path, directory, result):
    start, end, drained = (result["window"][key] for key in ("start", "end", "drain_end"))
    duration = end - start
    active_boot = {}
    last_known_boot = {}
    attempts = {}
    deliveries = {}
    signal_stats = {}
    arrivals = {node: [] for node in NODE_IDS}
    per_node = {
        node: dict(node=node, attempted=0, received=0, retransmissions_in_window=0,
                   tx_without_boot=0, received_without_tx_marker=0, offline_events=0,
                   boot_changes=0, boot_ids=[], delays=[])
        for node in NODE_IDS
    }
    invalid_records = 0

    def remember_boot(node, boot, in_window):
        old = last_known_boot.get(node)
        last_known_boot[node] = boot
        active_boot[node] = boot
        totals = per_node[node]
        if in_window:
            if old is not None and old != boot:
                totals["boot_changes"] += 1
            if boot not in totals["boot_ids"]:
                totals["boot_ids"].append(boot)

    with (directory / "signal.csv").open("w", encoding="utf-8-sig", newline="") as signal_stream:
        signals = csv.DictWriter(signal_stream, fieldnames=SIGNAL_COLUMNS)
        signals.writeheader()

        def write_signal(stamp, receiver, rssi, snr):
            signals.writerow(dict(time=stamp, receiver=receiver, rssi_dbm=rssi, snr_db=snr))
            stats = signal_stats.setdefault(receiver, dict(receiver=receiver, samples=0,
                                                            rssi_dbm=[rssi, rssi], snr_db=[snr, snr]))
            stats["samples"] += 1
            stats["rssi_dbm"] = [min(stats["rssi_dbm"][0], rssi), max(stats["rssi_dbm"][1], rssi)]
            stats["snr_db"] = [min(stats["snr_db"][0], snr), max(stats["snr_db"][1], snr)]

        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    invalid_records += 1
                    continue
                now, event = record["monotonic"], record["event"]
                if now > drained:
                    break
                in_window = start <= now <= end
                node = record.get("node")
                tracked = node in per_node
                if event == "joined" and tracked:
                    remember_boot(node, record["boot"].upper(), in_window)
                elif event == "node_uart" and tracked:
                    mark = record["line"]
                    boot = BOOT.match(mark)
                    if boot:
                        remember_boot(node, boot[1].upper(), in_window)
                    elif mark.startswith("MESH_INIT "):
                        # Prevent any TX from the new firmware boot using the previous identity.
                        active_boot.pop(node, None)
                    if not in_window:
                        continue
                    if match := TX.match(mark):
                        if int(match[1]) == node:
                            boot = active_boot.get(node)
                            first = match[2] == "0"
                            if boot is None and first:
                                per_node[node]["tx_without_boot"] += 1
                            elif boot is not None:
                                key = (node, boot, int(match[3]))
                                if first:
                                    attempts.setdefault(key, record)
                                elif key in attempts:
                                    per_node[node]["retransmissions_in_window"] += 1
                    if node == 3 and (signal := RA_SIGNAL.search(mark)):
                        write_signal(record["time"], "Ra-01SH node 3", int(signal[1])/10, int(signal[2])/10)
                elif event == "telemetry" and tracked and now >= start:
                    key = (node, record["boot"].upper(), record["seq"])
                    if key not in deliveries:
                        deliveries[key] = record
                        if in_window:
                            arrivals[node].append(now)
                elif event == "node_offline" and tracked and in_window:
                    per_node[node]["offline_events"] += 1
                elif event == "rf_signal" and in_window:
                    write_signal(record["time"], record["receiver"], record["rssi_dbm"], record["snr_db"])

    with (directory / "packets.csv").open("w", encoding="utf-8-sig", newline="") as packet_stream:
        packets = csv.DictWriter(packet_stream, fieldnames=PACKET_COLUMNS)
        packets.writeheader()
        for (node, boot, sequence), tx in attempts.items():
            rx = deliveries.get((node, boot, sequence))
            if rx and rx["monotonic"] < tx["monotonic"]:
                rx = None
            totals = per_node[node]
            totals["attempted"] += 1
            if boot not in totals["boot_ids"]:
                totals["boot_ids"].append(boot)
            delay = round(1000 * (rx["monotonic"] - tx["monotonic"]), 1) if rx else None
            if rx:
                totals["received"] += 1
                totals["delays"].append(delay)
            packets.writerow(dict(node=node, boot=boot, sequence=sequence, first_tx_time=tx["time"],
                                  delivered=bool(rx), receive_time=rx["time"] if rx else "",
                                  launch_to_receive_ms=delay, hops=rx["hops"] if rx else "",
                                  payload_bytes=27 if rx else 0))

    for (node, boot, sequence), rx in deliveries.items():
        tx = attempts.get((node, boot, sequence))
        if rx["monotonic"] <= end and (not tx or tx["monotonic"] > rx["monotonic"]):
            per_node[node]["received_without_tx_marker"] += 1

    for node, totals in per_node.items():
        delays = totals.pop("delays")
        attempts_count, received = totals["attempted"], totals["received"]
        totals.update(lost=attempts_count-received,
                      delivery_pct=round(100*received/attempts_count, 2) if attempts_count else None,
                      median_tx_to_rx_ms=round(median(delays), 1) if delays else None,
                      application_goodput_bps=round(received*27*8/duration, 2) if duration else None,
                      max_data_gap_s=largest_gap(arrivals[node], start, end),
                      accepted_during_observation=len(arrivals[node]))
    result.update(duration_s=round(duration, 3), nodes=list(per_node.values()),
                  invalid_log_records=invalid_records,
                  data_definition="Unique NodeID/BootID/Seq with source UART attempt=0, matched to authenticated DATA by end of drain; unbound markers excluded and counted",
                  latency_definition="PC monotonic time from source UART TX marker to authenticated gateway DATA; includes UART and software",
                  goodput_definition="Matched 27-byte LMv2 DATA application bodies divided by observation duration",
                  gap_definition="Largest gap between accepted gateway DATA, including observation boundaries and excluding drain",
                  signal_summary=list(signal_stats.values()))
