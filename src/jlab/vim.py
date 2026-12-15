"""Scope the jupyterlab-vim 4.1.4 notebook bindings to this server."""

import hashlib
import json
import re
import shutil
import sysconfig
from pathlib import Path


def prepare_vim(data: Path) -> None:
    extension = Path("labextensions/@axlair/jupyterlab_vim")
    source = Path(sysconfig.get_path("data")) / "share/jupyter" / extension
    target = data / extension
    shutil.copytree(source, target)
    manifest = target / "package.json"
    package = json.loads(manifest.read_text())
    loader = target / package["jupyterlab"]["_build"]["load"]
    chunk = next(loader.parent.glob("892.*.js"))

    # The extension registers these after extraKeybindings. Remove just the overrides
    # so CodeMirror handles counts, operators and columns with its native Vim motions.
    script = chunk.read_text()
    for key in ("j", "k"):
        pattern = (
            rf'\w+\.Vim\.mapCommand\("{key}","motion","moveByLinesOrCell",'
            r'\{forward:![01],linewise:!0\},\{context:"normal"\}\),'
        )
        script, count = re.subn(pattern, "", script)
        if count != 1:
            raise RuntimeError(f"Unexpected jupyterlab-vim binding for {key}")

    # Both webpack URLs are content-addressed. Keep stock and jlab caches separate.
    digest = hashlib.sha256(script.encode()).hexdigest()[:20]
    chunk.with_name(f"892.{digest}.js").write_text(script)
    bootstrap = loader.read_text().replace(chunk.name.split(".")[1], digest)
    entry = loader.with_name(f"remoteEntry.{digest}.js")
    entry.write_text(bootstrap)
    package["jupyterlab"]["_build"]["load"] = entry.relative_to(target).as_posix()
    manifest.write_text(json.dumps(package))
