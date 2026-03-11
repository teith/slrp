from __future__ import annotations

from slrp._filtering import FileFilter


class TestFileFilter:
    def test_no_patterns(self):
        f = FileFilter(use_default_ignores=False)
        assert f.match("anything.py") is True
        assert f.match("src/deep/file.rs") is True

    def test_include_only(self):
        f = FileFilter(include={"*.py"}, use_default_ignores=False)
        assert f.match("main.py") is True
        assert f.match("src/utils.py") is True
        assert f.match("README.md") is False
        assert f.match("style.css") is False

    def test_exclude_only(self):
        f = FileFilter(exclude={"*.log", "tmp/*"}, use_default_ignores=False)
        assert f.match("main.py") is True
        assert f.match("error.log") is False
        assert f.match("tmp/cache.dat") is False

    def test_include_and_exclude(self):
        f = FileFilter(include={"*.py"}, exclude={"tests/*"}, use_default_ignores=False)
        assert f.match("src/main.py") is True
        assert f.match("tests/test_main.py") is False
        assert f.match("README.md") is False

    def test_default_ignores(self):
        f = FileFilter(use_default_ignores=True)
        assert f.match("src/main.py") is True
        assert f.match("__pycache__/module.pyc") is False
        assert f.match("node_modules/pkg/index.js") is False
        assert f.match(".git/config") is False
        assert f.match("image.png") is False
        assert f.match("build/output.js") is False

    def test_default_ignores_disabled(self):
        f = FileFilter(use_default_ignores=False)
        assert f.match("__pycache__/module.pyc") is True
        assert f.match("node_modules/pkg/index.js") is True

    def test_globstar(self):
        f = FileFilter(include={"src/**/*.py"}, use_default_ignores=False)
        assert f.match("src/main.py") is True
        assert f.match("src/deep/nested/file.py") is True
        assert f.match("lib/main.py") is False

    def test_backslash_normalization(self):
        f = FileFilter(exclude={"tests/*"}, use_default_ignores=False)
        assert f.match("tests\\test_main.py") is False

    def test_exclude_overrides_include(self):
        f = FileFilter(include={"*.py"}, exclude={"secret.py"}, use_default_ignores=False)
        assert f.match("main.py") is True
        assert f.match("secret.py") is False

    def test_multiple_include_patterns(self):
        f = FileFilter(include={"*.py", "*.js", "*.ts"}, use_default_ignores=False)
        assert f.match("app.py") is True
        assert f.match("app.js") is True
        assert f.match("app.ts") is True
        assert f.match("app.go") is False
