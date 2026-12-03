// Copyright 2026 Andreas Schneider
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

// Design studio panel of the Lovelace card: theme, layout grid,
// layout templates and YAML export.

import type { DisplayStyle, LayoutGrid } from "./types/ha.js";
import {
  DEFAULT_GRID,
  type LayoutTemplate,
  templatesFor,
} from "./studio-math.js";

/** Callbacks the card provides to the panel. */
export interface StudioCallbacks {
  /** Persist a style update; resolves with the stored style. */
  saveStyle(update: Partial<DisplayStyle>): Promise<DisplayStyle>;
  /** Grid edited (not yet saved); update overlay and snapping. */
  previewGrid(grid: LayoutGrid): void;
  /** Theme edited (not yet saved); re-render the preview with it. */
  previewTheme(theme: Partial<DisplayStyle>): void;
  /**
   * Drop the widgets' own card and title styles so the theme applies
   * to all of them; resolves with the number of widgets changed.
   */
  useThemeForAll(): number;
  /** Arrange the widgets with a template. */
  applyTemplate(template: LayoutTemplate): void;
  /** Return the current layout as YAML. */
  exportYaml(): string;
  /**
   * Replace widgets and/or style from YAML; resolves with the stored
   * style, rejects with the reason.
   */
  importYaml(text: string): Promise<DisplayStyle>;
}

/** Select options of one theme field: [value, label]. */
type Options = [string, string][];

const PRESET: [string, string] = ["preset", "From preset"];

const THEME_FIELDS: [keyof DisplayStyle, string, Options][] = [
  ["font_family", "Font", [
    "Roboto", "Nunito", "Space Grotesk", "Silkscreen", "TRMNL",
  ].map((f): [string, string] => [f, f])],
  ["theme_preset", "Theme", [
    ["classic", "Classic"], ["minimal", "Minimal"], ["cards", "Cards"],
    ["contrast", "Contrast"], ["soft", "Soft"],
  ]],
  ["theme_card_style", "Card style", [
    PRESET, ["none", "None"], ["border", "Border"], ["filled", "Filled"],
    ["shadow", "Shadow"], ["left_bar", "Left bar"],
  ]],
  ["theme_radius", "Corner radius", [
    PRESET, ...["0", "4", "8", "14", "20", "28"].map(
      (v): [string, string] => [v, `${v} px`],
    ),
  ]],
  ["theme_border", "Border width", [
    PRESET, ...["0", "1", "2", "3", "4"].map(
      (v): [string, string] => [v, `${v} px`],
    ),
  ]],
  ["theme_title_style", "Title style", [
    PRESET, ["plain", "Plain"], ["underline", "Underline"], ["bar", "Bar"],
  ]],
  ["theme_contrast", "Contrast", [
    PRESET, ["standard", "Standard"], ["high", "High"],
  ]],
];

const GRID_FIELDS: [keyof Omit<LayoutGrid, "enabled">, string, number, number][] = [
  ["columns", "Columns", 1, 24],
  ["rows", "Rows", 1, 24],
  ["gap", "Gap (px)", 0, 64],
  ["margin", "Margin (px)", 0, 128],
];

/** Styles for the panel; appended to the card's shadow DOM styles. */
export const STUDIO_CSS = `
  .studio { padding: 8px 12px 12px; border-top: 1px solid var(--divider-color, #e0e0e0);
    font-size: 13px; color: var(--primary-text-color, #212121); }
  .studio h4 { margin: 10px 0 6px; font-size: 13px; font-weight: 600; }
  .studio .grid2 { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 6px 10px; }
  .studio label { display: flex; flex-direction: column; gap: 2px; font-size: 12px;
    color: var(--secondary-text-color, #666); }
  .studio select, .studio input[type=number], .studio textarea {
    font: inherit; font-size: 13px; padding: 4px 6px; border-radius: 4px;
    border: 1px solid var(--divider-color, #ccc);
    background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); }
  .studio .row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 8px; }
  .studio .check { flex-direction: row; align-items: center; gap: 6px; color: inherit; }
  .studio button { font: inherit; font-size: 12px; padding: 4px 10px; border-radius: 4px; cursor: pointer;
    border: 1px solid var(--divider-color, #ccc); background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121); }
  .studio button.primary { background: var(--primary-color, #03a9f4); color: #fff;
    border-color: var(--primary-color, #03a9f4); }
  .studio .status { font-size: 12px; color: var(--secondary-text-color, #666); }
  .studio .status.error { color: var(--error-color, #b00020); }
  .studio textarea { width: 100%; box-sizing: border-box; min-height: 160px;
    font-family: ui-monospace, Consolas, monospace; font-size: 12px; margin-top: 6px; }
  .studio .hint { font-size: 12px; color: var(--secondary-text-color, #666); margin: 4px 0 0; }
`;

/**
 * Escape text for use inside HTML attributes and content.
 *
 * @param s - Raw text.
 * @returns HTML-safe text.
 */
function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

/**
 * Readable message from a failed API call.
 *
 * @param err - Rejection value (Error, HA API error or string).
 * @returns Message text.
 */
function errorText(err: unknown): string {
  if (typeof err === "string") return err;
  const e = err as { body?: { message?: string } | string; message?: string };
  if (typeof e?.body === "string" && e.body) return e.body;
  if (e?.body && typeof e.body === "object" && e.body.message) return e.body.message;
  return e?.message || String(err);
}

/** The design studio panel. */
export class StudioPanel {
  /** Root element to insert into the card. */
  readonly el: HTMLDivElement;
  private _style: DisplayStyle | null = null;
  private _width = 0;
  private _height = 0;

  /**
   * @param cb - Card callbacks.
   */
  constructor(private readonly cb: StudioCallbacks) {
    this.el = document.createElement("div");
    this.el.className = "studio";
  }

  /**
   * Show the given style and offer templates for the display size.
   *
   * @param style - Stored style, or undefined for defaults.
   * @param width - Display width in pixels.
   * @param height - Display height in pixels.
   */
  setStyle(style: DisplayStyle | undefined, width: number, height: number): void {
    this._style = style ?? {
      theme_preset: "classic",
      theme_card_style: "preset",
      theme_radius: "preset",
      theme_border: "preset",
      theme_title_style: "preset",
      theme_contrast: "preset",
      layout_grid: { ...DEFAULT_GRID },
      font_family: "Roboto",
    };
    this._width = width;
    this._height = height;
    this._render();
  }

  /** Current grid as edited in the form. */
  private _readGrid(): LayoutGrid {
    const grid = { ...(this._style?.layout_grid ?? DEFAULT_GRID) };
    const enabled = this.el.querySelector<HTMLInputElement>("[data-grid=enabled]");
    if (enabled) grid.enabled = enabled.checked;
    for (const [key, , min, max] of GRID_FIELDS) {
      const input = this.el.querySelector<HTMLInputElement>(`[data-grid=${key}]`);
      const v = Math.round(Number(input?.value));
      if (Number.isFinite(v)) grid[key] = Math.max(min, Math.min(max, v));
    }
    return grid;
  }

  /** Theme values as edited in the form. */
  private _readTheme(): Partial<DisplayStyle> {
    const out: Record<string, string> = {};
    for (const [key] of THEME_FIELDS) {
      const sel = this.el.querySelector<HTMLSelectElement>(`[data-theme=${key}]`);
      if (sel) out[key] = sel.value;
    }
    return out as Partial<DisplayStyle>;
  }

  /**
   * Show a status line below the save button.
   *
   * @param text - Message.
   * @param error - Whether it reports a failure.
   */
  private _status(text: string, error = false): void {
    const el = this.el.querySelector<HTMLElement>(".save-status");
    if (!el) return;
    el.textContent = text;
    el.classList.toggle("error", error);
  }

  /** Persist theme and grid from the form. */
  private async _save(): Promise<void> {
    this._status("Saving…");
    try {
      const stored = await this.cb.saveStyle({
        ...this._readTheme(), layout_grid: this._readGrid(),
      });
      this._style = stored;
      this._status("Saved. The display updates with the next refresh.");
    } catch (err) {
      this._status(`Save failed: ${(err as Error).message || err}`, true);
    }
  }

  /** Rebuild the panel DOM from the current style. */
  private _render(): void {
    const style = this._style!;
    const grid = style.layout_grid ?? DEFAULT_GRID;
    const themeHtml = THEME_FIELDS.map(([key, label, options]) => {
      const current = String(style[key] ?? "");
      const opts = options.map(([v, l]) =>
        `<option value="${esc(v)}"${v === current ? " selected" : ""}>${esc(l)}</option>`,
      ).join("");
      return `<label>${esc(label)}<select data-theme="${key}">${opts}</select></label>`;
    }).join("");
    const gridHtml = GRID_FIELDS.map(([key, label, min, max]) =>
      `<label>${esc(label)}<input type="number" data-grid="${key}"
        min="${min}" max="${max}" value="${grid[key]}"></label>`,
    ).join("");
    const templates = templatesFor(this._width, this._height);
    const tplHtml = templates.map((t) =>
      `<button data-template="${esc(t.id)}">${esc(t.label)}</button>`,
    ).join("");
    this.el.innerHTML = `
      <h4>Theme</h4>
      <div class="grid2">${themeHtml}</div>
      <h4>Layout grid</h4>
      <label class="check"><input type="checkbox" data-grid="enabled"
        ${grid.enabled ? "checked" : ""}> Snap widgets to the grid</label>
      <div class="grid2">${gridHtml}</div>
      <div class="row">
        <button data-action="theme-all">Use theme for all widgets</button>
        <span class="theme-all-status status"></span>
      </div>
      <p class="hint">Widgets with their own card or title style keep it
        and ignore the theme. This resets them to the theme; save the
        widgets afterwards.</p>
      <div class="row">
        <button class="primary" data-action="save">Save design</button>
        <span class="status save-status"></span>
      </div>
      <h4>Layout templates</h4>
      <div class="row">${tplHtml}</div>
      <p class="hint">Places your widgets in list order into the template's
        cells. Review the result, then save the widgets.</p>
      <h4>Export / import</h4>
      <div class="row"><button data-action="yaml">Show layout as YAML</button>
        <button data-action="copy" style="display:none">Copy</button>
        <button data-action="import">Import YAML</button>
        <span class="status import-status"></span></div>
      <textarea style="display:none" spellcheck="false"
        placeholder="Paste a layout (widgets: and/or style:) here"></textarea>
    `;
    this.el.querySelector("[data-action=save]")!
      .addEventListener("click", () => void this._save());
    this.el.querySelector("[data-action=theme-all]")!
      .addEventListener("click", () => {
        const n = this.cb.useThemeForAll();
        const out = this.el.querySelector<HTMLElement>(".theme-all-status");
        if (out) {
          out.textContent = n
            ? `${n} widget(s) now follow the theme. Save the widgets to keep it.`
            : "All widgets already follow the theme.";
        }
      });
    for (const sel of this.el.querySelectorAll<HTMLSelectElement>("[data-theme]")) {
      sel.addEventListener("change", () => {
        this.cb.previewTheme(this._readTheme());
        this._status("Preview only. Save design to apply it to the display.");
      });
    }
    for (const input of this.el.querySelectorAll<HTMLInputElement>("[data-grid]")) {
      input.addEventListener("change", () => this.cb.previewGrid(this._readGrid()));
    }
    for (const btn of this.el.querySelectorAll<HTMLButtonElement>("[data-template]")) {
      btn.addEventListener("click", () => {
        const tpl = templates.find((t) => t.id === btn.dataset.template);
        if (tpl) this.cb.applyTemplate(tpl);
      });
    }
    const area = this.el.querySelector<HTMLTextAreaElement>("textarea")!;
    const copy = this.el.querySelector<HTMLButtonElement>("[data-action=copy]")!;
    this.el.querySelector("[data-action=yaml]")!.addEventListener("click", () => {
      area.value = this.cb.exportYaml();
      area.style.display = "block";
      copy.style.display = "";
    });
    const importBtn = this.el.querySelector<HTMLButtonElement>("[data-action=import]")!;
    const importStatus = this.el.querySelector<HTMLElement>(".import-status")!;
    let armed = false;
    const setImportStatus = (text: string, error = false): void => {
      importStatus.textContent = text;
      importStatus.classList.toggle("error", error);
    };
    area.addEventListener("input", () => {
      armed = false;
      importBtn.textContent = "Import YAML";
    });
    importBtn.addEventListener("click", () => {
      if (area.style.display === "none" || !area.value.trim()) {
        area.style.display = "block";
        area.value = "";
        area.focus();
        setImportStatus("Paste the YAML, then click Import YAML again.");
        return;
      }
      if (!armed) {
        armed = true;
        importBtn.textContent = "Replace layout";
        setImportStatus("This replaces the widgets and design in the YAML. Click again to confirm.");
        return;
      }
      armed = false;
      importBtn.textContent = "Import YAML";
      importBtn.disabled = true;
      setImportStatus("Importing…");
      this.cb.importYaml(area.value).then(
        (style) => {
          this._style = style;
          this._render();
          const out = this.el.querySelector<HTMLElement>(".import-status");
          if (out) out.textContent = "Imported. Widgets and design are saved.";
        },
        (err) => {
          importBtn.disabled = false;
          setImportStatus(`Import failed: ${errorText(err)}`, true);
        },
      );
    });
    copy.addEventListener("click", () => {
      area.select();
      void navigator.clipboard?.writeText(area.value).then(
        () => { copy.textContent = "Copied"; },
        () => { copy.textContent = "Select and copy manually"; },
      );
    });
  }

  /**
   * Reflect a grid chosen elsewhere (e.g. by a template) in the form.
   *
   * @param grid - New grid.
   */
  setGrid(grid: LayoutGrid): void {
    if (!this._style) return;
    this._style = { ...this._style, layout_grid: grid };
    this._render();
  }
}
