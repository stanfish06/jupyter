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


def check_shortcuts(mode):
    for keys, panel in (("Alt+Shift+p", "command-palette"), ("Alt+p", "jupyterlab-quickopen")):
        wait(f'nb.content.mode==="{mode}"')
        if mode == "edit":
            wait('document.activeElement.matches(".cm-vimMode .cm-content")')
        browser("press", keys)
        wait(f'document.activeElement.matches("#{panel} input")', 5)
        if panel == "jupyterlab-quickopen":
            browser("keyboard", "type", "sample")
            wait('document.getElementById("jupyterlab-quickopen").innerText.includes("sample.py")')
        browser("screenshot", str(ROOT / f"{panel}-{mode}.png"))
        browser("press", "Escape")
        expected = ".cm-vimMode .cm-content" if mode == "edit" else ".jp-Cell"
        wait(f'document.activeElement.matches("{expected}")', 5)


def check_normal_shortcuts(editor):
    notebook = editor == "notebook"
    focus = "nb.content.activeCell.editor" if notebook else "file.content.editor"
    evaluate(f"{focus}.focus()")
    normal = 'document.activeElement.matches(".cm-vimMode .cm-content")'
    wait(normal)
    browser("press", "/")
    wait('document.activeElement.matches(".cm-editor input")', 5)
    browser("press", "Escape")
    wait(normal)
    for collapsed in ("true", "false"):
        browser("press", "Alt+/")
        wait(f"jupyterapp.shell.leftCollapsed === {collapsed}", 5)
        time.sleep(0.3)
        browser("screenshot", str(ROOT / f"{editor}-collapsed-{collapsed}.png"))
    evaluate(f"{focus}.focus()")
    wait(normal)

    # Exercise real key resolution without deleting lines or shutting down the kernel.
    shortcuts = {
        "Alt+b": "lsp:jump-to-definition",
        "Alt+Shift+r": "running:show-panel",
        "Alt+Shift+d": "codemirror:select-next-occurrence",
        "Alt+Shift+e": "debugger:show-panel",
        "Alt+Shift+h": "apputils:display-shortcuts",
        "Alt+Shift+s": "docmanager:save-as",
        "Alt+Shift+x": "extensionmanager:show-panel",
        "Alt+Shift+q": "filemenu:close-and-cleanup",
        "Alt+Shift+f": "jupyter-ruff:format-cell" if notebook else "jupyter-ruff:format-editor",
        "Alt+Shift+k": "notebook:extend-marked-cells-above"
        if notebook
        else "codemirror:delete-line",
        "Control+g": "tooltip:launch-notebook" if notebook else "tooltip:launch-file",
    }
    if notebook:
        shortcuts["Alt+Shift+j"] = "notebook:extend-marked-cells-below"
        shortcuts["Alt+Shift+a"] = "jupyter-ruff:format-all-cells"
        shortcuts["Alt+Enter"] = "notebook:run-cell-and-insert-below"
    evaluate("""window.calls=[];
        window.originalExecute=jupyterapp.commands.execute;
        jupyterapp.commands.execute=function(id,args){
            calls.push([id,this.isEnabled(id,args)]);
            return Promise.resolve();
        };void 0""")
    try:
        for keys, command in shortcuts.items():
            browser("press", keys)
            actual = json.loads(evaluate("calls.splice(0)"))
            assert actual == [[command, True]], (editor, keys, actual)
    finally:
        evaluate("jupyterapp.commands.execute=originalExecute;void 0")
    print(f"{editor} sidebar, Vim search and {len(shortcuts)} shortcut routes passed", flush=True)


def check_undo(name, already_dirty=False):
    evaluate("""window.docModel=jupyterapp.shell.currentWidget.context.model;
      window.savedText=docModel.toString();
      window.hasDot=()=>!!document.querySelector(".lm-TabBar-tab.lm-mod-current.jp-mod-dirty");
      void 0""")
    wait("document.activeElement.matches('.cm-vimMode .cm-content')")
    for key in ("A", "9", "Escape"):
        browser("press", key)
    wait("docModel.toString()!==savedText && docModel.dirty && hasDot()")
    browser("screenshot", str(ROOT / f"{name}-edited.png"))
    for key in ("u", "Control+r", "u"):
        browser("press", key)
        if key == "Control+r":
            wait("docModel.toString()!==savedText && docModel.dirty && hasDot()", 5)
        else:
            wait("docModel.toString()===savedText", 5)
            if already_dirty:
                wait("docModel.dirty && hasDot()", 5)
            else:
                wait("!docModel.dirty && !hasDot()", 5)
    browser("screenshot", str(ROOT / f"{name}-undo.png"))
    print(f"{name} undo and redo passed", flush=True)


def check_block_cursor():
    wait(
        """(() => {
      const block = document.querySelector(".cm-focused .cm-fat-cursor");
      if (!block) return false;
      const { width, height } = block.getBoundingClientRect();
      const style = getComputedStyle(block);
      const line = parseFloat(style.lineHeight);
      const row = document.querySelector(".cm-focused .cm-line");
      const expected = parseFloat(getComputedStyle(row).fontSize) * 1.05;
      return Math.abs(row.getBoundingClientRect().height - expected) < 1
        && width > 0 && Math.abs(height / width - 1.5) < 0.05
        && Math.abs(2 * parseFloat(style.marginTop) + height - line) < 1;
    })()""",
        5,
    )


def check_git_contrast():
    # Measure the labels separately. Git can override the row color on child spans.
    ratios = json.loads(
        evaluate(r"""(() => {
      const panel = document.querySelector("#jp-git-sessions");
      const luminance = color => color.match(/[\d.]+/g).slice(0,3).reduce((sum, value, i) => {
        const c = Number(value) / 255;
        const linear = c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
        return sum + [0.2126, 0.7152, 0.0722][i] * linear;
      }, 0);
      const results = {};
      for (const [name, selector] of Object.entries({
        file: '[data-test-selected="true"]',
        branch: '[role=listitem]:has([data-icon="git:branch"])',
        count: '.jp-AccordionPanel-toolbar > span'
      })) {
        results[name] = [];
        for (const row of panel.querySelectorAll(selector)) {
          const bg = getComputedStyle(row).backgroundColor;
          if (bg === "rgba(0, 0, 0, 0)") continue;
          const nodes = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
          while (nodes.nextNode()) {
            const text = nodes.currentNode;
            if (!text.textContent.trim()) continue;
            const fg = getComputedStyle(text.parentElement).color;
            const ratio = (luminance(fg) + 0.05) / (luminance(bg) + 0.05);
            results[name].push(Math.max(ratio, 1/ratio));
          }
        }
      }
      return results;
    })()""")
    )
    for label, values in ratios.items():
        assert values and min(values) >= 4.5, (label, values)
        print(f"Git {label} contrast {min(values):.2f}:1", flush=True)


def check_theme():
    evaluate('void openFile("theme.py")')
    wait('jupyterapp.shell.currentWidget.context.path==="theme.py"')
    wait('document.querySelector(".jp-FileEditor .dark-function")')
    evaluate("jupyterapp.shell.currentWidget.content.editor.focus()")
    wait('document.querySelector(".cm-focused .cm-fat-cursor")')
    evaluate("""window.syntaxColor = text => getComputedStyle(
      [...jupyterapp.shell.currentWidget.node.querySelectorAll(".cm-line span")]
        .find(el => el.textContent===text)).color;void 0""")
    for token, color in {
        "def": "rgb(255, 242, 68)",
        "greet": "rgb(160, 217, 255)",
        '"hello"': "rgb(102, 235, 102)",
        "# Greeting": "rgb(152, 152, 152)",
        "True": "rgb(216, 124, 136)",
    }.items():
        assert json.loads(evaluate(f"syntaxColor({json.dumps(token)})")) == color, token
    wait("""getComputedStyle(document.querySelector(".cm-focused .cm-fat-cursor"))
        .backgroundColor==="rgb(239, 239, 0)" """)
    check_block_cursor()
    browser("screenshot", str(ROOT / "theme.png"))
    for name in ("JupyterLab Night", "Emacs Dark Default"):
        evaluate(f'void jupyterapp.commands.execute("apputils:change-theme",{{theme:"{name}"}})')
        wait(f'document.body.dataset.jpThemeName==="{name}"')
    print("Emacs theme, Vim cursor and theme switching passed", flush=True)


def check_hidden_files():
    listing = 'document.querySelector(".jp-FileBrowser .jp-DirListing-content")'
    wait(f'{listing}?.innerText.includes("notes.md")')
    hidden = f'{listing}.innerText.includes(".hidden.txt")'
    wait(f"!{hidden}")
    for show in (True, False):
        x, y = json.loads(
            evaluate(f"""(() => {{
          const rect = {listing}.getBoundingClientRect();
          return [rect.x + rect.width/2, rect.bottom - 20];
        }})()""")
        )
        browser("mouse", "move", str(x), str(y))
        browser("mouse", "down", "right")
        browser("mouse", "up", "right")
        wait('document.querySelector(".lm-Menu")?.innerText.includes("Show Hidden Files")', 5)
        if not show:
            browser("screenshot", str(ROOT / "hidden-files.png"))
        evaluate("""Array.from(document.querySelectorAll(".lm-Menu-item"))
          .find(el=>el.innerText.includes("Show Hidden Files"))
          .setAttribute("data-test-toggle","")""")
        browser("click", "[data-test-toggle]")
        wait(hidden if show else f"!{hidden}", 5)


def test_browser(url):
    browser("open", url.replace("/lab?", "/lab/tree/demo.ipynb?"))
    wait('window.jupyterapp && document.querySelector(".jp-Notebook .jlab-changed")', 40)
    evaluate("""window.nb=jupyterapp.shell.currentWidget;
      window.openFile=path=>jupyterapp.commands.execute("docmanager:open",{path});
      window.slow=[];
      new PerformanceObserver(list=>slow.push(...list.getEntries().map(e=>e.duration)))
        .observe({type:"longtask"});void 0""")
    wait("nb.context.sessionContext.session?.kernel?.status==='idle'")
    wait('document.body.dataset.jpThemeName==="Emacs Dark Default"')
    check_shortcuts("command")
    browser("press", "Enter")
    check_shortcuts("edit")
    check_normal_shortcuts("notebook")
    print("Quick Open and palette passed in command and Vim Normal modes", flush=True)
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
    browser("press", "Enter")
    browser("press", "0")
    browser("press", "l")
    wait('document.querySelector(".cm-focused .cm-fat-cursor")?.textContent === " "', 5)
    check_block_cursor()
    browser("screenshot", str(ROOT / "cursor-space.png"))
    check_undo("notebook")
    browser("press", "Escape")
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
    evaluate("nb.content.activeCell.editor.focus()")
    check_undo("other-cell-dirty", already_dirty=True)
    write_notebook("x = 43")
    time.sleep(2.5)
    assert evaluate("nb.content.widgets[1].model.sharedModel.getSource()") == '"unsaved = 99"'
    wait('nb.content.widgets[1].node.querySelector(".jlab-git .cm-gutterElement")')
    print("Notebook, Vim, busy, dirty and idle reload passed", flush=True)
    evaluate('void openFile("notes.md")')
    wait(
        'jupyterapp.shell.currentWidget.context?.path==="notes.md" && '
        'jupyterapp.shell.currentWidget.content.node.matches(".jp-FileEditor")'
    )
    wait('document.activeElement.matches(".cm-vimMode .cm-content")')
    browser("press", "Alt+Shift+p")
    wait('document.activeElement.matches("#command-palette input")')
    browser("keyboard", "type", "markdown preview")
    wait(
        'document.querySelector("#command-palette .lm-mod-active")'
        '?.innerText.includes("Show Markdown Preview")'
    )
    browser("press", "Enter")
    wait('document.querySelector(".jp-MarkdownViewer h1")')
    evaluate(
        'window.pageBody=document.querySelector(".jp-MarkdownViewer .jp-RenderedMarkdown");void 0'
    )
    wait("pageBody.scrollHeight > pageBody.clientHeight")
    browser("screenshot", str(ROOT / "markdown-split.png"))
    for down, up in (("j", "k"), ("ArrowDown", "ArrowUp"), ("PageDown", "PageUp")):
        browser("press", down)
        wait("pageBody.scrollTop > 0", 4)
        browser("press", up)
        wait("pageBody.scrollTop === 0", 4)
    browser("press", "Shift+g")
    wait("pageBody.scrollTop + pageBody.clientHeight >= pageBody.scrollHeight - 1", 4)
    browser("press", "g")
    browser("press", "g")
    wait("pageBody.scrollTop === 0", 4)
    browser("press", "End")
    wait("pageBody.scrollTop + pageBody.clientHeight >= pageBody.scrollHeight - 1", 4)
    browser("press", "Home")
    wait("pageBody.scrollTop === 0", 4)
    print("Markdown editor, preview and navigation passed", flush=True)
    (FILES / "notes.md").write_text("# Updated Markdown")
    wait('document.querySelector(".jp-MarkdownViewer h1").textContent.includes("Updated")')
    browser("screenshot", str(ROOT / "preview.png"))
    check_hidden_files()
    browser("press", "Alt+p")
    wait('document.activeElement.matches("#jupyterlab-quickopen input")')
    browser("keyboard", "type", "sample")
    wait(
        'document.querySelector("#jupyterlab-quickopen .lm-mod-active")'
        '?.innerText.includes("sample.py")'
    )
    browser("press", "Enter")
    wait('document.querySelector(".jp-FileEditor .jlab-changed")')
    evaluate("window.file=jupyterapp.shell.currentWidget;void 0")
    sample = FILES / "src/sample.py"
    sample.write_text("a = 11\nb = 21\nc = 30\nx = 42\nd = 40\n")
    wait('file.context.model.toString().includes("x = 42")')
    for kind in ("added", "deleted", "changed"):
        wait(f'document.querySelector(".jp-FileEditor .jlab-{kind}")')
    browser("screenshot", str(ROOT / "gutter.png"))
    evaluate("file.content.editor.focus()")
    check_normal_shortcuts("file")
    check_undo("file")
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
    check_git_contrast()
    evaluate("""document.querySelector('#jp-git-sessions [data-test-selected="true"]')
        .scrollIntoView({block:"center"})""")
    time.sleep(1)
    browser("screenshot", str(ROOT / "diff.png"))
    check_theme()
    print("Longest observed browser task (ms)", evaluate("Math.max(0,...slow)"))
    assert float(evaluate("Math.max(0,...slow)")) < 500


def main():
    print("Review files", ROOT, flush=True)
    (FILES / "src").mkdir(parents=True)
    write_notebook("x = 1")
    (FILES / ".hidden.txt").write_text("Hidden file")
    (FILES / "notes.md").write_text("# Preview\n\n" + "Scroll this **paragraph**.\n\n" * 100)
    (FILES / "theme.py").write_text(
        "def greet(name, enabled=True):\n    # Greeting\n    if enabled:\n"
        '        print("hello", name, 42)\n    return name.upper()\n'
    )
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
