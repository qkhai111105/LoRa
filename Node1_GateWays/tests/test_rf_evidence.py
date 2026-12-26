import csv
import json
from pathlib import Path
import tempfile
import unittest

from bench.rf_evidence import summarize


class RfEvidenceTest(unittest.TestCase):
    def test_same_sequence_after_boot_is_a_distinct_attempt(self):
        before, after = "F111111111111111", "F222222222222222"

        def datum(stamp, event, **payload):
            return dict(monotonic=stamp, time=str(stamp), event=event, node=3, **payload)

        def tx(stamp, sequence):
            return datum(stamp, "node_uart", line=("MESH_TX src=3 dst=1 next=1 hop=0 ttl=5 "
                                                 f"attempt=0 seq={sequence} kind=5"))

        log = [datum(0, "joined", boot=before), tx(2, 1),
               datum(3, "telemetry", seq=1, boot=before, hops=1),
               datum(4, "node_uart", line="MESH_INIT version=2 id=3"),
               tx(4.5, 2), datum(5, "joined", boot=after), tx(6, 1),
               datum(7, "node_offline"),
               datum(10.5, "telemetry", seq=1, boot=after, hops=2)]
        result = {"window": {"start": 1, "end": 10, "drain_end": 11}}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            stream_path = folder / "raw.jsonl"
            stream_path.write_text("\n".join(map(json.dumps, log)), encoding="utf-8")
            summarize(stream_path, folder, result)
            with (folder / "packets.csv").open(encoding="utf-8-sig", newline="") as stream:
                packets = list(csv.DictReader(stream))
        node = result["nodes"][1]
        self.assertEqual((node["attempted"], node["received"], node["lost"]), (2, 2, 0))
        self.assertEqual((node["boot_changes"], node["tx_without_boot"]), (1, 1))
        self.assertEqual((node["accepted_during_observation"], node["max_data_gap_s"]), (1, 7))
        self.assertEqual(node["offline_events"], 1)
        self.assertEqual([(row["boot"], row["hops"]) for row in packets], [(before, "1"), (after, "2")])


if __name__ == "__main__":
    unittest.main()
