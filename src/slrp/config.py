import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_CONFIG_FILENAMES = ("slrp.toml", "pyproject.toml")


@dataclass
class AggregateConfig:
    paths_file: str = ""
    output: str = "code.txt"
    max_file_size: int = 10 * 1024 * 1024
    max_files: int = 10_000
    workers: int = 4
    strip_comments: bool = False
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    no_default_ignores: bool = False


@dataclass
class DiffConfig:
    output: str = "diff.txt"
    mode: str = "diff_only"
    strip_comments: bool = False


@dataclass
class ConflictsConfig:
    output: str = "conflicts.txt"


@dataclass
class PatchConfig:
    input: str = "patch.txt"
    similarity_threshold: float = 0.82
    backup: bool = True
    max_backups: int = 0


@dataclass
class SlrpConfig:
    aggregate: AggregateConfig = field(default_factory=AggregateConfig)
    diff: DiffConfig = field(default_factory=DiffConfig)
    conflicts: ConflictsConfig = field(default_factory=ConflictsConfig)
    patch: PatchConfig = field(default_factory=PatchConfig)


def find_config_file(start: Path | None = None) -> Path | None:
    current = (start or Path.cwd()).resolve()
    for directory in (current, *current.parents):
        for name in _CONFIG_FILENAMES:
            candidate = directory / name
            if candidate.is_file():
                return candidate
        if (directory / ".git").exists():
            break
    return None


def load_config(config_path: Path | None = None) -> SlrpConfig:
    path = config_path or find_config_file()
    if path is None:
        return SlrpConfig()

    with open(path, "rb") as f:
        raw = tomllib.load(f)

    if path.name == "pyproject.toml":
        raw = raw.get("tool", {}).get("slrp", {})

    if not raw:
        return SlrpConfig()

    return _parse_config(raw)


def _parse_section(dataclass_type: type, raw: dict[str, Any], defaults: Any) -> Any:
    kwargs = {}
    for fld_name in dataclass_type.__dataclass_fields__:
        if fld_name in raw:
            kwargs[fld_name] = raw[fld_name]
        else:
            kwargs[fld_name] = getattr(defaults, fld_name)
    return dataclass_type(**kwargs)


def _parse_config(raw: dict[str, Any]) -> SlrpConfig:
    cfg = SlrpConfig()

    if "aggregate" in raw:
        cfg.aggregate = _parse_section(AggregateConfig, raw["aggregate"], cfg.aggregate)
    if "diff" in raw:
        cfg.diff = _parse_section(DiffConfig, raw["diff"], cfg.diff)
    if "conflicts" in raw:
        cfg.conflicts = _parse_section(ConflictsConfig, raw["conflicts"], cfg.conflicts)
    if "patch" in raw:
        cfg.patch = _parse_section(PatchConfig, raw["patch"], cfg.patch)

    return cfg
