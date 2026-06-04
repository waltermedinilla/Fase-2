"""Servidor HTTP para la guia web — accesible en toda la red local."""
import http.server
import socketserver
import socket
import os
import json
from urllib.parse import unquote, urlparse

PORT = 8181
BASE = os.path.dirname(os.path.abspath(__file__))
WEB_DIR    = os.path.join(BASE, "web")
DISTRIB_DIR = os.path.join(BASE, "distrib")
CONFIG_DIR  = os.path.join(BASE, "config")


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


LOCAL_IP = get_local_ip()


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        clean_path = unquote(urlparse(self.path).path)

        # ── /distrib/*.zip ──
        if clean_path.startswith("/distrib/"):
            filename = os.path.basename(clean_path[len("/distrib/"):])
            filepath = os.path.join(DISTRIB_DIR, filename)
            if os.path.isfile(filepath):
                size = os.path.getsize(filepath)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                self.send_header("Content-Length", str(size))
                self.send_header("Connection", "close")
                self.end_headers()
                with open(filepath, "rb") as f:
                    while True:
                        chunk = f.read(65536)
                        if not chunk:
                            break
                        try:
                            self.wfile.write(chunk)
                        except (BrokenPipeError, ConnectionResetError):
                            break
                print(f"  [zip] {filename} ({size} bytes)")
            else:
                available = os.listdir(DISTRIB_DIR) if os.path.isdir(DISTRIB_DIR) else []
                print(f"  [zip] no encontrado: '{filename}'. Hay: {available}")
                self.send_error(404)
            return

        # ── /info ──
        if clean_path == "/info":
            body = json.dumps({"ip": LOCAL_IP, "port": PORT}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
            return

        # ── web/ ──
        self.path = clean_path
        self.directory = WEB_DIR
        super().do_GET()

    def translate_path(self, path):
        self.directory = WEB_DIR
        return super().translate_path(path)

    def log_message(self, format, *args):
        print(f"  {self.address_string()} -> {args[0]}")


class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with ThreadedServer(("0.0.0.0", PORT), Handler) as httpd:
        print("=" * 54)
        print("  Guia Vientos sin Fronteras - Servidor activo")
        print("=" * 54)
        print(f"  Esta PC:    http://localhost:{PORT}/")
        print(f"  Red local:  http://{LOCAL_IP}:{PORT}/")
        print("=" * 54)
        print("  Compartir el link de Red local con el equipo.")
        print("  Ctrl+C para detener.\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServidor detenido.")
