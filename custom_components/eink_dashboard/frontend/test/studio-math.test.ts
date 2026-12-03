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

import { describe, it, expect } from "vitest";
import {
  DEFAULT_GRID,
  applyTemplate,
  cellBounds,
  gridTracks,
  snapPointToGrid,
  snapRectToGrid,
  templatesFor,
  toYaml,
} from "../src/studio-math.js";
import type { LayoutGrid, Widget } from "../src/types/ha.js";

const GRID: LayoutGrid = { enabled: true, columns: 4, rows: 2, gap: 8, margin: 8 };

describe("gridTracks", () => {
  it("splits the axis into equal cells with gaps and margins", () => {
    // 808 - 16 margin - 24 gaps = 768 / 4 = 192 per cell.
    const t = gridTracks(808, 4, 8, 8);
    expect(t.starts).toEqual([8, 208, 408, 608]);
    expect(t.ends).toEqual([200, 400, 600, 800]);
  });
});

describe("snapRectToGrid", () => {
  it("snaps edges to the nearest cell start and end", () => {
    const r = snapRectToGrid({ x: 190, y: 20, w: 230, h: 100 }, GRID, 808, 400);
    expect(r).toEqual({ x: 208, y: 8, w: 192, h: 188 });
  });

  it("keeps at least one cell", () => {
    const r = snapRectToGrid({ x: 400, y: 0, w: 5, h: 5 }, GRID, 808, 400);
    expect(r.w).toBe(192);
    expect(r.h).toBeGreaterThan(0);
  });
});

describe("snapPointToGrid", () => {
  it("moves the corner to the nearest cell start", () => {
    expect(snapPointToGrid(300, 230, GRID, 808, 400)).toEqual({ x: 208, y: 204 });
  });
});

describe("cellBounds", () => {
  it("spans cells including the gaps between them", () => {
    expect(cellBounds(1, 0, 2, 1, GRID, 808, 400)).toEqual(
      { x: 208, y: 8, w: 392, h: 188 },
    );
  });

  it("clamps spans past the grid", () => {
    const b = cellBounds(3, 1, 5, 5, GRID, 808, 400);
    expect(b.x + b.w).toBe(800);
  });
});

describe("templates", () => {
  it("offers templates matching the orientation", () => {
    expect(templatesFor(800, 480).every((t) => t.orientation === "landscape")).toBe(true);
    expect(templatesFor(480, 800).every((t) => t.orientation === "portrait")).toBe(true);
  });

  it("places boxed widgets in slot order and keeps the rest", () => {
    const tpl = templatesFor(800, 480).find((t) => t.id === "two_columns")!;
    const widgets: Widget[] = [
      { type: "calendar", x: 0, y: 0, w: 10, h: 10 },
      { type: "separator", y: 99 },
      { type: "weather_today", x: 0, y: 0, w: 10, h: 10 },
      { type: "tile", x: 1, y: 1, w: 1, h: 1 },
      { type: "tile", x: 2, y: 2, w: 2, h: 2 },
      { type: "tile", x: 3, y: 3, w: 3, h: 3 },
    ] as Widget[];
    const { widgets: out, grid } = applyTemplate(widgets, tpl, DEFAULT_GRID, 800, 480);
    expect(grid.columns).toBe(12);
    expect(grid.rows).toBe(6);
    expect(out[0].x).toBe(8);
    expect(out[0].y).toBe(8);
    expect(out[1]).toEqual(widgets[1]);
    expect(out[2].x).toBeGreaterThan(400);
    // Five boxed widgets, four slots: the last keeps its box.
    expect(out[5]).toEqual(widgets[5]);
    expect(widgets[0].x).toBe(0);
  });
});

describe("toYaml", () => {
  it("serializes nested objects and lists", () => {
    const y = toYaml({
      widgets: [{ type: "calendar", entity: "calendar.home", x: 8, show: true }],
      style: { theme_preset: "cards", layout_grid: { columns: 12 } },
    });
    expect(y).toBe([
      "widgets:",
      "  - type: calendar",
      "    entity: calendar.home",
      "    x: 8",
      "    show: true",
      "style:",
      "  theme_preset: cards",
      "  layout_grid:",
      "    columns: 12",
    ].join("\n"));
  });

  it("quotes strings that would change meaning", () => {
    expect(toYaml({ a: "on", b: "", c: "x: y", d: "12" })).toBe(
      ['a: "on"', 'b: ""', 'c: "x: y"', 'd: "12"'].join("\n"),
    );
  });

  it("writes empty containers inline", () => {
    expect(toYaml({ a: [], b: {} })).toBe("a: []\nb: {}");
  });
});
