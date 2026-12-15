# Working on jlab

Requires [mise](https://mise.jdx.dev/) and uv.

```bash
mise run sync      # uv sync
mise run start     # run jlab from this checkout
mise run install   # install this checkout as the global jlab tool
mise run lint      # ruff format, ruff check, ty
lefthook install   # pre-commit: ruff format, ruff check, ty
```

Changes to settings files only take effect after `mise run install`. uv copies data files into the tool environment when it installs.

## Layout

| Path | Role |
| --- | --- |
| `src/jlab/cli.py` | Finds the project, writes the kernelspec, sets Jupyter env vars, starts `LabApp` |
| `src/jlab/config/jupyter_server_config.py` | Server defaults: no browser, read-only extension manager, basedpyright path, default kernel |
| `share/jupyter/lab/settings/overrides.d/jlab.json` | Setting defaults (ruff, LSP priority, notifications). Installed to `<tool env>/share/jupyter/lab/settings/` |
| `src/jlab/user-settings/` | First-run copies for settings JupyterLab only reads from user settings: theme font overrides and shortcuts |

To add an extension, add the package to `dependencies` in `pyproject.toml`, then run `uv lock` and `mise run install`.
