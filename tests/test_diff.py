from __future__ import annotations

from pathlib import Path

from slrp._constants import CONTENT_SECTION, DIFF_SECTION, SEPARATOR
from slrp.diff import DiffAggregator, DiffOutputMode, DiffParser

SIMPLE_DIFF = """\
diff --git a/src/main.py b/src/main.py
index abc1234..def5678 100644
--- a/src/main.py
+++ b/src/main.py
@@ -1,3 +1,3 @@
 x = 1
-y = 2
+y = 20
 z = 3
"""

MULTI_FILE_DIFF = """\
diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1 +1 @@
-old_a
+new_a
diff --git a/b.py b/b.py
--- a/b.py
+++ b/b.py
@@ -1 +1 @@
-old_b
+new_b
"""

COMMIT_DIFF = """\
commit abc1234567890abcdef1234567890abcdef123456

    Fix the bug in main

diff --git a/src/main.py b/src/main.py
--- a/src/main.py
+++ b/src/main.py
@@ -1 +1 @@
-broken
+fixed
"""

DELETE_DIFF = """\
diff --git a/removed.py b/removed.py
--- a/removed.py
+++ /dev/null
@@ -1 +0,0 @@
-old content
"""


class TestDiffParser:
    def setup_method(self):
        self.parser = DiffParser()

    def test_simple_diff(self):
        entries = self.parser.parse(SIMPLE_DIFF)
        assert len(entries) == 1
        assert str(entries[0].path) == "src/main.py"
        assert "+y = 20" in entries[0].diff_content

    def test_multi_file(self):
        entries = self.parser.parse(MULTI_FILE_DIFF)
        assert len(entries) == 2
        assert str(entries[0].path) == "a.py"
        assert str(entries[1].path) == "b.py"

    def test_commit_info(self):
        entries = self.parser.parse(COMMIT_DIFF)
        assert len(entries) == 1
        assert entries[0].commit_hash is not None
        assert entries[0].commit_hash.startswith("abc1234")
        assert entries[0].commit_message == "Fix the bug in main"

    def test_deleted_file(self):
        entries = self.parser.parse(DELETE_DIFF)
        assert len(entries) == 1
        assert str(entries[0].path) == "removed.py"

    def test_empty_diff(self):
        entries = self.parser.parse("")
        assert entries == []

    def test_no_diff_content(self):
        entries = self.parser.parse("not a diff\njust text\n")
        assert entries == []


class TestDiffAggregator:
    def _setup_multi_file(self, tmp_path: Path) -> str:
        (tmp_path / "a.py").write_text("new_a\n")
        (tmp_path / "b.py").write_text("new_b\n")
        return MULTI_FILE_DIFF

    def test_diff_only_mode(self, tmp_path: Path):
        diff_text = self._setup_multi_file(tmp_path)
        output = tmp_path / "out.txt"
        agg = DiffAggregator(
            diff_text=diff_text,
            output_path=output,
            base_dir=tmp_path,
            mode=DiffOutputMode.DIFF_ONLY,
        )
        agg.run()
        content = output.read_text()
        assert "diff only" in content
        assert "+new_a" in content
        assert CONTENT_SECTION not in content

    def test_content_only_mode(self, tmp_path: Path):
        diff_text = self._setup_multi_file(tmp_path)
        output = tmp_path / "out.txt"
        agg = DiffAggregator(
            diff_text=diff_text,
            output_path=output,
            base_dir=tmp_path,
            mode=DiffOutputMode.CONTENT_ONLY,
        )
        agg.run()
        content = output.read_text()
        assert "content only" in content
        assert "new_a" in content
        assert "Directory structure:" in content

    def test_diff_and_content_mode(self, tmp_path: Path):
        diff_text = self._setup_multi_file(tmp_path)
        output = tmp_path / "out.txt"
        agg = DiffAggregator(
            diff_text=diff_text,
            output_path=output,
            base_dir=tmp_path,
            mode=DiffOutputMode.DIFF_AND_CONTENT,
        )
        agg.run()
        content = output.read_text()
        assert DIFF_SECTION in content
        assert CONTENT_SECTION in content

    def test_filtering(self, tmp_path: Path):
        diff_text = self._setup_multi_file(tmp_path)
        output = tmp_path / "out.txt"
        agg = DiffAggregator(
            diff_text=diff_text,
            output_path=output,
            base_dir=tmp_path,
            include_patterns={"a.py"},
        )
        agg.run()
        content = output.read_text()
        assert "a.py" in content
        assert "b.py" not in content.split("Files:")[1]

    def test_missing_file_on_disk(self, tmp_path: Path):
        output = tmp_path / "out.txt"
        agg = DiffAggregator(
            diff_text=SIMPLE_DIFF,
            output_path=output,
            base_dir=tmp_path,
            mode=DiffOutputMode.CONTENT_ONLY,
        )
        agg.run()
        content = output.read_text()
        assert "[file not found on disk]" in content

    def test_commit_info_in_output(self, tmp_path: Path):
        (tmp_path / "src").mkdir()
        (tmp_path / "src/main.py").write_text("fixed\n")
        output = tmp_path / "out.txt"
        agg = DiffAggregator(
            diff_text=COMMIT_DIFF,
            output_path=output,
            base_dir=tmp_path,
        )
        agg.run()
        content = output.read_text()
        assert "COMMIT:" in content

    def test_strip_comments(self, tmp_path: Path):
        (tmp_path / "src").mkdir()
        (tmp_path / "src/main.py").write_text("# comment\nx = 1\n")
        output = tmp_path / "out.txt"
        agg = DiffAggregator(
            diff_text=SIMPLE_DIFF,
            output_path=output,
            base_dir=tmp_path,
            mode=DiffOutputMode.CONTENT_ONLY,
            strip_comments=True,
        )
        agg.run()
        content = output.read_text()
        assert "# comment" not in content
