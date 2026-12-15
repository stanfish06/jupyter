import { theme } from "./theme";
import type { JupyterFrontEnd, JupyterFrontEndPlugin } from "@jupyterlab/application";
import type { CodeMirrorEditor } from "@jupyterlab/codemirror";
import type { DocumentRegistry } from "@jupyterlab/docregistry";
import type { Notebook } from "@jupyterlab/notebook";
import { ServerConnection, type Contents } from "@jupyterlab/services";
import { track } from "./gutter";

type Context = DocumentRegistry.IContext<DocumentRegistry.IModel>;
type Panel = {
  context: Context;
  content: { editor?: CodeMirrorEditor; widgets?: Notebook["widgets"]; activeCellIndex?: number };
};
type Source = { id?: string; source: string | string[] };
type Baseline = { text?: string; cells?: Map<string, string> };
const POLL_MS = 2000;
const HEAD_TTL_MS = 10000;
const cache = new WeakMap<Context, { path: string; until: number; base: Baseline }>();

async function head(app: JupyterFrontEnd, path: string, notebook: boolean): Promise<Baseline> {
  const parts = path.split("/");
  // Git resolves HEAD:./name relative to the endpoint's working directory.
  const filename = "./" + parts.pop();
  const settings = app.serviceManager.serverSettings;
  const url = settings.baseUrl + ["git", ...parts.map(encodeURIComponent), "content"].join("/");
  const response = await ServerConnection.makeRequest(
    url,
    { method: "POST", body: JSON.stringify({ filename, reference: { git: "HEAD" } }) },
    settings,
  );
  if (!response.ok) return {};
  const { content } = await response.json();
  if (typeof content !== "string") return {};
  if (!notebook) return { text: content };
  const cells = new Map<string, string>();
  const sources: Source[] = content ? JSON.parse(content).cells : [];
  sources.forEach(({ id, source }, i) =>
    cells.set(id ?? "#" + i, Array.isArray(source) ? source.join("") : source),
  );
  return { cells };
}

// Notebook cells can have independent undo managers on the same Yjs document.
type HistoryTransaction = { origin?: { undoing?: boolean; redoing?: boolean } | null };
type HistoryDocument = {
  on(event: "afterTransaction", callback: (transaction: HistoryTransaction) => void): void;
  off(event: "afterTransaction", callback: (transaction: HistoryTransaction) => void): void;
};

function trackSavedState(ctx: Context) {
  const model = ctx.model;
  const shared = model.sharedModel as typeof model.sharedModel & {
    ydoc?: HistoryDocument;
    undoManager?: { stopCapturing(): void };
  };
  const doc = shared.ydoc;
  if (!doc || model.collaborative) return;

  // Include outputs, metadata and other cells. Git HEAD can differ from the saved file.
  function snapshot() {
    const source = shared.getSource();
    return typeof source === "string" ? source : JSON.stringify(source);
  }
  let saved: string | undefined;
  let saving = false;
  function remember() {
    if (ctx.isDisposed || model.dirty || saving) return;
    saved = snapshot();
    // Keep the first keystroke after an external reload in a separate undo group.
    shared.undoManager?.stopCapturing();
  }
  void ctx.ready.then(remember);
  ctx.fileChanged.connect(remember);
  model.stateChanged.connect((_, change) => {
    if (change.name === "dirty" && change.newValue === false && !saving) remember();
  });
  ctx.saveState.connect((_, state) => {
    saving = state === "started";
    // A concurrent edit can leave the model ahead of the completed save.
    if (state === "completed") {
      saved = undefined;
      remember();
    }
  });

  function checkHistory({ origin }: HistoryTransaction) {
    if (!origin?.undoing && !origin?.redoing) return;
    // Wait until Lab has applied the transaction and marked the document dirty.
    queueMicrotask(() => {
      if (ctx.isDisposed || saving || saved === undefined || !model.dirty) return;
      if (snapshot() === saved) model.dirty = false;
    });
  }
  doc.on("afterTransaction", checkHistory);
  ctx.disposed.connect(() => doc.off("afterTransaction", checkHistory));
}

function idle(ctx: Context) {
  const kernel = ctx.sessionContext.session?.kernel;
  return !ctx.model.dirty && !ctx.model.collaborative && (!kernel || kernel.status === "idle");
}

async function refresh(app: JupyterFrontEnd, panel: Panel) {
  const { context: ctx, content } = panel;
  const path = ctx.path;
  const previous = ctx.contentsModel;
  if (!ctx.isReady || !previous || ctx.isDisposed || path.includes(":")) return;
  const notebook = previous.type === "notebook";
  if (!notebook && previous.format !== "text") return;
  let entry = cache.get(ctx);
  if (!entry || entry.path !== path || entry.until < Date.now()) {
    const base = await head(app, path, notebook).catch(() => ({}));
    entry = { path, base, until: Date.now() + HEAD_TTL_MS };
    cache.set(ctx, entry);
  }
  if (ctx.isDisposed || ctx.path !== path) return;
  const { base } = entry;
  if (notebook) {
    content.widgets?.forEach((cell, i) => {
      const editor = cell.editor as CodeMirrorEditor | null;
      if (editor?.editor)
        track(
          editor.editor,
          base.cells ? (base.cells.get(cell.model.id) ?? base.cells.get("#" + i) ?? "") : undefined,
        );
    });
  } else if (content.editor?.editor) track(content.editor.editor, base.text);
  if (!idle(ctx)) return;
  const drive = app.serviceManager.contents;
  const info = await drive.get(path, { content: false });
  if (info.last_modified === previous.last_modified) return;
  const file = await drive.get(path, {
    content: true,
    hash: true,
    type: previous.type,
    format: notebook ? "json" : "text",
  });
  // A save, keystroke or kernel execution during either request cancels the reload.
  if (
    ctx.isDisposed ||
    ctx.path !== path ||
    ctx.contentsModel?.last_modified !== previous.last_modified ||
    ctx.contentsModel?.hash !== previous.hash ||
    !idle(ctx) ||
    file.last_modified !== info.last_modified
  )
    return;
  // Context.revert fetches again without checking dirty state. Commit the fetched
  // metadata synchronously so the next save checks against the new disk revision.
  const context = ctx as Context & { _updateContentsModel?: (file: Contents.IModel) => void };
  if (!context._updateContentsModel) return;
  if (file.hash && file.hash === previous.hash) {
    // Touches and writes of identical bytes should leave editor state alone.
    context._updateContentsModel(file);
    return;
  }
  if (notebook) {
    if (!Array.isArray(file.content?.cells)) return;
    const index = content.activeCellIndex;
    const id = index === undefined ? undefined : content.widgets?.[index]?.model.id;
    ctx.model.fromJSON(file.content);
    const restored = content.widgets?.findIndex((cell) => cell.model.id === id);
    if (restored !== undefined && restored >= 0) content.activeCellIndex = restored;
  } else {
    if (typeof file.content !== "string") return;
    ctx.model.fromString(file.content.replace(/\r\n?/g, "\n"));
  }
  ctx.model.dirty = false;
  context._updateContentsModel(file);
}

function bindPreviewKeys(node: HTMLElement) {
  let lastG = -Infinity;
  node.addEventListener("focusout", () => {
    lastG = -Infinity;
  });
  node.addEventListener("keydown", (event) => {
    const { target, key } = event;
    const previousG = lastG;
    lastG = -Infinity;
    if (
      !(target instanceof HTMLElement) ||
      event.defaultPrevented ||
      event.isComposing ||
      event.metaKey ||
      event.altKey ||
      event.ctrlKey ||
      (event.shiftKey && key !== "G")
    )
      return;

    // Lab focuses the viewer, while its renderer owns the scrollbars.
    const viewer = target.closest(".jp-MarkdownViewer");
    const page = viewer?.querySelector<HTMLElement>(".jp-RenderedMarkdown");
    if (!page || (target !== viewer && target !== page)) return;
    const line = parseFloat(getComputedStyle(page).lineHeight) || 24;
    const step = Math.max(line, page.clientHeight - line);
    switch (key) {
      case "j":
      case "ArrowDown":
        page.scrollTop += line;
        break;
      case "k":
      case "ArrowUp":
        page.scrollTop -= line;
        break;
      case "h":
      case "ArrowLeft":
        page.scrollLeft -= line;
        break;
      case "l":
      case "ArrowRight":
        page.scrollLeft += line;
        break;
      case "PageDown":
        page.scrollTop += step;
        break;
      case "PageUp":
        page.scrollTop -= step;
        break;
      case "g":
        if (event.timeStamp - previousG < 800) page.scrollTop = 0;
        else lastG = event.timeStamp;
        break;
      case "Home":
        page.scrollTop = 0;
        break;
      case "G":
      case "End":
        page.scrollTop = page.scrollHeight;
        break;
      default:
        return;
    }
    event.preventDefault();
    event.stopPropagation();
  });
}

const plugin: JupyterFrontEndPlugin<void> = {
  id: "jlab-changes:plugin",
  autoStart: true,
  activate(app) {
    app.contextMenu.addItem({
      command: "filebrowser:toggle-hidden-files",
      selector: ".jp-DirListing",
      rank: 10,
    });
    const tracked = new WeakSet<Context>();
    for (const factory of ["Notebook", "Editor", "Markdown Preview"]) {
      app.docRegistry.addWidgetExtension(factory, {
        createNew(widget, ctx) {
          if (factory === "Markdown Preview") bindPreviewKeys(widget.node);
          if (tracked.has(ctx)) return;
          tracked.add(ctx);
          trackSavedState(ctx);
        },
      });
    }

    let origin: WeakRef<HTMLElement> | undefined;
    window.addEventListener(
      "keydown",
      (event) => {
        const target = event.target;
        if (!(target instanceof HTMLElement) || event.isComposing || event.defaultPrevented) return;

        if (target.closest("#command-palette, #jupyterlab-quickopen")) {
          const previous = origin?.deref();
          if (event.key === "Enter" || event.key === "Escape") origin = undefined;
          if (event.key === "Escape" && previous) {
            // Lab may focus the cell container while the popup is closing.
            target.addEventListener(
              "focusout",
              () =>
                requestAnimationFrame(() => {
                  if (
                    previous.isConnected &&
                    (document.activeElement === document.body ||
                      document.activeElement === previous.closest(".jp-Cell"))
                  ) {
                    previous.focus({ preventScroll: true });
                  }
                }),
              { once: true },
            );
          }
          return;
        }
        if (!event.altKey || event.ctrlKey || event.metaKey || event.getModifierState("AltGraph"))
          return;
        if (event.key === "Alt" || event.key === "Shift") return;
        origin =
          event.code === "KeyP" && target.matches(".jp-Cell, .cm-content")
            ? new WeakRef(target)
            : undefined;
        // Let Lab resolve Alt shortcuts before Vim consumes the key. Unmatched keys
        // continue to CodeMirror, including plain Vim motions and search.
        if (target.closest(".cm-vimMode .cm-content")) app.commands.processKeydownEvent(event);
      },
      true,
    );

    const pending = new WeakSet<Context>();
    function scan() {
      if (document.hidden) return;
      // A preview and an editor may share one context. Prefer the editor for gutter updates.
      const panels = new Map<Context, Panel>();
      for (const widget of app.shell.widgets("main")) {
        const panel = widget as unknown as Panel;
        const ctx = panel.context;
        if (!ctx || !panel.content || pending.has(ctx)) continue;
        if (!panels.has(ctx) || panel.content.editor) panels.set(ctx, panel);
      }
      for (const [ctx, panel] of panels) {
        pending.add(ctx);
        void refresh(app, panel)
          .catch((error) => console.warn("jlab-changes", ctx.path, error))
          .finally(() => pending.delete(ctx));
      }
    }
    window.setInterval(scan, POLL_MS);
    document.addEventListener("visibilitychange", scan);
  },
};
export default [plugin, theme];
