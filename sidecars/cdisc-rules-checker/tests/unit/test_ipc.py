from __future__ import annotations

import unittest

from cdisc_rules_checker.integration.protocol import (
    PROTOCOL_VERSION,
    FrameDecoder,
    ProtocolError,
    ProtocolMessage,
    encode_message,
)


class IpcProtocolTests(unittest.TestCase):
    def test_frame_round_trip_preserves_unicode_and_location_payload(self) -> None:
        message = ProtocolMessage(
            PROTOCOL_VERSION,
            "request-1",
            "locate_record",
            "secret-token",
            {
                "dataset": "AE",
                "source_directory": "C:/study",
                "source_path": "C:/study/ae.xpt",
                "row": 7,
                "source_sha256": "a" * 64,
                "define_xml": "",
                "variable": "有害事象",
            },
        )
        self.assertEqual(FrameDecoder().feed(encode_message(message)), (message,))

    def test_decoder_rejects_oversized_declared_frame(self) -> None:
        decoder = FrameDecoder(max_payload_bytes=4)
        with self.assertRaises(ProtocolError):
            decoder.feed(b"\x00\x00\x00\x05abcde")


if __name__ == "__main__":
    unittest.main()
