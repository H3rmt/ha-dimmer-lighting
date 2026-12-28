# Dimmer Lighting

A Home Assistant custom integration for configuring dimmer-to-light brightness
mapping. Each **Dimmer Lighting** config entry represents one zone. Its child
config subentries describe that zone's dimmers, lights, buttons, and switches.

## Home Assistant compatibility

The integration is being developed against Home Assistant 2026.11. It uses the
Home Assistant config-entry UI, so there is no YAML configuration or build step.

## Stability

This integration changes quickly and does not follow a deprecation policy.
Configuration options may be renamed, moved, or removed between versions
without a migration path; existing settings can be silently ignored after an
update, so re-check the zone options after upgrading.

## Install for development

Copy `custom_components/dimmer_lighting` into the Home Assistant configuration
directory's `custom_components/` directory, then restart Home Assistant. Add
**Dimmer Lighting** from **Settings → Devices & services → Add integration**.

After creating a zone, add subitems to it:

- **Dimmer** — one light entity whose brightness controls the zone.
- **Light** — one light entity (or a light-group entity) with its own dimmer
  range, curve, and output-brightness limits.
- **Button** — one event entity with event-type and brightness settings.
- **Switch** — one light entity used as a simple on/off control that turns the
  zone on at a configured brightness. It mirrors the zone's on/off state and
  turns off immediately when the zone reaches 0%.

All dimmers in the zone drive its configured lights; buttons and switches in the
zone act on its lights and synchronize with the dimmers. These are configuration
subentries, not synthetic HA devices.

In the zone options, **Delay dimmer shutoff after reaching 0%** controls how long
dimmers remain on at 0% after a zero/off request. The default is `5` seconds;
setting it to `0` leaves dimmers on at 0% indefinitely.

Each zone exposes a **light entity** for dashboards and automations. Its on/off
state and brightness represent the zone level; brightness requests are mapped to
the configured lights, and standard light transitions are supported. Turning it
on without a brightness uses the first configured dimmer or switch turn-on level,
or 100% if the zone has neither. A hold on a configured button and the **Fade off**
button both start the same special sequence: a short configurable dip confirms the
request, then the zone fades to 0% over the **Fade-off duration** (default `30`
seconds). The fade uses a quadratic ease-in curve: brightness changes slowly at
first and accelerates toward off. Only the hold, this button, and explicit light
transitions fade; other brightness changes — clicks, switches, and dimmer moves —
are immediate. Button and switch inputs cancel a running fade. A dimmer change
cancels it if the changed level is still present at the fade's next check; a
change reverted before then does not.

## Architecture

Each config entry is one zone. Setup parses its dimmer, light, button, and
switch subentries into typed runtime config, creates one `ZoneController`,
registers state listeners, and adds the zone's **Light** and **Fade off**
entities. Subentry flows prevent reusing an entity across roles, avoiding
competing input/output commands to the same entity.

At runtime, state listeners route dimmer, switch, and button events to the
corresponding role handler. The controller tracks its own Home Assistant
contexts so service-call echoes are ignored instead of becoming new inputs.
Role handlers interpret input and request a zone level; their planning
functions decide what should happen but do not call Home Assistant services.
The controller serializes changes under a per-zone lock, snapshots current
entity states, applies the light/dimmer/switch plans, and sends commands through
`commands.py`.

The controller keeps both a requested `target_pct` and an `applied_pct`:
immediate requests update both after applying, while a fade updates the applied
level one frame at a time. Fade requests are coalesced and revision-checked, so
a newer input cancels an older fade. The zone light reports the applied level and
can also request a new target. Its restored state is only used as a startup
fallback when no dimmer or switch state is readable.

## Code layout

- `config_flow.py` creates a zone and exposes zone options; `subentries/`
  contains shared form behavior and the per-role forms.
- `config.py` parses subentry data into typed runtime configs. User-facing
  subentry names remain in Home Assistant config; runtime configs keep only
  values used by the controller and role logic.
- `zone/controller.py` owns shared zone state, coordination, locking, fades,
  delayed dimmer shutoff, and internal-context tracking.
- `zone/listeners.py` subscribes to external dimmer, switch, and button state
  changes and routes them to `roles/`.
- `roles/` contains role-specific event interpretation and pure planners:
  `dimmers.py`, `switches.py`, and `buttons.py` handle their respective inputs;
  `lights.py` plans mapped light actions; `curves.py` calculates brightness
  mappings.
- `light.py` and `button.py` expose the zone light and Fade off
  entities.
- `commands.py` is the only module that calls Home Assistant light services.
  `const.py` and `utils.py` hold shared constants and state helpers.
- `__init__.py` owns config-entry setup, runtime data, platform forwarding, and
  reload-on-change.

## Development status

- [x] One config entry per named zone
- [x] Repeatable dimmer, light, button, and switch config subentries
- [x] Role-specific add/reconfigure forms and config-entry lifecycle
- [x] Optional per-zone logging for dimmer changes and button events
- [x] Per-zone brightness target and fade-off button entities
- [x] Instant brightness changes; only the hold and fade-off button use a
  cancellable software fade
- [x] Switches activate the zone at their configured brightness and synchronize
  with the zone's on/off state
- [x] Click and double-click set configured levels or toggle the zone off within
  a 1-percentage-point margin (and at higher levels); a zone-off target leaves
  dimmers on at 0%
- [x] Hold briefly dips the zone to acknowledge the event, then fades it
  continuously to off over the configured fade-off duration; any new input
  cancels the fade
- [x] Dimmer synchronization and light brightness mapping
- [x] Configurable delay before dimmers switch off after a zero-level request
- [x] Brightness increases only brighten mapped lights; decreases apply the mapped target
- [x] Unit tests for config flows, curve/light/dimmer/switch/button decisions,
  zone targets, fade cancellation, restoration, and delayed shutoff
- [ ] Integration diagnostics

When zone debugging is enabled, diagnostic messages use the
`custom_components.dimmer_lighting.debug` logger and appear in Home Assistant's
system log. To inspect incoming state-change events before the integration
filters them, enable **Log raw incoming events** in the zone options. Raw event
records include the old and new states, event origin, and context. Feedback from
commanded dimmers and switches is ignored for one second; dimmers commanded on
from off are not added to that temporary block list.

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
