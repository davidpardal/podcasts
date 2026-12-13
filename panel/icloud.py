"""Panel con acceso local de solo lectura a calendarios de iCloud."""
import functools
import getpass
import hashlib
import threading
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

import caldav
from icalendar import Calendar
from serve import Handler


def render(calendar):
    now = datetime.now(timezone.utc)
    result = Calendar()
    result.add("version", "2.0")
    result.add("prodid", "-//Panel//iCloud//ES")
    zones = set()
    for item in calendar.search(event=True, start=now - timedelta(days=47),
                                end=now + timedelta(days=77), expand=False):
        for part in Calendar.from_ical(item.data).subcomponents:
            if part.name == "VTIMEZONE":
                if part["TZID"] in zones:
                    continue
                zones.add(part["TZID"])
            elif part.name != "VEVENT":
                continue
            result.add_component(part)
    return result.to_ical()


class LocalHandler(Handler):
    def do_GET(self):
        if not self.path.startswith("/icloud/"):
            return super().do_GET()
        port = self.server.server_port
        if (self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}")
                or self.headers.get("X-Panel") != "icloud"
                or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"):
            return self.send_error(403)
        calendar = self.server.selected.get(self.path)
        if calendar is None:
            return self.send_error(404)
        try:
            with self.server.dav_lock:
                body = render(calendar)
        except Exception:
            return self.send_error(502, "Error de lectura de iCloud")
        self.send_response(200)
        self.send_header("Content-Type", "text/calendar; charset=utf-8")
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    user = input("Correo de la cuenta de Apple: ").strip()
    with caldav.DAVClient(url="https://caldav.icloud.com/", username=user,
                          password=getpass.getpass("Contraseña específica de app: "),
                          timeout=30) as client:
        try:
            calendars = client.principal().calendars()
            names = [c.get_display_name() for c in calendars]
        except Exception:
            raise SystemExit("No se pudo acceder a iCloud. Revisa la conexión y las credenciales.") from None
        for i, name in enumerate(names, 1):
            print(i, name)
        choices = input("Números de calendarios que quieres mostrar (separados por espacios): ").split()
        selected = {}
        for i, calendar in enumerate(calendars, 1):
            if str(i) in choices:
                key = hashlib.sha256(str(calendar.url).encode()).hexdigest()[:16]
                selected["/icloud/" + key] = calendar
                print(names[i - 1], "→", "icloud:" + key)
        if not selected:
            raise SystemExit("Sin calendarios seleccionados.")
        handler = functools.partial(LocalHandler, directory=str(Path(__file__).parent.resolve()))
        with ThreadingHTTPServer(("127.0.0.1", 8080), handler) as server:
            server.selected = selected
            server.dav_lock = threading.Lock()
            print("Panel en http://127.0.0.1:8080")
            server.serve_forever()


if __name__ == "__main__":
    main()
