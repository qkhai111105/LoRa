"""Start the local IoT server and the LoRa gateway on this PC."""

import argparse
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser


ROOT = Path(__file__).resolve().parent


def wait_server(process, url):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen(url + "/health", timeout=.5) as response:
                if json.load(response).get("ok") is True:
                    return
        except (OSError, ValueError, urllib.error.URLError):
            time.sleep(.2)
    raise RuntimeError("Server cục bộ chưa sẵn sàng")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM10", help="WB26 USB UART")
    parser.add_argument("--server-port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=ROOT.parent / "data")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--run-seconds", type=int)
    args = parser.parse_args()
    try:
        import_module("serial")
        import_module("cryptography.hazmat.primitives.ciphers.aead")
    except ImportError:
        parser.error(f"Thiếu thư viện gateway. Chạy python -m pip install -r \"{ROOT / 'requirements.txt'}\".")
    data = args.data_dir.resolve()
    data.mkdir(parents=True, exist_ok=True)
    url = f"http://127.0.0.1:{args.server_port}"
    with tempfile.TemporaryDirectory(prefix="run_", dir=data) as control:
        stop = Path(control) / "stop"
        server = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--port", str(args.server_port),
                                  "--db", str(data / "server.sqlite3")])
        bridge = None
        try:
            wait_server(server, url)
            args_bridge = [sys.executable, str(ROOT / "bridge.py"), "--port", args.port, "--server", url,
                           "--db", str(data / "gateway.sqlite3"), "--log-dir", str(data / "logs"),
                           "--stop-file", str(stop)]
            if args.run_seconds is not None:
                args_bridge.extend(("--run-seconds", str(args.run_seconds)))
            bridge = subprocess.Popen(args_bridge)
            print(f"Màn hình LoRa Gateway {url}", flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            while bridge.poll() is None and server.poll() is None:
                time.sleep(.4)
            return bridge.returncode if bridge.returncode is not None else 1
        except KeyboardInterrupt:
            print("Đang đóng gateway và nhả cổng COM", flush=True)
            return 0
        finally:
            if bridge is not None and bridge.poll() is None:
                stop.touch()
                try:
                    bridge.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    bridge.terminate()
                    bridge.wait(timeout=5)
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
