import os
import sys
import json
import io
import zipfile
import shutil
import socket
import threading
import time
import tempfile

from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path


BASE_DIR = Path(__file__).parent.resolve()
WEB_DIR = BASE_DIR / "web"
DISTRIB_DIR = BASE_DIR / "distrib"

CENTRAL_PORT = 8080
WS_PORT = 8765

ROLES = [
    "Operario Panel",
    "Operario Aerogenerador",
    "Técnico",
    "Programador",
    "Distribuidor",
]

ARCHIVOS_AGENTE = [
    "agente.py",
    "agente_gui.py",
    "region_config.py",
    "acciones.py",
    "matcher.py",
    "trigger_engine.py",
    "requirements.txt",
]


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"


LOCAL_IP = get_local_ip()


def generar_readme_rol(rol):
    lineas = [
        f"=== {rol.upper()} - Vientos Sin Fronteras ===",
        "",
        f"Servidor Central: {LOCAL_IP}:{WS_PORT}",
        "",
        "INSTALACION:",
        "1. Instalar Python 3.10+ (marcar 'Add to PATH')",
        "2. Click derecho en setup_rol.ps1 -> Ejecutar como Administrador",
        "",
        "PARA CONFIGURAR (primera vez):",
        f"   python agente.py --gui --rol \"{rol}\" --server {LOCAL_IP}",
        "",
        "PARA INICIAR:",
        f"   python agente.py --start --rol \"{rol}\" --server {LOCAL_IP}",
        "",
        "Para ver esta PC en la Central:",
        f"   http://{LOCAL_IP}:{CENTRAL_PORT}",
    ]
    return "\n".join(lineas)


def generar_zip_rol(rol):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for archivo in ARCHIVOS_AGENTE:
            path = BASE_DIR / archivo
            if path.exists():
                z.write(path, archivo)

        config_json = {
            "rol": rol,
            "monitor_idx": 0,
            "server_host": LOCAL_IP,
            "server_port": WS_PORT,
            "regiones": [],
            "hotkeys": {},
        }
        z.writestr("config_rol.json", json.dumps(config_json, indent=2))

        readme = generar_readme_rol(rol)
        z.writestr("README.txt", readme)

        setup_ps1 = BASE_DIR / "setup_rol.ps1"
        if setup_ps1.exists():
            z.write(setup_ps1, "setup_rol.ps1")

        z.writestr("central_info.txt",
            f"Servidor Central: {LOCAL_IP}:{WS_PORT}\n"
            f"Panel Web: http://{LOCAL_IP}:{CENTRAL_PORT}\n"
        )

    buf.seek(0)
    return buf


class SetupHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        self.static_dir = str(WEB_DIR)
        super().__init__(*args, directory=self.static_dir, **kwargs)

    def do_GET(self):
        if self.path == "/":
            self.path = "/index.html"
            return super().do_GET()

        if self.path.startswith("/zip/"):
            rol_name = self.path[5:].replace("+", " ").replace("%20", " ")
            for rol in ROLES:
                if rol.lower().replace(" ", "_") == rol_name.lower().replace(" ", "_") or rol == rol_name:
                    try:
                        buf = generar_zip_rol(rol)
                        self.send_response(200)
                        self.send_header("Content-Type", "application/zip")
                        safe_name = rol.replace(" ", "_")
                        self.send_header("Content-Disposition", f'attachment; filename="{safe_name}.zip"')
                        self.send_header("Content-Length", str(len(buf.getvalue())))
                        self.end_headers()
                        self.wfile.write(buf.getvalue())
                        return
                    except Exception as e:
                        self.send_error(500, f"Error generando ZIP: {e}")
                        return
            self.send_error(404, f"Rol '{rol_name}' no encontrado")
            return

        if self.path == "/info":
            conexiones = []
            if hasattr(self.server, "central_ref"):
                central = self.server.central_ref
                for rol in ROLES:
                    conectado = rol in central.agent_panels and central.agent_panels[rol].connected
                    conexiones.append({"rol": rol, "conectado": conectado})
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({
                "server": LOCAL_IP,
                "ws_port": WS_PORT,
                "http_port": CENTRAL_PORT,
                "roles": ROLES,
                "conexiones": conexiones,
            }).encode())
            return

        return super().do_GET()

    def log_message(self, format, *args):
        print(f"[web] {self.client_address[0]} - {format % args}")


def generar_zip_todos_los_roles():
    for rol in ROLES:
        safe = rol.replace(" ", "_")
        path = DISTRIB_DIR / f"{safe}.zip"
        buf = generar_zip_rol(rol)
        with open(path, "wb") as f:
            f.write(buf.getvalue())
        print(f"[distrib] Generado: {path.name}")


def run_server(central_ref=None, port=CENTRAL_PORT):
    server = HTTPServer(("0.0.0.0", port), SetupHandler)
    server.central_ref = central_ref
    print(f"[web] Servidor de instalación: http://{LOCAL_IP}:{port}")
    print(f"[web] Comparte esta URL con los otros roles")
    server.serve_forever()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Servidor Web de Instalación")
    parser.add_argument("--port", type=int, default=CENTRAL_PORT, help="Puerto HTTP")
    parser.add_argument("--generate-zips", action="store_true", help="Solo generar ZIPs y salir")
    parser.add_argument("--central", help="IP del servidor central (default: auto)")
    args = parser.parse_args()

    global LOCAL_IP
    if args.central:
        LOCAL_IP = args.central

    if args.generate_zips:
        generar_zip_todos_los_roles()
        print(f"[distrib] ZIPs generados en: {DISTRIB_DIR}")
        return

    generar_zip_todos_los_roles()
    print(f"[web] Servidor listo en http://{LOCAL_IP}:{args.port}")
    run_server(port=args.port)


if __name__ == "__main__":
    main()
