import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

os.environ.setdefault("QWEN_API_KEY", "test")
os.environ.setdefault("QWEN_BASE_URL", "https://example.invalid/v1")

from src.workflow import Workflow


class FakeWeChat:
    def __init__(self, rich_messages):
        self.rich_messages = rich_messages
        self.obj_pinyin = "contact"
        self.rich_reads = 0

    def get_message_list(self, _obj, capture_media=True):
        self.assert_capture_media = capture_media
        self.rich_reads += 1
        return list(self.rich_messages)


class FakeCatalog:
    def __init__(self, base_dir, description="开心小猫"):
        self.base_dir = Path(base_dir)
        self.description = description
        self.paths = []

    async def describe_image(self, path, describer):
        self.paths.append(Path(path))
        return self.description


class WorkflowImageTests(unittest.IsolatedAsyncioTestCase):
    async def test_plain_text_delta_does_not_capture_media(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            wechat = FakeWeChat(["旧消息", "新消息"])
            workflow = Workflow(wechat=wechat, image_catalog=FakeCatalog(temp_dir))
            result = await workflow._enrich_incoming_images("联系人", ["新消息"])
            self.assertEqual(result, ["新消息"])
            self.assertEqual(wechat.rich_reads, 0)

    async def test_new_image_is_described_before_agent_input(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            saved_path = Path(temp_dir) / "contact" / "saved.png"
            saved_path.parent.mkdir()
            saved_path.write_bytes(b"image")
            wechat = FakeWeChat(["看这个", "saved.png"])
            catalog = FakeCatalog(temp_dir)
            workflow = Workflow(wechat=wechat, image_catalog=catalog)
            with patch("src.workflow.emojis2text", new=AsyncMock(return_value="unused")):
                result = await workflow._enrich_incoming_images(
                    "联系人", ["看这个", "[图片]"]
                )

            self.assertEqual(result, ["看这个", "[图片：开心小猫]"])
            self.assertEqual(
                catalog.paths,
                [saved_path.resolve()],
            )
            self.assertEqual(wechat.rich_reads, 1)

    async def test_capture_failure_uses_stable_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            wechat = FakeWeChat(["[图片]"])
            workflow = Workflow(wechat=wechat, image_catalog=FakeCatalog(temp_dir))
            result = await workflow._enrich_incoming_images("联系人", ["[图片]"])
            self.assertEqual(result, ["[图片：暂时无法识别]"])


if __name__ == "__main__":
    unittest.main()
