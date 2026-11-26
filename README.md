# Dimmer Lighting

A Home Assistant custom integration for configuring dimmer-to-light brightness
mapping. Each **Dimmer Lighting** config entry represents one zone. Its child
config subentries describe that zone's dimmers, lights, and buttons.

## Home Assistant compatibility

The integration is being developed against Home Assistant 2026.11. It uses the
Home Assistant config-entry UI, so there is no YAML configuration or build step.

## Install for development

Copy `custom_components/dimmer_lighting` into the Home Assistant configuration
directory's `custom_components/` directory, then restart Home Assistant. Add
**Dimmer Lighting** from **Settings → Devices & services → Add integration**.

After creating a zone, add subitems to it:

- **Dimmer** — one light entity whose brightness controls the zone.
- **Light** — one light entity (or a light-group entity) with its own dimmer
  range, curve, and output-brightness limits.
- **Button** — one event entity with event-type, brightness, hold, and optional
  fade-down settings.

All dimmers in the zone drive its configured lights; buttons in that zone act on
its dimmers. These are configuration subentries, not synthetic HA devices.

## Code layout

- `config_flow.py` creates a zone and exposes zone options.
- `subentries/` contains the shared form logic and separate dimmer, light, and
  button forms.
- `listeners.py` subscribes to entity changes and routes them to the controller.
- `zone_controller.py` orders button/dimmer decisions, light mapping, and dimmer
  synchronization.
- `button_controller.py` handles button toggle, hold, and timer behavior.
- `curves.py` contains the pure dimmer-to-light curve calculations.
- `light_mapping.py` applies per-light ranges and the increase-only policy.
- `light_actions.py` contains the Home Assistant light service wrappers.
- `hold_feedback.py` snapshots/restores dimmers for the brief hold acknowledgement.
- `__init__.py` owns config-entry setup and runtime data.

## Development status

- [x] One config entry per named zone
- [x] Repeatable dimmer, light, and button config subentries
- [x] Role-specific add/reconfigure forms and config-entry lifecycle
- [x] Optional per-zone logging for dimmer changes and button events
- [x] Click and double-click set configured levels or toggle the zone off within
  a 1-percentage-point margin (and at higher levels)
- [x] Hold briefly dips dimmers to acknowledge the event, restores their prior
  states, then waits to turn off or uses Home Assistant's built-in fade transition
- [x] Dimmer synchronization and light brightness mapping
- [x] Brightness increases only brighten mapped lights; decreases apply the mapped target
- [x] Curve and button-toggle tests
- [ ] Integration diagnostics

When zone debugging is enabled, diagnostic messages use the
`custom_components.dimmer_lighting.debug` logger and appear in Home Assistant's
system log.

## Developer tooling

The `uv.lock` file pins the development environment. Install it with:

```sh
uv sync --locked
```

Run tests, lint, formatting, and type checks with:

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check custom_components/dimmer_lighting
```

GitHub Actions runs pytest separately from the lint and type checks on pushes
and pull requests.
