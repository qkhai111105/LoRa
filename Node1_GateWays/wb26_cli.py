"""Readable LMv2 coordinator CLI over WB26, with an explicit USB bench option.

The existing Task3 authenticated wire protocol and registration engine are reused
unchanged. WB26 AT commands are an internal transport detail. A command is not
reported as complete merely because a serial write or radio AT command succeeded.
"""
from __future__ import annotations

import argparse
from collections import deque
import datetime as dt
import importlib.util
import json
from pathlib import Path
import queue
import re
import shlex
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent
REFERENCE_HOST = ROOT / "lmv2" / "host"
if not REFERENCE_HOST.is_dir():
    raise RuntimeError(f"Missing LMv2 host package at {REFERENCE_HOST}")
sys.path.insert(0, str(REFERENCE_HOST))

from protocol import CHALLENGE, INTERVAL, SAMPLE, STATUS  # noqa: E402
from transport import Lines, Radio as ReferenceRadio  # noqa: E402

# Load the reference gateway from its bundled source.
_spec = importlib.util.spec_from_file_location("lmv2_reference_gateway", REFERENCE_HOST / "gateway.py")
if _spec is None or _spec.loader is None:
    raise RuntimeError("Cannot load existing LMv2 Gateway")
_reference = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_reference)
BaseGateway = _reference.Gateway


class EvidenceLog:
    """Keep this run's evidence in this new output folder, never print keys."""

    def __init__(self, directory=None, quiet=False):
        directory = Path(directory) if directory else ROOT / "logs"
        directory.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.path = directory / f"gateway_{stamp}.jsonl"
        self.file = self.path.open("w", encoding="utf-8")
        self.quiet = quiet

    def __call__(self, event, **values):
        row = dict(time=dt.datetime.now().astimezone().isoformat(timespec="milliseconds"),
                   monotonic=time.monotonic(), event=event, **values)
        self.file.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.file.flush()
        if not self.quiet and event in ("joined", "telemetry", "control_ack", "control_timeout", "node_offline"):
            print(json.dumps(row, ensure_ascii=False), flush=True)

    def close(self):
        self.file.close()


class WB26Radio(ReferenceRadio):
    """Documented WB26 private LoRa profile, queried and verified on startup."""

    def __init__(self, port, log, frequency_hz=922000000, sf=7, power_dbm=2,
                 allow_unknown_firmware=False, restore_on_close=True):
        super().__init__(port, log)
        self.frequency_hz, self.sf, self.power_dbm = frequency_hz, sf, power_dbm
        self.allow_unknown_firmware = allow_unknown_firmware
        self.version = None
        self.profile_before = None
        self.restore_on_close = restore_on_close
        self._restore_radio = None
        self._profile_changed = False
        self._closed = False
        self.evidence_mode = "HARDWARE_RF_WB26"

    def poll(self):
        for line in self.read():
            if "+LORARECV:" in line:
                value = line.split("+LORARECV:", 1)[1].strip()
                try:
                    if not re.fullmatch(r"[0-9a-fA-F \t]+", value):
                        raise ValueError("non-hex packet")
                    raw = bytes.fromhex(value)
                    if not 1 <= len(raw) <= 242:
                        raise ValueError("packet size")
                    self.packets.append(raw)
                    self.log("rf_rx", raw=raw.hex(), bytes=len(raw))
                except ValueError:
                    self.log("radio_parse_error", line=line)
                continue
            self.responses.append(line)
            text = line.strip()
            if text == "OK":
                self.done = True
            elif text in ("ERROR", "BAD PARM") or text.startswith("ERR+"):
                self.done = self.error = True
            if text.startswith("+DEVEUI:"):
                value = "".join(text.split(":", 1)[1].split())
                if re.fullmatch(r"[0-9a-fA-F]{16}", value):
                    self.eui = value.upper()
            if text.startswith("+VER:"):
                self.version = text.split(":", 1)[1].strip()
            if not text.startswith("AT+LORASEND="):
                self.log("radio_line", line=line)

    def _query(self, command, service):
        for attempt in range(1, 4):
            try:
                return self.at(command, service=service)
            except TimeoutError:
                self.log("at_config_retry", command=command, attempt=attempt)
                if attempt == 3:
                    raise
                until = time.monotonic() + .2
                while time.monotonic() < until:
                    self.poll()
                    if service:
                        service()
                    time.sleep(.005)

    def configure(self, service=None):
        self._query("AT+VER?", service)
        if not self.version:
            raise RuntimeError("WB26 did not return its firmware version")
        if ".71-02.00.00_" not in self.version and not self.allow_unknown_firmware:
            raise RuntimeError("Unverified WB26 AT profile; inspect version before allowing this firmware")
        self._query("AT+DEVEUI?", service)
        if not self.eui:
            raise RuntimeError("WB26 did not return a valid 8-byte DevEUI")
        before_mode = self._query("AT+MODE?", service)
        before_radio = self._query("AT+LORA?", service) if any(s.replace(" ", "").strip() == "+MODE:LORA" for s in before_mode) else []
        self.profile_before = dict(mode=before_mode, radio=before_radio)
        for line in before_radio:
            if line.strip().startswith("+LORA:"):
                value = line.split(":", 1)[1].replace(" ", "").strip()
                if re.fullmatch(r"(RX|CAD|SLEEP),\d{9},(7|9|12),\d{1,2}", value):
                    self._restore_radio = value
        self._query("AT+MODE=LORA", service)
        self._profile_changed = True
        self._query(f"AT+LORA=RX,{self.frequency_hz},{self.sf},{self.power_dbm}", service)
        after = self._query("AT+LORA?", service)
        expected = f"RX,{self.frequency_hz},{self.sf},{self.power_dbm}"
        values = [s.split(":", 1)[1].replace(" ", "").strip() for s in after if s.strip().startswith("+LORA:")]
        if values != [expected]:
            raise RuntimeError("WB26 radio readback differs from requested RX profile")
        self.log("radio_configured", eui=self.eui, firmware=self.version,
                 frequency_hz=self.frequency_hz, sf=self.sf, power_dbm=self.power_dbm,
                 receiver_mode="RX", before=self.profile_before,
                 phy_unexposed=["syncword", "coding_rate", "header", "crc", "iq", "preamble"])

    def send(self, raw, service=None):
        if not 1 <= len(raw) <= 242:
            raise ValueError("WB26 data must be 1..242 bytes")
        self.log("rf_tx", raw=raw.hex(), bytes=len(raw))
        # Long SF12 packets may occupy the radio longer than the UART query timeout.
        return self.at("AT+LORASEND=FFFFFFFFFFFFFFFF,RX,HEX," + raw.hex().upper(),
                       timeout=15 if self.sf == 12 else 5, service=service)

    def close(self):
        if self._closed:
            return
        try:
            if self.restore_on_close and self._profile_changed and self._restore_radio:
                expected = self._restore_radio
                self.at("AT+LORA=" + expected, timeout=3)
                after = self.at("AT+LORA?", timeout=3)
                values = [s.split(":", 1)[1].replace(" ", "").strip() for s in after if s.strip().startswith("+LORA:")]
                self.log("radio_restored", verified=values == [expected], restored_profile=expected)
            elif self._profile_changed:
                self.log("radio_restore_skipped", reason=("explicit_keep_radio_profile" if not self.restore_on_close
                         else "prior protocol was not LORA or prior RF profile could not be parsed"))
        except Exception as exc:
            self.log("radio_restore_failed", error=str(exc))
        finally:
            self._closed = True
            super().close()


class UsbBenchRadio(Lines):
    """Explicit wired LMv2 testing; this is never evidence of RF communication."""

    def __init__(self, port, log):
        super().__init__(port, 115200, log)
        self.packets = deque()
        self.eui = None
        self.evidence_mode = "WIRED_USB_BENCH_NO_RF"

    def configure(self, service=None):
        self.log("usb_bench_configured", port=self.port, baud=115200,
                 mode=self.evidence_mode, rf_tested=False)
        self.poll()
        if service:
            service()

    def poll(self):
        for line in self.read():
            if line.startswith("MESH_TX ") and not line.startswith("MESH_TX src="):
                try:
                    value = line[len("MESH_TX "):].strip()
                    if not re.fullmatch(r"[0-9a-fA-F]+", value):
                        raise ValueError("non-hex packet")
                    raw = bytes.fromhex(value)
                    if not 52 <= len(raw) <= 242:
                        raise ValueError("packet size")
                    self.packets.append(raw)
                    self.log("usb_bench_rx", raw=raw.hex(), bytes=len(raw), rf_tested=False)
                except ValueError:
                    self.log("usb_bench_parse_error", line=line)
            else:
                self.log("usb_bench_line", line=line)

    def send(self, raw, service=None):
        if not 52 <= len(raw) <= 242:
            raise ValueError("LMv2 packet size must be 52..242 bytes")
        self.command("MESH_RX " + raw.hex().upper())
        self.log("usb_bench_tx", raw=raw.hex(), bytes=len(raw), rf_tested=False)
        if service:
            service()


class CommandGateway(BaseGateway):
    """Capture authenticated telemetry arrival order without changing LMv2 wire."""

    def __init__(self, cfg, log, radio):
        self.telemetry_number = 0
        self.telemetry_arrivals = deque(maxlen=2000)
        super().__init__(cfg, log, with_debug=False, radio=radio)

    def enqueue(self, raw):
        super().enqueue(raw)
        if raw[34] == CHALLENGE and isinstance(self.radio, WB26Radio):
            # Let a node's queued HELLO finish before the half-duplex join reply.
            self.next_tx = max(self.next_tx, self.clock() + 1.5)

    def deliver(self, message, duplicate):
        before = len(self.telemetry)
        latest = self.telemetry[-1] if self.telemetry else None
        super().deliver(message, duplicate)
        # Reference Gateway caps its list at 2000, so length alone is insufficient.
        if self.telemetry and (len(self.telemetry) != before or self.telemetry[-1] is not latest):
            self.telemetry_number += 1
            self.telemetry_arrivals.append((self.telemetry_number, self.clock(), dict(self.telemetry[-1])))

    def snapshot(self):
        value = super().snapshot()
        value["mode"] = getattr(self.radio, "evidence_mode", "INJECTED_TRANSPORT_UNVERIFIED")
        value["rf_tested"] = value["mode"] == "HARDWARE_RF_WB26" and self.engine.stats.get("rx", 0) > 0
        if value["mode"] == "WIRED_USB_BENCH_NO_RF":
            for link in value["links"]:
                link["evidence"] = "wired_usb_bench"
        return value


class CommandSession:
    def __init__(self, gateway, log):
        self.gateway, self.log = gateway, log

    def _wait(self, predicate, deadline):
        while time.monotonic() < deadline:
            self.gateway.step()
            if predicate():
                return True
            time.sleep(.005)
        return False

    def _registered(self, node_id):
        node = self.gateway.nodes.get(node_id)
        return bool(node and node.get("online") and not node.get("joining"))

    def nodes(self):
        now = self.gateway.clock()
        rows = []
        for node_id in sorted(set(self.gateway.nodes) | set(self.gateway.discovered)):
            node = self.gateway.nodes.get(node_id)
            found = self.gateway.discovered.get(node_id, {})
            rows.append(dict(id=node_id, registered=bool(node),
                             online=bool(node and node.get("online")),
                             joining=bool(node and node.get("joining")),
                             role=(node or found).get("role"),
                             age_s=round(now - (node or found).get("last_seen", now), 1),
                             interval_ms=node.get("interval_ms") if node else None,
                             latest=node.get("latest") if node else None))
        snapshot = self.gateway.snapshot()
        return dict(command="NODES", success=True, mode=snapshot["mode"],
                    rf_tested=snapshot["rf_tested"], nodes=rows)

    def execute(self, command, timeout=120):
        words = shlex.split(command)
        if not words:
            raise ValueError("Empty command")
        name = words[0].upper()
        if name == "NODES" and len(words) == 1:
            return self.nodes()
        if name not in ("STATUS", "SAMPLE", "INTERVAL"):
            raise ValueError("Use NODES, STATUS <id>, SAMPLE <id>, INTERVAL <id> <ms>")
        if len(words) != (3 if name == "INTERVAL" else 2):
            raise ValueError("Wrong number of command arguments")
        node_id = int(words[1], 0)
        cfg = self.gateway.cfg
        if node_id == cfg["gateway_id"] or node_id not in cfg["allowed_ids"] or str(node_id) not in cfg["node_keys"]:
            raise ValueError("Node ID is not provisioned for this gateway")
        arg = int(words[2], 0) if name == "INTERVAL" else 0
        if name == "INTERVAL" and not 5000 <= arg <= 3600000:
            raise ValueError("INTERVAL must be 5000..3600000 ms")
        start = time.monotonic()
        deadline = start + timeout
        result = dict(command=name, node=node_id, success=False,
                      mode=self.gateway.snapshot()["mode"], rf_tested=self.gateway.snapshot()["rf_tested"])
        self.log("cli_wait_registration", command=name, node=node_id, timeout_s=timeout)
        if not self._wait(lambda: self._registered(node_id), deadline):
            result.update(stage="registration", error="No authenticated completed registration before timeout")
            self.log("cli_result", **result)
            return result
        node_boot = self.gateway.nodes[node_id]["boot"]
        baseline = self.gateway.telemetry_number
        issued = self.gateway.clock()
        op = {"STATUS": STATUS, "SAMPLE": SAMPLE, "INTERVAL": INTERVAL}[name]
        message = self.gateway.control(node_id, op, arg)
        result["control_seq"] = message.seq
        if not self._wait(lambda: message.seq in self.gateway.results, deadline):
            result.update(stage="ack", error="No matching authenticated control ACK before timeout")
            self.log("cli_result", **result)
            return result
        ack = self.gateway.results[message.seq]
        result["ack"] = dict(ack)
        if ack.get("status") != 0 or ack.get("node") != node_id or ack.get("seq") != message.seq:
            result.update(stage="ack", error="Control was rejected or exhausted retries")
            self.log("cli_result", **result)
            return result
        if name in ("STATUS", "SAMPLE"):
            def sample():
                for serial, received, row in self.gateway.telemetry_arrivals:
                    if (serial > baseline and received >= issued and row["node"] == node_id
                            and row["boot"] == f"{node_boot:016X}"
                            and row["seq"] > ack["reply_seq"]):
                        return row
                return None
            if not self._wait(lambda: sample() is not None, deadline):
                result.update(stage="data", error="Matched ACK received, but no fresh authenticated DATA before timeout")
                self.log("cli_result", **result)
                return result
            result["data"] = sample()
            # The existing DATA payload has no request ID. Preserve the distinction.
            result["data_correlation"] = "same node and boot; DATA sequence follows the authenticated command ACK"
            # DATA receive queued an authenticated ACK. Give it time to leave the
            # transport before a successful one-shot CLI closes its serial port.
            self._wait(lambda: not self.gateway.outgoing, min(deadline, time.monotonic() + 4))
            result["gateway_tx_queue_drained"] = not self.gateway.outgoing
        else:
            result["interval_ms"] = self.gateway.nodes[node_id]["interval_ms"]
        result.update(success=True, stage="complete", rf_tested=self.gateway.snapshot()["rf_tested"],
                      elapsed_s=round(time.monotonic() - start, 3))
        self.log("cli_result", **result)
        return result


def build_gateway(cfg, log, radio=None):
    """Injection point for an explicitly selected physical or test transport."""
    if radio is None:
        radio = WB26Radio(cfg["radio_port"], log, cfg["frequency_hz"], cfg["spreading_factor"], cfg["power_dbm"])
    return CommandGateway(cfg, log, radio=radio)


def parser():
    p = argparse.ArgumentParser(description="LMv2 gateway commands, WB26 RX 922 MHz by default")
    p.add_argument("--config", type=Path, default=REFERENCE_HOST / "provisioning.json")
    p.add_argument("--port", default="COM10", help="WB26 Enhanced UART, 9600 baud")
    p.add_argument("--frequency", type=int, default=922000000, help="WB26 private LoRa frequency in Hz")
    p.add_argument("--sf", type=int, choices=(7, 9, 12), default=7)
    p.add_argument("--power", type=int, default=2, help="WB26 configured TX power, 0..22 dBm")
    p.add_argument("--allow-unknown-firmware", action="store_true", help="Explicitly permit an unverified WB26 AT version")
    p.add_argument("--keep-radio-profile", action="store_true", help="Keep 922 MHz profile on exit; default restores a captured prior LORA profile")
    p.add_argument("--usb-bench-port", help="Explicit wired 115200 baud MESH_RX/MESH_TX bench, no RF claim")
    p.add_argument("--command", "-c", action="append", default=[], help='Batch command, e.g. "STATUS 3"; may repeat')
    p.add_argument("--status", type=int, action="append", default=[], metavar="ID")
    p.add_argument("--sample", type=int, action="append", default=[], metavar="ID")
    p.add_argument("--timeout", type=float, default=120, help="Total registration/ACK/DATA timeout per batch command")
    p.add_argument("--listen", type=float, default=0, help="Service gateway for N seconds before commands")
    p.add_argument("--interactive", action="store_true", help="Continue with the same command vocabulary after batch commands")
    p.add_argument("--result", type=Path, help="Write command results as JSON; contains no provisioned keys")
    p.add_argument("--log-dir", type=Path)
    p.add_argument("--quiet", action="store_true", help="Print command results without event progress")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if not 850000000 <= args.frequency <= 960000000 or not 0 <= args.power <= 22:
        raise SystemExit("WB26 frequency must be 850000000..960000000 Hz and power 0..22 dBm")
    if args.timeout <= 0 or args.listen < 0:
        raise SystemExit("Timeout must be positive and listen duration nonnegative")
    cfg = json.loads(args.config.read_text(encoding="utf-8-sig"))
    cfg.update(radio_port=args.port, frequency_hz=args.frequency, spreading_factor=args.sf, power_dbm=args.power)
    commands = list(args.command) + [f"STATUS {n}" for n in args.status] + [f"SAMPLE {n}" for n in args.sample]
    log = EvidenceLog(args.log_dir, args.quiet)
    gateway = None
    results = []
    exit_code = 0
    try:
        if args.usb_bench_port:
            radio = UsbBenchRadio(args.usb_bench_port, log)
        else:
            radio = WB26Radio(args.port, log, args.frequency, args.sf, args.power, args.allow_unknown_firmware,
                              restore_on_close=not args.keep_radio_profile)
        gateway = build_gateway(cfg, log, radio=radio)
        gateway.configure()
        log("cli_start", mode=gateway.snapshot()["mode"], with_debug=False,
            expected_node_ids=[n for n in cfg["allowed_ids"] if n != cfg["gateway_id"]])
        session = CommandSession(gateway, log)
        if args.listen:
            session._wait(lambda: False, time.monotonic() + args.listen)
        for command in commands:
            value = session.execute(command, args.timeout)
            results.append(value)
            print(json.dumps(value, ensure_ascii=False), flush=True)
            if not value["success"]:
                exit_code = 2
        if args.interactive or (not commands and not args.listen):
            inbox = queue.Queue()
            def read_input():
                while True:
                    try:
                        inbox.put(input())
                    except EOFError:
                        inbox.put("QUIT")
                        return
            threading.Thread(target=read_input, daemon=True).start()
            print("NODES | STATUS <id> | SAMPLE <id> | INTERVAL <id> <ms> | QUIT", flush=True)
            while True:
                gateway.step()
                try:
                    command = inbox.get_nowait().strip()
                except queue.Empty:
                    time.sleep(.005)
                    continue
                if not command:
                    continue
                if command.upper() in ("QUIT", "EXIT"):
                    break
                try:
                    value = session.execute(command, args.timeout)
                    results.append(value)
                    print(json.dumps(value, ensure_ascii=False), flush=True)
                except ValueError as exc:
                    print("Command error:", exc, flush=True)
        elif not commands:
            value = session.nodes()
            results.append(value)
            print(json.dumps(value, ensure_ascii=False), flush=True)
    except KeyboardInterrupt:
        exit_code = 130
    except Exception as exc:
        # No config/key contents are included in exception output.
        value = dict(success=False, stage="startup_or_transport", error=str(exc))
        results.append(value)
        log("cli_error", **value)
        print(json.dumps(value, ensure_ascii=False), file=sys.stderr, flush=True)
        exit_code = 2
    finally:
        if gateway:
            log("gateway_stop", **gateway.snapshot())
            gateway.close()
        if args.result:
            args.result.parent.mkdir(parents=True, exist_ok=True)
            args.result.write_text(json.dumps(dict(results=results, log=str(log.path)), ensure_ascii=False, indent=2), encoding="utf-8")
        log.close()
        print("Evidence log:", log.path, flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
