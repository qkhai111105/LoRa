"""Shared platform commands and access to the deployed LMv2 wire codec."""

from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys


COMMAND_CODES = {"INTERVAL": 2, "SAMPLE": 3, "STATUS": 5}
MIN_INTERVAL_MS = 5_000
MAX_INTERVAL_MS = 3_600_000


def normalize_command(node_id, command, value=None):
    """Validate one application command and attach its existing RF opcode."""
    if type(node_id) is not int or not 2 <= node_id <= 15:
        raise ValueError("node_id must be an integer between 2 and 15")
    if not isinstance(command, str) or command.upper() not in COMMAND_CODES:
        raise ValueError("command must be STATUS, SAMPLE, or INTERVAL")
    name = command.upper()
    if name == "INTERVAL":
        if type(value) is not int or not MIN_INTERVAL_MS <= value <= MAX_INTERVAL_MS:
            raise ValueError("INTERVAL requires an integer from 5000 to 3600000 milliseconds")
    elif value is not None:
        raise ValueError(f"{name} does not take a value")
    return {"node_id": node_id, "command": name, "value": value, "code": COMMAND_CODES[name]}


def to_cli(normalized):
    """Translate a validated command into the installed gateway session syntax."""
    command = normalize_command(normalized["node_id"], normalized["command"], normalized.get("value"))
    line = f"{command['command']} {command['node_id']}"
    if command["value"] is not None:
        line = f"{line} {command['value']}"
    return line


@lru_cache(maxsize=1)
def load_lmv2():
    """Load the tested Task 3 codec without loading provisioning or opening a radio."""
    path = Path(__file__).resolve().parent / "lmv2" / "host" / "protocol.py"
    spec = spec_from_file_location("lora_platform_lmv2_codec", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load the LMv2 codec from {path}")
    codec = module_from_spec(spec)
    sys.modules[spec.name] = codec
    try:
        spec.loader.exec_module(codec)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    return codec


def encode_packet(key, message):
    """Encode with the same binary layout, CRC and AES-CCM as the firmware."""
    return load_lmv2().encode(key, message)


def decode_packet(key, network_id, raw):
    """Authenticate and decode one LMv2 packet using the deployed codec."""
    return load_lmv2().decode(key, network_id, raw)
