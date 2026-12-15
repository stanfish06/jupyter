# Usage

`jlab` takes the same arguments as `jupyter lab`:

```bash
jlab                                     # serve the current directory, no browser
jlab --port 9999 --ServerApp.open_browser=True
jlab path                                # print the directories jlab uses
```

## Editing and reviewing changes

- In Vim Normal mode, `h j k l` stay in the current cell. Press `Esc` to enter notebook command mode, then `j` or `k` to select another cell. Press `Enter` to edit it. From Insert mode the first `Esc` returns to Normal mode.
- Blue bars mark changed lines, green bars mark additions, and red triangles mark deletions relative to Git HEAD. Notebook comparisons use cell source and match by cell ID, falling back to position for old notebooks without IDs. Use the Git panel for deleted cells and full diffs. Single-click a changed file to open its diff.
- Right-click the file list and select **Show Hidden Files** to toggle dotfiles. The server allows access to hidden files under its root even when the list hides them. To disable that access, set `c.ContentsManager.allow_hidden = False` in `~/.config/jlab/jupyter_server_config.py` and restart.
- Markdown files open in the editor. Press `Alt+Shift+P` and run **Show Markdown Preview** to open a live preview beside the source. With the preview focused, use `j`/`k` or the arrow keys to scroll, `PageUp`/`PageDown` to move a page, and `gg`/`G` or `Home`/`End` to jump to the top or bottom. Use `h`/`l` for horizontal scrolling.
- While the browser tab is visible, jlab checks disk timestamps every two seconds and refreshes Git baselines every ten seconds. Clean text files, Markdown previews and idle notebooks reload automatically. Notebook reload replaces the notebook model from disk, keeps the kernel and restores the selected cell by ID. Save local changes before editing externally. Dirty, collaborative and busy documents skip automatic reload.
- Line comparisons skip editors over one million characters and stop after a 30 ms diff budget. The full Git diff remains available.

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

## Keymap

Firefox and Chromium both use the Ctrl/Cmd shortcuts below, so jlab hands them back to the browser and moves the JupyterLab command to Alt. Where one key does two things, the first applies with the cursor in a code cell or editor.

| Was | Now | Command |
| --- | --- | --- |
| `Ctrl+B` | `Alt+/` | Toggle left sidebar |
| `Ctrl+B` | `Alt+B` | Jump to definition or toggle bold in Markdown |
| `Ctrl+D` | `Alt+Shift+K` | Delete line in the text editor |
| `Ctrl+D` | `Alt+Shift+D` | Duplicate file in the file browser |
| `Ctrl+P` | File menu | Print |
| `Ctrl+Shift+P` | `Alt+P` | Quick Open files under the server root |
| `Ctrl+Shift+B` | `Alt+Shift+R` | Running sessions panel |
| `Ctrl+Shift+C` | `Alt+Shift+P` | Command palette |
| `Ctrl+Shift+D` | `Alt+Shift+D` | Select next occurrence; toggle simple mode |
| `Ctrl+Shift+E` | `Alt+Shift+E` | Debugger panel |
| `Ctrl+Shift+H` | `Alt+Shift+H` | Show keyboard shortcuts |
| `Ctrl+Shift+K` | `Alt+Shift+K` | Extend cell selection up in Vim Normal mode, delete line in text editors, show table of contents outside editors |
| `Ctrl+Shift+J` | `Alt+Shift+J` | Vim: extend selection down |
| `Ctrl+Shift+M` | `Alt+Shift+M` | Merge cell below; R pipe `%>%` |
| `Ctrl+Shift+S` | `Alt+Shift+S` | Save as |
| `Ctrl+Shift+X` | `Alt+Shift+X` | Extension manager |
| `Ctrl+Shift+Q` | `Alt+Shift+Q` | Close and shut down |
| `Ctrl + G`/`Shift + Tab` | `Ctrl + G`/`Shift + Tab` | lsp hover |

Unchanged: `Ctrl+S` (formats, then saves), `Ctrl+F`/`Ctrl+G` (search in the notebook), the vim keys `Ctrl+1/2/3` and `Ctrl+J/K`, and `Ctrl+W`, which the browser always keeps.

In Vim Normal mode, JupyterLab handles matching Alt shortcuts first. Plain `/` still opens Vim search.

The keymap lives in jlab's defaults (`overrides.d/jlab.json5`). Shortcuts you set in Settings > Keyboard Shortcuts override it.

## Settings and state

| Path | Contents |
| --- | --- |
| `~/.config/jlab/lab/user-settings/` | Lab settings, shared by all projects |
| `~/.config/jlab/jupyter_server_config.py` | Optional server config that overrides jlab's defaults |
| `~/.local/state/jlab/workspaces/<hash>/` | Open tabs and layout, one folder per project |
| `~/.local/state/jlab/kernels/<hash>/` | Generated project kernelspec |

The default theme is **Emacs Dark Default**. Choose another under **Settings → Theme**. On first launch, jlab copies the theme and fonts into `user-settings/`. If the existing file exactly matches the previous Night preset, jlab saves `themes.night-v1.bak` alongside it and upgrades it once. Customized settings stay unchanged. jlab does not read `~/.jupyter`.

## Limitations

- jupyter-ruff reads config through the Jupyter contents API. It can't see files above the served directory, so launch from the project root.
- Vim `:w` uses jupyter-ruff's built-in format-on-save, which formats after the save starts. The file on disk is one save behind. Use `Ctrl/Cmd+S`, or save twice.
- The extension manager is read-only. To add an extension, add it to jlab's `pyproject.toml` and reinstall.
