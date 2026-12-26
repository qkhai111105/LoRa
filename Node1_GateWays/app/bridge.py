"""Run the physical LoRa gateway and bridge it to an IoT server over HTTP."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import signal
import sys
from threading import Event, Lock
import time
from urllib.parse import urlsplit
from uuid import uuid4

from cloud_sync import CloudSync, LocalStore
from common import normalize_command, to_cli
from radio_adapter import load_gateway, open_gateway


ROOT = Path(__file__).resolve().parent
AUDIT_EVENTS = {'radio_configured', 'joined', 'node_offline', 'control_ack', 'control_timeout'}
SNAPSHOT_FIELDS = {'mode', 'rf_tested', 'wire_version', 'epoch', 'stats', 'nodes', 'routes',
                   'telemetry_count', 'discovered', 'links', 'expected_ids'}


class BridgeLog:
    """Record local evidence and queue selected authenticated events for the server."""

    def __init__(self, path, store, gateway_id, quiet):
        self.evidence = load_gateway().EvidenceLog(path, quiet=quiet)
        self.store, self.gateway_id = store, gateway_id
        self.lock = Lock()

    def record(self, event, **data):
        # Only the JSONL writer is shared with CloudSync. Each store stays on its
        # owning thread, and sync diagnostics never enter the upload queue.
        with self.lock:
            self.evidence(event, **data)

    def enqueue(self, kind, data, event_id=None):
        self.store.event(dict(event_id=event_id or uuid4().hex,
                             gateway_id=self.gateway_id, type=kind,
                             timestamp=datetime.now().astimezone().isoformat(timespec='milliseconds'),
                             data=data))

    def __call__(self, event, **data):
        self.record(event, **data)
        if event == 'telemetry':
            identity = f"{self.gateway_id}:telemetry:{data['node']}:{data['boot']}:{data['seq']}"
            self.enqueue('telemetry', data, event_id=identity)
        elif event in AUDIT_EVENTS:
            self.enqueue('audit', dict(event=event, **data))


def monitored_session(gateway, log, stop_requested, report_snapshot):
    """Keep existing LMv2 ACK checks and gateway polling during a command."""
    class BridgeSession(load_gateway().CommandSession):
        def _wait(self, predicate, deadline):
            def monitored():
                if stop_requested():
                    raise InterruptedError('Gateway stopped while awaiting RF confirmation')
                report_snapshot()
                return predicate()

            return super()._wait(monitored, deadline)

    return BridgeSession(gateway, log)


def execute_command(command, store, session, log, options):
    command_id = str(command['id'])
    if not store.begin(command_id):
        return
    try:
        normalized = normalize_command(command['node_id'], command['command'], command.get('value'))
        log.record('platform_command_started', command_id=command_id, **normalized)
        outcome = session.execute(to_cli(normalized), timeout=options.command_timeout)
    except (InterruptedError, KeyboardInterrupt) as exc:
        store.finish(command_id, options.gateway_id, dict(success=False, stage='delivery_unknown', error=str(exc)))
        raise
    except (KeyError, ValueError) as exc:
        outcome = dict(success=False, stage='validation', error=str(exc))
    except Exception as exc:
        # Faults here can occur after transmission. The gateway must never
        # silently reapply an operation whose delivery state is uncertain.
        outcome = dict(success=False, stage='delivery_unknown', error=str(exc))
    store.finish(command_id, options.gateway_id, outcome)
    log.record('platform_command_finished', command_id=command_id,
               success=outcome['success'], stage=outcome['stage'])


def run(options):
    store = LocalStore(options.db)
    log = None
    gateway = None
    sync = None
    stop = Event()
    stop_sync = Event()
    duration_deadline = None

    def signal_stop(signum, _frame):
        stop.set()

    def stop_requested():
        return stop.is_set() or (options.stop_file is not None and options.stop_file.exists()) or (
            duration_deadline is not None and time.monotonic() >= duration_deadline)

    signals = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, 'SIGBREAK'):
        signals.append(signal.SIGBREAK)
    for signum in signals:
        signal.signal(signum, signal_stop)

    try:
        log = BridgeLog(options.log_dir, store, options.gateway_id, options.quiet)
        gateway = open_gateway(options, log)
        gateway.configure()
        recovered = store.recover_interrupted(options.gateway_id)
        if recovered:
            log.record('platform_recovered_commands', count=recovered, stage='delivery_unknown')
        sync = CloudSync(options.db, options.server, options.gateway_id, stop_sync, log.record)
        sync.start()
        started = time.monotonic()
        duration_deadline = started + options.run_seconds if options.run_seconds else None
        snapshot_at = 0.0

        def report_snapshot():
            nonlocal snapshot_at
            now = time.monotonic()
            if now >= snapshot_at:
                snapshot = {k: v for k, v in gateway.snapshot().items() if k in SNAPSHOT_FIELDS}
                log.record('platform_snapshot', **snapshot)
                log.enqueue('snapshot', snapshot)
                snapshot_at = now + options.snapshot_seconds

        session = monitored_session(gateway, log, stop_requested, report_snapshot)
        log.record('bridge_ready', mode=gateway.radio.evidence_mode, port=options.port,
                   gateway_id=options.gateway_id, frequency_hz=options.frequency,
                   interval_ms=options.interval_ms)
        print(f"LoRa gateway {options.gateway_id} on {options.port} · Log {log.evidence.path}", flush=True)
        command_at = 0.0
        while not stop_requested():
            gateway.step()
            report_snapshot()
            now = time.monotonic()
            if now >= command_at:
                command_at = now + .1
                command = store.next_command()
                if command is not None:
                    execute_command(command, store, session, log, options)
            time.sleep(.005)
        return 0
    except (InterruptedError, KeyboardInterrupt):
        return 0
    except Exception as exc:
        if log is not None:
            log.record('bridge_error', error=str(exc))
        print(str(exc), file=sys.stderr, flush=True)
        return 2
    finally:
        try:
            if gateway is not None:
                gateway.close()
        finally:
            stop_sync.set()
            if sync is not None:
                sync.join(3)
            if log is not None:
                log.record('bridge_stopped', outbox_pending=store.pending())
                log.evidence.close()
            store.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM10')
    parser.add_argument('--frequency', type=int, default=922000000)
    parser.add_argument('--sf', type=int, choices=(7, 9, 12), default=7)
    parser.add_argument('--power', type=int, default=2)
    parser.add_argument('--interval-ms', type=int, default=60000)
    parser.add_argument('--server', default='http://127.0.0.1:8765')
    parser.add_argument('--gateway-id', default='gateway-1')
    parser.add_argument('--db', type=Path, default=ROOT.parent / 'data' / 'gateway.sqlite')
    parser.add_argument('--log-dir', type=Path, default=ROOT.parent / 'logs')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--run-seconds', type=float, default=0, help='0 means run until requested to stop')
    parser.add_argument('--snapshot-seconds', type=float, default=5)
    parser.add_argument('--command-timeout', type=float, default=120)
    parser.add_argument('--stop-file', type=Path, help='Gracefully exit when this file appears')
    parser.add_argument('--quiet', action='store_true')
    options = parser.parse_args()
    normalize_command(2, 'INTERVAL', options.interval_ms)
    address = urlsplit(options.server)
    if address.scheme not in ('http', 'https') or not address.netloc or address.query or address.fragment:
        parser.error('--server must be an HTTP(S) origin without query or fragment')
    if not 850000000 <= options.frequency <= 960000000 or not 0 <= options.power <= 22:
        parser.error('unsupported WB26 frequency or power')
    if options.run_seconds < 0 or not options.snapshot_seconds > 0 or not options.command_timeout > 0:
        parser.error('invalid timeout or snapshot period')
    return run(options)


if __name__ == '__main__':
    raise SystemExit(main())
