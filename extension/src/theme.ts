import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import type { JupyterFrontEndPlugin } from "@jupyterlab/application";
import { IThemeManager } from "@jupyterlab/apputils";
import { EditorExtensionRegistry, IEditorExtensionRegistry } from "@jupyterlab/codemirror";
import { tags as t } from "@lezer/highlight";

// Lab shares several syntax colors. Add classes for the distinct Emacs faces.
// The associated styles are unloaded when another theme is selected.
const faces = HighlightStyle.define([
  { tag: t.variableName, class: "dark-variable" },
  {
    tag: [
      t.function(t.variableName),
      t.function(t.definition(t.variableName)),
      t.standard(t.variableName),
    ],
    class: "dark-function",
  },
  { tag: [t.className, t.typeName], class: "dark-type" },
  { tag: [t.bool, t.null, t.constant(t.variableName)], class: "dark-constant" },
  { tag: t.number, class: "dark-number" },
  { tag: [t.keyword, t.operator], class: "dark-normal" },
]);

export const theme: JupyterFrontEndPlugin<void> = {
  id: "jlab-changes:dark-default",
  autoStart: true,
  requires: [IThemeManager, IEditorExtensionRegistry],
  activate(_, manager: IThemeManager, editors: IEditorExtensionRegistry) {
    editors.addExtension({
      name: "dark-default-faces",
      factory: () => EditorExtensionRegistry.createImmutableExtension(syntaxHighlighting(faces)),
    });
    manager.register({
      name: "Emacs Dark Default",
      isLight: false,
      themeScrollbars: true,
      load: async () => {
        await manager.loadCSS("@jupyterlab/theme-dark-extension/index.css");
        await manager.loadCSS("jlab-changes/index.css");
      },
      unload: () => Promise.resolve(),
    });
  },
};
