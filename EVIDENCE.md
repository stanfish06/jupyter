# Emacs Dark Default in JupyterLab

The source is the installed [dark-theme revision 4ede968](https://github.com/stanfish06/dark-theme/tree/4ede96875e5b29117a94602982dac9d5226e4f27/emacs) under `~/.emacs.d/elpa/dark-theme/emacs/`. The separate checkout at `~/Git/dark-theme` has a newer revision. The installed revision matches the package selected by `~/.emacs.d/init.el` lines 170–206.

| Emacs source | JupyterLab implementation and adaptation |
| --- | --- |
| `dark-default-theme.el`, `dark-colors.el` | `extension/src/theme.ts` registers **Emacs Dark Default**. It loads JupyterLab Dark for widget and layout defaults, then `extension/src/theme.css` for the palette. The canvas uses `bg` (#101015) and `fg` (#EBEBEB). |
| `dark-faces-ui.el` | Current tab uses `faded-green` on the tab background with dark text. The modeline maps to the status bar. The region maps to editor selections, search faces to search matches, and `cursor-bg` to both caret and Vim block. Sidebar surfaces use the gray ramp. |
| `init.el` lines 185–206 | Keep the preset's 20px BerkeleyMono Nerd Font. Line numbers and the status bar prefer Maple Mono NF and fall back to the configured editor font. |
| `dark-faces-syntax.el` | CodeMirror variables and Lezer tags in `theme.ts` map keywords to yellow, functions and builtins to nord, strings to green, comments to italic gray14, types to purple, constants to coral-red and numbers to bold foreground. Token distinctions depend on the language parser. For example, docstrings classified as strings use green. |
| `dark-faces-org.el` | Rendered Markdown uses the heading gray ramp, bright-blue links and gray8 code backgrounds. |
| `dark-faces-diff.el` | Git gutter marks use neutral-green, neutral-blue and neutral-red. The separate nbdime viewer keeps its own diff styling. |

The port leaves Emacs settings unchanged. The JupyterLab theme manager unloads both stylesheets when switching themes. Mail faces have no notebook equivalent.

## Vim block proportions

`~/.local/share/chezmoi/alacritty/alacritty.toml` lines 18–19 select BerkeleyMono Regular with a vertical cell offset of −3. The reference screenshot shows a block about 28 pixels wide and 41 high. In `extension/src/theme.css`, the focused Vim block is at least one character wide and 1.5 character widths tall, capped at the line height. Centering the glyph preserves CodeMirror line spacing and the Insert mode caret.
