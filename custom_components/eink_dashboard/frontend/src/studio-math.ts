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

// Pure helpers for the card's design studio: layout grid snapping,
// layout templates and YAML export.

import type { LayoutGrid, Widget, WidgetBounds } from "./types/ha.js";

/** Grid used when the layout response carries none. */
export const DEFAULT_GRID: LayoutGrid = {
  enabled: false,
  columns: 12,
  rows: 8,
  gap: 8,
  margin: 8,
};

/** Start and end coordinates of the cells along one axis. */
export interface GridTracks {
  /** Leading edge of each cell. */
  starts: number[];
  /** Trailing edge of each cell. */
  ends: number[];
}

/**
 * Compute the cell edges along one axis.
 *
 * The axis is split into `count` equal cells separated by `gap`,
 * inset by `margin` at both ends. Edges are rounded to whole pixels.
 *
 * @param size - Axis length in pixels (display width or height).
 * @param count - Number of cells.
 * @param gap - Space between cells in pixels.
 * @param margin - Space before the first and after the last cell.
 * @returns The rounded start and end coordinates of every cell.
 */
export function gridTracks(
  size: number, count: number, gap: number, margin: number,
): GridTracks {
  const n = Math.max(1, Math.round(count));
  const cell = Math.max(1, (size - 2 * margin - (n - 1) * gap) / n);
  const starts: number[] = [];
  const ends: number[] = [];
  for (let i = 0; i < n; i++) {
    const start = margin + i * (cell + gap);
    starts.push(Math.round(start));
    ends.push(Math.round(start + cell));
  }
  return { starts, ends };
}

/**
 * Return the value in `candidates` closest to `v`.
 *
 * @param v - Raw coordinate.
 * @param candidates - Non-empty list of snap targets.
 * @returns The nearest candidate.
 */
function nearest(v: number, candidates: number[]): number {
  let best = candidates[0];
  for (const c of candidates) {
    if (Math.abs(c - v) < Math.abs(best - v)) best = c;
  }
  return best;
}

/**
 * Snap a widget box to the grid: its leading edges to the nearest
 * cell start and its trailing edges to the nearest cell end. The box
 * always spans at least one cell.
 *
 * @param rect - Raw widget bounds.
 * @param grid - Layout grid settings.
 * @param width - Display width in pixels.
 * @param height - Display height in pixels.
 * @returns Snapped bounds.
 */
export function snapRectToGrid(
  rect: WidgetBounds, grid: LayoutGrid, width: number, height: number,
): WidgetBounds {
  const cols = gridTracks(width, grid.columns, grid.gap, grid.margin);
  const rows = gridTracks(height, grid.rows, grid.gap, grid.margin);
  const x = nearest(rect.x, cols.starts);
  const y = nearest(rect.y, rows.starts);
  const right = Math.max(
    nearest(rect.x + rect.w, cols.ends),
    cols.ends[cols.starts.indexOf(x)],
  );
  const bottom = Math.max(
    nearest(rect.y + rect.h, rows.ends),
    rows.ends[rows.starts.indexOf(y)],
  );
  return { x, y, w: right - x, h: bottom - y };
}

/**
 * Snap only the position of a widget box to the nearest cell start.
 *
 * @param x - Raw left edge.
 * @param y - Raw top edge.
 * @param grid - Layout grid settings.
 * @param width - Display width in pixels.
 * @param height - Display height in pixels.
 * @returns The snapped top-left corner.
 */
export function snapPointToGrid(
  x: number, y: number, grid: LayoutGrid, width: number, height: number,
): { x: number; y: number } {
  const cols = gridTracks(width, grid.columns, grid.gap, grid.margin);
  const rows = gridTracks(height, grid.rows, grid.gap, grid.margin);
  return { x: nearest(x, cols.starts), y: nearest(y, rows.starts) };
}

/**
 * Bounds of a block of cells.
 *
 * @param col - First column (0-based).
 * @param row - First row (0-based).
 * @param colSpan - Number of columns.
 * @param rowSpan - Number of rows.
 * @param grid - Layout grid settings.
 * @param width - Display width in pixels.
 * @param height - Display height in pixels.
 * @returns Pixel bounds covering the cells and the gaps between them.
 */
export function cellBounds(
  col: number, row: number, colSpan: number, rowSpan: number,
  grid: LayoutGrid, width: number, height: number,
): WidgetBounds {
  const cols = gridTracks(width, grid.columns, grid.gap, grid.margin);
  const rows = gridTracks(height, grid.rows, grid.gap, grid.margin);
  const c0 = Math.min(col, cols.starts.length - 1);
  const r0 = Math.min(row, rows.starts.length - 1);
  const c1 = Math.min(col + colSpan - 1, cols.ends.length - 1);
  const r1 = Math.min(row + rowSpan - 1, rows.ends.length - 1);
  return {
    x: cols.starts[c0],
    y: rows.starts[r0],
    w: cols.ends[c1] - cols.starts[c0],
    h: rows.ends[r1] - rows.starts[r0],
  };
}

// ── Layout templates ────────────────────────────────────────────────────────

/** A predefined arrangement of widgets on a grid. */
export interface LayoutTemplate {
  /** Stable identifier. */
  id: string;
  /** Button label. */
  label: string;
  /** Orientation the template is designed for. */
  orientation: "landscape" | "portrait";
  /** Grid columns the slots refer to. */
  columns: number;
  /** Grid rows the slots refer to. */
  rows: number;
  /** Slots as `[col, row, colSpan, rowSpan]`, filled in list order. */
  slots: [number, number, number, number][];
}

/** Built-in layout templates. */
export const LAYOUT_TEMPLATES: LayoutTemplate[] = [
  {
    id: "calendar_focus",
    label: "Calendar focus",
    orientation: "landscape",
    columns: 12,
    rows: 9,
    slots: [
      [0, 0, 7, 3], [7, 0, 5, 3], [0, 3, 7, 6],
      [7, 3, 5, 2], [7, 5, 5, 2], [7, 7, 5, 2],
    ],
  },
  {
    id: "two_columns",
    label: "Two columns",
    orientation: "landscape",
    columns: 12,
    rows: 6,
    slots: [[0, 0, 7, 3], [7, 0, 5, 3], [0, 3, 7, 3], [7, 3, 5, 3]],
  },
  {
    id: "hero_left",
    label: "Hero left",
    orientation: "landscape",
    columns: 12,
    rows: 6,
    slots: [[0, 0, 7, 6], [7, 0, 5, 2], [7, 2, 5, 2], [7, 4, 5, 2]],
  },
  {
    id: "stacked",
    label: "Stacked",
    orientation: "portrait",
    columns: 6,
    rows: 10,
    slots: [[0, 0, 6, 1], [0, 1, 6, 3], [0, 4, 6, 3], [0, 7, 6, 3]],
  },
  {
    id: "tiles",
    label: "Tiles",
    orientation: "portrait",
    columns: 6,
    rows: 10,
    slots: [
      [0, 0, 6, 3], [0, 3, 3, 2], [3, 3, 3, 2],
      [0, 5, 6, 3], [0, 8, 3, 2], [3, 8, 3, 2],
    ],
  },
];

/** Widget types without a box (positioned by their line instead). */
const UNBOXED_TYPES = new Set(["separator"]);

/**
 * Templates that suit a display of the given size.
 *
 * @param width - Display width in pixels.
 * @param height - Display height in pixels.
 * @returns Templates whose orientation matches the display.
 */
export function templatesFor(width: number, height: number): LayoutTemplate[] {
  const orientation = width >= height ? "landscape" : "portrait";
  return LAYOUT_TEMPLATES.filter((t) => t.orientation === orientation);
}

/**
 * Place widgets into a template's slots.
 *
 * Boxed widgets fill the slots in list order; widgets beyond the last
 * slot and separators keep their position. The input is not mutated.
 *
 * @param widgets - Current widget list.
 * @param template - Template to apply.
 * @param grid - Grid whose gap and margin are used; columns and rows
 *   come from the template.
 * @param width - Display width in pixels.
 * @param height - Display height in pixels.
 * @returns The new widget list and the grid matching the template.
 */
export function applyTemplate(
  widgets: Widget[], template: LayoutTemplate, grid: LayoutGrid,
  width: number, height: number,
): { widgets: Widget[]; grid: LayoutGrid } {
  const tplGrid: LayoutGrid = {
    ...grid,
    columns: template.columns,
    rows: template.rows,
  };
  let slot = 0;
  const placed = widgets.map((w) => {
    if (UNBOXED_TYPES.has(w.type) || slot >= template.slots.length) {
      return { ...w };
    }
    const [c, r, cs, rs] = template.slots[slot++];
    return {
      ...w, ...cellBounds(c, r, cs, rs, tplGrid, width, height),
    } as Widget;
  });
  return { widgets: placed, grid: tplGrid };
}

// ── YAML export ─────────────────────────────────────────────────────────────

const PLAIN_SCALAR = /^[A-Za-z_][A-Za-z0-9_.\-/ ]*$/;
const RESERVED = new Set([
  "true", "false", "yes", "no", "on", "off", "null", "~",
]);

/**
 * Format a scalar as YAML, quoting strings only when needed.
 *
 * @param v - Scalar value.
 * @returns The YAML representation.
 */
function yamlScalar(v: unknown): string {
  if (v === null || v === undefined) return "null";
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  const s = String(v);
  if (
    s === "" || !PLAIN_SCALAR.test(s) || s.endsWith(" ")
    || RESERVED.has(s.toLowerCase())
  ) {
    return JSON.stringify(s);
  }
  return s;
}

/**
 * Serialize JSON-compatible data as block-style YAML.
 *
 * @param value - Object, array or scalar.
 * @param indent - Current indentation in spaces (internal).
 * @returns YAML text without a trailing newline.
 */
export function toYaml(value: unknown, indent = 0): string {
  const pad = " ".repeat(indent);
  if (Array.isArray(value)) {
    if (value.length === 0) return `${pad}[]`;
    return value.map((item) => {
      if (item !== null && typeof item === "object") {
        const body = toYaml(item, indent + 2);
        return `${pad}- ${body.slice(indent + 2)}`;
      }
      return `${pad}- ${yamlScalar(item)}`;
    }).join("\n");
  }
  if (value !== null && typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, v]) => v !== undefined);
    if (entries.length === 0) return `${pad}{}`;
    return entries.map(([k, v]) => {
      const key = yamlScalar(k);
      if (v !== null && typeof v === "object") {
        const empty = Array.isArray(v) ? v.length === 0
          : Object.keys(v).length === 0;
        if (empty) return `${pad}${key}: ${Array.isArray(v) ? "[]" : "{}"}`;
        return `${pad}${key}:\n${toYaml(v, indent + 2)}`;
      }
      return `${pad}${key}: ${yamlScalar(v)}`;
    }).join("\n");
  }
  return `${pad}${yamlScalar(value)}`;
}
