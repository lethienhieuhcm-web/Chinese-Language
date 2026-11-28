import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import fitz

from scripts.build_bundle import make_bundle, parse_ids


class BundleTests(unittest.TestCase):
    def test_order_text_and_missing_page_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdfs = []
            for idx, title in enumerate(("Textbook lesson one", "Workbook practice two", None), start=1):
                path = root / f"{idx}.pdf"
                doc = fitz.open()
                page = doc.new_page()
                if title:
                    page.insert_text((72, 72), title)
                doc.save(path)
                doc.close()
                pdfs.append(path)
            out = root / "bundle.zip"
            result = make_bundle(pdfs, out)
            self.assertLessEqual(out.stat().st_size, 8 * 1024 * 1024)
            with zipfile.ZipFile(out) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.namelist(), [
                    "01_textbook.txt", "02_workbook.txt", "03_handwriting.txt", "manifest.json"
                ])
                self.assertIn("Textbook lesson one", archive.read("01_textbook.txt").decode())
                self.assertIn("Workbook practice two", archive.read("02_workbook.txt").decode())
                self.assertIn("no selectable text", archive.read("03_handwriting.txt").decode())
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual([s["source"] for s in manifest["sources"]], ["textbook", "workbook", "handwriting"])
                self.assertEqual(manifest["sources"][2]["pages_without_selectable_text"], [1])
                self.assertFalse(manifest["ocr_performed"])
            self.assertEqual(result["source_count"], 3)

    def test_ids_require_three_unique_ordered_values(self):
        self.assertEqual(parse_ids('["abcdefghij_1", "abcdefghij_2", "abcdefghij_3"]'),
                         ["abcdefghij_1", "abcdefghij_2", "abcdefghij_3"])
        for value in ('[]', '["abcdefghij_1"]', '["abcdefghij_1","abcdefghij_1","abcdefghij_3"]', 'not-json'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_ids(value)


if __name__ == "__main__":
    unittest.main()
