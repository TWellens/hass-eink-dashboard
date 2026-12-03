# Testing the fork next to the upstream release

Home Assistant identifies an integration by its domain, and this
repository keeps upstream's `eink_dashboard` so it stays mergeable.
To try changes from this fork without replacing an installed upstream
release, build a renamed copy with its own domain:

| | Upstream / fork | Dev variant |
|---|---|---|
| Folder and domain | `eink_dashboard` | `eink_dashboard_dev` |
| Lovelace card | `custom:eink-dashboard-card` | `custom:eink-dashboard-dev-card` |
| Image URL | `/api/eink_dashboard/<entry>/image.png` | `/api/eink_dashboard_dev/<entry>/image.png` |
| Name in HA | E-Ink Dashboard | E-Ink Dashboard Dev |

## Build

Requires Python 3 and Node.js (pnpm, or `corepack` from Node.js ≤ 24).

```bash
python scripts/build_dev_variant.py
```

The result is written to `dist/dev/eink_dashboard_dev`. Use
`--skip-frontend` to reuse an already built frontend.

## Install

Copy `dist/dev/eink_dashboard_dev` to `<config>/custom_components/`
(Samba, SSH or the File editor add-on), or let the script do it when
the HA config folder is mounted locally:

```bash
python scripts/build_dev_variant.py --install /path/to/ha/config
```

Restart Home Assistant, then add **E-Ink Dashboard Dev** under
**Settings → Devices & Services → Add Integration**. It has its own
config entries, so create the device and dashboard once more; the
upstream integration and its dashboards stay untouched. Point the
display at the dev image URL while testing and back when done.

## Remove

Delete the dev config entry in HA, remove
`custom_components/eink_dashboard_dev` and restart.
