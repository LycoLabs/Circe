# Circe

A small, read-only local web app for inspecting appearance-related settings in a lightweight Wayland/LabWC desktop.

## Run

Requires Python 3.9+; no third-party Python packages are needed.

```bash
cd circe
python3 circe.py
```

Circe listens only on `127.0.0.1:8765` and attempts to open your browser. Visit http://127.0.0.1:8765 if it does not open.

Stop with `Ctrl+C`. Set a different port with `CIRCE_PORT=8766 python3 circe.py`.

## What it reads

- `~/.config/gtk-2.0/gtkrc`
- `~/.config/gtk-3.0/settings.ini`
- `~/.config/gtk-4.0/settings.ini`
- `~/.config/labwc/rc.xml`
- First matching file in `~/.config/waybar/`: `config`, `config.json`, `config.jsonc`, `config.cjs`
- `~/.config/waybar/style.css`
- `~/.config/mako/config`
- A handful of live GTK interface values via `gsettings`, if available.

The parser is deliberately lightweight. Waybar `config.cjs` is listed as a possible config filename, but this first version parses JSON/JSONC only; JavaScript-based configs will show a parse note and their raw source. CSS extraction is a simple declaration scanner, not a complete CSS parser.

## Safety and limitations

- Read-only: there are no write, edit, delete, or apply endpoints.
- Binds to loopback (`127.0.0.1`), not the LAN.
- Reads only the known configuration paths above.
- This is an initial inspector, not yet a complete view of effective compositor/application styling. Environment variables, imported CSS, theme assets, symlinks, runtime overrides, and application-specific settings may affect what you see.
- Missing files are reported rather than created.

## Next sensible steps

1. Add detection of LabWC theme assets and included configuration.
2. Improve Waybar config support, including multiple bars and JS configs.
3. Add environment/runtime values and distinguish configured from effective values.
4. Add search/filtering and source navigation.
