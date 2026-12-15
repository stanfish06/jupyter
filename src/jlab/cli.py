"""`jlab`: run JupyterLab from jlab's own environment in the current directory.

The server, extensions and language server live in the tool environment. Notebook
kernels run in the project found from the current directory, started through
`uv run --with ipykernel` so the project does not need ipykernel as a dependency.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from jlab.vim import prepare_vim

# Kernel name stored in notebook metadata; constant so notebooks reopen in any jlab project
PROJECT_KERNEL = "jlab-project"
APP = "jlab"
PACKAGED_CONFIG_DIR = Path(__file__).parent / "config"
# Theme font overrides only apply from user settings.
SEED_SETTINGS_DIR = Path(__file__).parent / "user-settings"


@dataclass(frozen=True)
class Project:
    root: Path
    # Interpreter of a plain virtualenv; None for a pyproject-based (uv) project
    venv_python: Path | None

    @property
    def venv(self) -> Path:
        return self.venv_python.parent.parent if self.venv_python else self.root / ".venv"


def _xdg(var: str, fallback: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / fallback) / APP


def _venv_python(venv: Path) -> Path | None:
    if not (venv / "pyvenv.cfg").is_file():
        return None
    bindir = "Scripts" if os.name == "nt" else "bin"
    exe = "python.exe" if os.name == "nt" else "python"
    python = venv / bindir / exe
    return python if python.exists() else None


def find_project(start: Path) -> Project | None:
    """Nearest pyproject.toml wins; otherwise the nearest .venv, then $VIRTUAL_ENV."""
    for d in (start, *start.parents):
        if (d / "pyproject.toml").is_file():
            return Project(d, None)
        if python := _venv_python(d / ".venv"):
            return Project(d, python)
    if (venv := os.environ.get("VIRTUAL_ENV")) and (python := _venv_python(Path(venv))):
        return Project(start, python)
    return None


def kernel_argv(uv: str, project: Project) -> list[str]:
    target = (
        ["--no-project", "--python", str(project.venv_python)]
        if project.venv_python
        else ["--project", str(project.root)]
    )
    return [
        uv, "run", *target, "--with", "ipykernel",
        "python", "-m", "ipykernel_launcher", "-f", "{connection_file}",
    ]  # fmt: skip


def write_kernelspec(data_dir: Path, argv: list[str], project: Project) -> None:
    spec_dir = data_dir / "kernels" / PROJECT_KERNEL
    spec_dir.mkdir(parents=True, exist_ok=True)
    spec = {
        "argv": argv,
        "display_name": f"Python ({project.root.name})",
        "language": "python",
        "metadata": {"debugger": True},
    }
    (spec_dir / "kernel.json").write_text(json.dumps(spec, indent=2) + "\n")


def seed_user_settings(settings_dir: Path) -> None:
    for seed in SEED_SETTINGS_DIR.rglob("*.jupyterlab-settings"):
        target = settings_dir / seed.relative_to(SEED_SETTINGS_DIR)
        if target.exists() and seed.name == "themes.jupyterlab-settings":
            # Upgrade only the unchanged Night preset. A later choice of Night must stick.
            backup = target.with_suffix(".night-v1.bak")
            previous = seed.read_text().replace('"Emacs Dark Default"', '"JupyterLab Night"')
            if not backup.exists() and target.read_text() == previous:
                shutil.copyfile(target, backup)
                shutil.copyfile(seed, target)
        elif not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(seed, target)


def _prepend(var: str, *items: str | Path) -> None:
    parts = [str(i) for i in items]
    if current := os.environ.get(var):
        parts.append(current)
    os.environ[var] = os.pathsep.join(parts)


def configure_env(cwd: Path) -> Project | None:
    """Set the Jupyter env vars before jupyter_core reads them; return the detected project."""
    project = find_project(cwd)
    project_key = hashlib.sha256(str(project.root if project else cwd).encode()).hexdigest()[:16]
    config_home = _xdg("XDG_CONFIG_HOME", ".config")
    state_home = _xdg("XDG_STATE_HOME", ".local/state")

    # User config in ~/.config/jlab outranks the packaged config; ~/.jupyter is not read
    os.environ["JUPYTER_CONFIG_DIR"] = str(config_home)
    _prepend("JUPYTER_CONFIG_PATH", PACKAGED_CONFIG_DIR)
    settings_dir = config_home / "lab" / "user-settings"
    os.environ["JUPYTERLAB_SETTINGS_DIR"] = str(settings_dir)
    seed_user_settings(settings_dir)
    # Workspaces (open tabs, layout) keyed per project so one project's tabs don't open in another
    os.environ["JUPYTERLAB_WORKSPACES_DIR"] = str(state_home / "workspaces" / project_key)
    # Serve the prebuilt app shipped in the tool env, never a stale custom build
    os.environ.pop("JUPYTERLAB_DIR", None)

    if project is None:
        os.environ.pop("JLAB_DEFAULT_KERNEL", None)
        return None

    uv = shutil.which("uv")
    if uv is None:
        sys.exit("jlab: uv not found on PATH; it is needed to start project kernels")
    data_dir = state_home / "kernels" / project_key
    write_kernelspec(data_dir, kernel_argv(uv, project), project)
    _prepend("JUPYTER_PATH", data_dir)
    os.environ["JLAB_DEFAULT_KERNEL"] = PROJECT_KERNEL
    # Terminals and basedpyright resolve `python` to the project's venv, like `uv run`
    os.environ["VIRTUAL_ENV"] = str(project.venv)
    bindir = "Scripts" if os.name == "nt" else "bin"
    _prepend("PATH", project.venv / bindir)
    return project


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    project = configure_env(Path.cwd().resolve())
    where = f"{project.root} ({project.venv})" if project else "none, using jlab's own kernel"
    print(f"jlab: project {where}", file=sys.stderr)

    # Import after configure_env: jupyter_core reads the env vars at import/startup
    from jupyterlab.labapp import LabApp

    with TemporaryDirectory(prefix="jlab-") as data:
        prepare_vim(Path(data))
        _prepend("JUPYTER_PATH", data)
        LabApp.launch_instance(argv=args)


if __name__ == "__main__":
    main()
