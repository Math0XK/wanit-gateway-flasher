import struct
import tempfile
import unittest
from pathlib import Path

import serial
from esptool.util import FatalError

from tests import images
from wanit_flasher import flasher


class CheckImageTest(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.dir = Path(self._dir.name)

    def tearDown(self):
        self._dir.cleanup()

    def write(self, data: bytes, name: str = "wanit-gateway-v2.1.0-full.bin") -> Path:
        path = self.dir / name
        path.write_bytes(data)
        return path

    def check(self, data: bytes, name: str = "wanit-gateway-v2.1.0-full.bin"):
        return flasher.check_image(self.write(data, name))

    def test_valid_full_image(self):
        result = self.check(images.flash(slots={"ota_0": images.app()}))
        self.assertTrue(result.ok, result.message)
        self.assertIn("ESP32-C6", result.message)
        self.assertIsNone(result.warning)
        self.assertFalse(result.authenticated)  # pas de manifeste signé à côté

    def test_debug_variant_warns(self):
        result = self.check(images.flash(), "wanit-gateway-v2.1.0-debug-full.bin")
        self.assertTrue(result.ok)
        self.assertIn("debug", result.warning)

    def test_ota_image_is_refused(self):
        self.assertFalse(self.check(images.flash(), "wanit-gateway-v2.1.0-ota.bin").ok)

    def test_not_an_esp_image(self):
        self.assertIn("pas une image ESP32", self.check(b"\x00" * 0x9000).message)

    def test_app_only_image_without_partition_table(self):
        data = bytearray(images.flash())
        data[0x8000:0x8002] = b"\xff\xff"
        self.assertIn("-full.bin", self.check(bytes(data)).message)

    def test_other_chip(self):
        data = bytearray(images.flash())
        struct.pack_into("<H", data, 12, 9)  # ESP32-S3
        self.assertIn("ESP32-C6", self.check(bytes(data)).message)
        self.assertFalse(self.check(bytes(data)).ok)

    def test_overlapping_partitions(self):
        overlap = (("a", 0x01, 0x02, 0x9000, 0x5000), ("b", 0x00, 0x10, 0xA000, 0x40000))
        self.assertIn("chevauchent", self.check(images.flash(entries=overlap, size=0x50000)).message)

    def test_partition_in_the_bootloader_area(self):
        low = (("a", 0x00, 0x10, 0x1000, 0x40000),)
        self.assertIn("hors limites", self.check(images.flash(entries=low, size=0x50000)).message)

    def test_missing_end_marker(self):
        data = bytearray(images.flash())
        end = 0x8000 + 32 * len(images.LAYOUT)
        data[end:end + 2] = b"\x00\x00"
        self.assertFalse(self.check(bytes(data)).ok)


class WritePlanTest(unittest.TestCase):
    def plan(self, data: bytes, erase_all: bool = False):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image-full.bin"
            path.write_bytes(data)
            logs = []
            return flasher._write_plan(path, erase_all, logs.append), logs

    def test_empty_nvs_is_skipped_to_keep_the_device_settings(self):
        data = images.flash(slots={"ota_0": images.app()})
        plan, logs = self.plan(data)
        nvs_start, nvs_end = 0x9000, 0x9000 + 0x5000
        self.assertEqual([(addr, len(chunk)) for addr, chunk in plan],
                         [(0, nvs_start), (nvs_end, len(data) - nvs_end)])
        self.assertEqual(b"".join(chunk for _, chunk in plan), data[:nvs_start] + data[nvs_end:])
        self.assertTrue(any("conservée" in line for line in logs))

    def test_nvs_with_content_is_written(self):
        data = images.flash(nvs=b"WIFI=Atelier")
        plan, logs = self.plan(data)
        self.assertEqual(plan, [(0, data)])
        self.assertTrue(any("remplace" in line for line in logs))

    def test_erase_all_writes_everything(self):
        data = images.flash()
        plan, _ = self.plan(data, erase_all=True)
        self.assertEqual(plan, [(0, data)])


class ImageAppSlotTest(unittest.TestCase):
    def test_first_app_slot_covered_by_the_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image-full.bin"
            path.write_bytes(images.flash())
            self.assertEqual(flasher._image_app_slot(path).label, "ota_0")

    def test_image_without_app_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image-full.bin"
            path.write_bytes(images.flash(entries=(images.NVS, images.OTADATA), size=0x10000))
            with self.assertRaises(flasher.FlashError):
                flasher._image_app_slot(path)


class ExplainTest(unittest.TestCase):
    def test_busy_port(self):
        exc = serial.SerialException("could not open port 'COM3': PermissionError(13, 'Access is denied.')")
        self.assertIn("occupé", flasher.explain(exc, "COM3"))

    def test_no_answer(self):
        self.assertIn("ne répond pas", flasher.explain(FatalError("Failed to connect to ESP32-C6"), "COM3"))

    def test_wrong_chip(self):
        self.assertIn("n'est pas un ESP32-C6", flasher.explain(FatalError("Wrong chip type"), "COM3"))

    def test_unexpected(self):
        self.assertIn("Erreur inattendue", flasher.explain(RuntimeError("boom"), "COM3"))


if __name__ == "__main__":
    unittest.main()
