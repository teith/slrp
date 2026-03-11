from __future__ import annotations

from slrp.comments import CommentStripper


class TestPythonComments:
    def test_line_comments(self):
        code = "# comment\nx = 1\n# another\ny = 2\n"
        result = CommentStripper.strip(code, ".py")
        assert "# comment" not in result
        assert "# another" not in result
        assert "x = 1" in result
        assert "y = 2" in result

    def test_preserves_shebangs(self):
        code = "#!/usr/bin/env python3\n# comment\nx = 1\n"
        result = CommentStripper.strip(code, ".py")
        assert "#!/usr/bin/env python3" in result
        assert "# comment" not in result

    def test_triple_quote_strings_preserved(self):
        code = 'x = """\n# not a comment\n"""\n# real comment\n'
        result = CommentStripper.strip(code, ".py")
        assert "# not a comment" in result
        assert "# real comment" not in result

    def test_single_triple_quote(self):
        code = "x = '''\n# inside\n'''\n# outside\n"
        result = CommentStripper.strip(code, ".py")
        assert "# inside" in result
        assert "# outside" not in result

    def test_inline_code_not_stripped(self):
        code = "x = 1\ny = x + 2\n"
        result = CommentStripper.strip(code, ".py")
        assert result.strip() == code.strip()


class TestCStyleComments:
    def test_line_comments(self):
        code = "// comment\nint x = 1;\n// another\n"
        result = CommentStripper.strip(code, ".js")
        assert "// comment" not in result
        assert "int x = 1;" in result

    def test_block_comments(self):
        code = "/* block\ncomment */\nint x = 1;\n"
        result = CommentStripper.strip(code, ".c")
        assert "block" not in result
        assert "int x = 1;" in result

    def test_mixed_comments(self):
        code = "// line\n/* block */\ncode();\n"
        result = CommentStripper.strip(code, ".java")
        assert "// line" not in result
        assert "block" not in result
        assert "code();" in result

    def test_multiline_block(self):
        code = "x = 1;\n/*\n * multi\n * line\n */\ny = 2;\n"
        result = CommentStripper.strip(code, ".ts")
        assert "multi" not in result
        assert "x = 1;" in result
        assert "y = 2;" in result


class TestHTMLComments:
    def test_html_block(self):
        code = "<div><!-- comment --></div>\n"
        result = CommentStripper.strip(code, ".html")
        assert "<!-- comment -->" not in result
        assert "<div>" in result

    def test_multiline_html(self):
        code = "<!--\nmultiline\n-->\n<p>text</p>\n"
        result = CommentStripper.strip(code, ".html")
        assert "multiline" not in result
        assert "<p>text</p>" in result


class TestCSSComments:
    def test_css_block(self):
        code = "/* style */\nbody { color: red; }\n"
        result = CommentStripper.strip(code, ".css")
        assert "style" not in result
        assert "body { color: red; }" in result

    def test_scss(self):
        code = "/* comment */\n$var: blue;\n"
        result = CommentStripper.strip(code, ".scss")
        assert "comment" not in result


class TestSQLComments:
    def test_line_and_block(self):
        code = "-- line comment\nSELECT 1;\n/* block */\nSELECT 2;\n"
        result = CommentStripper.strip(code, ".sql")
        assert "-- line" not in result
        assert "block" not in result
        assert "SELECT 1;" in result
        assert "SELECT 2;" in result


class TestEdgeCases:
    def test_unknown_extension(self):
        code = "# this stays\ndata\n"
        result = CommentStripper.strip(code, ".xyz")
        assert result == code

    def test_empty_content(self):
        assert CommentStripper.strip("", ".py") == ""

    def test_blank_line_collapsing(self):
        code = "x = 1\n\n\n\n\ny = 2\n"
        result = CommentStripper.strip(code, ".py")
        assert "\n\n\n" not in result
        assert "x = 1" in result
        assert "y = 2" in result

    def test_unclosed_block_comment(self):
        code = "/* unclosed\nstill going\n"
        result = CommentStripper.strip(code, ".css")
        assert result == code

    def test_case_insensitive_extension(self):
        code = "// comment\ncode();\n"
        result = CommentStripper.strip(code, ".JS")
        assert "// comment" not in result
        assert "code();" in result
