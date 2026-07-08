import tempfile
import unittest
from pathlib import Path

from src.prompt_loader import PromptBundleError, PromptBundleProvider


class PromptBundleProviderTests(unittest.TestCase):
    def make_common(self, root):
        common = root / "common"
        common.mkdir(parents=True)
        (common / "planner.md").write_text("planner-common", encoding="utf-8")
        (common / "reply.md").write_text("reply-common", encoding="utf-8")
        (common / "image_reply.md").write_text("image-common", encoding="utf-8")

    def make_relationship(self, root, kind, *, reply, planner=None, image=None):
        relation = root / "relationships" / kind
        relation.mkdir(parents=True)
        (relation / "reply.md").write_text(reply, encoding="utf-8")
        if planner is not None:
            (relation / "planner.md").write_text(planner, encoding="utf-8")
        if image is not None:
            (relation / "image_reply.md").write_text(image, encoding="utf-8")

    def test_composes_common_before_relationship_overlay(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.make_common(root)
            self.make_relationship(
                root,
                "couple",
                reply="reply-couple",
                planner="planner-couple",
            )
            bundle = PromptBundleProvider(root).load("couple")
        self.assertLess(bundle.reply.index("reply-common"), bundle.reply.index("reply-couple"))
        self.assertLess(
            bundle.planner.index("planner-common"),
            bundle.planner.index("planner-couple"),
        )
        self.assertEqual(bundle.image_reply, "image-common\n")

    def test_switches_relation_and_hot_reloads_next_bundle_only(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.make_common(root)
            self.make_relationship(root, "couple", reply="couple-v1")
            self.make_relationship(root, "friend", reply="friend-v1")
            provider = PromptBundleProvider(root)
            frozen = provider.load("couple")
            friend = provider.load("friend")
            (root / "relationships/couple/reply.md").write_text(
                "couple-version-two", encoding="utf-8"
            )
            refreshed = provider.load("couple")
        self.assertIn("couple-v1", frozen.reply)
        self.assertIn("friend-v1", friend.reply)
        self.assertIn("couple-version-two", refreshed.reply)
        self.assertIn("couple-v1", frozen.reply)

    def test_missing_required_relation_reply_and_unsafe_kind_fail(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.make_common(root)
            provider = PromptBundleProvider(root)
            with self.assertRaisesRegex(PromptBundleError, "缺少必需提示词"):
                provider.load("friend")
            with self.assertRaisesRegex(PromptBundleError, "非法"):
                provider.load("../couple")


if __name__ == "__main__":
    unittest.main()
