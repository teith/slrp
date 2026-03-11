# slrp

Aggregate source code for LLM processing with built-in patching support.

AI coding agents are expensive. Copy-pasting files into chat is slow and error-prone. slrp bridges the gap: aggregate your codebase into a single context file, get an LLM patch back, and apply it in one command — fast, cheap, and deterministic.

## Installation

```bash
pip install git+https://github.com/teith/slrp
```

Or with [uv](https://github.com/astral-sh/uv):

```bash
uv pip install git+https://github.com/teith/slrp
```

## Quick Start

### 0. Set up the system prompt

slrp ships a system prompt (`assets/prompts/claude.txt`) that teaches the LLM the patch format. Without it, the LLM won't know how to produce patches that slrp can apply.

**Where to put it** — append or paste it into whatever system prompt you already use. It is fully composable: it doesn't conflict with other instructions, coding style guides, or persona prompts. Just concatenate it. For example, in a Claude Project you can add it as a project instruction alongside your own rules.

### 1. Aggregate

```bash
slrp src/ -i "*.py" -o code.txt
```

### 2. Chat

Open a conversation with Claude (or another LLM). Paste the contents of `code.txt`. Describe what you need changed. Ask the LLM to produce a plan first — review it, adjust, then ask for the patch.

The LLM will respond with an artifact/document containing patch blocks. Save it as `patch.txt`.

### 3. Apply

```bash
slrp patch patch.txt
```

Interactive mode (default) shows a dry-run preview, asks for confirmation, creates a backup, then applies. If something goes wrong:

```bash
slrp rollback
```

## Commands

### `slrp` (aggregate)

Collects source files into a single text file with directory tree, file headers, and content. Binary files are skipped automatically. Default output: `code.txt`.

```bash
slrp /path/to/project                    # aggregate a directory
slrp src/ lib/ config.py                  # multiple paths
slrp . -i "*.py" -i "*.toml"             # only Python and TOML files
slrp src/ -e "tests/*" -e "migrations/*" # exclude patterns
slrp . --strip-comments                  # remove comments from output
slrp . --stdout | pbcopy                 # pipe to clipboard
slrp                                     # re-aggregate from existing code.txt
```

**Key options:** `-o` output path, `-i` include patterns (gitignore syntax), `-e` exclude patterns, `-w` parallel workers, `-s` max file size, `--no-default-ignores` to disable built-in ignore list (`.git`, `node_modules`, `__pycache__`, images, etc.).

When called with no arguments, slrp re-reads the file list from the existing output and regenerates it — useful after making changes.

### `slrp patch`

Applies LLM-generated patches with progressive fuzzy matching. Supports `EDIT FILE` (find/replace blocks), `CREATE FILE`, `DELETE FILE`, and `RENAME FILE` operations.

```bash
slrp patch response.txt          # interactive: preview → confirm → apply
slrp patch response.txt -y       # skip confirmation
slrp patch -                     # read from stdin
slrp patch response.txt --dry-run
slrp patch response.txt --threshold 0.75  # lower fuzzy match threshold
slrp patch response.txt --no-backup
slrp patch response.txt --raw    # skip LLM response extraction (raw patch only)
```

**Matching pipeline** — FIND blocks are matched against file content using progressively softer strategies: exact → trailing whitespace stripped → blank lines collapsed → whitespace normalized → fuzzy (difflib, default threshold 0.82). If a block can't be matched, slrp shows the best candidate with a diff and suggestions.

**Interactive mode** (default): runs a dry-run first, shows a color-coded report of what matched and how, asks for confirmation, creates a backup, then applies. Files that already exist for `CREATE FILE` operations prompt for overwrite confirmation individually.

### `slrp diff`

Runs `git diff` and formats the output for LLM context. Three output modes control what gets included.

```bash
slrp diff                              # unstaged changes (diff only)
slrp diff main..feature                # branch comparison
slrp diff HEAD~5                       # last 5 commits
slrp diff --file changes.diff          # from a diff file
slrp diff main --add-content           # diff + full file content
slrp diff main --content               # full file content only (no diff)
slrp diff -i "*.py" -e "tests/*"       # filter files
```

**Modes:** `--content` outputs full file content instead of diff hunks (useful when the LLM needs full context). `--add-content` includes both.

### `slrp conflicts`

Aggregates merge conflict context for LLM-assisted resolution. Collects conflicted files (with conflict markers), diffs from both sides relative to merge-base, and commit history from both branches.

```bash
git merge feature
slrp conflicts
# Send conflicts.txt to LLM, get resolution patch back
slrp patch resolution.txt
```

### `slrp reverse`

Splits an aggregated file back into individual files on disk.

```bash
slrp reverse code.txt                  # extract to current directory
slrp reverse code.txt -b output_dir/   # extract to specific directory
slrp reverse code.txt --dry-run        # preview only
slrp reverse code.txt -i "*.py"        # only Python files
```

### `slrp rollback`

Restores files from automatic backups created before patch application.

```bash
slrp rollback                    # restore most recent backup
slrp rollback --list             # list available backups
slrp rollback 20250311T143022    # restore specific backup
slrp rollback --dry-run          # preview restoration
```

Backups are stored in `.slrp/backups/` as aggregated text files.

### `slrp init`

Creates a `slrp.toml` configuration file with all available options commented out. This is the recommended starting point — uncomment what you need, and every subsequent command gets shorter.

```bash
slrp init
```

## Configuration

slrp looks for `slrp.toml` in the current directory or any parent (up to the git root). Settings can also live under `[tool.slrp]` in `pyproject.toml`.

```toml
# slrp.toml
[aggregate]
paths_file = "paths.txt"   # file listing paths to aggregate (one per line)
output = "code.txt"
max_file_size = 10_485_760  # 10 MB
max_files = 10_000
workers = 4
strip_comments = false
include = ["*.py", "*.toml"]
exclude = ["tests/*"]

[diff]
output = "diff.txt"
mode = "diff_only"  # diff_only | content_only | diff_and_content

[patch]
input = "patch.txt"
similarity_threshold = 0.82
backup = true
max_backups = 0  # 0 = unlimited

[conflicts]
output = "conflicts.txt"
```

All CLI flags override config file values.

**Why bother?** With a config in place, daily usage collapses to bare commands:

```bash
# Without config:
slrp src/ lib/ -i "*.py" -e "tests/*" -e "migrations/*" -o code.txt
slrp patch response.txt --threshold 0.75

# With config (same behavior):
slrp
slrp patch
```

A `paths_file` is especially useful for projects where you always aggregate the same set of directories. Create a `paths.txt` with one path per line (comments with `#` are supported), point the config at it, and `slrp` with no arguments does the right thing.

## Patch Format

The patch format is designed to be natural for LLMs to produce and robust for machines to apply. The system prompt that teaches this format lives at `assets/prompts/claude.txt` — see [Quick Start](#quick-start) for setup.

**Edit a file** (find/replace):
```
===== EDIT FILE: path/to/file.py =====
----- FIND -----
def old():
    return 1
----- REPLACE -----
def old():
    return 2
----- END -----
===== END EDIT =====
```

**Create a file:**
```
===== CREATE FILE: path/to/new.py =====
def hello():
    print("hello")
===== END CREATE =====
```

**Delete / Rename:**
```
===== DELETE FILE: path/to/old.py =====
===== RENAME FILE: old/path.py -> new/path.py =====
```

**Insert adjacent to existing code** (without replacing it):
```
===== EDIT FILE: path/to/file.py =====
----- INSERT AFTER -----
----- ANCHOR -----
import os
----- CONTENT -----
import logging
----- END INSERT -----
===== END EDIT =====
```

Use `INSERT BEFORE` or `INSERT AFTER` when you need to add code next to an anchor line without touching it. The ANCHOR block follows the same matching rules as FIND.

Multiple FIND/REPLACE blocks within a single EDIT FILE are applied bottom-to-top to avoid line shift issues. Each FIND block must be unique within the file — add surrounding context lines if needed.

## License

MIT