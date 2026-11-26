# Dimmer Lighting

A Home Assistant custom integration for configuring dimmer-to-light brightness
mapping. This repository currently contains the integration scaffold: its setup
and options flows store the per-zone configuration in Home Assistant. Event
handling and light control are not implemented yet.

## Home Assistant compatibility

The integration is being developed against Home Assistant 2026.11. It uses the
Home Assistant config-entry UI, so there is no YAML configuration or build step.

## Install for development

Copy `custom_components/dimmer_lighting` into the Home Assistant configuration
directory's `custom_components/` directory, then restart Home Assistant. Add
**Dimmer Lighting** from **Settings → Devices & services → Add integration**.

Each config entry represents one room or lighting setup. Its **Configure**
option edits the selected entities and brightness settings.

## Development status

- [x] Config flow for a named lighting setup
- [x] Options flow for entity selections and brightness settings
- [x] Config-entry setup/unload lifecycle
- [ ] Dimmer state-change handling
- [ ] Button event handling
- [ ] Python brightness mapping and light service calls
- [ ] Tests and diagnostics
