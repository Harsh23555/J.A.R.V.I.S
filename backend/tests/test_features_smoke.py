"""
test_features_smoke.py — End-to-end smoke tests for all core JARVIS backend modules:
memory, personal_memory, assistant_core, file_manager (search + RAG),
system_monitor, coding_assistant, brain math, voice wakeword/TTS, and data_analysis.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import assistant_core
import brain as brain_mod
import coding_assistant
import data_analysis
import file_manager
import memory
import personal_memory
import system_monitor
import voice_tts_service
import voice_wakeword_service


class TestFeatureModules(unittest.TestCase):
    def test_brain_math_evaluation(self) -> None:
        res = brain_mod.evaluate_math_expression("sqrt(144) + 2^3")
        self.assertIsNotNone(res)
        self.assertEqual(res["result"], 20)

    def test_conversation_and_personal_memory(self) -> None:
        memory.add_message("user", "Hello JARVIS smoke test", session_id="smoke_test_sess")
        msgs = memory.get_recent_messages(limit=5, session_id="smoke_test_sess")
        self.assertTrue(any(m["content"] == "Hello JARVIS smoke test" for m in msgs))

        added = personal_memory.add_memory_item(
            content="User prefers dark mode and offline local models.",
            scope="preference",
            title="Smoke Test Pref",
        )
        self.assertTrue(added["ok"])
        mem_id = added["id"]
        found = personal_memory.search_memories("offline local models", scope="preference")
        self.assertTrue(any(m["id"] == mem_id for m in found))
        deleted = personal_memory.delete_memory_item(mem_id)
        self.assertTrue(deleted["ok"])

    def test_assistant_core_crud(self) -> None:
        t = assistant_core.create_task("Smoke test task", priority="high")
        self.assertTrue(t["ok"])
        tid = t["id"]
        self.assertTrue(assistant_core.update_task_status(tid, "done")["ok"])
        self.assertTrue(assistant_core.delete_task(tid)["ok"])

        n = assistant_core.save_note("Smoke Note", "Body content")
        self.assertTrue(n["ok"])
        self.assertTrue(assistant_core.delete_note(n["id"])["ok"])

    def test_file_manager_and_rag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sample = root / "notes.md"
            sample.write_text("# JARVIS\nLocal privacy-first AI assistant with SQLite FTS5.", encoding="utf-8")

            found = file_manager.search_files(str(root), query="notes")
            self.assertEqual(len(found), 1)

            idx_res = file_manager.index_folder_documents(str(root))
            self.assertGreaterEqual(idx_res.get("indexed", 0), 1)

            hits = file_manager.search_indexed_documents("privacy-first")
            self.assertTrue(len(hits) >= 1)

    def test_system_monitor_and_coding_assistant(self) -> None:
        snap = system_monitor.get_system_snapshot()
        self.assertIn("cpu", snap)
        self.assertIn("ram", snap)

        runtimes = coding_assistant.detect_compilers_and_runtimes()
        self.assertIsInstance(runtimes, dict)

    def test_data_analysis_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "sample.csv"
            csv_path.write_text("item,price,qty\nA,10,2\nB,20,3\nC,30,4\n", encoding="utf-8")
            res = data_analysis.analyze_csv(str(csv_path))
            self.assertEqual(res["rows"], 3)
            self.assertEqual(res["columns"], 3)

    def test_voice_wakeword_and_tts_clean(self) -> None:
        ww = voice_wakeword_service.voice_wakeword.detect_in_text("Hey Jarvis open notepad")
        self.assertTrue(ww["detected"])
        self.assertEqual(ww["command"], "open notepad")

        cleaned = voice_tts_service.clean_text_for_speech("**Hello** `code` [link](https://example.com)")
        self.assertEqual(cleaned, "Hello code link")


if __name__ == "__main__":
    unittest.main(verbosity=2)
