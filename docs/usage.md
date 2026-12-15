# Usage

`jlab` takes the same arguments as `jupyter lab`:

```bash
jlab                                     # serve the current directory, no browser
jlab --port 9999 --ServerApp.open_browser=True
jlab path                                # print the directories jlab uses
```

## Kernel

jlab looks for these starting in the current directory and moving up through its parents. The first match sets the default kernel, named `Python (<dir name>)`:

| Found | Kernel command |
| --- | --- |
| `pyproject.toml` | `uv run --project <root> --with ipykernel python -m ipykernel_launcher` |
| `.venv/` | `uv run --no-project --python .venv/bin/python --with ipykernel ...` |
| `$VIRTUAL_ENV` | same as `.venv/` |
| none | jlab's own "Python 3 (ipykernel)" |

`--with ipykernel` installs ipykernel into a temporary layer that uv caches. The project's dependency list is not modified. Like any `uv run`, starting the kernel syncs the project's `.venv`.

The server also sets `VIRTUAL_ENV` and puts the project's `.venv/bin` first on `PATH`, so terminals and basedpyright see the project's packages.

Notebooks store the kernel name `jlab-project`, so a notebook opens with the right kernel in whichever project you launch jlab from.

## Editor

- **Formatting.** jupyter-ruff runs ruff in the browser. It reads `ruff.toml`, `.ruff.toml` or `[tool.ruff]` in `pyproject.toml`. `Ctrl/Cmd+S` formats and sorts imports, then saves. `Alt+Shift+F` formats the current cell.
- **Type checking.** basedpyright runs through jupyterlab-lsp in `standard` mode. A `[tool.basedpyright]` section in the project overrides it.

## Settings and state

| Path | Contents |
| --- | --- |
| `~/.config/jlab/lab/user-settings/` | Lab settings, shared by all projects |
| `~/.config/jlab/jupyter_server_config.py` | Optional server config that overrides jlab's defaults |
| `~/.local/state/jlab/workspaces/<hash>/` | Open tabs and layout, one folder per project |
| `~/.local/state/jlab/kernels/<hash>/` | Generated project kernelspec |

The theme and `Ctrl/Cmd+S` shortcut are copied into `user-settings/` on first run and never overwritten. Delete a file there to get the current default back. jlab does not read `~/.jupyter`.

## Limitations

- jupyter-ruff reads config through the Jupyter contents API. It can't see files above the served directory, so launch from the project root.
- Vim `:w` uses jupyter-ruff's built-in format-on-save, which formats after the save starts. The file on disk is one save behind. Use `Ctrl/Cmd+S`, or save twice.
- The extension manager is read-only. To add an extension, add it to jlab's `pyproject.toml` and reinstall.
