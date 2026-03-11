import re

from slrp.patch._models import FilePatch, FindReplaceBlock, InsertBlock, PatchOp


class PatchParser:
    def parse(self, text: str) -> list[FilePatch]:
        patches: list[FilePatch] = []
        lines = text.split("\n")
        i = 0

        while i < len(lines):
            stripped = lines[i].rstrip()
            compact = re.sub(r"\s+", " ", stripped).strip()

            if (path := self._extract_keyword(compact, "EDIT FILE:")) is not None:
                patch, i = self._parse_edit_file(lines, i + 1, path)
                patches.append(patch)
                continue

            if (path := self._extract_keyword(compact, "CREATE FILE:")) is not None:
                patch, i = self._parse_create_file(lines, i + 1, path)
                patches.append(patch)
                continue

            if (path := self._extract_keyword(compact, "DELETE FILE:")) is not None:
                patches.append(FilePatch(path=path, op=PatchOp.DELETE))
                i += 1
                if i < len(lines) and lines[i].rstrip().startswith("===== END"):
                    i += 1
                continue

            if (rest := self._extract_keyword(compact, "RENAME FILE:")) is not None:
                for sep in (" -> ", " TO ", " => "):
                    if sep in rest:
                        old, new = rest.split(sep, 1)
                        patches.append(FilePatch(path=old.strip(), op=PatchOp.RENAME, rename_to=new.strip()))
                        break
                i += 1
                if i < len(lines) and lines[i].rstrip().startswith("===== END"):
                    i += 1
                continue

            i += 1

        return patches

    @staticmethod
    def _extract_keyword(compact: str, keyword: str) -> str | None:
        if keyword in compact:
            return compact.split(keyword, 1)[1].strip().rstrip("=").strip()
        return None

    @staticmethod
    def _is_marker(stripped: str, *keywords: str) -> bool:
        compact = re.sub(r"\s+", " ", stripped).strip()
        return any(kw in compact for kw in keywords)

    def _parse_edit_file(
        self,
        lines: list[str],
        start: int,
        path: str,
    ) -> tuple[FilePatch, int]:
        patch = FilePatch(path=path, op=PatchOp.EDIT)
        i = start
        block_idx = 0

        while i < len(lines):
            stripped = lines[i].rstrip()

            if self._is_marker(stripped, "END EDIT"):
                return patch, i + 1

            if self._is_marker(stripped, "FIND"):
                block, i = self._parse_find_replace(lines, i + 1, block_idx)
                patch.blocks.append(block)
                block_idx += 1
                continue

            if self._is_marker(stripped, "INSERT BEFORE", "INSERT AFTER"):
                is_before = "BEFORE" in stripped.upper()
                insert, i = self._parse_insert(lines, i + 1, is_before, block_idx)
                patch.inserts.append(insert)
                block_idx += 1
                continue

            i += 1

        return patch, i

    def _parse_find_replace(
        self,
        lines: list[str],
        start: int,
        block_idx: int,
    ) -> tuple[FindReplaceBlock, int]:
        find_lines: list[str] = []
        replace_lines: list[str] = []
        i = start
        in_replace = False

        while i < len(lines):
            stripped = lines[i].rstrip()

            if self._is_marker(stripped, "REPLACE"):
                in_replace = True
                i += 1
                continue

            if self._is_marker(stripped, "----- END"):
                break

            if in_replace:
                replace_lines.append(lines[i])
            else:
                find_lines.append(lines[i])

            i += 1

        find_text = "\n".join(find_lines).removesuffix("\n")
        replace_text = "\n".join(replace_lines).removesuffix("\n")

        return FindReplaceBlock(
            find_text=find_text,
            replace_text=replace_text,
            block_index=block_idx,
        ), i + 1

    def _parse_insert(
        self,
        lines: list[str],
        start: int,
        before: bool,
        block_idx: int,
    ) -> tuple[InsertBlock, int]:
        anchor_lines: list[str] = []
        content_lines: list[str] = []
        i = start
        in_content = False
        in_anchor = False

        while i < len(lines):
            stripped = lines[i].rstrip()

            if self._is_marker(stripped, "ANCHOR"):
                in_anchor = True
                in_content = False
                i += 1
                continue

            if self._is_marker(stripped, "CONTENT"):
                in_content = True
                in_anchor = False
                i += 1
                continue

            if self._is_marker(stripped, "END INSERT"):
                break

            if in_content:
                content_lines.append(lines[i])
            elif in_anchor:
                anchor_lines.append(lines[i])

            i += 1

        return InsertBlock(
            anchor_text="\n".join(anchor_lines),
            content="\n".join(content_lines),
            before=before,
            block_index=block_idx,
        ), i + 1

    def _parse_create_file(
        self,
        lines: list[str],
        start: int,
        path: str,
    ) -> tuple[FilePatch, int]:
        content_lines: list[str] = []
        i = start

        while i < len(lines):
            stripped = lines[i].rstrip()
            if stripped.startswith("===== END CREATE"):
                break
            content_lines.append(lines[i])
            i += 1

        content = "\n".join(content_lines)
        if content and not content.endswith("\n"):
            content += "\n"

        return FilePatch(path=path, op=PatchOp.CREATE, create_content=content), i + 1


def strip_markdown_fences(text: str) -> str:
    text = re.sub(r"^```[\w]*\s*\n", "", text, count=1)
    text = re.sub(r"\n```\s*$", "", text, count=1)
    return text


_PATCH_START_KEYWORDS = ("EDIT FILE:", "CREATE FILE:", "DELETE FILE:", "RENAME FILE:")
_PATCH_END_KEYWORDS = ("END EDIT", "END CREATE", "END DELETE")


def extract_patch_from_llm_response(text: str) -> str:
    lines = text.split("\n")
    result_lines: list[str] = []
    in_patch = False

    for line in lines:
        compact = re.sub(r"\s+", " ", line.rstrip()).strip()

        if any(kw in compact for kw in _PATCH_START_KEYWORDS):
            in_patch = True

        if in_patch:
            result_lines.append(line)

        if in_patch and any(kw in compact for kw in _PATCH_END_KEYWORDS):
            in_patch = False
            result_lines.append("")

    return "\n".join(result_lines) if result_lines else text
