from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf

from tools.sync_manual import MANUAL_NAME, SECTIONS, sync_manual


class ManualSyncTests(unittest.TestCase):
    def setUp(self):
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.folder = Path(fixture.name)

    def write_manual(self, *, cover=False, bookmarks=True, omit=None):
        source = self.folder / MANUAL_NAME
        with pymupdf.open() as document:
            outline = []
            if cover:
                document.new_page().insert_text((40, 75), "Cover", fontsize=29)
            for _, topics in SECTIONS:
                for slug, heading in topics:
                    if slug == omit:
                        continue
                    page = document.new_page()
                    page.insert_text((40, 75), heading, fontsize=29)
                    outline.append([1, heading, page.number + 1])
            if bookmarks:
                document.set_toc(outline)
            document.save(source)

    def test_new_cover_updates_page_number_and_preserves_link(self):
        path = self.folder / "pages" / "driver-pinouts.pdf"
        self.write_manual()
        first = sync_manual(self.folder)
        previous_link = self.folder / "page-02-driver-pinouts.pdf"
        previous_link.write_bytes(path.read_bytes())
        self.write_manual(cover=True, bookmarks=False)
        second = sync_manual(self.folder)

        self.assertEqual(second["driver-pinouts"], first["driver-pinouts"] + 1)
        self.assertEqual(previous_link.read_bytes(), path.read_bytes())
        with pymupdf.open(path) as page:
            self.assertEqual(len(page), 1)
            self.assertIn("Connector pinouts", page[0].get_text())
        index = (self.folder / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"[{second['driver-pinouts']} \u00b7 Connector pinouts](pages/driver-pinouts.pdf)", index)

    def test_missing_topic_keeps_published_files(self):
        self.write_manual()
        sync_manual(self.folder)
        index = self.folder / "README.md"
        excerpt = self.folder / "pages" / "driver-pinouts.pdf"
        saved = index.read_bytes(), excerpt.read_bytes()

        self.write_manual(omit="driver-pinouts")
        with self.assertRaisesRegex(ValueError, "Connector pinouts"):
            sync_manual(self.folder)

        self.assertEqual((index.read_bytes(), excerpt.read_bytes()), saved)

    def test_unchanged_manual_reproduces_identical_files(self):
        self.write_manual()
        sync_manual(self.folder)
        first = {p.name: p.read_bytes() for p in (self.folder / "pages").glob("*.pdf")}
        sync_manual(self.folder)
        self.assertEqual(first, {p.name: p.read_bytes() for p in (self.folder / "pages").glob("*.pdf")})


if __name__ == "__main__":
    unittest.main()
