import { StateEffect, StateField, RangeSet } from "@codemirror/state";
import { EditorView, gutter, GutterMarker } from "@codemirror/view";
import { diffArrays } from "diff";

type Kind = "added" | "changed" | "deleted";
class Mark extends GutterMarker {
  constructor(readonly kind: Kind) {
    super();
  }
  toDOM() {
    const el = document.createElement("div");
    el.className = "jlab-" + this.kind;
    el.title = "Git HEAD: " + this.kind;
    return el;
  }
}
const marks = {
  added: new Mark("added"),
  changed: new Mark("changed"),
  deleted: new Mark("deleted"),
};

export function changes(base: string, current: string) {
  const result = new Map<number, Kind>();
  if (base === current) return result;
  const lines = (s: string) => (s ? s.replace(/\r\n/g, "\n").split("\n") : []);
  const now = lines(current);
  const parts = diffArrays(lines(base), now, { timeout: 30 });
  if (!parts) return result;
  let line = 0;
  for (let i = 0; i < parts.length; i++) {
    const part = parts[i];
    if (part.removed) {
      const next = parts[i + 1];
      const added = next?.added ? next.count : 0;
      for (let j = 0; j < added; j++) result.set(line++, j < part.count ? "changed" : "added");
      if (added) i++;
      if (part.count > added) result.set(Math.min(line, Math.max(0, now.length - 1)), "deleted");
    } else {
      if (part.added) for (let j = 0; j < part.count; j++) result.set(line + j, "added");
      line += part.count;
    }
  }
  return result;
}

const update = StateEffect.define<RangeSet<GutterMarker>>();
const field = StateField.define<RangeSet<GutterMarker>>({
  create: () => RangeSet.empty,
  update(value, tr) {
    for (const effect of tr.effects) if (effect.is(update)) return effect.value;
    return value.map(tr.changes);
  },
});

const baselines = new WeakMap<EditorView, string>();
function render(view: EditorView) {
  const base = baselines.get(view);
  const { doc } = view.state;
  const ranges =
    base === undefined || doc.length > 1_000_000
      ? []
      : Array.from(changes(base, doc.toString()), ([i, kind]) =>
          marks[kind].range(doc.line(i + 1).from),
        );
  view.dispatch({ effects: update.of(RangeSet.of(ranges, true)) });
}
export function track(view: EditorView, base: string | undefined) {
  if (baselines.get(view) === base && (base === undefined || view.state.field(field, false)))
    return;
  if (base === undefined) baselines.delete(view);
  else baselines.set(view, base);
  if (!view.state.field(field, false)) {
    let timer: number;
    view.dispatch({
      effects: StateEffect.appendConfig.of([
        field,
        gutter({ class: "jlab-git", markers: (v) => v.state.field(field) }),
        EditorView.baseTheme({
          ".jlab-git": { width: "5px" },
          ".jlab-git .cm-gutterElement > div": { height: "100%", width: "3px" },
          ".jlab-added": { background: "#36b96b" },
          ".jlab-changed": { background: "#469cff" },
          ".jlab-git .cm-gutterElement > .jlab-deleted": {
            height: "0",
            width: "0",
            borderLeft: "6px solid #ed5555",
            borderTop: "4px solid transparent",
            borderBottom: "4px solid transparent",
          },
        }),
        EditorView.updateListener.of((u) => {
          if (!u.docChanged) return;
          clearTimeout(timer);
          timer = window.setTimeout(() => {
            if (view.state.field(field, false)) render(view);
          }, 120);
        }),
      ]),
    });
  }
  render(view);
}
