"""Server defaults for jlab; ~/.config/jlab/jupyter_server_config.py overrides these."""

import os
import sysconfig
from pathlib import Path

from jupyter_lsp.specs.basedpyright import BasedPyrightLanguageServer

c = get_config()  # noqa: F821  # ty: ignore[unresolved-reference]

c.ServerApp.open_browser = False
# Lab hides its Show Hidden Files command unless the server allows dotfiles.
c.ContentsManager.allow_hidden = True
# Extensions come from jlab's pyproject.toml; installs through the UI would land in the tool env
c.LabApp.extension_manager = "readonly"

# Use basedpyright by absolute path; `uv tool` envs keep their scripts off PATH
_langserver = Path(sysconfig.get_path("scripts")) / BasedPyrightLanguageServer.cmd
if _langserver.exists():
    _spec = BasedPyrightLanguageServer()(None)["basedpyright"]  # ty: ignore[invalid-argument-type]
    c.LanguageServerManager.language_servers = {
        "basedpyright": {**_spec, "argv": [str(_langserver), *BasedPyrightLanguageServer.args]}
    }

if _kernel := os.environ.get("JLAB_DEFAULT_KERNEL"):
    c.MultiKernelManager.default_kernel_name = _kernel
