from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from slrp.cli import cli


class TestDefaultCommand:
    def test_help(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "aggregate" in result.output
        assert "diff" in result.output
        assert "patch" in result.output
        assert "reverse" in result.output
        assert "rollback" in result.output
        assert "init" in result.output
        assert "conflicts" in result.output


class TestAggregateCommand:
    def test_basic(self, monkeypatch, tmp_path: Path):
        (tmp_path / "main.py").write_text("x = 1\n")
        output = tmp_path / "out.txt"
        runner = CliRunner()
        monkeypatch.chdir(tmp_path)
        result = runner.invoke(cli, ["aggregate", str(tmp_path / "main.py"), "-o", str(output)])
        assert result.exit_code == 0
        assert output.exists()
        assert "main.py" in output.read_text()

    def test_no_args_no_output_file(self, monkeypatch, tmp_path: Path):
        runner = CliRunner()
        monkeypatch.chdir(tmp_path)
        result = runner.invoke(cli, ["aggregate"])
        assert result.exit_code != 0

    def test_default_command_routing(self, monkeypatch, tmp_path: Path):
        (tmp_path / "main.py").write_text("x = 1\n")
        output = tmp_path / "out.txt"
        runner = CliRunner()
        monkeypatch.chdir(tmp_path)
        result = runner.invoke(cli, [str(tmp_path / "main.py"), "-o", str(output)])
        assert result.exit_code == 0
        assert output.exists()


class TestPatchCommand:
    def test_empty_input(self, tmp_path: Path):
        empty = tmp_path / "empty.txt"
        empty.write_text("")
        runner = CliRunner()
        result = runner.invoke(cli, ["patch", str(empty)])
        assert result.exit_code != 0

    def test_no_patches_found(self, tmp_path: Path):
        no_patch = tmp_path / "no_patch.txt"
        no_patch.write_text("just some text, no patches\n")
        runner = CliRunner()
        result = runner.invoke(cli, ["patch", str(no_patch)])
        assert result.exit_code != 0

    def test_dry_run(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x = 1\n")
        patch_file = tmp_path / "patch.txt"
        patch_file.write_text(
            "===== EDIT FILE: f.py =====\n"
            "----- FIND -----\n"
            "x = 1\n"
            "----- REPLACE -----\n"
            "x = 2\n"
            "----- END -----\n"
            "===== END EDIT =====\n"
        )
        runner = CliRunner()
        result = runner.invoke(cli, ["patch", str(patch_file), "--dry-run", "-b", str(tmp_path)])
        assert result.exit_code == 0
        assert (tmp_path / "f.py").read_text() == "x = 1\n"

    def test_yes_flag(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x = 1\n")
        patch_file = tmp_path / "patch.txt"
        patch_file.write_text(
            "===== EDIT FILE: f.py =====\n"
            "----- FIND -----\n"
            "x = 1\n"
            "----- REPLACE -----\n"
            "x = 2\n"
            "----- END -----\n"
            "===== END EDIT =====\n"
        )
        runner = CliRunner()
        result = runner.invoke(cli, ["patch", str(patch_file), "-y", "-b", str(tmp_path)])
        assert result.exit_code == 0
        assert (tmp_path / "f.py").read_text() == "x = 2\n"

    def test_missing_patch_file(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["patch", "/nonexistent/file.txt"])
        assert result.exit_code != 0


class TestDiffCommand:
    def test_basic(self, tmp_path: Path):
        diff_file = tmp_path / "changes.diff"
        diff_file.write_text(
            "diff --git a/f.py b/f.py\n"
            "--- a/f.py\n"
            "+++ b/f.py\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )
        output = tmp_path / "out.txt"
        runner = CliRunner()
        result = runner.invoke(cli, ["diff", "--file", str(diff_file), "-o", str(output)])
        assert result.exit_code == 0
        assert output.exists()
        assert "f.py" in output.read_text()

    def test_stdin(self, tmp_path: Path):
        diff_text = (
            "diff --git a/f.py b/f.py\n"
            "--- a/f.py\n+++ b/f.py\n"
            "@@ -1 +1 @@\n-old\n+new\n"
        )
        output = tmp_path / "out.txt"
        runner = CliRunner()
        result = runner.invoke(cli, ["diff", "--file", "-", "-o", str(output)], input=diff_text)
        assert result.exit_code == 0
        assert output.exists()

    def test_empty_diff(self, monkeypatch, tmp_path: Path):
        runner = CliRunner()
        monkeypatch.chdir(tmp_path)
        result = runner.invoke(cli, ["diff", "--file", "-"], input="")
        assert result.exit_code == 0


class TestReverseCommand:
    def test_basic(self, tmp_path: Path):
        from slrp._constants import SEPARATOR

        agg = tmp_path / "code.txt"
        agg.write_text(
            f"{SEPARATOR}\nFILE: restored.py\n{SEPARATOR}\nprint('restored')\n\n"
        )
        runner = CliRunner()
        result = runner.invoke(cli, ["reverse", str(agg), "-b", str(tmp_path)])
        assert result.exit_code == 0
        assert (tmp_path / "restored.py").exists()

    def test_dry_run(self, tmp_path: Path):
        from slrp._constants import SEPARATOR

        agg = tmp_path / "code.txt"
        agg.write_text(
            f"{SEPARATOR}\nFILE: f.py\n{SEPARATOR}\ncontent\n\n"
        )
        runner = CliRunner()
        result = runner.invoke(cli, ["reverse", str(agg), "-b", str(tmp_path), "--dry-run"])
        assert result.exit_code == 0
        assert not (tmp_path / "f.py").exists()

    def test_with_filters(self, tmp_path: Path):
        from slrp._constants import SEPARATOR

        agg = tmp_path / "code.txt"
        agg.write_text(
            f"{SEPARATOR}\nFILE: keep.py\n{SEPARATOR}\nkeep\n\n"
            f"{SEPARATOR}\nFILE: skip.js\n{SEPARATOR}\nskip\n\n"
        )
        runner = CliRunner()
        result = runner.invoke(cli, ["reverse", str(agg), "-b", str(tmp_path), "-i", "*.py"])
        assert result.exit_code == 0
        assert (tmp_path / "keep.py").exists()
        assert not (tmp_path / "skip.js").exists()

    def test_empty_aggregation(self, tmp_path: Path):
        agg = tmp_path / "code.txt"
        agg.write_text("nothing useful\n")
        runner = CliRunner()
        result = runner.invoke(cli, ["reverse", str(agg), "-b", str(tmp_path)])
        assert result.exit_code != 0


class TestInitCommand:
    def test_creates_config(self, monkeypatch, tmp_path: Path):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(cli, ["init"])
        assert result.exit_code == 0
        assert (tmp_path / "slrp.toml").exists()
        content = (tmp_path / "slrp.toml").read_text()
        assert "[aggregate]" in content
        assert "[patch]" in content

    def test_refuses_overwrite(self, monkeypatch, tmp_path: Path):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "slrp.toml").write_text("existing\n")
        runner = CliRunner()
        result = runner.invoke(cli, ["init"])
        assert result.exit_code != 0


class TestRollbackCommand:
    def test_list_empty(self, monkeypatch, tmp_path: Path):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(cli, ["rollback", "--list"])
        assert result.exit_code == 0
        assert "No backups" in result.output

    def test_no_backups_error(self, monkeypatch, tmp_path: Path):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(cli, ["rollback"])
        assert result.exit_code != 0

    def test_list_with_backups(self, monkeypatch, tmp_path: Path):
        monkeypatch.chdir(tmp_path)
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        (backup_dir / "20250101T000000.txt").write_text("backup\n")
        runner = CliRunner()
        result = runner.invoke(cli, ["rollback", "--list"])
        assert result.exit_code == 0
        assert "20250101T000000" in result.output

    def test_restore_latest(self, monkeypatch, tmp_path: Path):
        from slrp._constants import SEPARATOR

        monkeypatch.chdir(tmp_path)
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        backup_content = (
            f"Backup: 20250101T000000\nFiles: 1\n\n"
            f"{SEPARATOR}\nFILE: f.py\n{SEPARATOR}\noriginal\n\n"
        )
        (backup_dir / "20250101T000000.txt").write_text(backup_content)
        (tmp_path / "f.py").write_text("modified\n")
        runner = CliRunner()
        result = runner.invoke(cli, ["rollback"])
        assert result.exit_code == 0
        assert (tmp_path / "f.py").read_text() == "original\n"

    def test_restore_by_timestamp(self, monkeypatch, tmp_path: Path):
        from slrp._constants import SEPARATOR

        monkeypatch.chdir(tmp_path)
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        for ts in ("20250101T000000", "20250102T000000"):
            content = f"Backup: {ts}\nFiles: 1\n\n{SEPARATOR}\nFILE: f.py\n{SEPARATOR}\nfrom_{ts}\n\n"
            (backup_dir / f"{ts}.txt").write_text(content)
        runner = CliRunner()
        result = runner.invoke(cli, ["rollback", "20250101T000000"])
        assert result.exit_code == 0
        assert "from_20250101T000000" in (tmp_path / "f.py").read_text()

    def test_missing_timestamp(self, monkeypatch, tmp_path: Path):
        monkeypatch.chdir(tmp_path)
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        (backup_dir / "20250101T000000.txt").write_text("backup\n")
        runner = CliRunner()
        result = runner.invoke(cli, ["rollback", "99999999T999999"])
        assert result.exit_code != 0

    def test_dry_run(self, monkeypatch, tmp_path: Path):
        from slrp._constants import SEPARATOR

        monkeypatch.chdir(tmp_path)
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        backup_content = (
            f"Backup: 20250101T000000\nFiles: 1\n\n"
            f"{SEPARATOR}\nFILE: f.py\n{SEPARATOR}\noriginal\n\n"
        )
        (backup_dir / "20250101T000000.txt").write_text(backup_content)
        runner = CliRunner()
        result = runner.invoke(cli, ["rollback", "--dry-run"])
        assert result.exit_code == 0
        assert not (tmp_path / "f.py").exists()
