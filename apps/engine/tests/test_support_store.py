from __future__ import annotations

import os
import tempfile
import unittest


class SupportStoreTests(unittest.TestCase):
    """The chat history lives in the same local library as the practice desk."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def test_messages_round_trip_in_order(self) -> None:
        from apps.engine.support import store

        conversation = store.new_conversation_id()
        store.save_message(conversation, "user", "How do I upload documents?")
        store.save_message(
            conversation,
            "assistant",
            "Open the client's month and choose files.",
            topic="uploading-documents",
            source="knowledge",
        )
        messages = store.recent_messages(conversation)
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "user")
        self.assertEqual(messages[1]["role"], "assistant")
        self.assertEqual(messages[1]["topic"], "uploading-documents")
        self.assertEqual(messages[1]["source"], "knowledge")

    def test_conversations_are_isolated(self) -> None:
        from apps.engine.support import store

        first = store.new_conversation_id()
        second = store.new_conversation_id()
        store.save_message(first, "user", "first conversation question")
        store.save_message(second, "user", "second conversation question")
        self.assertEqual(
            [m["text"] for m in store.recent_messages(first)],
            ["first conversation question"],
        )
        self.assertEqual(
            [m["text"] for m in store.recent_messages(second)],
            ["second conversation question"],
        )

    def test_invalid_conversation_id_is_refused(self) -> None:
        from apps.engine.support import store

        with self.assertRaises(ValueError):
            store.save_message("bad id; drop table", "user", "hello")
        with self.assertRaises(ValueError):
            store.recent_messages("../escape")
        with self.assertRaises(ValueError):
            store.recent_messages("")

    def test_empty_body_is_refused(self) -> None:
        from apps.engine.support import store

        conversation = store.new_conversation_id()
        with self.assertRaises(ValueError):
            store.save_message(conversation, "user", "   ")

    def test_oversized_body_is_truncated_not_rejected(self) -> None:
        from apps.engine.support import store

        conversation = store.new_conversation_id()
        store.save_message(conversation, "user", "x" * 9000)
        self.assertEqual(len(store.recent_messages(conversation)[0]["text"]), 4000)

    def test_history_for_model_carries_role_text_topic(self) -> None:
        from apps.engine.support import store

        conversation = store.new_conversation_id()
        store.save_message(conversation, "user", "question one")
        store.save_message(conversation, "assistant", "answer one", topic="tally-workflow")
        history = store.history_for_model(conversation, limit=2)
        self.assertEqual(
            history,
            [
                {"role": "user", "text": "question one", "topic": ""},
                {"role": "assistant", "text": "answer one", "topic": "tally-workflow"},
            ],
        )

    def test_clear_conversation_removes_only_that_one(self) -> None:
        from apps.engine.support import store

        first = store.new_conversation_id()
        second = store.new_conversation_id()
        store.save_message(first, "user", "keep me out")
        store.save_message(second, "user", "keep me in")
        removed = store.clear_conversation(first)
        self.assertEqual(removed, 1)
        self.assertEqual(store.recent_messages(first), [])
        self.assertEqual(len(store.recent_messages(second)), 1)

    def test_history_survives_an_engine_reset(self) -> None:
        from apps.engine.db import reset_engine
        from apps.engine.support import store

        conversation = store.new_conversation_id()
        store.save_message(conversation, "user", "still here after a restart")
        reset_engine()
        self.assertEqual(
            [m["text"] for m in store.recent_messages(conversation)],
            ["still here after a restart"],
        )


if __name__ == "__main__":
    unittest.main()
