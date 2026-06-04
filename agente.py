import argparse
import json
import sys
import threading
import time
import io
import base64
import os

import websocket
from PIL import Image
import numpy as np
import mss

from region_config import Config
from trigger_engine import TriggerEngine
import pytesseract


CONFIG_PATH = "config_rol.json"


def ocr_extract(img, lang="spa"):
    try:
        text = pytesseract.image_to_string(img, lang=lang, config="--psm 7")
        return text.strip()
    except Exception:
        return ""


class AgentClient:
    def __init__(self, config):
        self.config = config
        self.ws = None
        self.connected = False
        self.running = False
        self.engine = None
        self.sct = mss.mss()
        self.monitor = self.sct.monitors[config.monitor_idx + 1]
        self._readings = {}
        self._lock = threading.Lock()
        self.pipeline_tareas = []
        self.broadcast_callback = None

    def _on_message(self, ws, message):
        try:
            msg = json.loads(message)
            self._handle_command(msg)
        except Exception as e:
            print(f"[agente] Error en mensaje: {e}")

    def _on_error(self, ws, error):
        print(f"[agente] WebSocket error: {error}")

    def _on_close(self, ws, close_status_code, close_msg):
        self.connected = False
        print("[agente] Desconectado de Central")

    def _on_open(self, ws):
        self.connected = True
        print("[agente] Conectado a Central")
        ws.send(json.dumps({
            "type": "register",
            "rol": self.config.rol,
            "pc": f"PC-{self.config.rol}"
        }))

    def notify_coordination(self, event_type, task_id=None, resultado="ok", datos=None, razon=""):
        msg = {
            "type": event_type,
            "rol": self.config.rol,
            "task_id": task_id or "",
        }
        if event_type == "task_complete":
            msg["resultado"] = resultado
            msg["datos"] = datos or {}
        elif event_type == "task_failed":
            msg["razon"] = razon
        elif event_type == "data_published":
            msg["datos"] = datos or {}
            msg["broadcast"] = True
            msg["mensaje"] = f"{self.config.rol} publicó datos"
        self._send(msg)
        print(f"[coordinacion] Enviado: {event_type} task={task_id}")

    def _handle_command(self, msg):
        msg_type = msg.get("type", "")
        if msg_type == "click":
            from acciones import click
            click(msg["x"], msg["y"], msg.get("button", "left"), msg.get("clicks", 1))
        elif msg_type == "type":
            from acciones import type_text
            type_text(msg.get("text", ""))
        elif msg_type == "hotkey":
            from acciones import hotkey
            hotkey(*msg.get("keys", []))
        elif msg_type == "press":
            from acciones import press
            press(msg.get("key", ""))
        elif msg_type == "move":
            from acciones import mover_mouse
            mover_mouse(msg["x"], msg["y"])
        elif msg_type == "request_screenshot":
            self._send_screenshot(full=msg.get("full", False))
        elif msg_type == "pipeline_init":
            self.pipeline_tareas = msg.get("tareas", [])
            print(f"[coordinacion] Tareas recibidas: {len(self.pipeline_tareas)}")
            for t in self.pipeline_tareas:
                print(f"  - {t.get('id')}: {t.get('descripcion')}")
        elif msg_type == "coordination_broadcast":
            from_rol = msg.get("from", "")
            event_type = msg.get("event_type", "")
            data = msg.get("data", {})
            texto = f"[{from_rol}] {event_type}: {json.dumps(data.get('datos', {}))}"
            print(f"[coordinacion] {texto}")
            if self.broadcast_callback:
                self.broadcast_callback(from_rol, event_type, data)

    def _send_screenshot(self, full=False):
        try:
            img = self.sct.grab(self.monitor)
            pil_img = Image.frombytes("RGB", img.size, img.rgb)
            if not full:
                pil_img.thumbnail((320, 240), Image.LANCZOS)
            buf = io.BytesIO()
            pil_img.save(buf, format="JPEG", quality=65)
            b64 = base64.b64encode(buf.getvalue()).decode()
            self._send({
                "type": "screenshot_thumb" if not full else "screenshot_full",
                "rol": self.config.rol,
                "data": b64,
            })
        except Exception as e:
            print(f"[agente] Error capturando screenshot: {e}")

    def _send(self, data):
        if self.ws and self.connected:
            try:
                self.ws.send(json.dumps(data))
            except Exception:
                pass

    def _engine_callback_lectura(self, nombre, valor):
        with self._lock:
            if nombre == "__todas__":
                self._readings.update(valor)
            else:
                self._readings[nombre] = valor

    def _engine_callback_trigger(self, nombre, evento, detalle):
        self._send({
            "type": "trigger",
            "rol": self.config.rol,
            "region": nombre,
            "event": evento,
            "detail": detalle,
        })

    def _send_readings_loop(self):
        while self.running:
            if self.connected:
                with self._lock:
                    if self._readings:
                        self._send({
                            "type": "readings",
                            "rol": self.config.rol,
                            "data": dict(self._readings),
                        })
            time.sleep(1)

    def _send_screenshot_loop(self):
        while self.running:
            if self.connected:
                self._send_screenshot(full=False)
            time.sleep(2)

    def start(self):
        self.running = True

        self.engine = TriggerEngine(self.config, ocr_func=ocr_extract)
        self.engine.callback_lectura = self._engine_callback_lectura
        self.engine.callback_trigger = self._engine_callback_trigger
        self.engine.start()

        ws_url = f"ws://{self.config.server_host}:{self.config.server_port}"
        self.ws = websocket.WebSocketApp(
            ws_url,
            on_open=self._on_open,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close,
        )

        threading.Thread(target=self._send_readings_loop, daemon=True).start()
        threading.Thread(target=self._send_screenshot_loop, daemon=True).start()

        self.ws.run_forever()

    def stop(self):
        self.running = False
        if self.engine:
            self.engine.stop()
        if self.ws:
            self.ws.close()


def main():
    parser = argparse.ArgumentParser(description="Agente - Vientos Sin Fronteras")
    parser.add_argument("--config", default=CONFIG_PATH, help="Ruta al archivo de config")
    parser.add_argument("--start", action="store_true", help="Iniciar sin GUI")
    parser.add_argument("--gui", action="store_true", help="Forzar GUI")
    parser.add_argument("--rol", help="Nombre del rol")
    parser.add_argument("--server", help="Host del servidor central")
    parser.add_argument("--port", type=int, help="Puerto del servidor central")
    args = parser.parse_args()

    config = Config.load(args.config)

    if args.rol:
        config.rol = args.rol
    if args.server:
        config.server_host = args.server
    if args.port:
        config.server_port = args.port

    if args.start:
        config.save(args.config)
        print(f"[agente] Iniciando agente: {config.rol}")
        print(f"[agente] Conectando a {config.server_host}:{config.server_port}")
        client = AgentClient(config)
        try:
            client.start()
        except KeyboardInterrupt:
            client.stop()
    else:
        try:
            from agente_gui import run_gui
            run_gui(args.config)
        except ImportError as e:
            print(f"Error: {e}")
            print("Usa --start para modo sin GUI")


if __name__ == "__main__":
    main()
