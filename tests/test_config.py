from __future__ import annotations

from pathlib import Path

from slrp.config import (
    AggregateConfig,
    DiffConfig,
    PatchConfig,
    SlrpConfig,
    find_config_file,
    load_config,
)


class TestFindConfigFile:
    def test_finds_slrp_toml(self, monkeypatch, tmp_path: Path):
        (tmp_path / "slrp.toml").write_text("[aggregate]\n")
        monkeypatch.chdir(tmp_path)
        assert find_config_file() == tmp_path / "slrp.toml"

    def test_finds_pyproject_toml(self, monkeypatch, tmp_path: Path):
        (tmp_path / "pyproject.toml").write_text("[tool.slrp]\n")
        monkeypatch.chdir(tmp_path)
        assert find_config_file() == tmp_path / "pyproject.toml"

    def test_prefers_slrp_over_pyproject(self, monkeypatch, tmp_path: Path):
        (tmp_path / "slrp.toml").write_text("[aggregate]\n")
        (tmp_path / "pyproject.toml").write_text("[tool.slrp]\n")
        monkeypatch.chdir(tmp_path)
        assert find_config_file() == tmp_path / "slrp.toml"

    def test_walks_up_to_git_root(self, monkeypatch, tmp_path: Path):
        (tmp_path / ".git").mkdir()
        (tmp_path / "slrp.toml").write_text("[aggregate]\n")
        sub = tmp_path / "deep" / "nested"
        sub.mkdir(parents=True)
        monkeypatch.chdir(sub)
        assert find_config_file() == tmp_path / "slrp.toml"

    def test_stops_at_git_root(self, monkeypatch, tmp_path: Path):
        parent = tmp_path / "parent"
        parent.mkdir()
        (parent / "slrp.toml").write_text("[aggregate]\n")
        child = parent / "child"
        child.mkdir()
        (child / ".git").mkdir()
        monkeypatch.chdir(child)
        assert find_config_file() is None

    def test_returns_none_when_missing(self, monkeypatch, tmp_path: Path):
        (tmp_path / ".git").mkdir()
        monkeypatch.chdir(tmp_path)
        assert find_config_file() is None

    def test_explicit_start_path(self, tmp_path: Path):
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "slrp.toml").write_text("[aggregate]\n")
        assert find_config_file(sub) == sub / "slrp.toml"


class TestLoadConfig:
    def test_defaults_when_no_file(self, monkeypatch, tmp_path: Path):
        (tmp_path / ".git").mkdir()
        monkeypatch.chdir(tmp_path)
        cfg = load_config()
        assert isinstance(cfg, SlrpConfig)
        assert cfg.aggregate.output == "code.txt"
        assert cfg.patch.similarity_threshold == 0.82

    def test_loads_slrp_toml(self, tmp_path: Path):
        config = tmp_path / "slrp.toml"
        config.write_text(
            '[aggregate]\noutput = "custom.txt"\nworkers = 16\n'
            '[patch]\nsimilarity_threshold = 0.95\n'
        )
        cfg = load_config(config)
        assert cfg.aggregate.output == "custom.txt"
        assert cfg.aggregate.workers == 16
        assert cfg.patch.similarity_threshold == 0.95
        assert cfg.aggregate.max_files == 10_000  # default preserved

    def test_loads_pyproject_toml(self, tmp_path: Path):
        config = tmp_path / "pyproject.toml"
        config.write_text(
            '[tool.slrp.aggregate]\noutput = "from_pyproject.txt"\n'
        )
        cfg = load_config(config)
        assert cfg.aggregate.output == "from_pyproject.txt"

    def test_empty_config(self, tmp_path: Path):
        config = tmp_path / "slrp.toml"
        config.write_text("")
        cfg = load_config(config)
        assert cfg.aggregate.output == "code.txt"

    def test_partial_sections(self, tmp_path: Path):
        config = tmp_path / "slrp.toml"
        config.write_text('[diff]\noutput = "changes.txt"\n')
        cfg = load_config(config)
        assert cfg.diff.output == "changes.txt"
        assert cfg.diff.mode == "diff_only"  # default
        assert cfg.aggregate.output == "code.txt"  # untouched section

    def test_all_sections(self, tmp_path: Path):
        config = tmp_path / "slrp.toml"
        config.write_text(
            '[aggregate]\noutput = "a.txt"\n'
            '[diff]\noutput = "d.txt"\nmode = "content_only"\n'
            '[conflicts]\noutput = "c.txt"\n'
            '[patch]\ninput = "p.txt"\nbackup = false\n'
        )
        cfg = load_config(config)
        assert cfg.aggregate.output == "a.txt"
        assert cfg.diff.output == "d.txt"
        assert cfg.diff.mode == "content_only"
        assert cfg.conflicts.output == "c.txt"
        assert cfg.patch.input == "p.txt"
        assert cfg.patch.backup is False

    def test_aggregate_lists(self, tmp_path: Path):
        config = tmp_path / "slrp.toml"
        config.write_text(
            '[aggregate]\n'
            'include = ["*.py", "*.js"]\n'
            'exclude = ["tests/*"]\n'
        )
        cfg = load_config(config)
        assert cfg.aggregate.include == ["*.py", "*.js"]
        assert cfg.aggregate.exclude == ["tests/*"]

    def test_pyproject_without_slrp_section(self, tmp_path: Path):
        config = tmp_path / "pyproject.toml"
        config.write_text('[build-system]\nrequires = ["hatchling"]\n')
        cfg = load_config(config)
        assert cfg.aggregate.output == "code.txt"
