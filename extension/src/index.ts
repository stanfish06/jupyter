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

const plugin: JupyterFrontEndPlugin<void> = {
  id: "jlab-changes:plugin",
  autoStart: true,
  activate(app) {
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
export default plugin;
