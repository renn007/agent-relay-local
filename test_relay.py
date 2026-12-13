"""Black-box CLI tests. All data is synthetic and disposable."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

from demo import call, RELAY


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "Project 空间"
        self.root.mkdir()
        self.source = self.root / "brief.md"
        self.work = self.root / "进度.md"
        self.source.write_bytes(b"ORIGINAL INPUT BODY")
        self.work.write_bytes(b"ORIGINAL DRAFT BODY")
        self.state = self.root / ".agent-relay" / "current.json"
        self.start = {"goal": "Check the total", "source": self.source.name, "work": self.work.name,
                      "done": "North 36", "next": "Add east", "limits": "Local only",
                      "options": ["Z", "青瓷风铃", "A"]}
        self.update = {"done": "North 36, East 39", "next": "Review"}

    def begin(self):
        receipt = call(self.root, "init", body=self.start)
        self.assertTrue(receipt["verified"])
        return receipt["revision"]

    def test_separate_processes_preserve_progress(self):
        first = self.begin()
        b = call(self.root, "resume", "--json")
        self.assertEqual(first, b["revision"])
        self.work.write_bytes(self.work.read_bytes() + b"\nEast 39")
        saved = call(self.root, "save", "--expect", first, body=self.update)
        self.assertTrue(saved["verified"])
        current = call(self.root, "resume", "--json")
        self.assertEqual(current["done"], self.update["done"])
        self.assertEqual(current["generation"], 2)
        self.assertNotEqual(current["revision"], first)
        self.assertEqual(current["limits"], self.start["limits"])
        self.assertEqual(self.work.read_bytes(), b"ORIGINAL DRAFT BODY\nEast 39")

    def test_order(self):
        self.begin()
        self.assertEqual(call(self.root, "resume", "--item", "2")["value"], "青瓷风铃")
        for n in ("0", "4"):
            call(self.root, "resume", "--item", n, expected=2)

    def test_local_state_excludes_bodies(self):
        self.begin()
        self.assertNotIn(b"ORIGINAL", self.state.read_bytes())
        self.assertNotIn(str(self.root), self.state.read_text(encoding="utf-8"))
        self.assertEqual((self.state.parent / ".gitignore").read_text().strip(), "*")
        self.assertNotIn("done", call(self.root, "status"))

    def test_stale_or_short_revision(self):
        rev = self.begin()
        call(self.root, "save", "--expect", rev, body=self.update)
        before = self.state.read_bytes()
        for stale in (rev, rev[:8], ""):
            call(self.root, "save", "--expect", stale, body=self.update, expected=3)
        self.assertEqual(before, self.state.read_bytes())

    def test_two_writers_one_winner(self):
        rev = self.begin()

        def attempt(n):
            return subprocess.run([sys.executable, "-I", "-B", str(RELAY), "--root", str(self.root),
                                   "save", "--expect", rev], capture_output=True,
                                  input=json.dumps(dict(self.update, done=str(n))).encode()).returncode

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(attempt, [1, 2])), [0, 3])
        self.assertEqual(call(self.root, "resume", "--json")["generation"], 2)

    def test_work_changed(self):
        self.begin()
        self.work.write_bytes(b"Other editor")
        call(self.root, "resume", expected=3)
        self.assertEqual(call(self.root, "status")["changed"], ["work_sha256"])

    def test_source_change_requires_exact_review(self):
        rev = self.begin()
        self.source.write_bytes(b"Corrected seats")
        call(self.root, "resume", expected=3)
        call(self.root, "save", "--expect", rev, body=self.update, expected=3)
        digest = call(self.root, "status")["actual"]["source_sha256"]
        call(self.root, "save", "--expect", rev, "--accept-source", "0" * 64, body=self.update, expected=3)
        call(self.root, "save", "--expect", rev, "--accept-source", digest, body=self.update)
        self.assertEqual(call(self.root, "status")["changed"], [])

    def test_no_reset(self):
        rev = self.begin()
        call(self.root, "init", body=self.start, expected=3)
        self.assertEqual(call(self.root, "status")["revision"], rev)

    def test_fail_closed_on_manual_edit(self):
        self.begin()
        self.state.write_bytes(self.state.read_bytes().replace(b"North 36", b"North 96"))
        call(self.root, "resume", expected=2)

    def test_unknown_and_overlong(self):
        for extra in [{"other": "misc"}, {"next": "x" * 601}, {"done": "\n"}, {"options": ["a", "a"]}]:
            call(self.root, "init", body={**self.start, **extra}, expected=2)
        self.assertFalse(self.state.exists())

    def test_no_extra_write_fields(self):
        rev = self.begin()
        call(self.root, "save", "--expect", rev, body=dict(self.update, limits="None"), expected=2)
        self.assertEqual(call(self.root, "status")["revision"], rev)

    def test_invalid_paths(self):
        outside = self.root.parent / "outside.md"
        outside.write_bytes(b"should never be fingerprinted")
        for name in (self.work.name, "../outside.md", str(outside), "absent.md", ".env", "credentials.txt"):
            call(self.root, "init", body=dict(self.start, source=name), expected=2)
        self.assertFalse(self.state.exists())

    def test_links(self):
        try:
            (self.root / "link.md").symlink_to(self.source)
            os.link(self.work, self.root / "alias.md")
        except OSError:
            self.skipTest("Local link creation not available.")
        call(self.root, "init", body=dict(self.start, source="link.md"), expected=2)
        call(self.root, "init", body=self.start, expected=2)
        self.assertFalse(self.state.exists())

    def test_linked_state(self):
        try:
            self.state.parent.symlink_to(self.root.parent, target_is_directory=True)
        except OSError:
            self.skipTest("Local link creation not available.")
        call(self.root, "init", body=self.start, expected=2)
        self.assertFalse((self.root.parent / "current.json").exists())

    def test_malformed_json_and_duplicate_keys(self):
        for raw in (b"{", b'{"done":"x","done":"y"}', b"[" * 40000):
            p = subprocess.run([sys.executable, "-I", "-B", str(RELAY), "--root", str(self.root),
                                "init"], input=raw, capture_output=True)
            self.assertEqual(p.returncode, 2)
            self.assertNotIn(b"Traceback", p.stderr)

    def test_distinct_projects_have_distinct_revisions(self):
        first = self.begin()
        other = self.root / "copy"
        other.mkdir()
        (other / self.source.name).write_bytes(self.source.read_bytes())
        (other / self.work.name).write_bytes(self.work.read_bytes())
        self.assertNotEqual(first, call(other, "init", body=self.start)["revision"])


if __name__ == "__main__":
    unittest.main()
