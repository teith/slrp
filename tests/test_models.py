from __future__ import annotations

from slrp.patch._models import BlockResult, FileResult, MatchResult, MatchStrategy, PatchResult


class TestFormatReport:
    def test_all_success(self):
        result = PatchResult(
            success=True,
            files=[
                FileResult(path="a.py", success=True, blocks=[
                    BlockResult(success=True, match=MatchResult(strategy=MatchStrategy.EXACT), block_index=0),
                ]),
                FileResult(path="b.py", success=True),
            ],
        )
        report = result.format_report(color=False)
        assert "2/2 files succeeded" in report
        assert "0 failed" in report
        assert "[OK] a.py" in report
        assert "[OK] b.py" in report

    def test_partial_failure(self):
        result = PatchResult(
            success=False,
            files=[
                FileResult(path="ok.py", success=True),
                FileResult(path="fail.py", success=False, error_message="File not found"),
            ],
        )
        report = result.format_report(color=False)
        assert "1/2 files succeeded" in report
        assert "1 failed" in report
        assert "[OK] ok.py" in report
        assert "[FAILED] fail.py" in report
        assert "File not found" in report

    def test_overwrite_warning(self):
        result = PatchResult(
            success=False,
            files=[FileResult(path="f.py", success=False, overwrite_needed=True)],
        )
        report = result.format_report()
        assert "overwrite" in report.lower()

    def test_ambiguous_warning(self):
        result = PatchResult(
            success=True,
            files=[FileResult(path="f.py", success=True, blocks=[
                BlockResult(
                    success=True,
                    match=MatchResult(strategy=MatchStrategy.EXACT, ambiguous=True, match_count=3),
                    block_index=0,
                ),
            ])],
        )
        report = result.format_report()
        assert "3 locations" in report

    def test_suggestion_in_report(self):
        result = PatchResult(
            success=False,
            files=[FileResult(path="f.py", success=False, blocks=[
                BlockResult(
                    success=False,
                    match=MatchResult(strategy=MatchStrategy.NOT_FOUND),
                    block_index=0,
                    error_message="Not found",
                    suggestion="Try checking indentation",
                ),
            ])],
        )
        report = result.format_report()
        assert "Try checking indentation" in report

    def test_empty_result(self):
        result = PatchResult(success=True, files=[])
        report = result.format_report()
        assert "0/0" in report

    def test_block_strategy_in_report(self):
        result = PatchResult(
            success=True,
            files=[FileResult(path="f.py", success=True, blocks=[
                BlockResult(
                    success=True,
                    match=MatchResult(strategy=MatchStrategy.FUZZY, similarity=0.88),
                    block_index=0,
                ),
            ])],
        )
        report = result.format_report()
        assert "fuzzy" in report
        assert "0.88" in report
