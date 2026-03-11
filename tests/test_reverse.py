from __future__ import annotations

from pathlib import Path

import pytest

from slrp._constants import CONTENT_SECTION, DIFF_SECTION, SEPARATOR
from slrp.reverse import AggregatedFileParser, ReverseAggregator


def _make_aggregated(files: dict[str, str]) -> str:
    parts = []
    for path, content in files.items():
        parts.append(f"{SEPARATOR}\nFILE: {path}\n{SEPARATOR}\n{content}\n\n")
    return "".join(parts)


class TestAggregatedFileParser:
    def setup_method(self):
        self.parser = AggregatedFileParser()

    def test_parse_single_file(self):
        text = _make_aggregated({"main.py": "x = 1\n"})
        entries = self.parser.parse(text)
        assert len(entries) == 1
        assert entries[0].path == "main.py"
        assert "x = 1" in entries[0].content

    def test_parse_multiple_files(self):
        text = _make_aggregated({"a.py": "a = 1\n", "b.py": "b = 2\n"})
        entries = self.parser.parse(text)
        assert len(entries) == 2

    def test_skip_diff_only_blocks(self):
        text = (
            f"{SEPARATOR}\nFILE: changed.py\n{SEPARATOR}\n"
            f"diff --git a/changed.py b/changed.py\n--- a/changed.py\n+++ b/changed.py\n"
            f"@@ -1 +1 @@\n-old\n+new\n\n"
        )
        entries = self.parser.parse(text)
        assert len(entries) == 0

    def test_extract_content_from_diff_and_content(self):
        text = (
            f"{SEPARATOR}\nFILE: f.py\n{SEPARATOR}\n"
            f"{DIFF_SECTION}\ndiff stuff\n"
            f"{CONTENT_SECTION}\nactual_content = True\n\n"
        )
        entries = self.parser.parse(text)
        assert len(entries) == 1
        assert "actual_content" in entries[0].content
        assert "diff stuff" not in entries[0].content

    def test_skip_placeholder_content(self):
        text = (
            f"{SEPARATOR}\nFILE: missing.py\n{SEPARATOR}\n"
            f"[file not found on disk]\n\n"
        )
        entries = self.parser.parse(text)
        assert len(entries) == 0

    def test_empty_input(self):
        entries = self.parser.parse("")
        assert entries == []

    def test_preserves_multiline_content(self):
        content = "line1\nline2\nline3\n"
        text = _make_aggregated({"f.py": content})
        entries = self.parser.parse(text)
        assert "line1" in entries[0].content
        assert "line2" in entries[0].content
        assert "line3" in entries[0].content

    def test_with_header(self):
        text = (
            "Directories: src\nTotal files: 1\nTotal size: 100 B\n\n"
            "Directory structure:\nsrc/\n  main.py\n\n"
            + _make_aggregated({"main.py": "code\n"})
        )
        entries = self.parser.parse(text)
        assert len(entries) == 1
        assert entries[0].path == "main.py"

    def test_separator_without_file_prefix(self):
        text = f"{SEPARATOR}\nNOT_A_FILE: something\n{SEPARATOR}\ncontent\n\n"
        entries = self.parser.parse(text)
        assert entries == []

    def test_single_block_no_trailing_separator(self):
        text = f"{SEPARATOR}\nFILE: only.py\n{SEPARATOR}\nthe_content\n"
        entries = self.parser.parse(text)
        assert len(entries) == 1
        assert "the_content" in entries[0].content


class TestReverseAggregator:
    def test_writes_files(self, tmp_path: Path):
        agg_file = tmp_path / "code.txt"
        agg_file.write_text(_make_aggregated({
            "src/main.py": "hello\n",
            "src/utils.py": "world\n",
        }))
        reverser = ReverseAggregator(aggregated_path=agg_file, base_dir=tmp_path)
        reverser.run()
        assert (tmp_path / "src/main.py").read_text() == "hello\n"
        assert (tmp_path / "src/utils.py").read_text() == "world\n"

    def test_creates_directories(self, tmp_path: Path):
        agg_file = tmp_path / "code.txt"
        agg_file.write_text(_make_aggregated({"deep/nested/dir/f.py": "content\n"}))
        reverser = ReverseAggregator(aggregated_path=agg_file, base_dir=tmp_path)
        reverser.run()
        assert (tmp_path / "deep/nested/dir/f.py").exists()

    def test_dry_run(self, tmp_path: Path):
        agg_file = tmp_path / "code.txt"
        agg_file.write_text(_make_aggregated({"f.py": "content\n"}))
        reverser = ReverseAggregator(aggregated_path=agg_file, base_dir=tmp_path, dry_run=True)
        reverser.run()
        assert not (tmp_path / "f.py").exists()

    def test_include_filter(self, tmp_path: Path):
        agg_file = tmp_path / "code.txt"
        agg_file.write_text(_make_aggregated({
            "keep.py": "keep\n",
            "skip.js": "skip\n",
        }))
        reverser = ReverseAggregator(
            aggregated_path=agg_file, base_dir=tmp_path, include_patterns={"*.py"}
        )
        reverser.run()
        assert (tmp_path / "keep.py").exists()
        assert not (tmp_path / "skip.js").exists()

    def test_exclude_filter(self, tmp_path: Path):
        agg_file = tmp_path / "code.txt"
        agg_file.write_text(_make_aggregated({
            "keep.py": "keep\n",
            "tests/test.py": "skip\n",
        }))
        reverser = ReverseAggregator(
            aggregated_path=agg_file, base_dir=tmp_path, exclude_patterns={"tests/*"}
        )
        reverser.run()
        assert (tmp_path / "keep.py").exists()
        assert not (tmp_path / "tests/test.py").exists()

    def test_empty_aggregation_exits(self, tmp_path: Path):
        agg_file = tmp_path / "code.txt"
        agg_file.write_text("nothing useful here\n")
        reverser = ReverseAggregator(aggregated_path=agg_file, base_dir=tmp_path)
        with pytest.raises(SystemExit):
            reverser.run()

    def test_overwrites_existing_files(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("old content\n")
        agg_file = tmp_path / "code.txt"
        agg_file.write_text(_make_aggregated({"f.py": "new content\n"}))
        reverser = ReverseAggregator(aggregated_path=agg_file, base_dir=tmp_path)
        reverser.run()
        assert (tmp_path / "f.py").read_text() == "new content\n"
