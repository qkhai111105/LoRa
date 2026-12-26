"""Create local gateway credentials and matching firmware profiles."""

import argparse
import json
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "host/provisioning.json"
C562_PROFILES = ROOT / "firmware/app/profiles"
L476_PROFILES = ROOT.parent / "Ra01H_WB26_Gateway/node/include/profiles"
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
    print(f"Prepared {path.name} in {directory.relative_to(ROOT.parent)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", type=int, choices=ROLES)
    parser.add_argument("--role", choices=("end", "relay"))
    args = parser.parse_args()
    if args.role and args.id is None:
        parser.error("--role requires --id")

    if CONFIG.is_file():
        config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    else:
        config = json.loads(CONFIG.with_name("provisioning.example.json").read_text(encoding="utf-8"))
        config["network_key"] = secrets.token_hex(16)
        config["node_keys"] = {}

    for node in ROLES:
        if str(node) not in config["node_keys"]:
            config["node_keys"][str(node)] = secrets.token_hex(16)

    selections = (
        [(args.id, args.role or ROLES[args.id])]
        if args.id
        else [*ROLES.items(), (2, "end")]
    )
    for node, role in selections:
        write_profile(C562_PROFILES, node, role, config)
    write_profile(L476_PROFILES, 3, "end", config)
    CONFIG.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
