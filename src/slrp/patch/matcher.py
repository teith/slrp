import difflib
import re

from slrp.patch._models import MatchResult, MatchStrategy


class FuzzyMatcher:
    def __init__(self, similarity_threshold: float = 0.82):
        self.similarity_threshold = similarity_threshold

    def find_match(self, file_content: str, find_text: str) -> MatchResult:
        if not find_text.strip():
            return MatchResult(strategy=MatchStrategy.NOT_FOUND)

        for method in (
            self._exact_match,
            self._stripped_match,
            self._blank_line_match,
            self._normalized_match,
            self._fuzzy_match,
        ):
            result = method(file_content, find_text)
            if result.strategy != MatchStrategy.NOT_FOUND:
                return result

        return self._fuzzy_match(file_content, find_text)

    def _exact_match(self, content: str, find: str) -> MatchResult:
        idx = content.find(find)
        if idx == -1:
            return MatchResult(strategy=MatchStrategy.NOT_FOUND)

        count = 1
        search_from = idx + 1
        while (next_idx := content.find(find, search_from)) != -1:
            count += 1
            search_from = next_idx + 1

        start_line = content[:idx].count("\n")
        end_line = start_line + find.count("\n") + 1
        return MatchResult(
            strategy=MatchStrategy.EXACT,
            start_line=start_line,
            end_line=end_line,
            similarity=1.0,
            matched_text=find,
            ambiguous=count > 1,
            match_count=count,
        )

    def _stripped_match(self, content: str, find: str) -> MatchResult:
        content_stripped = "\n".join(line.rstrip() for line in content.split("\n"))
        find_stripped = "\n".join(line.rstrip() for line in find.split("\n"))

        idx = content_stripped.find(find_stripped)
        if idx == -1:
            return MatchResult(strategy=MatchStrategy.NOT_FOUND)

        start_line = content_stripped[:idx].count("\n")
        end_line = start_line + find_stripped.count("\n") + 1
        matched = "\n".join(content.split("\n")[start_line:end_line])

        return MatchResult(
            strategy=MatchStrategy.STRIP_TRAILING,
            start_line=start_line,
            end_line=end_line,
            similarity=0.98,
            matched_text=matched,
        )

    def _blank_line_match(self, content: str, find: str) -> MatchResult:
        def collapse(text: str) -> str:
            return re.sub(r"\n{3,}", "\n\n", text)

        find_collapsed = collapse(find)
        find_stripped = "\n".join(line.rstrip() for line in find_collapsed.split("\n"))

        original_lines = content.split("\n")
        collapsed_to_original: list[int] = []
        blank_run = 0
        for i, line in enumerate(original_lines):
            if not line.strip():
                blank_run += 1
                if blank_run <= 1:
                    collapsed_to_original.append(i)
            else:
                blank_run = 0
                collapsed_to_original.append(i)

        content_stripped = "\n".join(original_lines[ci].rstrip() for ci in collapsed_to_original)

        idx = content_stripped.find(find_stripped)
        if idx == -1:
            return MatchResult(strategy=MatchStrategy.NOT_FOUND)

        collapsed_start = content_stripped[:idx].count("\n")
        find_line_count = find_stripped.count("\n") + 1
        collapsed_end = collapsed_start + find_line_count

        orig_start = collapsed_to_original[collapsed_start]
        orig_end = (
            collapsed_to_original[collapsed_end] if collapsed_end < len(collapsed_to_original) else len(original_lines)
        )
        matched = "\n".join(original_lines[orig_start:orig_end])

        return MatchResult(
            strategy=MatchStrategy.STRIP_BLANK_LINES,
            start_line=orig_start,
            end_line=orig_end,
            similarity=0.95,
            matched_text=matched,
        )

    def _normalized_match(self, content: str, find: str) -> MatchResult:
        def normalize_line(line: str) -> str:
            stripped = line.lstrip()
            indent_len = len(line) - len(stripped)
            return " " * indent_len + stripped.rstrip()

        content_lines = content.split("\n")
        find_lines = find.split("\n")

        norm_content_str = "\n".join(normalize_line(line) for line in content_lines)
        norm_find_str = "\n".join(normalize_line(line) for line in find_lines)

        idx = norm_content_str.find(norm_find_str)
        if idx == -1:
            return MatchResult(strategy=MatchStrategy.NOT_FOUND)

        start_line = norm_content_str[:idx].count("\n")
        end_line = start_line + len(find_lines)
        matched = "\n".join(content_lines[start_line:end_line])

        return MatchResult(
            strategy=MatchStrategy.NORMALIZED,
            start_line=start_line,
            end_line=end_line,
            similarity=0.93,
            matched_text=matched,
        )

    def _fuzzy_match(self, content: str, find: str) -> MatchResult:
        content_lines = content.split("\n")
        find_lines = find.split("\n")

        if not find_lines:
            return MatchResult(strategy=MatchStrategy.NOT_FOUND)

        window_size = len(find_lines)
        if window_size > len(content_lines):
            return MatchResult(strategy=MatchStrategy.NOT_FOUND)

        find_stripped = [line.rstrip() for line in find_lines]
        find_joined = "\n".join(find_stripped)
        first_find = find_stripped[0].strip()

        best_ratio = 0.0
        best_start = -1

        for start in range(len(content_lines) - window_size + 1):
            window = content_lines[start : start + window_size]
            window_stripped = [line.rstrip() for line in window]

            if first_find and window_stripped[0].strip():
                quick = difflib.SequenceMatcher(None, first_find, window_stripped[0].strip()).quick_ratio()
                if quick < 0.5:
                    continue

            window_joined = "\n".join(window_stripped)
            ratio = difflib.SequenceMatcher(None, find_joined, window_joined).ratio()

            if ratio > best_ratio:
                best_ratio = ratio
                best_start = start

        if best_ratio >= self.similarity_threshold and best_start >= 0:
            matched = "\n".join(content_lines[best_start : best_start + window_size])
            return MatchResult(
                strategy=MatchStrategy.FUZZY,
                start_line=best_start,
                end_line=best_start + window_size,
                similarity=best_ratio,
                matched_text=matched,
            )

        if best_start >= 0 and best_ratio > 0.3:
            candidate = "\n".join(content_lines[best_start : best_start + window_size])
            return MatchResult(
                strategy=MatchStrategy.NOT_FOUND,
                best_candidate_text=candidate,
                best_candidate_similarity=best_ratio,
                best_candidate_start=best_start,
                best_candidate_end=best_start + window_size,
            )

        return MatchResult(strategy=MatchStrategy.NOT_FOUND)
