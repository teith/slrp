import abc
import difflib
from pathlib import Path

from slrp._io import read_file_with_encoding_fallback
from slrp.patch._models import (
    BlockResult,
    FilePatch,
    FileResult,
    MatchResult,
    MatchStrategy,
    PatchOp,
    PatchResult,
)
from slrp.patch.matcher import FuzzyMatcher
from slrp.patch.parser import PatchParser


class FileReader(abc.ABC):
    @abc.abstractmethod
    def read(self, path: Path) -> str | None: ...


class DiskFileReader(FileReader):
    def read(self, path: Path) -> str | None:
        return read_file_with_encoding_fallback(path)


class PatchApplier:
    def __init__(
        self,
        *,
        similarity_threshold: float = 0.82,
        dry_run: bool = False,
        allow_overwrite_paths: set[str] | None = None,
    ):
        self.matcher = FuzzyMatcher(similarity_threshold=similarity_threshold)
        self.dry_run = dry_run
        self.allow_overwrite_paths = allow_overwrite_paths or set()

    def apply(
        self,
        patches: list[FilePatch],
        base_dir: Path,
        *,
        file_reader: FileReader | None = None,
        skip_paths: set[str] | None = None,
    ) -> PatchResult:
        reader = file_reader or DiskFileReader()
        results: list[FileResult] = []

        for patch in patches:
            if skip_paths and patch.path in skip_paths:
                continue
            results.append(self._apply_file_patch(patch, base_dir, reader))

        return PatchResult(success=all(r.success for r in results), files=results)

    def _apply_file_patch(self, patch: FilePatch, base_dir: Path, reader: FileReader) -> FileResult:
        target = base_dir / patch.path

        try:
            target.resolve().relative_to(base_dir)
        except ValueError:
            return FileResult(
                path=patch.path, success=False, error_message=f"Path escapes base directory: {patch.path}"
            )

        if patch.op == PatchOp.DELETE:
            return self._handle_delete(target, patch.path)
        if patch.op == PatchOp.CREATE:
            return self._handle_create(target, patch)
        if patch.op == PatchOp.RENAME:
            return self._handle_rename(target, patch, base_dir)
        return self._handle_edit(target, patch, reader)

    def _handle_delete(self, target: Path, path: str) -> FileResult:
        if not target.exists():
            return FileResult(path=path, success=False, error_message=f"Cannot delete: file not found: {path}")
        if not self.dry_run:
            target.unlink()
        return FileResult(path=path, success=True)

    def _handle_create(self, target: Path, patch: FilePatch) -> FileResult:
        if target.exists() and patch.path not in self.allow_overwrite_paths:
            existing_text = read_file_with_encoding_fallback(target)
            existing_lines = len(existing_text.splitlines()) if existing_text else 0
            new_lines = len((patch.create_content or "").splitlines())
            diff = new_lines - existing_lines
            diff_str = f"+{diff}" if diff >= 0 else str(diff)
            return FileResult(
                path=patch.path,
                success=False,
                error_message=(
                    f"File already exists: {patch.path} ({existing_lines} lines -> {new_lines} lines, {diff_str})"
                ),
                new_content=patch.create_content,
                overwrite_needed=True,
            )
        if not self.dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(patch.create_content or "", encoding="utf-8")
        return FileResult(path=patch.path, success=True, new_content=patch.create_content)

    def _handle_rename(self, target: Path, patch: FilePatch, base_dir: Path) -> FileResult:
        if not target.exists():
            return FileResult(
                path=patch.path, success=False, error_message=f"Cannot rename: source not found: {patch.path}"
            )
        assert patch.rename_to is not None
        new_target = base_dir / patch.rename_to
        if new_target.exists():
            return FileResult(
                path=patch.path, success=False, error_message=f"Cannot rename: target exists: {patch.rename_to}"
            )
        if not self.dry_run:
            new_target.parent.mkdir(parents=True, exist_ok=True)
            target.rename(new_target)
        return FileResult(path=patch.path, success=True)

    def _handle_edit(self, target: Path, patch: FilePatch, reader: FileReader) -> FileResult:
        content = reader.read(target)
        if content is None:
            return FileResult(path=patch.path, success=False, error_message=f"File not found: {patch.path}")

        block_results: list[BlockResult] = []
        all_ok = True
        pending_ops: list[tuple[int, int, list[str], int]] = []

        for block in patch.blocks:
            match = self.matcher.find_match(content, block.find_text)
            if match.strategy == MatchStrategy.NOT_FOUND:
                block_results.append(
                    BlockResult(
                        success=False,
                        match=match,
                        block_index=block.block_index,
                        error_message=f"FIND block #{block.block_index} could not be matched in {patch.path}.",
                        suggestion=self._build_not_found_suggestion(content, block.find_text, patch.path, match),
                    )
                )
                all_ok = False
                continue

            replace_text = self._adjust_indentation(match.matched_text, block.find_text, block.replace_text)
            pending_ops.append((match.start_line, match.end_line, replace_text.split("\n"), block.block_index))
            block_results.append(BlockResult(success=True, match=match, block_index=block.block_index))

        for insert in patch.inserts:
            match = self.matcher.find_match(content, insert.anchor_text)
            if match.strategy == MatchStrategy.NOT_FOUND:
                block_results.append(
                    BlockResult(
                        success=False,
                        match=match,
                        block_index=insert.block_index,
                        error_message=f"INSERT anchor #{insert.block_index} could not be matched in {patch.path}.",
                    )
                )
                all_ok = False
                continue

            insert_lines = insert.content.split("\n")
            if insert.before:
                pending_ops.append((match.start_line, match.start_line, insert_lines, insert.block_index))
            else:
                pending_ops.append((match.end_line, match.end_line, insert_lines, insert.block_index))
            block_results.append(BlockResult(success=True, match=match, block_index=insert.block_index))

        if pending_ops and all_ok:
            ops_asc = sorted(pending_ops, key=lambda x: x[0])
            for i in range(len(ops_asc) - 1):
                _, e1, _, bidx1 = ops_asc[i]
                s2, _, _, bidx2 = ops_asc[i + 1]
                if e1 > s2:
                    block_results.append(
                        BlockResult(
                            success=False,
                            match=MatchResult(strategy=MatchStrategy.NOT_FOUND),
                            block_index=bidx2,
                            error_message=(
                                f"Block #{bidx2} overlaps with block #{bidx1}. "
                                f"Overlapping edits cannot be applied safely."
                            ),
                        )
                    )
                    all_ok = False

        new_content = content
        if pending_ops and all_ok:
            lines = content.split("\n")
            for start, end, repl_lines, _ in sorted(pending_ops, key=lambda x: x[0], reverse=True):
                lines[start:end] = repl_lines
            new_content = "\n".join(lines)

        if all_ok and not self.dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(new_content, encoding="utf-8")

        return FileResult(
            path=patch.path,
            success=all_ok,
            blocks=block_results,
            new_content=new_content if all_ok else None,
        )

    @staticmethod
    def _adjust_indentation(matched_text: str, find_text: str, replace_text: str) -> str:
        matched_lines = matched_text.split("\n")
        find_lines = find_text.split("\n")
        replace_lines = replace_text.split("\n")

        if not matched_lines or not find_lines:
            return replace_text

        def get_indent(line: str) -> int:
            return len(line) - len(line.lstrip()) if line.strip() else -1

        offsets: list[int] = []
        for ml, fl in zip(matched_lines, find_lines):
            mi, fi = get_indent(ml), get_indent(fl)
            if mi >= 0 and fi >= 0:
                offsets.append(mi - fi)

        if not offsets:
            return replace_text

        offset = max(set(offsets), key=offsets.count)
        if offset == 0:
            return replace_text

        adjusted: list[str] = []
        for line in replace_lines:
            if not line.strip():
                adjusted.append(line)
                continue
            current_indent = get_indent(line)
            if current_indent < 0:
                current_indent = 0
            new_indent = max(0, current_indent + offset)
            adjusted.append(" " * new_indent + line.lstrip())

        return "\n".join(adjusted)

    @staticmethod
    def _build_not_found_suggestion(
        content: str,
        find_text: str,
        file_path: str,
        match_result: MatchResult | None = None,
    ) -> str:
        suggestions: list[str] = []
        find_lines = find_text.strip().split("\n")
        content_lines = content.split("\n")

        if not find_lines:
            return "The FIND block is empty."

        if match_result and match_result.best_candidate_text:
            sim = match_result.best_candidate_similarity
            start = match_result.best_candidate_start
            end = match_result.best_candidate_end
            suggestions.append(f"Best candidate (similarity={sim:.1%}) at lines {start + 1}-{end}:")
            suggestions.append("")

            candidate_lines = match_result.best_candidate_text.split("\n")
            ctx_start = max(0, start - 2)
            ctx_end = min(len(content_lines), end + 2)
            for i in range(ctx_start, ctx_end):
                marker = ">>>" if start <= i < end else "   "
                suggestions.append(f"  {marker} {i + 1:4d} | {content_lines[i]}")
            suggestions.append("")

            diff = list(
                difflib.unified_diff(
                    find_lines,
                    candidate_lines,
                    fromfile="FIND block",
                    tofile="actual file",
                    lineterm="",
                )
            )
            if diff:
                suggestions.append("Diff between FIND block and best candidate:")
                suggestions.extend(f"  {dl}" for dl in diff)
        else:
            first_line = find_lines[0].strip()
            close_matches = difflib.get_close_matches(
                first_line,
                [line.strip() for line in content_lines],
                n=3,
                cutoff=0.6,
            )
            if close_matches:
                suggestions.append("The first line of your FIND block is similar to these lines in the file:")
                for m in close_matches:
                    for idx, cl in enumerate(content_lines):
                        if cl.strip() == m:
                            suggestions.append(f'  Line ~{idx + 1}: "{cl.rstrip()}"')
                            break
                suggestions.append(
                    "Check for whitespace differences, missing/extra comments, or small typos in your FIND block."
                )
            else:
                suggestions.append(
                    f'Could not find anything similar to the first line of your FIND block: "{first_line}"'
                )
                suggestions.append(
                    "The file may have been modified since you last saw it. "
                    "Consider re-reading the file and updating your FIND block."
                )

        find_stripped = "\n".join(line.strip() for line in find_lines)
        content_stripped = "\n".join(line.strip() for line in content_lines)
        if find_stripped in content_stripped:
            suggestions.append(
                "NOTE: The content matches if indentation is ignored. Your FIND block likely has wrong indentation."
            )

        return "\n".join(suggestions)


def parse_and_apply(
    patch_text: str,
    base_dir: Path | str,
    *,
    similarity_threshold: float = 0.82,
    dry_run: bool = False,
    file_reader: FileReader | None = None,
) -> PatchResult:
    base = Path(base_dir).resolve()
    patches = PatchParser().parse(patch_text)

    if not patches:
        return PatchResult(
            success=False,
            files=[FileResult(path="<none>", success=False, error_message="No patch operations found in the input.")],
        )

    applier = PatchApplier(similarity_threshold=similarity_threshold, dry_run=dry_run)
    return applier.apply(patches, base, file_reader=file_reader)
