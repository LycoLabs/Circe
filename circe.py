#!/usr/bin/env python3
"""Circe: a read-only local appearance/configuration inspector."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
import json, os, re, subprocess, threading, webbrowser

BASE = Path(__file__).resolve().parent
HOME = Path.home()
CONFIG = HOME / ".config"

def read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, IsADirectoryError):
        return None

def section(title, path, parser, note=""):
    raw = read_text(path)
    return {
        "title": title, "path": str(path), "exists": raw is not None,
        "note": note, "raw": raw if raw is not None else "",
        "settings": parser(raw) if raw is not None else []
    }

def parse_ini(raw):
    result, group = [], ""
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", ";")): continue
        if s.startswith("[") and s.endswith("]"):
            group = s[1:-1]; continue
        if "=" in s:
            k, v = s.split("=", 1)
            result.append({"group": group or "General", "key": k.strip(), "value": v.strip()})
    return result

def parse_key_value(raw):
    result = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", ";")): continue
        if "=" in s:
            k, v = s.split("=", 1)
            result.append({"group": "Settings", "key": k.strip(), "value": v.strip()})
    return result

def parse_xml(raw):
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        return [{"group": "Parser", "key": "XML parse error", "value": str(e)}]
    rows = []
    interesting = {"theme", "name", "font", "size", "width", "height", "border", "cornerRadius",
                   "padding", "margin", "opacity", "keepBorder", "osd", "position", "direction"}
    def walk(node, trail=""):
        here = f"{trail}/{node.tag}" if trail else node.tag
        for k, v in node.attrib.items():
            if k.lower() in interesting or node.tag.lower() in ("theme", "font"):
                rows.append({"group": here, "key": f"@{k}", "value": v})
        txt = (node.text or "").strip()
        if txt and (node.tag.lower() in interesting or len(txt) < 100):
            rows.append({"group": here, "key": node.tag, "value": txt})
        for child in node:
            walk(child, here)
    walk(root)
    return rows

def parse_css(raw):
    rows = []
    # A lightweight declaration scanner, intentionally not a full CSS parser.
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", raw, re.S):
        selector = " ".join(selector.split())
        for declaration in body.split(";"):
            if ":" in declaration:
                key, value = declaration.split(":", 1)
                key, value = key.strip(), value.strip()
                if key and value:
                    rows.append({"group": selector, "key": key, "value": value})
    return rows

def parse_jsonc(raw):
    # Remove comments while respecting quoted strings, then remove trailing commas.
    out, i, quote, escape = [], 0, None, False
    while i < len(raw):
        c = raw[i]
        if quote:
            out.append(c)
            if escape: escape = False
            elif c == "\\": escape = True
            elif c == quote: quote = None
            i += 1; continue
        if c in ('"', "'"):
            quote = c; out.append(c); i += 1; continue
        if c == "/" and i + 1 < len(raw) and raw[i+1] == "/":
            while i < len(raw) and raw[i] != "\n": i += 1
            continue
        if c == "/" and i + 1 < len(raw) and raw[i+1] == "*":
            i += 2
            while i + 1 < len(raw) and raw[i:i+2] != "*/": i += 1
            i += 2; continue
        out.append(c); i += 1
    cleaned = re.sub(r",\s*([}\]])", r"\1", "".join(out))
    try:
        data = json.loads(cleaned)
    except Exception as e:
        return [{"group": "Parser", "key": "JSONC parse note", "value": str(e)}]
    rows = []
    def flatten(obj, prefix=""):
        if isinstance(obj, dict):
            for k, v in obj.items(): flatten(v, f"{prefix}.{k}" if prefix else str(k))
        elif isinstance(obj, list):
            rows.append({"group": prefix, "key": "items", "value": f"{len(obj)} item(s)"})
        else:
            rows.append({"group": prefix.rpartition(".")[0] or "Settings",
                         "key": prefix.rpartition(".")[2] or prefix, "value": str(obj)})
    flatten(data)
    return rows

def find_first(paths):
    for p in paths:
        if p.is_file(): return p
    return paths[0]

def collect():
    gtk3 = CONFIG / "gtk-3.0" / "settings.ini"
    gtk4 = CONFIG / "gtk-4.0" / "settings.ini"
    gtk2 = CONFIG / "gtk-2.0" / "gtkrc"
    labwc = CONFIG / "labwc" / "rc.xml"
    waybar_dir = CONFIG / "waybar"
    waybar_cfg = find_first([waybar_dir/"config", waybar_dir/"config.json",
                             waybar_dir/"config.jsonc", waybar_dir/"config.cjs"])
    waybar_css = waybar_dir / "style.css"
    mako = CONFIG / "mako" / "config"

    sections = [
        section("GTK 3", gtk3, parse_ini, "GTK 3 settings file"),
        section("GTK 4", gtk4, parse_ini, "GTK 4 settings file"),
        section("GTK 2", gtk2, parse_key_value, "Legacy GTK 2 gtkrc file"),
        section("LabWC", labwc, parse_xml, "LabWC window-manager configuration"),
        section("Waybar configuration", waybar_cfg, parse_jsonc, "First matching Waybar config file"),
        section("Waybar stylesheet", waybar_css, parse_css, "CSS declarations grouped by selector"),
        section("Mako", mako, parse_key_value, "Mako notification daemon configuration"),
    ]

    live = []
    commands = [
        ("GTK theme", ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"]),
        ("Icon theme", ["gsettings", "get", "org.gnome.desktop.interface", "icon-theme"]),
        ("Cursor theme", ["gsettings", "get", "org.gnome.desktop.interface", "cursor-theme"]),
        ("Text scaling", ["gsettings", "get", "org.gnome.desktop.interface", "text-scaling-factor"]),
        ("Color scheme", ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"]),
    ]
    for label, cmd in commands:
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=1.5, check=False)
            value = p.stdout.strip() if p.returncode == 0 else ""
            if value:
                live.append({"key": label, "value": value, "source": "gsettings"})
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

    return {"app": "Circe", "sections": sections, "live": live,
            "generated_at": __import__("datetime").datetime.now().astimezone().isoformat(),
            "home": str(HOME)}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        route = urlparse(self.path).path
        if route == "/api/config":
            body = json.dumps(collect()).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body); return
        if route in ("/", "/index.html"):
            path, ctype = BASE/"templates"/"index.html", "text/html; charset=utf-8"
        elif route == "/style.css":
            path, ctype = BASE/"static"/"style.css", "text/css; charset=utf-8"
        elif route == "/app.js":
            path, ctype = BASE/"static"/"app.js", "application/javascript; charset=utf-8"
        else:
            self.send_error(404); return
        body = path.read_bytes()
        self.send_response(200); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

if __name__ == "__main__":
    host, port = "127.0.0.1", int(os.environ.get("CIRCE_PORT", "8765"))
    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}"
    print(f"Circe is running at {url} (read-only; Ctrl+C to stop)")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nStopping Circe.")
    finally: server.server_close()
