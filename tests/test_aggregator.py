from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from slrp._constants import SEPARATOR
from slrp.aggregator import CodeAggregator, FileType, _format_size, detect_file_type, parse_file_list_from_aggregation


class TestDetectFileType:
    def test_python_by_extension(self, tmp_path: Path):
        p = tmp_path / "test.py"
        p.write_text("x = 1")
        assert detect_file_type(p) == FileType.TEXT

    def test_javascript_by_extension(self, tmp_path: Path):
        p = tmp_path / "app.js"
        p.write_text("const x = 1;")
        assert detect_file_type(p) == FileType.TEXT

    def test_binary_with_null_bytes(self, tmp_path: Path):
        p = tmp_path / "data.bin"
        p.write_bytes(b"\x00\x01\x02\x03")
        assert detect_file_type(p) == FileType.BINARY

    def test_text_by_content(self, tmp_path: Path):
        p = tmp_path / "noext"
        p.write_text("plain text content")
        assert detect_file_type(p) == FileType.TEXT

    def test_unknown_binary(self, tmp_path: Path):
        p = tmp_path / "mystery.dat"
        p.write_bytes(bytes(range(256)))
        assert detect_file_type(p) == FileType.BINARY


class TestFormatSize:
    def test_bytes(self):
        assert _format_size(500) == "500.0 B"

    def test_kilobytes(self):
        assert _format_size(2048) == "2.0 KB"

    def test_megabytes(self):
        assert _format_size(1_048_576) == "1.0 MB"

    def test_gigabytes(self):
        assert _format_size(1_073_741_824) == "1.0 GB"

    def test_terabytes(self):
        assert _format_size(1_099_511_627_776) == "1.0 TB"

    def test_zero(self):
        assert _format_size(0) == "0.0 B"


class TestParseFileListFromAggregation:
    def test_parses_file_entries(self, tmp_path: Path):
        (tmp_path / "a.py").write_text("content")
        (tmp_path / "b.py").write_text("content")
        agg_file = tmp_path / "code.txt"
        agg_file.write_text(
            f"{SEPARATOR}\nFILE: a.py\n{SEPARATOR}\ncontent\n\n"
            f"{SEPARATOR}\nFILE: b.py\n{SEPARATOR}\ncontent\n\n"
        )
        paths = parse_file_list_from_aggregation(agg_file, tmp_path)
        assert len(paths) == 2
        assert paths[0].name == "a.py"
        assert paths[1].name == "b.py"

    def test_skips_missing_files(self, tmp_path: Path):
        (tmp_path / "a.py").write_text("content")
        agg_file = tmp_path / "code.txt"
        agg_file.write_text(
            f"{SEPARATOR}\nFILE: a.py\n{SEPARATOR}\ncontent\n\n"
            f"{SEPARATOR}\nFILE: deleted.py\n{SEPARATOR}\ncontent\n\n"
        )
        paths = parse_file_list_from_aggregation(agg_file, tmp_path)
        assert len(paths) == 1


class TestCodeAggregator:
    def _create_project(self, tmp_path: Path) -> Path:
        src = tmp_path / "project"
        src.mkdir()
        (src / "main.py").write_text("print('hello')\n")
        (src / "utils.py").write_text("def add(a, b): return a + b\n")
        (src / "data.bin").write_bytes(b"\x00\x01\x02")
        return src

    def test_basic_aggregation(self, monkeypatch, tmp_path: Path):
        src = self._create_project(tmp_path)
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(root_paths=[src], output_path=output)
        agg.aggregate()
        content = output.read_text()
        assert "FILE: " in content
        assert "print('hello')" in content
        assert "def add" in content
        assert "Total files:" in content
        assert "Directory structure:" in content

    def test_include_filter(self, monkeypatch, tmp_path: Path):
        src = self._create_project(tmp_path)
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(
            root_paths=[src],
            output_path=output,
            include_patterns={"*.py"},
        )
        agg.aggregate()
        content = output.read_text()
        assert "main.py" in content
        assert "data.bin" not in content

    def test_exclude_filter(self, monkeypatch, tmp_path: Path):
        src = self._create_project(tmp_path)
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(
            root_paths=[src],
            output_path=output,
            exclude_patterns={"utils.*"},
            use_default_ignores=False,
        )
        agg.aggregate()
        content = output.read_text()
        assert "main.py" in content
        assert "utils.py" not in content

    def test_max_files_limit(self, monkeypatch, tmp_path: Path):
        src = tmp_path / "project"
        src.mkdir()
        for i in range(10):
            (src / f"f{i}.py").write_text(f"x = {i}\n")
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(root_paths=[src], output_path=output, max_files=3)
        agg.aggregate()
        content = output.read_text()
        blocks = [line for line in content.split("\n") if line.startswith("FILE: ")]
        assert len(blocks) == 3

    def test_max_file_size_filter(self, monkeypatch, tmp_path: Path):
        src = tmp_path / "project"
        src.mkdir()
        (src / "small.py").write_text("x = 1\n")
        (src / "big.py").write_text("x" * 10000)
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(root_paths=[src], output_path=output, max_file_size=100)
        agg.aggregate()
        content = output.read_text()
        assert "small.py" in content
        assert "big.py" not in content

    def test_strip_comments(self, monkeypatch, tmp_path: Path):
        src = tmp_path / "project"
        src.mkdir()
        (src / "main.py").write_text("# comment\nx = 1\n")
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(root_paths=[src], output_path=output, strip_comments=True)
        agg.aggregate()
        content = output.read_text()
        assert "# comment" not in content
        assert "x = 1" in content

    def test_single_file_input(self, monkeypatch, tmp_path: Path):
        f = tmp_path / "single.py"
        f.write_text("hello\n")
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(root_paths=[f], output_path=output)
        agg.aggregate()
        content = output.read_text()
        assert "single.py" in content
        assert "hello" in content

    def test_binary_files_excluded_from_content(self, monkeypatch, tmp_path: Path):
        src = self._create_project(tmp_path)
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(root_paths=[src], output_path=output, use_default_ignores=False)
        agg.aggregate()
        content = output.read_text()
        text_blocks = content.split(SEPARATOR)
        for i, block in enumerate(text_blocks):
            if "FILE: " in block and "data.bin" in block:
                body = text_blocks[i + 1] if i + 1 < len(text_blocks) else ""
                assert "\x00" not in body

    def test_default_ignores(self, monkeypatch, tmp_path: Path):
        src = tmp_path / "project"
        src.mkdir()
        (src / "main.py").write_text("code\n")
        pycache = src / "__pycache__"
        pycache.mkdir()
        (pycache / "main.cpython-312.pyc").write_bytes(b"\x00")
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(root_paths=[src], output_path=output)
        agg.aggregate()
        content = output.read_text()
        assert "__pycache__" not in content
        assert "main.py" in content

    def test_unreadable_file_skipped(self, monkeypatch, tmp_path: Path):
        src = tmp_path / "project"
        src.mkdir()
        (src / "good.py").write_text("x = 1\n")
        bad = src / "bad.py"
        bad.write_text("y = 2\n")
        bad.chmod(0o000)
        output = tmp_path / "out.txt"
        monkeypatch.chdir(tmp_path)
        try:
            agg = CodeAggregator(root_paths=[src], output_path=output, use_default_ignores=False)
            agg.aggregate()
            content = output.read_text()
            assert "good.py" in content
        finally:
            bad.chmod(stat.S_IRUSR | stat.S_IWUSR)

    def test_detect_file_type_by_mime(self, tmp_path: Path):
        p = tmp_path / "page.html"
        p.write_text("<html></html>")
        assert detect_file_type(p) == FileType.TEXT

    def test_roundtrip_aggregate_reverse(self, monkeypatch, tmp_path: Path):
        from slrp.reverse import ReverseAggregator

        src = tmp_path / "project"
        src.mkdir()
        files = {
            "main.py": "def main():\n    print('hello')\n",
            "lib/utils.py": "def add(a, b):\n    return a + b\n",
            "lib/helpers.py": "CONSTANT = 42\n",
        }
        for name, content in files.items():
            p = src / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)

        output = tmp_path / "code.txt"
        monkeypatch.chdir(tmp_path)
        agg = CodeAggregator(root_paths=[src], output_path=output, use_default_ignores=False)
        agg.aggregate()

        restored = tmp_path / "restored"
        restored.mkdir()
        reverser = ReverseAggregator(aggregated_path=output, base_dir=restored)
        reverser.run()

        for name, original_content in files.items():
            restored_path = restored / f"project/{name}"
            assert restored_path.exists(), f"Missing: {name}"
            assert restored_path.read_text() == original_content, f"Content mismatch: {name}"
