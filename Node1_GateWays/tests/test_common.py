import unittest

from common import decode_packet, encode_packet, load_lmv2, normalize_command, to_cli


class CommonTest(unittest.TestCase):
    def test_command_ids_match_the_deployed_codec(self):
        codec = load_lmv2()
        for command, value, opcode in (
            ("status", None, codec.STATUS),
            ("sample", None, codec.SAMPLE),
            ("interval", 60_000, codec.INTERVAL),
        ):
            normalized = normalize_command(3, command, value)
            self.assertEqual(normalized, dict(node_id=3, command=command.upper(), value=value, code=opcode))
            self.assertEqual(to_cli(normalized), f"{command.upper()} 3" + (f" {value}" if value else ""))

    def test_rejects_invalid_parameters(self):
        for arguments in (
            (1, "SAMPLE"),
            (True, "SAMPLE"),
            ("2", "SAMPLE"),
            (16, "SAMPLE"),
            (2, "SAMPLE", 1),
            (2, "SLEEP", 1),
            (2, "INTERVAL"),
            (2, "INTERVAL", 4_999),
            (2, "INTERVAL", 3_600_001),
            (2, "INTERVAL", True),
            (2, "INTERVAL", 60_000.0),
        ):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                normalize_command(*arguments)
        self.assertEqual(normalize_command(2, "INTERVAL", 5_000)["value"], 5_000)
        self.assertEqual(normalize_command(15, "INTERVAL", 3_600_000)["value"], 3_600_000)

    def test_radio_frame_version_crc_and_authenticated_payload(self):
        codec = load_lmv2()
        key = bytes(range(16))  # Public test fixture.
        message = codec.Message(net=0x2601, tx=1, tx_boot=11, tx_seq=1, src=1,
                                dst=2, boot=11, seq=1, kind=codec.CONTROL)
        clear = codec.pack(11, 8) + codec.pack(22, 8) + bytes((codec.SAMPLE,)) + codec.pack(0, 4)
        message.data = codec.app_seal(key, message, clear)
        packet = encode_packet(key, message)
        self.assertEqual(packet[:5], b"LM\x02\x26\x01")
        self.assertEqual(len(packet), 52 + len(message.data))
        self.assertEqual(codec.app_open(key, decode_packet(key, message.net, packet)), clear)

        other_version = bytearray(packet[:-2])
        other_version[2] = 1
        with self.assertRaisesRegex(codec.PacketError, "header"):
            decode_packet(key, message.net, bytes(other_version) + codec.pack(codec.crc16(other_version), 2))

        altered = bytearray(packet[:-2])
        altered[42] ^= 1
        with self.assertRaisesRegex(codec.PacketError, "crc"):
            decode_packet(key, message.net, bytes(altered) + packet[-2:])
        with self.assertRaisesRegex(codec.PacketError, "auth"):
            decode_packet(key, message.net, bytes(altered) + codec.pack(codec.crc16(altered), 2))
