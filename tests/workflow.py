"""Exercise the installed jlab package with a private server, Git repo and browser."""

import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import mkdtemp

ROOT = Path(mkdtemp(prefix="jlab-check-", dir=Path.home()))
FILES = ROOT / "files"
SESSION = ROOT.name


def browser(*args):
    return subprocess.check_output(
        ["agent-browser", "--session", SESSION, *args], text=True
    ).strip()


def evaluate(js):
    return browser("eval", js)


def wait(js, timeout=18):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if evaluate(f"Boolean({js})") == "true":
            return
        time.sleep(0.35)
    raise AssertionError(f"Timed out waiting for {js}")


def write_notebook(first):
    cells = [
        dict(
            cell_type="code", id=name, source=source, metadata={}, outputs=[], execution_count=None
        )
        for name, source in zip("abc", [first, "y = 2\nz = 3", "w = 4"], strict=True)
    ]
    kernel = dict(name="python3", language="python", display_name="Python 3")
    data = dict(nbformat=4, nbformat_minor=5, metadata={"kernelspec": kernel}, cells=cells)
    (FILES / "demo.ipynb").write_text(json.dumps(data))


def test_browser(url):
    browser("open", url.replace("/lab?", "/lab/tree/demo.ipynb?"))
    wait('window.jupyterapp && document.querySelector(".jp-Notebook .jlab-changed")', 40)
    evaluate("""window.nb=jupyterapp.shell.currentWidget;
      window.openFile=path=>jupyterapp.commands.execute("docmanager:open",{path});
      window.slow=[];
      new PerformanceObserver(list=>slow.push(...list.getEntries().map(e=>e.duration)))
        .observe({type:"longtask"});void 0""")
    wait("nb.context.sessionContext.session?.kernel?.status==='idle'")
    for key in ("Escape", "j", "Enter", "j", "j", "j", "k", "k", "k"):
        browser("press", key)
        if key in ("j", "k") and evaluate("nb.content.activeCellIndex") != "1":
            raise AssertionError("Vim crossed cell boundary")
    assert evaluate("nb.content.mode") == '"edit"'
    browser("press", "Escape")
    browser("press", "j")
    wait('nb.content.mode==="command" && nb.content.activeCellIndex===2')
    browser("screenshot", str(ROOT / "notebook.png"))
    evaluate("void nb.context.save()")
    wait("!nb.context.model.dirty")
    time.sleep(0.6)
    evaluate("""window.kernel=nb.context.sessionContext.session.kernel;
        void kernel.requestExecute({code:"import time; time.sleep(5)",silent:true})""")
    wait('kernel.status==="busy"')
    write_notebook("x = 42")
    time.sleep(2.5)
    assert evaluate("nb.content.widgets[0].model.sharedModel.getSource()") == '"x = 2"'
    wait('kernel.status==="idle"')
    wait('nb.content.widgets[0].model.sharedModel.getSource()==="x = 42"')
    assert evaluate("nb.content.activeCellIndex") == "2"
    assert evaluate("nb.context.sessionContext.session.kernel===kernel") == "true"
    evaluate('nb.content.widgets[1].model.sharedModel.setSource("unsaved = 99")')
    wait("nb.context.model.dirty")
    write_notebook("x = 43")
    time.sleep(2.5)
    assert evaluate("nb.content.widgets[1].model.sharedModel.getSource()") == '"unsaved = 99"'
    wait('nb.content.widgets[1].node.querySelector(".jlab-git .cm-gutterElement")')
    print("Notebook, Vim, busy, dirty and idle reload passed", flush=True)
    evaluate('void openFile("notes.md")')
    wait('document.querySelector(".jp-MarkdownViewer h1")')
    (FILES / "notes.md").write_text("# Updated Markdown")
    wait('document.querySelector(".jp-MarkdownViewer h1").textContent.includes("Updated")')
    browser("screenshot", str(ROOT / "preview.png"))
    evaluate('void openFile("src/sample.py")')
    wait('document.querySelector(".jp-FileEditor .jlab-changed")')
    evaluate("window.file=jupyterapp.shell.currentWidget;void 0")
    sample = FILES / "src/sample.py"
    sample.write_text("a = 11\nb = 21\nc = 30\nx = 42\nd = 40\n")
    wait('file.context.model.toString().includes("x = 42")')
    for kind in ("added", "deleted", "changed"):
        wait(f'document.querySelector(".jp-FileEditor .jlab-{kind}")')
    browser("screenshot", str(ROOT / "gutter.png"))
    # Hold a real disk response until after a keystroke.
    evaluate("""const drive=jupyterapp.serviceManager.contents;
        const get=drive.get.bind(drive);
        drive.get=async (path,opts)=>{
          const result=await get(path,opts);
          if(path==="src/sample.py"&&opts?.content===true){
            await new Promise(resolve=>window.releaseRead=resolve);
            drive.get=get;
          }
          return result;
        };void 0""")
    sample.write_text("external = 1\n")
    wait("window.releaseRead")
    evaluate("file.content.editor.focus()")
    browser("press", "A")
    browser("press", "9")
    browser("press", "Escape")
    wait("file.context.model.dirty")
    evaluate("window.localText=file.context.model.toString();releaseRead()")
    time.sleep(3)
    assert (
        evaluate("file.context.model.toString()===localText && file.context.model.dirty") == "true"
    )
    assert sample.read_text() == "external = 1\n"
    print("Markdown, text, gutter, dirty and in-flight protection passed", flush=True)
    evaluate('jupyterapp.shell.activateById("jp-git-sessions")')
    wait('document.getElementById("jp-git-sessions").innerText.includes("demo.ipynb")')
    evaluate("""[...document.querySelectorAll("#jp-git-sessions *")]
       .find(el=>el.innerText?.trim()==="demo.ipynb").click()""")
    time.sleep(1)
    print(evaluate("jupyterapp.shell.currentWidget.node.className"))
    wait('document.querySelector(".jp-git-diff-root")')
    time.sleep(1)
    browser("screenshot", str(ROOT / "diff.png"))
    print("Longest observed browser task (ms)", evaluate("Math.max(0,...slow)"))
    assert float(evaluate("Math.max(0,...slow)")) < 500


def main():
    print("Review files", ROOT, flush=True)
    (FILES / "src").mkdir(parents=True)
    write_notebook("x = 1")
    (FILES / "notes.md").write_text("# Preview")
    sample = FILES / "src/sample.py"
    sample.write_text("a = 10\nb = 21\nold = 15\nc = 30\nd = 40\n")
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "Create browser test fixture"]):
        subprocess.run(["git", *args], cwd=FILES, check=True)
    sample.write_text("a = 11\nb = 21\nold = 15\nc = 30\nd = 40\n")
    write_notebook("x = 2")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    log = ROOT / "server.log"
    with log.open("w") as output:
        server = subprocess.Popen(
            [
                str(Path(sys.executable).with_name("jlab")),
                f"--port={port}",
                "--ServerApp.port_retries=0",
                "--LabApp.expose_app_in_browser=True",
            ],
            cwd=FILES,
            stdout=output,
            stderr=subprocess.STDOUT,
            env={**os.environ, "XDG_STATE_HOME": str(ROOT), "XDG_CONFIG_HOME": str(ROOT)},
        )
    try:
        for _ in range(100):
            match = re.search(rf"http://localhost:{port}/lab\?token=\w+", log.read_text())
            if match:
                test_browser(match[0])
                break
            if server.poll() is not None:
                raise RuntimeError(log)
            time.sleep(0.2)
        else:
            raise TimeoutError(log)
    finally:
        server.terminate()
        server.wait(timeout=15)
        browser("close")


if __name__ == "__main__":
    main()
