from __future__ import annotations

from slrp.patch.matcher import FuzzyMatcher
from slrp.patch._models import MatchStrategy


class TestExactMatch:
    def setup_method(self):
        self.m = FuzzyMatcher()

    def test_simple(self):
        content = "line1\nline2\nline3\n"
        result = self.m.find_match(content, "line2")
        assert result.strategy == MatchStrategy.EXACT
        assert result.similarity == 1.0
        assert result.start_line == 1
        assert result.end_line == 2

    def test_multiline(self):
        content = "a\nb\nc\nd\n"
        result = self.m.find_match(content, "b\nc")
        assert result.strategy == MatchStrategy.EXACT
        assert result.start_line == 1
        assert result.end_line == 3

    def test_ambiguous(self):
        content = "x = 1\ny = 2\nx = 1\n"
        result = self.m.find_match(content, "x = 1")
        assert result.strategy == MatchStrategy.EXACT
        assert result.ambiguous is True
        assert result.match_count == 2

    def test_single_match_not_ambiguous(self):
        content = "a\nb\nc\n"
        result = self.m.find_match(content, "b")
        assert result.ambiguous is False
        assert result.match_count == 1

    def test_at_start(self):
        content = "first\nsecond\n"
        result = self.m.find_match(content, "first")
        assert result.strategy == MatchStrategy.EXACT
        assert result.start_line == 0

    def test_at_end(self):
        content = "first\nlast"
        result = self.m.find_match(content, "last")
        assert result.strategy == MatchStrategy.EXACT


class TestStrippedMatch:
    def setup_method(self):
        self.m = FuzzyMatcher()

    def test_trailing_whitespace(self):
        content = "def foo():  \n    pass  \n"
        find = "def foo():\n    pass"
        result = self.m.find_match(content, find)
        assert result.strategy == MatchStrategy.STRIP_TRAILING
        assert result.similarity == 0.98

    def test_no_match_when_exact_works(self):
        content = "x = 1\n"
        result = self.m.find_match(content, "x = 1")
        assert result.strategy == MatchStrategy.EXACT


class TestBlankLineMatch:
    def setup_method(self):
        self.m = FuzzyMatcher()

    def test_collapsed_blank_lines(self):
        content = "def a():\n    pass\n\n\n\ndef b():\n    pass\n"
        find = "def a():\n    pass\n\ndef b():\n    pass"
        result = self.m.find_match(content, find)
        assert result.strategy in (
            MatchStrategy.EXACT,
            MatchStrategy.STRIP_TRAILING,
            MatchStrategy.STRIP_BLANK_LINES,
        )


class TestNormalizedMatch:
    def setup_method(self):
        self.m = FuzzyMatcher()

    def test_internal_whitespace(self):
        content = "x  =  1\ny  =  2\n"
        find = "x = 1\ny = 2"
        result = self.m.find_match(content, find)
        assert result.strategy in (
            MatchStrategy.EXACT,
            MatchStrategy.STRIP_TRAILING,
            MatchStrategy.NORMALIZED,
            MatchStrategy.FUZZY,
        )
        assert result.strategy != MatchStrategy.NOT_FOUND


class TestFuzzyMatch:
    def setup_method(self):
        self.m = FuzzyMatcher(similarity_threshold=0.82)

    def test_minor_difference(self):
        content = "def calculate_total(items):\n    total = sum(items)\n    return total\n"
        find = "def calculate_total(items):\n    total = sum(item)\n    return total"
        result = self.m.find_match(content, find)
        assert result.strategy == MatchStrategy.FUZZY
        assert result.similarity >= 0.82
        assert result.start_line == 0

    def test_below_threshold(self):
        content = "completely different content\nanother line\nmore stuff\n"
        find = "nothing in common\nwhatsoever\nhere"
        result = self.m.find_match(content, find)
        assert result.strategy == MatchStrategy.NOT_FOUND

    def test_candidate_returned_when_close(self):
        content = "def foo():\n    x = 1\n    return x\n"
        find = "def bar():\n    x = 1\n    return x"
        result = self.m.find_match(content, find)
        if result.strategy == MatchStrategy.NOT_FOUND:
            assert result.best_candidate_similarity > 0.3
            assert result.best_candidate_text != ""

    def test_find_larger_than_content(self):
        content = "short\n"
        find = "this is\na much\nlonger\nblock of\ntext"
        result = self.m.find_match(content, find)
        assert result.strategy == MatchStrategy.NOT_FOUND


class TestEdgeCases:
    def setup_method(self):
        self.m = FuzzyMatcher()

    def test_empty_find(self):
        result = self.m.find_match("content", "")
        assert result.strategy == MatchStrategy.NOT_FOUND

    def test_whitespace_only_find(self):
        result = self.m.find_match("content", "   \n  \n  ")
        assert result.strategy == MatchStrategy.NOT_FOUND

    def test_empty_content(self):
        result = self.m.find_match("", "find me")
        assert result.strategy == MatchStrategy.NOT_FOUND

    def test_single_line_content_and_find(self):
        result = self.m.find_match("hello world", "hello world")
        assert result.strategy == MatchStrategy.EXACT

    def test_custom_threshold(self):
        m_low = FuzzyMatcher(similarity_threshold=0.5)
        content = "def foo(x):\n    return x + 1\n"
        find = "def bar(y):\n    return y + 1"
        result = m_low.find_match(content, find)
        assert result.strategy != MatchStrategy.NOT_FOUND

    def test_strategy_priority_exact_over_fuzzy(self):
        m = FuzzyMatcher()
        content = "x = 1\ny = 2\nz = 3\n"
        result = m.find_match(content, "y = 2")
        assert result.strategy == MatchStrategy.EXACT

    def test_matched_text_preserved(self):
        m = FuzzyMatcher()
        content = "  def foo():  \n    pass  \n"
        find = "def foo():\n    pass"
        result = m.find_match(content, find)
        assert result.strategy != MatchStrategy.NOT_FOUND
        assert "def foo()" in result.matched_text

    def test_line_numbers_correct(self):
        m = FuzzyMatcher()
        content = "a\nb\nc\ntarget_line\nd\ne\n"
        result = m.find_match(content, "target_line")
        assert result.strategy == MatchStrategy.EXACT
        assert result.start_line == 3
        assert result.end_line == 4
