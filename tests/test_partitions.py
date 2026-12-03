import unittest

from tests import images
from wanit_flasher import partitions


class ParseTableTest(unittest.TestCase):
    def test_reads_every_entry_until_the_end_marker(self):
        table = partitions.parse_table(images.table())
        self.assertEqual([p.label for p in table], ["nvs", "otadata", "ota_0", "ota_1"])
        nvs, otadata, ota0, ota1 = table
        self.assertTrue(nvs.is_nvs)
        self.assertTrue(otadata.is_otadata)
        self.assertEqual((ota0.ota_index, ota1.ota_index), (0, 1))
        self.assertEqual((ota1.offset, ota1.size), (0x50000, 0x40000))

    def test_stops_on_erased_flash(self):
        self.assertEqual(partitions.parse_table(b"\xff" * 0xC00), [])


class ReadAppTest(unittest.TestCase):
    def test_empty_slot(self):
        info = partitions.read_app(images.reader(b"\xff" * 0x2000), 0, 0x2000)
        self.assertFalse(info.present)
        self.assertEqual(info.label, "vide")

    def test_version_from_the_fw_version_marker(self):
        info = partitions.read_app(images.reader(images.app("v2.3.1-rc1")), 0, 0x2000)
        self.assertTrue(info.present)
        self.assertEqual(info.version, "v2.3.1-rc1")
        self.assertEqual(info.elf_sha256, "11" * 32)

    def test_idf_version_is_not_taken_for_the_firmware_version(self):
        info = partitions.read_app(images.reader(images.app(None)), 0, 0x2000)
        self.assertTrue(info.present)
        self.assertIsNone(info.version)
        self.assertTrue(info.label.startswith("version inconnue (ELF 11111111"))


class OtadataTest(unittest.TestCase):
    def test_otadata_selecting_round_trips(self):
        for index in range(3):
            entries = partitions.parse_otadata(partitions.otadata_selecting(index, 0x2000))
            self.assertEqual(entries[0].seq, index + 1)
            self.assertTrue(entries[0].valid)
            self.assertFalse(entries[1].valid)  # seconde copie effacée

    def test_bad_crc_or_aborted_state_is_invalid(self):
        entry = bytearray(images.otadata_entry(2))
        entry[-1] ^= 0xFF
        self.assertFalse(partitions.parse_otadata(bytes(entry).ljust(0x2000, b"\xff"))[0].valid)
        aborted = images.otadata_entry(2, partitions.OTA_STATE_ABORTED).ljust(0x2000, b"\xff")
        self.assertFalse(partitions.parse_otadata(aborted)[0].valid)


class InspectTest(unittest.TestCase):
    def inspect(self, **kwargs):
        return partitions.inspect(images.reader(images.flash(**kwargs)))

    def test_follows_the_highest_valid_sequence(self):
        otadata = images.otadata_entry(1).ljust(0x1000, b"\xff") + images.otadata_entry(2)
        report = self.inspect(slots={"ota_0": images.app("v1.0.0"), "ota_1": images.app("v2.0.0")}, otadata=otadata)
        self.assertEqual(report.boot.partition.label, "ota_1")
        self.assertEqual(report.boot.app.version, "v2.0.0")
        self.assertIsNone(report.note)

    def test_erased_otadata_boots_the_first_slot(self):
        report = self.inspect(slots={"ota_0": images.app("v1.0.0"), "ota_1": images.app("v2.0.0")})
        self.assertTrue(report.otadata_erased)
        self.assertEqual(report.boot.partition.label, "ota_0")

    def test_falls_back_when_the_selected_slot_is_empty(self):
        report = self.inspect(slots={"ota_0": images.app("v1.0.0")}, otadata=partitions.otadata_selecting(1, 0x2000))
        self.assertEqual(report.boot.partition.label, "ota_0")
        selected = next(s for s in report.slots if s.selected)
        self.assertEqual(selected.partition.label, "ota_1")
        self.assertIn("se rabat sur ota_0", report.note)

    def test_no_firmware_at_all(self):
        report = self.inspect()
        self.assertIsNone(report.boot)
        self.assertIn("ne démarrera pas", report.note)

    def test_lines_mark_the_booting_slot(self):
        report = self.inspect(slots={"ota_0": images.app("v1.0.0")})
        self.assertIn("ota_0 @0x10000 : v1.0.0 ← démarre", report.lines())


if __name__ == "__main__":
    unittest.main()
