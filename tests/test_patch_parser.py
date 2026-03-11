from __future__ import annotations

from slrp.patch._models import PatchOp
from slrp.patch.parser import PatchParser, extract_patch_from_llm_response, strip_markdown_fences


class TestPatchParser:
    def setup_method(self):
        self.parser = PatchParser()

    def test_parse_edit(self):
        text = (
            "===== EDIT FILE: src/main.py =====\n"
            "----- FIND -----\n"
            "x = 1\n"
            "----- REPLACE -----\n"
            "x = 2\n"
            "----- END -----\n"
            "===== END EDIT =====\n"
        )
        patches = self.parser.parse(text)
        assert len(patches) == 1
        assert patches[0].path == "src/main.py"
        assert patches[0].op == PatchOp.EDIT
        assert len(patches[0].blocks) == 1
        assert patches[0].blocks[0].find_text == "x = 1"
        assert patches[0].blocks[0].replace_text == "x = 2"

    def test_parse_multiple_blocks_in_one_file(self):
        text = (
            "===== EDIT FILE: f.py =====\n"
            "----- FIND -----\n"
            "a = 1\n"
            "----- REPLACE -----\n"
            "a = 10\n"
            "----- END -----\n"
            "\n"
            "----- FIND -----\n"
            "b = 2\n"
            "----- REPLACE -----\n"
            "b = 20\n"
            "----- END -----\n"
            "===== END EDIT =====\n"
        )
        patches = self.parser.parse(text)
        assert len(patches) == 1
        assert len(patches[0].blocks) == 2
        assert patches[0].blocks[0].find_text == "a = 1"
        assert patches[0].blocks[1].find_text == "b = 2"
        assert patches[0].blocks[0].block_index == 0
        assert patches[0].blocks[1].block_index == 1

    def test_parse_create(self):
        text = (
            "===== CREATE FILE: new.py =====\n"
            "print('hello')\n"
            "===== END CREATE =====\n"
        )
        patches = self.parser.parse(text)
        assert len(patches) == 1
        assert patches[0].op == PatchOp.CREATE
        assert patches[0].path == "new.py"
        assert patches[0].create_content == "print('hello')\n"

    def test_parse_create_adds_trailing_newline(self):
        text = (
            "===== CREATE FILE: f.py =====\n"
            "x = 1\n"
            "===== END CREATE =====\n"
        )
        patches = self.parser.parse(text)
        assert patches[0].create_content is not None
        assert patches[0].create_content.endswith("\n")

    def test_parse_delete(self):
        text = "===== DELETE FILE: old.py =====\n"
        patches = self.parser.parse(text)
        assert len(patches) == 1
        assert patches[0].op == PatchOp.DELETE
        assert patches[0].path == "old.py"

    def test_parse_rename_arrow(self):
        text = "===== RENAME FILE: old.py -> new.py =====\n"
        patches = self.parser.parse(text)
        assert len(patches) == 1
        assert patches[0].op == PatchOp.RENAME
        assert patches[0].path == "old.py"
        assert patches[0].rename_to == "new.py"

    def test_parse_rename_to(self):
        text = "===== RENAME FILE: old.py TO new.py =====\n"
        patches = self.parser.parse(text)
        assert patches[0].rename_to == "new.py"

    def test_parse_rename_fat_arrow(self):
        text = "===== RENAME FILE: old.py => new.py =====\n"
        patches = self.parser.parse(text)
        assert patches[0].rename_to == "new.py"

    def test_parse_multiple_operations(self):
        text = (
            "===== CREATE FILE: a.py =====\ncode\n===== END CREATE =====\n"
            "===== DELETE FILE: b.py =====\n"
            "===== EDIT FILE: c.py =====\n"
            "----- FIND -----\nx\n----- REPLACE -----\ny\n----- END -----\n"
            "===== END EDIT =====\n"
        )
        patches = self.parser.parse(text)
        assert len(patches) == 3
        assert patches[0].op == PatchOp.CREATE
        assert patches[1].op == PatchOp.DELETE
        assert patches[2].op == PatchOp.EDIT

    def test_parse_insert_before(self):
        text = (
            "===== EDIT FILE: f.py =====\n"
            "----- INSERT BEFORE -----\n"
            "----- ANCHOR -----\n"
            "def main():\n"
            "----- CONTENT -----\n"
            "import sys\n"
            "----- END INSERT -----\n"
            "===== END EDIT =====\n"
        )
        patches = self.parser.parse(text)
        assert len(patches[0].inserts) == 1
        assert patches[0].inserts[0].before is True
        assert patches[0].inserts[0].anchor_text == "def main():"
        assert patches[0].inserts[0].content == "import sys"

    def test_parse_insert_after(self):
        text = (
            "===== EDIT FILE: f.py =====\n"
            "----- INSERT AFTER -----\n"
            "----- ANCHOR -----\n"
            "import os\n"
            "----- CONTENT -----\n"
            "import sys\n"
            "----- END INSERT -----\n"
            "===== END EDIT =====\n"
        )
        patches = self.parser.parse(text)
        assert patches[0].inserts[0].before is False

    def test_whitespace_tolerant_markers(self):
        text = (
            "=====   EDIT FILE:  src/main.py   =====\n"
            "-----  FIND  -----\n"
            "x = 1\n"
            "-----  REPLACE  -----\n"
            "x = 2\n"
            "-----  END  -----\n"
            "=====  END EDIT  =====\n"
        )
        patches = self.parser.parse(text)
        assert len(patches) == 1
        assert patches[0].path == "src/main.py"

    def test_empty_input(self):
        assert self.parser.parse("") == []

    def test_no_patch_content(self):
        assert self.parser.parse("just some random text\nnothing here\n") == []

    def test_multiline_find_replace(self):
        text = (
            "===== EDIT FILE: f.py =====\n"
            "----- FIND -----\n"
            "def foo():\n"
            "    return 1\n"
            "----- REPLACE -----\n"
            "def foo():\n"
            "    return 2\n"
            "----- END -----\n"
            "===== END EDIT =====\n"
        )
        patches = self.parser.parse(text)
        assert "def foo():\n    return 1" == patches[0].blocks[0].find_text
        assert "def foo():\n    return 2" == patches[0].blocks[0].replace_text

    def test_delete_to_empty(self):
        text = (
            "===== EDIT FILE: f.py =====\n"
            "----- FIND -----\n"
            "remove_me()\n"
            "----- REPLACE -----\n"
            "----- END -----\n"
            "===== END EDIT =====\n"
        )
        patches = self.parser.parse(text)
        assert patches[0].blocks[0].replace_text == ""


class TestStripMarkdownFences:
    def test_python_fence(self):
        text = "```python\ncode here\n```"
        assert strip_markdown_fences(text) == "code here"

    def test_generic_fence(self):
        text = "```\ncode here\n```"
        assert strip_markdown_fences(text) == "code here"

    def test_no_fence(self):
        text = "just text"
        assert strip_markdown_fences(text) == "just text"

    def test_only_opening_fence(self):
        text = "```python\ncode here"
        assert strip_markdown_fences(text) == "code here"


class TestExtractPatchFromLLMResponse:
    def test_extracts_patch_blocks(self):
        text = (
            "Here's the fix:\n\n"
            "===== EDIT FILE: main.py =====\n"
            "----- FIND -----\nx = 1\n----- REPLACE -----\nx = 2\n----- END -----\n"
            "===== END EDIT =====\n\n"
            "Let me know if you have questions."
        )
        result = extract_patch_from_llm_response(text)
        assert "===== EDIT FILE:" in result
        assert "Here's the fix" not in result
        assert "Let me know" not in result

    def test_multiple_blocks(self):
        text = (
            "Prose\n"
            "===== CREATE FILE: a.py =====\ncode\n===== END CREATE =====\n"
            "More prose\n"
            "===== DELETE FILE: b.py =====\n"
            "Final prose\n"
        )
        result = extract_patch_from_llm_response(text)
        assert "CREATE FILE:" in result
        assert "DELETE FILE:" in result
        assert "Prose" not in result

    def test_no_patch_returns_original(self):
        text = "No patches here at all."
        assert extract_patch_from_llm_response(text) == text

    def test_strips_surrounding_prose(self):
        F, R, E = "FIN" + "D", "REPL" + "ACE", "EN" + "D"
        eq, d = "=" * 5, "-" * 5
        text = "\n".join([
            "Sure, here is the fix:", "",
            "```",
            f"{eq} EDIT FILE: f.py {eq}",
            f"{d} {F} {d}",
            "x = 1",
            f"{d} {R} {d}",
            "x = 2",
            f"{d} {E} {d}",
            f"{eq} {E} EDIT {eq}",
            "```", "",
            "Hope that helps!",
        ])
        result = strip_markdown_fences(text)
        result = extract_patch_from_llm_response(result)
        patches = PatchParser().parse(result)
        assert len(patches) == 1
        assert patches[0].blocks[0].replace_text == "x = 2"
