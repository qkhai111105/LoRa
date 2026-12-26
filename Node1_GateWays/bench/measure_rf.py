"""Measure the actual WB26 + C562RE + L476RG/Ra-01SH bench without synthesizing packets."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time

from rf_evidence import NODE_IDS, required_gap_limit, summarize, write_json_atomic


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from wb26_cli import CommandGateway, CommandSession, EvidenceLog, REFERENCE_HOST, WB26Radio
from transport import Lines

PROGRAMMER = Path(r"D:\Riot Games\STM32CubeIDE_2.2.0\STM32CubeIDE\plugins\com.st.stm32cube.ide.mcu.externaltools.cubeprogrammer.win32_2.2.500.202603051304\tools\bin\STM32_Programmer_CLI.exe")
WB_SIGNAL = re.compile(r"^\+LORASTATUS:\s*(-?\d+)\s+(-?\d+)\s*$")
DRAIN_SECONDS = 23


def request_windows_awake():
    """Prevent automatic system sleep for this thread without changing the power plan."""
    import ctypes
    continuous, system_required = 0x80000000, 0x00000001
    setter = ctypes.WinDLL("Kernel32", use_last_error=True).SetThreadExecutionState
    setter.argtypes = (ctypes.c_uint32,)
    setter.restype = ctypes.c_uint32
    if not setter(continuous | system_required):
        raise OSError("Windows did not grant the temporary request to stay awake")
    return lambda: setter(continuous)


class StopRequested(Exception):
    pass


class BenchGateway(CommandGateway):
    def __init__(self, config, log, radio, ports, stop_file):
        self.ports = ports
        self.stop_file = stop_file
        super().__init__(config, log, radio)

    def step(self):
        if self.stop_file and self.stop_file.exists():
            raise StopRequested("Stop file detected")
        super().step()

    def debug_poll(self):
        for node, port in self.ports.items():
            for line in port.read():
                self.log("node_uart", node=node, line=line)


def wait(gateway, predicate, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        gateway.step()
        if predicate():
            return True
        time.sleep(.013)
    return False


def on_air(gateway, node):
    entry = gateway.nodes.get(node, {})
    return entry.get("online") and not entry.get("joining")


def sample_wb26(gateway, phase):
    try:
        lines = gateway.radio.at("AT+LORASTATUS?", timeout=1.6, service=gateway.debug_poll)
        for line in lines:
            match = WB_SIGNAL.match(line)
            if match:
                gateway.log("rf_signal", receiver="WB26 gateway", phase=phase,
                            rssi_dbm=float(match[1]), snr_db=float(match[2]), subject="last RX packet")
                return
    except (TimeoutError, RuntimeError) as error:
        gateway.log("rf_signal_unavailable", receiver="WB26 gateway", error=str(error))


def reboot_node_3(gateway):
    old = gateway.nodes[3]["boot"]
    before = time.monotonic()
    result = subprocess.run([str(PROGRAMMER), "-c", "port=SWD", "mode=UR",
                             "sn=0670FF535752877167093735", "-rst"], capture_output=True, timeout=20)
    if result.returncode:
        return dict(verified=False, error="ST-LINK reset did not complete")
    recovered = wait(gateway, lambda: on_air(gateway, 3) and gateway.nodes[3]["boot"] != old, 90)
    return dict(verified=recovered, elapsed_s=round(time.monotonic()-before, 3),
                old_boot=f"{old:016X}", new_boot=f"{gateway.nodes[3]['boot']:016X}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--observe-seconds", type=float, default=90)
    parser.add_argument("--samples-per-node", type=int, default=2)
    parser.add_argument("--restart-test", action="store_true")
    parser.add_argument("--stop-file", type=Path, help="Create this file to stop gracefully and save partial results")
    parser.add_argument("--progress-seconds", type=float, default=60, help="How often to update progress.json")
    parser.add_argument("--keep-awake", action="store_true", help="Prevent automatic system sleep for this run on Windows")
    parser.add_argument("--gateway-port", default="COM10")
    parser.add_argument("--node2-port", default="COM12")
    parser.add_argument("--node3-port", default="COM19")
    args = parser.parse_args()
    if any(not math.isfinite(s) or s <= 0 for s in (args.observe_seconds, args.progress_seconds)) or args.samples_per_node < 0:
        parser.error("positive finite times and nonnegative sample count required")
    if args.stop_file and args.stop_file.exists():
        parser.error("stop file already exists; choose an unused path")
    if args.keep_awake and sys.platform != "win32":
        parser.error("--keep-awake is available on Windows only")
    args.output.mkdir(parents=True, exist_ok=False)
    log = EvidenceLog(args.output, quiet=True)
    period_s = 60
    ports = {}
    gateway = None
    observe_start = None
    observe_until = None
    radio = None
    release_awake = None
    result = dict(mode="physical bench RF", date=datetime.now().astimezone().isoformat(),
                  frequency_hz=922000000, bandwidth_khz=125, sf=7, power_dbm=2, commands=[],
                  target_observation_s=args.observe_seconds, completed_requested_passive_observation=False,
                  nominal_period_s=period_s, status="initializing", raw_log=log.path.name)

    def progress(phase):
        now = time.monotonic()
        elapsed = max(now - observe_start, 0) if observe_start is not None else 0
        if observe_until is not None:
            elapsed = min(elapsed, args.observe_seconds)
        elapsed = result.get("actual_passive_observation_s", elapsed)
        nodes = []
        if gateway:
            for node in NODE_IDS:
                entry = gateway.nodes.get(node, {})
                nodes.append(dict(node=node, online=bool(on_air(gateway, node)),
                                  last_seen_age_s=round(now-entry["last_seen"], 1) if "last_seen" in entry else None,
                                  last_data_sequence=(entry.get("latest") or {}).get("seq")))
        write_json_atomic(args.output / "progress.json", dict(
            phase=phase, updated_at=datetime.now().astimezone().isoformat(timespec="seconds"),
            elapsed_passive_s=round(elapsed, 1), target_passive_s=args.observe_seconds,
            passive_complete=result["completed_requested_passive_observation"],
            authenticated_data_since_gateway_start=gateway.telemetry_number if gateway else 0,
            nodes=nodes, raw_log=log.path.name, stop_file=str(args.stop_file) if args.stop_file else None))

    try:
        progress("initializing")
        if args.keep_awake:
            release_awake = request_windows_awake()
            result["temporary_windows_awake_request"] = True
        config = json.loads((REFERENCE_HOST / "provisioning.json").read_text(encoding="utf-8-sig"))
        config["interval_ms"] = period_s * 1000
        for node, port in zip(NODE_IDS, (args.node2_port, args.node3_port)):
            ports[node] = Lines(port, 115200, log)
        radio = WB26Radio(args.gateway_port, log)
        gateway = BenchGateway(config, log, radio, ports, args.stop_file)
        gateway.configure()
        ports[2].command("JOIN")
        wait(gateway, lambda: on_air(gateway, 2), 23)
        if not on_air(gateway, 3):
            ports[3].command("JOIN")
        if not wait(gateway, lambda: on_air(gateway, 2) and on_air(gateway, 3), 95):
            raise RuntimeError("Both nodes did not become online")
        start = time.monotonic()
        print("Physical nodes 2 and 3 online; measuring", flush=True)
        result["window"] = dict(start=start, end=start, drain_end=start)
        session = CommandSession(gateway, log)
        for _ in range(args.samples_per_node):
            for node in (2, 3):
                value = session.execute(f"SAMPLE {node}", timeout=60)
                result["commands"].append(value)
                print("SAMPLE", node, value["success"], value.get("ack", {}).get("roundtrip_ms"), flush=True)
                sample_wb26(gateway, f"after_sample_{node}")
        observe_start = time.monotonic()
        observe_until = observe_start + args.observe_seconds
        next_signal = observe_start
        next_progress = observe_start + args.progress_seconds
        progress("observing")
        while time.monotonic() < observe_until:
            gateway.step()
            now = time.monotonic()
            if now >= next_signal:
                sample_wb26(gateway, "passive")
                next_signal = now + 25
            if now >= next_progress:
                progress("observing")
                next_progress = now + args.progress_seconds
            time.sleep(.012)
        result["window"]["end"] = time.monotonic()
        result["completed_requested_passive_observation"] = True
        progress("draining")
        wait(gateway, lambda: False, DRAIN_SECONDS)
        result["window"]["drain_end"] = time.monotonic()
        result["completed_delivery_drain"] = True
        if args.restart_test:
            result["node3_restart"] = reboot_node_3(gateway)
            print("NODE 3 restart", result["node3_restart"], flush=True)
        result["status"] = "completed"
    except (StopRequested, KeyboardInterrupt) as error:
        result.update(status="stopped", stop_reason=str(error) or "Keyboard interrupt")
    except Exception as error:
        result.update(status="failed", error=str(error))
    finally:
        ended = time.monotonic()
        result["actual_passive_observation_s"] = round(max(0, min(ended, observe_until)-observe_start), 3) if observe_start is not None else 0
        if window := result.get("window"):
            if window["end"] == window["start"]:
                window["end"] = ended
            if window["drain_end"] == window["start"]:
                window["drain_end"] = ended
        cleanup = ([gateway.close] if gateway else [radio.close] if radio else []) + [port.close for port in ports.values()]
        for close in cleanup:
            try:
                close()
            except Exception as error:
                result.setdefault("cleanup_errors", []).append(str(error))
        if release_awake:
            release_awake()
        log.close()
        if window and window["end"] > window["start"]:
            try:
                summarize(log.path, args.output, result)
                gap_limit_s = required_gap_limit(period_s)
                result["diagnostic_gap_limit_s"] = gap_limit_s
                for node in result["nodes"]:
                    node["exceeded_diagnostic_gap_limit"] = node["max_data_gap_s"] > gap_limit_s
            except Exception as error:
                result.update(status="failed", analysis_error=str(error))
        if result.get("cleanup_errors") and result["status"] == "completed":
            result["status"] = "failed"
        result.setdefault("completed_delivery_drain", False)
        write_json_atomic(args.output / "summary.json", result)
        progress(result["status"])
        print("BENCH", args.output, flush=True)
    if result["status"] == "failed":
        print(result.get("error") or result.get("analysis_error") or result["cleanup_errors"], file=sys.stderr)
        return 1
    return 130 if result["status"] == "stopped" else 0


if __name__ == "__main__":
    raise SystemExit(main())
