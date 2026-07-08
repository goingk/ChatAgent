import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.conversation_config import (
    ConversationConfigError,
    ConversationConfigProvider,
    resolve_conversation_config_path,
)


def config_payload(*, kind="couple", label="情侣"):
    return {
        "version": 1,
        "self_profile": {"name": "本人", "attributes": {"style": "简洁"}},
        "contacts": {
            "联系人": {
                "counterpart_profile": {
                    "name": "对方",
                    "attributes": {"interest": "旅行"},
                },
                "relationship": {
                    "kind": kind,
                    "label": label,
                    "attributes": {},
                },
            }
        },
    }


class ConversationConfigProviderTests(unittest.TestCase):
    def write(self, path, payload):
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def test_resolves_exact_contact_and_profiles(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "conversations.json"
            self.write(path, config_payload())
            snapshot = ConversationConfigProvider(path).resolve("联系人")
        self.assertEqual(snapshot.self_profile.name, "本人")
        self.assertEqual(snapshot.counterpart_profile.name, "对方")
        self.assertEqual(snapshot.relationship.kind, "couple")

    def test_hot_reload_changes_the_next_snapshot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "conversations.json"
            self.write(path, config_payload())
            provider = ConversationConfigProvider(path)
            first = provider.resolve("联系人")
            self.write(path, config_payload(kind="friend", label="朋友关系"))
            second = provider.resolve("联系人")
        self.assertEqual(first.relationship.kind, "couple")
        self.assertEqual(second.relationship.kind, "friend")
        self.assertEqual(first.relationship.kind, "couple")

    def test_invalid_reload_does_not_fall_back_and_can_recover(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "conversations.json"
            self.write(path, config_payload())
            provider = ConversationConfigProvider(path)
            provider.resolve("联系人")
            path.write_text("{invalid", encoding="utf-8")
            with self.assertRaisesRegex(ConversationConfigError, "无效"):
                provider.resolve("联系人")
            self.write(path, config_payload(kind="family", label="亲戚"))
            recovered = provider.resolve("联系人")
        self.assertEqual(recovered.relationship.kind, "family")

    def test_unknown_contact_and_unsafe_kind_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "conversations.json"
            self.write(path, config_payload())
            provider = ConversationConfigProvider(path)
            with self.assertRaisesRegex(ConversationConfigError, "没有联系人"):
                provider.resolve("另一个人")

            self.write(path, config_payload(kind="../couple"))
            with self.assertRaisesRegex(ConversationConfigError, "无效"):
                provider.resolve("联系人")

    def test_explicit_path_precedes_environment_and_default(self):
        with patch.dict("os.environ", {"CHAT_AGENT_CONFIG": "from-env.json"}):
            self.assertEqual(
                resolve_conversation_config_path("from-cli.json"),
                Path("from-cli.json"),
            )
            self.assertEqual(
                resolve_conversation_config_path(), Path("from-env.json")
            )


if __name__ == "__main__":
    unittest.main()
