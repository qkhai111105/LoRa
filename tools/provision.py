"""Create local gateway credentials and matching firmware profiles."""

import argparse
import json
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "Node1_GateWays/app/lmv2/host/provisioning.json"
PREVIOUS_CONFIGS = (
    ROOT / "Node1_GateWays/lmv2/host/provisioning.json",
    ROOT / "Task3_LoRa_Mesh_29-11-2026/host/provisioning.json",
)
C562_PROFILES = ROOT / "Node2/firmware/app/profiles"
L476_PROFILES = ROOT / "Node3/include/profiles"
ROLES = {2: "relay", 3: "relay", 4: "end", 5: "end", 6: "relay"}


def write_profile(directory, node, role, config):
    def c_array(key):
        return "{" + ", ".join(f"0x{value:02x}" for value in bytes.fromhex(key)) + "}"

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"node{node}_{role}.h"
    path.write_text(
        "/* Local credentials. Keep this file private. */\n"
        f"#define LORA_DEMO_KEY {c_array(config['network_key'])}\n"
        f"#define LORA_NODE_KEY {c_array(config['node_keys'][str(node)])}\n"
        f"#define LORA_NODE_ID {node}\n"
        f"#define LORA_NODE_ROLE {int(role == 'relay')}\n",
        encoding="utf-8",
    )
    print(f"Prepared {path.name} in {directory.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", type=int, choices=ROLES, help="Optional C562 build profile; defaults to Node 2")
    parser.add_argument("--role", choices=("end", "relay"), help="Override the role of the selected C562 profile")
    args = parser.parse_args()
    if args.role and args.id is None:
        parser.error("--role requires --id")

    existing = next((path for path in (CONFIG, *PREVIOUS_CONFIGS) if path.is_file()), None)
    if existing is not None:
        config = json.loads(existing.read_text(encoding="utf-8-sig"))
        if existing != CONFIG:
            print("Reused the local network configuration from the previous layout.")
    else:
        config = json.loads(CONFIG.with_name("provisioning.example.json").read_text(encoding="utf-8"))
        config["network_key"] = secrets.token_hex(16)
        config["node_keys"] = {}

    for node in ROLES:
        if str(node) not in config["node_keys"]:
            config["node_keys"][str(node)] = secrets.token_hex(16)

    c562_node = args.id or 2
    write_profile(C562_PROFILES, c562_node, args.role or ROLES[c562_node], config)
    write_profile(L476_PROFILES, 3, "end", config)
    CONFIG.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
