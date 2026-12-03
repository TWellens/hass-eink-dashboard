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
  style keep it. Headings, separators, frames and the week views are
  never framed by the theme.
- **Corner radius / Border width** – size of every card frame in px,
  also of frames a widget sets itself.
- **Title style** – `plain`, `underline` or `bar` (white title on a
  black bar). Applies to list widgets with a title (calendar,
  entities, waste schedule, week calendar, week strip); a widget's own
  *Title style* wins.
- **Contrast** – `high` renders all text and dividers black, like the
  *Black text* and *Black dividers* options together.
