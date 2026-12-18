"""Wheel and sdist must ship langs/ and problems/."""

from __future__ import annotations

import zipfile
from pathlib import Path

from honepad.catalog import resolve_repo_root


def test_resolve_repo_root_prefers_env(tmp_path: Path) -> None:
    assert resolve_repo_root(Path("/unused/src/honepad/catalog.py"), str(tmp_path)) == tmp_path


def test_resolve_repo_root_checkout_when_langs_exist(tmp_path: Path) -> None:
    checkout = tmp_path / "honepad"
    module = checkout / "src" / "honepad" / "catalog.py"
    module.parent.mkdir(parents=True)
    (checkout / "langs").mkdir()
    (checkout / "langs" / "catalog.json").write_text("{}\n", encoding="utf-8")
    assert resolve_repo_root(module, None) == checkout


def test_resolve_repo_root_bundled_data(tmp_path: Path) -> None:
    pkg = tmp_path / "site-packages" / "honepad"
    module = pkg / "catalog.py"
    data = pkg / "_data" / "langs"
    data.mkdir(parents=True)
    (data / "catalog.json").write_text("{}\n", encoding="utf-8")
    assert resolve_repo_root(module, None) == pkg / "_data"


def test_sdist_rebuild_keeps_bundled_data(tmp_path: Path) -> None:
    import subprocess
    import sys
    import tarfile

    root = Path(__file__).resolve().parents[1]
    dest = tmp_path / "dist"
    dest.mkdir()
    subprocess.run(
        [sys.executable, "-m", "build", "--sdist", "--wheel", "--outdir", str(dest)],
        check=True,
        cwd=root,
    )
    wheels = list(dest.glob("honepad-*.whl"))
    sdists = list(dest.glob("honepad-*.tar.gz"))
    assert len(wheels) == 1
    assert len(sdists) == 1
    with zipfile.ZipFile(wheels[0]) as archive:
        names = archive.namelist()
    assert any(name.endswith("honepad/_data/langs/catalog.json") for name in names)
    with tarfile.open(sdists[0], "r:gz") as archive:
        members = archive.getnames()
    assert any(name.endswith("honepad/_data/langs/catalog.json") for name in members)


def test_wheel_includes_langs_and_problems(tmp_path: Path) -> None:
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    dest = tmp_path / "dist"
    dest.mkdir()
    subprocess.run(
        [sys.executable, "-m", "pip", "wheel", str(root), "-w", str(dest), "--no-deps"],
        check=True,
        cwd=root,
    )
    wheels = list(dest.glob("honepad-*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as archive:
        names = archive.namelist()
    assert "honepad/py.typed" in names
    for tree in ("langs", "problems"):
        prefix = f"honepad/_data/{tree}/"
        packaged = {
            name[len(prefix) :]
            for name in names
            if name.startswith(prefix) and not name.endswith("/")
        }
        checkout = {
            path.relative_to(root / tree).as_posix()
            for path in (root / tree).rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
        }
        # Earlier tests compile Python solutions under langs/.
        # Those bytecode files are not package data.
        assert packaged == checkout, sorted(packaged.symmetric_difference(checkout))


def test_wheel_built_from_sdist_uses_bundled_trees(tmp_path: Path) -> None:
    import subprocess
    import sys
    import tarfile

    root = Path(__file__).resolve().parents[1]
    dist = tmp_path / "dist"
    dist.mkdir()
    subprocess.run(
        [sys.executable, "-m", "build", "--sdist", "--outdir", str(dist)],
        check=True,
        cwd=root,
    )
    sdists = list(dist.glob("honepad-*.tar.gz"))
    assert len(sdists) == 1
    extracted = tmp_path / "extracted"
    extracted.mkdir()
    with tarfile.open(sdists[0], "r:gz") as archive:
        archive.extractall(extracted, filter="data")
    projects = [path for path in extracted.iterdir() if path.is_dir()]
    assert len(projects) == 1
    project = projects[0]
    data = project / "src" / "honepad" / "_data"
    assert (data / "langs" / "catalog.json").is_file()
    hidden = (
        data / "problems" / "workers" / "hidden" / "level1.json",
        data / "problems" / "bank_system" / "hidden" / "level4.json",
    )
    for path in hidden:
        assert path.is_file()
    assert not (project / "langs").exists()
    assert not (project / "problems").exists()
    wheel_dir = tmp_path / "wheel"
    wheel_dir.mkdir()
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--outdir", str(wheel_dir)],
        check=True,
        cwd=project,
    )
    wheels = list(wheel_dir.glob("honepad-*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as archive:
        names = archive.namelist()
    assert any(name.endswith("honepad/_data/langs/catalog.json") for name in names)
    for suffix in (
        "honepad/_data/problems/workers/hidden/level1.json",
        "honepad/_data/problems/bank_system/hidden/level4.json",
    ):
        assert any(name.endswith(suffix) for name in names)


def test_editable_install_reads_checkout_not_bundled_data(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    if sys.platform == "win32":
        py = venv / "Scripts" / "python.exe"
    else:
        py = venv / "bin" / "python"
    subprocess.run([str(py), "-m", "pip", "install", "hatchling>=1.26"], check=True)
    subprocess.run(
        [str(py), "-m", "pip", "install", "--no-deps", "--no-build-isolation", "-e", str(root)],
        check=True,
    )
    probe = tmp_path / "probe_editable.py"
    probe.write_text(
        "\n".join(
            (
                "import sysconfig",
                "from pathlib import Path",
                "import honepad.catalog as catalog",
                f"root = Path({str(root)!r})",
                "got = Path(catalog.__file__).resolve()",
                "want = (root / 'src' / 'honepad' / 'catalog.py').resolve()",
                "assert got == want, (got, want)",
                "resolved = catalog.repo_root().resolve()",
                "assert resolved == root.resolve(), resolved",
                "assert resolved.name != '_data'",
                "pure = Path(sysconfig.get_path('purelib'))",
                "bundled = pure / 'honepad' / '_data' / 'langs' / 'catalog.json'",
                "assert not bundled.exists(), bundled",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env.pop("HONEPAD_ROOT", None)
    env["PYTHONPATH"] = ""
    subprocess.run([str(py), str(probe)], check=True, env=env)


def test_installed_wheel_reads_bundled_data(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    trace = root / "problems" / "workers" / "cases" / "level1.json"
    assert trace.is_file()
    dist = tmp_path / "dist"
    dist.mkdir()
    subprocess.run(
        [sys.executable, "-m", "pip", "wheel", str(root), "-w", str(dist), "--no-deps"],
        check=True,
        cwd=root,
    )
    wheels = list(dist.glob("honepad-*.whl"))
    assert len(wheels) == 1
    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    if sys.platform == "win32":
        py = venv / "Scripts" / "python.exe"
        honepad = venv / "Scripts" / "honepad.exe"
    else:
        py = venv / "bin" / "python"
        honepad = venv / "bin" / "honepad"
    outside = tmp_path / "outside"
    outside.mkdir()
    subprocess.run(
        [str(py), "-m", "pip", "install", "--no-deps", str(wheels[0])],
        check=True,
        cwd=outside,
    )
    assert honepad.is_file(), honepad
    env = os.environ.copy()
    env.pop("HONEPAD_ROOT", None)
    env["PYTHONPATH"] = ""
    env["PYTHONIOENCODING"] = "utf-8"
    langs = subprocess.run(
        [str(honepad), "langs"],
        check=True,
        cwd=outside,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert "languages runner=" in langs.stdout
    probe = outside / "probe_wheel.py"
    probe.write_text(
        "\n".join(
            (
                "from pathlib import Path",
                "import honepad.catalog as catalog",
                f"checkout = Path({str(root)!r})",
                "resolved = catalog.repo_root().resolve()",
                "mod = Path(catalog.__file__).resolve()",
                "assert checkout.resolve() not in mod.parents, mod",
                "assert resolved != checkout.resolve(), resolved",
                "assert checkout.resolve() not in resolved.parents, resolved",
                "assert resolved.name == '_data', resolved",
                "catalog_path = resolved / 'langs' / 'catalog.json'",
                "got_catalog = catalog_path.read_text(encoding='utf-8')",
                "want_catalog = (checkout / 'langs' / 'catalog.json').read_text(encoding='utf-8')",
                "assert got_catalog == want_catalog, catalog_path",
                "trace = resolved / 'problems' / 'workers' / 'cases' / 'level1.json'",
                "want = checkout / 'problems' / 'workers' / 'cases' / 'level1.json'",
                "got = trace.read_text(encoding='utf-8')",
                "assert got == want.read_text(encoding='utf-8'), trace",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    subprocess.run([str(py), str(probe)], check=True, cwd=outside, env=env)


def test_hook_prefers_checkout_marker_over_bundled_copy(tmp_path: Path) -> None:
    from hatch_build import CustomBuildHook

    root = tmp_path / "proj"
    for name in ("langs", "problems"):
        (root / name).mkdir(parents=True)
        (root / "src" / "honepad" / "_data" / name).mkdir(parents=True)
    marker = root / "langs" / "only-checkout.txt"
    marker.write_text("from-checkout\n", encoding="utf-8")
    (root / "src" / "honepad" / "_data" / "langs" / "only-bundled.txt").write_text(
        "from-bundle\n",
        encoding="utf-8",
    )
    hook = CustomBuildHook(str(root), {}, None, None, str(root), "wheel")
    build_data: dict[str, object] = {"force_include": {}}
    hook.initialize("standard", build_data)
    included = build_data["force_include"]
    assert isinstance(included, dict)
    assert included[str(root / "langs")] == "honepad/_data/langs"
    assert included[str(root / "problems")] == "honepad/_data/problems"
    assert (root / "langs" / "only-checkout.txt").read_text(encoding="utf-8") == "from-checkout\n"
    bundled_langs = root / "src" / "honepad" / "_data" / "langs"
    assert not (bundled_langs / "only-checkout.txt").exists()
    assert str(bundled_langs) not in included


def test_hook_raises_when_no_data_tree(tmp_path: Path) -> None:
    import pytest

    from hatch_build import CustomBuildHook

    hook = CustomBuildHook(str(tmp_path), {}, None, None, str(tmp_path), "wheel")
    with pytest.raises(FileNotFoundError):
        hook.initialize("standard", {"force_include": {}})
