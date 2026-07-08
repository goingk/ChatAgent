import json
import tempfile
import unittest
from pathlib import Path

from src.image_catalog import ImageCatalog


class ImageCatalogTests(unittest.IsolatedAsyncioTestCase):
    async def test_scan_backfill_deduplicates_and_excludes_work_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "a").mkdir()
            (root / "b").mkdir()
            (root / "a" / "one.png").write_bytes(b"same")
            (root / "b" / "copy.png").write_bytes(b"same")
            (root / "a" / "shot.png").write_bytes(b"screen")
            (root / "a" / "temp_raw.png").write_bytes(b"raw")
            descriptions = []

            async def describe(path):
                descriptions.append(path)
                return "一只点头的小猫"

            catalog = ImageCatalog(root)
            completed, failed = await catalog.backfill(describe)

            self.assertEqual((completed, failed), (1, 0))
            self.assertEqual(len(descriptions), 1)
            page = catalog.list_page(1)
            self.assertEqual(page["total_items"], 1)
            image = catalog.resolve(page["items"][0]["image_id"])
            self.assertEqual(image.description, "一只点头的小猫")
            payload = json.loads((root / ".image_catalog.json").read_text("utf-8"))
            record = next(iter(payload["images"].values()))
            self.assertEqual(record["paths"], ["a/one.png", "b/copy.png"])
            self.assertFalse((root / ".image_catalog.json.tmp").exists())

    async def test_persisted_description_is_not_regenerated(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "contact" / "image.png"
            image_path.parent.mkdir()
            image_path.write_bytes(b"image")
            calls = 0

            async def describe(_path):
                nonlocal calls
                calls += 1
                return "开心表情"

            first = ImageCatalog(temp_dir)
            await first.backfill(describe)
            second = ImageCatalog(temp_dir)
            await second.backfill(describe)
            self.assertEqual(calls, 1)

    async def test_empty_description_stays_out_of_search_and_retries(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "contact" / "image.png"
            image_path.parent.mkdir()
            image_path.write_bytes(b"image")
            calls = 0

            async def describe(_path):
                nonlocal calls
                calls += 1
                return "" if calls == 1 else "后补说明"

            catalog = ImageCatalog(temp_dir)
            self.assertEqual(await catalog.backfill(describe), (0, 1))
            self.assertEqual(catalog.list_page(1)["total_items"], 0)
            self.assertEqual(await catalog.backfill(describe), (1, 0))
            self.assertEqual(catalog.list_page(1)["total_items"], 1)

    async def test_pagination_uses_twenty_items_per_page(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            folder = root / "contact"
            folder.mkdir()
            for index in range(21):
                (folder / f"{index}.png").write_bytes(f"image-{index}".encode())

            async def describe(path):
                return Path(path).stem

            catalog = ImageCatalog(root)
            await catalog.backfill(describe)
            first = catalog.list_page(1)
            second = catalog.list_page(2)
            self.assertEqual(first["total_pages"], 2)
            self.assertEqual(len(first["items"]), 20)
            self.assertEqual(len(second["items"]), 1)

    async def test_scan_prunes_deleted_paths(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "contact" / "image.png"
            image_path.parent.mkdir()
            image_path.write_bytes(b"image")

            async def describe(_path):
                return "临时图片"

            catalog = ImageCatalog(temp_dir)
            await catalog.backfill(describe)
            self.assertEqual(catalog.list_page(1)["total_items"], 1)
            image_path.unlink()
            catalog.scan()
            self.assertEqual(catalog.list_page(1)["total_items"], 0)


if __name__ == "__main__":
    unittest.main()
