"""Codec selection for QO-100 transport streams, without USB hardware."""
import unittest
from longmynd_av1 import Av1Probe, receiver_codec


class CodecTests(unittest.TestCase):
    def test_video_types(self):
        for kind, expected in [(0x1b, 'h264'), (0x24, 'hevc'), (0x33, 'vvc')]:
            ts = {'PIDs': [[20, 3], [21, kind]]}
            self.assertEqual(receiver_codec(ts, False), expected)
            self.assertEqual(receiver_codec(ts, True), 'av1')
        self.assertIsNone(receiver_codec({'PIDs': [[20, 6]]}, False))

    def test_registration_and_station_change(self):
        probe = Av1Probe()
        probe.programs[100] = bytes(12)
        probe.streams[100] = [(256, 6, b'AV01')]
        probe.select()
        self.assertEqual(probe.av1[-1], 256)
        probe.streams[100] = [(257, 0x33, None)]
        probe.select()
        self.assertIsNone(probe.av1)
        self.assertEqual(probe.video_codec, 'vvc')

    def test_unlabelled_stream_is_only_a_candidate(self):
        probe = Av1Probe()
        probe.programs[100] = bytes(12)
        probe.streams[100] = [(256, 6, None), (257, 6, b'AC-3')]
        probe.select()
        self.assertIsNone(probe.av1)
        self.assertEqual(list(probe.private), [256])

    def test_pmt_descriptor_bounds(self):
        entry = bytes.fromhex('06 e1 00 f0 06 05 04 41 56 30 31')
        entries = lambda data: list(Av1Probe.entries(bytes(12) + data + bytes(4)))
        self.assertEqual(entries(entry), [(256, 6, b'AV01')])
        self.assertEqual(entries(entry[:-1]), [])


if __name__ == '__main__':
    unittest.main()
