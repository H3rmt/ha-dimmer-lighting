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

In the zone options, **Delay dimmer shutoff after reaching 0%** controls how long
dimmers remain on at 0% after a zero/off request. The default is `0`, which
leaves dimmers on at 0%; values above zero turn them off after that many seconds.

## Code layout

- `config_flow.py` creates a zone and exposes zone options.
- `subentries/` contains the shared form logic and separate dimmer, light, and
  button forms.
- `config.py` contains the typed per-role config dataclasses parsed once from
  subentry data, including their runtime defaults.
- `zone/` coordinates one zone at runtime:
  - `controller.py` owns the zone's shared state and is the only module that
    triggers commands: it snapshots entity states, asks the role modules for
    plans, and sends them in the required lights-then-dimmers order under the
    zone lock. It also handles internal-context filtering and the cancellable
    delayed-off timer.
  - `listeners.py` subscribes to entity changes and routes dimmer changes to
    the dimmer role and button events to the button role.
  - `hold_feedback.py` sequences the hold acknowledgement pulse on top of the
    service adapter.
- `roles/` contains one decision module per configured entry. They interpret
  inputs and produce plans, and never send commands themselves:
  - `dimmers.py` interprets dimmer changes and plans dimmer synchronization.
  - `buttons.py` contains the pure button decisions (toggle margin, hold
    modes) and the button event handler.
  - `lights.py` contains the pure per-light action policy and command
    planning, with `curves.py` holding the pure curve calculations.
- `commands.py` is the only module that calls Home Assistant services (lights
  and hold-feedback scenes).
- `const.py` and `utils.py` hold shared constants and state helpers.
- `__init__.py` owns config-entry setup, runtime data, and reload-on-change.

## Development status

- [x] One config entry per named zone
- [x] Repeatable dimmer, light, and button config subentries
- [x] Role-specific add/reconfigure forms and config-entry lifecycle
- [x] Optional per-zone logging for dimmer changes and button events
- [x] Click and double-click set configured levels or toggle the zone off within
  a 1-percentage-point margin (and at higher levels); a zone-off target leaves
  dimmers on at 0%
- [x] Hold briefly dips dimmers to acknowledge the event, restores their prior
  states, then waits to turn off or uses Home Assistant's built-in fade
  transition; moving a dimmer cancels the pending turn-off
- [x] Dimmer synchronization and light brightness mapping
- [x] Configurable delay before dimmers switch off after a zero-level request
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
