# Display theme

A theme restyles every widget of a display at once. Pick it under
**Settings → Devices & Services → E-Ink Dashboard → Configure →
Display settings → Theme**, and fine-tune single tokens in the
collapsed **Theme tokens** section.

| Preset | Card style | Radius | Border | Title | Contrast |
|---|---|---|---|---|---|
| Classic (default) | widget's own | derived | derived | plain | standard |
| Minimal | widget's own | 0 | derived | underline | standard |
| Cards | border | 14 | 2 | plain | standard |
| Contrast | shadow | 6 | 3 | bar | high |
| Soft | filled | 20 | 0 | plain | standard |

Classic sets nothing, so a display without theme options renders
exactly as before.

## Tokens

- **Card style** – frame for widgets whose own card style is *None*:
  `border`, `filled` (light gray card), `shadow` (bordered card over an
  offset black block), `left_bar` or `none`. Widgets with an explicit
  style keep it. Headings, separators, frames and the week calendar
  are never framed by the theme; the week strip is.
- **Corner radius / Border width** – size of every card frame in px,
  also of frames a widget sets itself.
- **Title style** – `plain`, `underline` or `bar` (white title on a
  black bar). Applies to list widgets with a title (calendar,
  entities, waste schedule, week calendar, week strip); a widget's own
  *Title style* wins.
- **Contrast** – `high` renders all text and dividers black, like the
  *Black text* and *Black dividers* options together.

## Design studio

In the dashboard card, click **Edit Widgets** and then **Design**:

- **Theme** – the preset and token overrides above. Changing a value
  previews it on the canvas right away; **Save design** stores it in
  the integration options (same as the options flow) and re-renders
  the display. Leaving the editor without saving drops the preview.
- **Use theme for all widgets** – widgets with their own card style
  (anything but *None (theme)*) or title style ignore the theme. This
  button resets those styles; save the widgets to keep the change.
- **Layout grid** – columns, rows, gap and margin. With *Snap widgets
  to the grid* on, dragged widgets jump to the nearest cell start and
  resized widgets to whole cells; a dashed overlay shows the cells.
  Shift still snaps to other widgets' edges. The grid is saved with
  **Save design**.
- **Layout templates** – place the widgets, in list order, into a
  predefined arrangement for the display orientation and switch the
  grid to match. Separators and widgets beyond the last slot keep
  their place. Nothing is stored until you save the widgets in the
  editor.
- **Export / import** – *Show layout as YAML* shows the widgets and
  style to copy, e.g. for a backup or to share a layout. *Import YAML*
  takes such a text (with `widgets:`, `style:` or both), validates it
  and, after a second click to confirm, replaces the widgets and/or
  design and saves them. Nothing is changed when the YAML is invalid.
  Quote dates and times in the YAML.
