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
| `share/jupyter/lab/settings/overrides.d/jlab.json5` | Setting defaults: ruff, LSP priority, notifications, keymap. Installed to `<tool env>/share/jupyter/lab/settings/` |
| `src/jlab/user-settings/` | Initial theme and one-time Night preset migration; JupyterLab applies font overrides only from user settings |

To add an extension, add the package to `dependencies` in `pyproject.toml`, then run `uv lock` and `mise run install`.

## Local extension

Edit `extension/src/`, then run `mise run extension` with pnpm available. This builds the JupyterLab extension and refreshes the checkout's installed data files. Include the generated `share/jupyter/labextensions/jlab-changes/` files so uv tool installs can run without Node.

Run `pnpm --dir extension run check` and `mise run e2e`. The latter needs agent-browser, Chromium, and a configured Git identity. It creates a private repository under `~/jlab-check-*`, starts a local server, saves screenshots and logs there, and stops the server after testing.

When upgrading JupyterLab, recheck the document context's private `_updateContentsModel` method used to update save-conflict metadata after a guarded reload. The Vim override in `src/jlab/vim.py` targets the pinned 4.1.4 webpack bundle and runs only on a private copy.
