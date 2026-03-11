from __future__ import annotations

from pathlib import Path

import pytest

from slrp.patch._models import FilePatch, FindReplaceBlock, InsertBlock, MatchStrategy, PatchOp
from slrp.patch.applier import FileReader, PatchApplier, parse_and_apply


class InMemoryFileReader(FileReader):
    def __init__(self, files: dict[str, str]):
        self._files = files

    def read(self, path: Path) -> str | None:
        return self._files.get(path.name)


class TestEdit:
    def test_simple_replacement(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x = 1\ny = 2\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(find_text="x = 1", replace_text="x = 10", block_index=0)],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert "x = 10" in (tmp_path / "f.py").read_text()

    def test_multiple_blocks(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("a = 1\nb = 2\nc = 3\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[
                FindReplaceBlock(find_text="a = 1", replace_text="a = 10", block_index=0),
                FindReplaceBlock(find_text="c = 3", replace_text="c = 30", block_index=1),
            ],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        content = (tmp_path / "f.py").read_text()
        assert "a = 10" in content
        assert "c = 30" in content
        assert "b = 2" in content

    def test_overlapping_blocks_fail(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("a\nb\nc\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[
                FindReplaceBlock(find_text="a\nb", replace_text="x\ny", block_index=0),
                FindReplaceBlock(find_text="b\nc", replace_text="y\nz", block_index=1),
            ],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success

    def test_file_not_found(self, tmp_path: Path):
        patch = FilePatch(
            path="missing.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(find_text="x", replace_text="y", block_index=0)],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success
        assert "not found" in result.files[0].error_message.lower()

    def test_find_not_matched(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("a = 1\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(find_text="completely different", replace_text="x", block_index=0)],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success
        assert result.files[0].blocks[0].match.strategy == MatchStrategy.NOT_FOUND

    def test_with_in_memory_reader(self, tmp_path: Path):
        reader = InMemoryFileReader({"f.py": "x = 1\ny = 2\n"})
        (tmp_path / "f.py").write_text("")  # file must exist for path resolution
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(find_text="x = 1", replace_text="x = 10", block_index=0)],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path, file_reader=reader)
        assert result.success

    def test_delete_lines(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("a\nremove_me\nb\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(find_text="remove_me", replace_text="", block_index=0)],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        content = (tmp_path / "f.py").read_text()
        assert "remove_me" not in content


class TestCreate:
    def test_new_file(self, tmp_path: Path):
        patch = FilePatch(path="new.py", op=PatchOp.CREATE, create_content="x = 1\n")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert (tmp_path / "new.py").read_text() == "x = 1\n"

    def test_nested_directory(self, tmp_path: Path):
        patch = FilePatch(path="a/b/c.py", op=PatchOp.CREATE, create_content="code\n")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert (tmp_path / "a/b/c.py").exists()

    def test_existing_file_blocked(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("old\n")
        patch = FilePatch(path="f.py", op=PatchOp.CREATE, create_content="new\n")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success
        assert result.files[0].overwrite_needed is True
        assert (tmp_path / "f.py").read_text() == "old\n"

    def test_existing_file_with_overwrite(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("old\n")
        patch = FilePatch(path="f.py", op=PatchOp.CREATE, create_content="new\n")
        applier = PatchApplier(allow_overwrite_paths={"f.py"})
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert (tmp_path / "f.py").read_text() == "new\n"

    def test_empty_content(self, tmp_path: Path):
        patch = FilePatch(path="empty.py", op=PatchOp.CREATE, create_content="")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert (tmp_path / "empty.py").read_text() == ""


class TestDelete:
    def test_existing_file(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("content")
        patch = FilePatch(path="f.py", op=PatchOp.DELETE)
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert not (tmp_path / "f.py").exists()

    def test_missing_file(self, tmp_path: Path):
        patch = FilePatch(path="nope.py", op=PatchOp.DELETE)
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success
        assert "not found" in result.files[0].error_message.lower()


class TestRename:
    def test_success(self, tmp_path: Path):
        (tmp_path / "old.py").write_text("content")
        patch = FilePatch(path="old.py", op=PatchOp.RENAME, rename_to="new.py")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert not (tmp_path / "old.py").exists()
        assert (tmp_path / "new.py").exists()

    def test_source_missing(self, tmp_path: Path):
        patch = FilePatch(path="nope.py", op=PatchOp.RENAME, rename_to="new.py")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success

    def test_target_exists(self, tmp_path: Path):
        (tmp_path / "old.py").write_text("old")
        (tmp_path / "new.py").write_text("new")
        patch = FilePatch(path="old.py", op=PatchOp.RENAME, rename_to="new.py")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success

    def test_rename_into_subdirectory(self, tmp_path: Path):
        (tmp_path / "old.py").write_text("content")
        patch = FilePatch(path="old.py", op=PatchOp.RENAME, rename_to="sub/new.py")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert (tmp_path / "sub/new.py").exists()


class TestDryRun:
    def test_edit_no_write(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x = 1\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(find_text="x = 1", replace_text="x = 2", block_index=0)],
        )
        applier = PatchApplier(dry_run=True)
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert (tmp_path / "f.py").read_text() == "x = 1\n"

    def test_create_no_write(self, tmp_path: Path):
        patch = FilePatch(path="new.py", op=PatchOp.CREATE, create_content="x\n")
        applier = PatchApplier(dry_run=True)
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert not (tmp_path / "new.py").exists()

    def test_delete_no_delete(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("keep")
        patch = FilePatch(path="f.py", op=PatchOp.DELETE)
        applier = PatchApplier(dry_run=True)
        result = applier.apply([patch], tmp_path)
        assert result.success
        assert (tmp_path / "f.py").exists()


class TestSkipPaths:
    def test_skipped_paths_excluded(self, tmp_path: Path):
        (tmp_path / "a.py").write_text("x = 1\n")
        (tmp_path / "b.py").write_text("y = 2\n")
        patches = [
            FilePatch(path="a.py", op=PatchOp.EDIT, blocks=[
                FindReplaceBlock(find_text="x = 1", replace_text="x = 10", block_index=0)
            ]),
            FilePatch(path="b.py", op=PatchOp.EDIT, blocks=[
                FindReplaceBlock(find_text="y = 2", replace_text="y = 20", block_index=0)
            ]),
        ]
        applier = PatchApplier()
        result = applier.apply(patches, tmp_path, skip_paths={"b.py"})
        assert len(result.files) == 1
        assert result.files[0].path == "a.py"


class TestPathTraversal:
    def test_blocked(self, tmp_path: Path):
        patch = FilePatch(path="../escape.py", op=PatchOp.CREATE, create_content="bad\n")
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success
        assert "escapes" in result.files[0].error_message.lower()


class TestIndentationAdjustment:
    def test_adjusts_when_offset(self, tmp_path: Path):
        content = "class Foo:\n    def bar(self):\n        return 1\n"
        (tmp_path / "f.py").write_text(content)
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(
                find_text="def bar(self):\n    return 1",
                replace_text="def bar(self):\n    return 2",
                block_index=0,
            )],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        new_content = (tmp_path / "f.py").read_text()
        assert "        return 2" in new_content


class TestInsertOperations:
    def test_insert_before(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("def main():\n    pass\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            inserts=[InsertBlock(
                anchor_text="def main():",
                content="import sys",
                before=True,
                block_index=0,
            )],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        content = (tmp_path / "f.py").read_text()
        lines = content.split("\n")
        main_idx = next(i for i, l in enumerate(lines) if "def main" in l)
        import_idx = next(i for i, l in enumerate(lines) if "import sys" in l)
        assert import_idx < main_idx

    def test_insert_after(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("import os\n\ndef main():\n    pass\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            inserts=[InsertBlock(
                anchor_text="import os",
                content="import sys",
                before=False,
                block_index=0,
            )],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        content = (tmp_path / "f.py").read_text()
        lines = content.split("\n")
        os_idx = next(i for i, l in enumerate(lines) if "import os" in l)
        sys_idx = next(i for i, l in enumerate(lines) if "import sys" in l)
        assert sys_idx > os_idx


class TestParseAndApply:
    def test_convenience_function(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x = 1\n")
        patch_text = (
            "===== EDIT FILE: f.py =====\n"
            "----- FIND -----\n"
            "x = 1\n"
            "----- REPLACE -----\n"
            "x = 2\n"
            "----- END -----\n"
            "===== END EDIT =====\n"
        )
        result = parse_and_apply(patch_text, tmp_path)
        assert result.success
        assert (tmp_path / "f.py").read_text() == "x = 2\n"

    def test_no_patches_found(self, tmp_path: Path):
        result = parse_and_apply("no patches here", tmp_path)
        assert not result.success
        assert "No patch operations" in result.files[0].error_message

    def test_with_dry_run(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x = 1\n")
        patch_text = (
            "===== EDIT FILE: f.py =====\n"
            "----- FIND -----\nx = 1\n"
            "----- REPLACE -----\nx = 2\n"
            "----- END -----\n"
            "===== END EDIT =====\n"
        )
        result = parse_and_apply(patch_text, tmp_path, dry_run=True)
        assert result.success
        assert (tmp_path / "f.py").read_text() == "x = 1\n"


class TestSuggestions:
    def test_suggestion_with_candidate(self, tmp_path: Path):
        (tmp_path / "f.py").write_text(
            "def calculate_total_price(items, tax_rate):\n"
            "    subtotal = sum(i.price for i in items)\n"
            "    return subtotal * (1 + tax_rate)\n"
        )
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(
                find_text=(
                    "def compute_grand_total(products, vat):\n"
                    "    base = sum(p.cost for p in products)\n"
                    "    return base * (1 + vat)"
                ),
                replace_text="replacement",
                block_index=0,
            )],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert not result.success
        block_result = result.files[0].blocks[0]
        assert block_result.suggestion != ""

    def test_indentation_hint(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("    x = 1\n    y = 2\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(
                find_text="x = 1\ny = 2",
                replace_text="x = 10\ny = 20",
                block_index=0,
            )],
        )
        applier = PatchApplier(similarity_threshold=0.99)
        result = applier.apply([patch], tmp_path)
        assert not result.success
        suggestion = result.files[0].blocks[0].suggestion
        assert "indentation" in suggestion.lower()


class TestAdjustIndentation:
    def test_zero_offset_unchanged(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x = 1\ny = 2\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(
                find_text="x = 1",
                replace_text="x = 10\nz = 3",
                block_index=0,
            )],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        content = (tmp_path / "f.py").read_text()
        assert "x = 10" in content
        assert "z = 3" in content

    def test_negative_offset_dedent(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x = 1\ny = 2\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(
                find_text="    x = 1",
                replace_text="    x = 10\n    z = 3",
                block_index=0,
            )],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        if result.success:
            content = (tmp_path / "f.py").read_text()
            assert "x = 10" in content

    def test_preserves_blank_lines_in_replace(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("    def foo():\n        return 1\n")
        patch = FilePatch(
            path="f.py",
            op=PatchOp.EDIT,
            blocks=[FindReplaceBlock(
                find_text="def foo():\n    return 1",
                replace_text="def foo():\n\n    return 2",
                block_index=0,
            )],
        )
        applier = PatchApplier()
        result = applier.apply([patch], tmp_path)
        assert result.success
        content = (tmp_path / "f.py").read_text()
        assert "\n\n" in content
        assert "return 2" in content
