import asyncio
import json
import threading
import time
import io
import base64
import queue
import os
import socket

import websockets
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk

from coordinacion import CoordinationEngine

WEB_SERVER_PORT = 8080


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"


ROLES = [
    "Operario Panel", "Operario Aerogenerador", "Técnico",
    "Programador", "Distribuidor"
]


class AgentPanel:
    def __init__(self, parent, rol_name, row, col, central):
        self.rol_name = rol_name
        self.central = central
        self.connected = False
        self.last_readings = {}
        self.last_screenshot = None

        self.frame = ttk.LabelFrame(parent, text=f"{rol_name} (desconectado)")
        self.frame.grid(row=row, column=col, padx=3, pady=3, sticky="nsew")
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=3)
        self.frame.rowconfigure(1, weight=1)

        self.screenshot_label = tk.Label(self.frame, bg="#1a1a1a", text="Esperando...", fg="#666")
        self.screenshot_label.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
        self.screenshot_label.bind("<Button-1>", self._on_click)

        readings_frame = ttk.Frame(self.frame)
        readings_frame.grid(row=1, column=0, sticky="nsew", padx=2, pady=2)

        self.readings_text = tk.Text(readings_frame, height=6, width=30, font=("Consolas", 9), state="disabled")
        scroll = ttk.Scrollbar(readings_frame, orient="vertical", command=self.readings_text.yview)
        self.readings_text.configure(yscrollcommand=scroll.set)
        self.readings_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def update_connection(self, connected):
        self.connected = connected
        status = "conectado" if connected else "desconectado"
        color = "#2d5" if connected else "#d55"
        self.frame.configure(text=f"{self.rol_name} ({status})")
        self.frame.configure(labelforeground=color)

    def update_readings(self, data):
        self.last_readings = data
        self.readings_text.configure(state="normal")
        self.readings_text.delete("1.0", tk.END)
        for k, v in data.items():
            self.readings_text.insert(tk.END, f"{k}: {v}\n")
        self.readings_text.configure(state="disabled")

    def update_screenshot(self, b64_data):
        try:
            img_bytes = base64.b64decode(b64_data)
            pil_img = Image.open(io.BytesIO(img_bytes))
            fw = self.screenshot_label.winfo_width() or 280
            fh = self.screenshot_label.winfo_height() or 200
            if fw > 10 and fh > 10:
                pil_img.thumbnail((fw, fh), Image.LANCZOS)
            self.last_screenshot = ImageTk.PhotoImage(pil_img)
            self.screenshot_label.configure(image=self.last_screenshot, text="")
        except Exception as e:
            print(f"Error cargando screenshot {self.rol_name}: {e}")

    def _on_click(self, event):
        if not self.connected:
            return
        self.central._focus_agent(self.rol_name)


class PipelinePanel:
    COLORES = {
        "pendiente": "#555",
        "lista": "#ff8",
        "en_progreso": "#48f",
        "completada": "#2d5",
        "fallida": "#d55",
    }

    def __init__(self, parent, central):
        self.central = central
        self.frame = ttk.Frame(parent)
        self.frame.pack(fill="both", expand=True, padx=5, pady=5)

        top = ttk.Frame(self.frame)
        top.pack(fill="x")
        ttk.Label(top, text="Pipeline de Coordinación", font=("", 14, "bold")).pack(side="left")
        ttk.Button(top, text="Refrescar", command=self.refresh).pack(side="right", padx=5)
        ttk.Button(top, text="Reiniciar Pipeline", command=self._reset_pipeline).pack(side="right", padx=5)

        notas = ttk.LabelFrame(self.frame, text="Flujo del juego")
        notas.pack(fill="x", pady=(5, 0))
        ttk.Label(notas, text=(
            "Cada rol recibe datos → ejecuta tarea → publica resultado → "
            "el siguiente rol recibe los datos y continúa"
        ), wraplength=800).pack(padx=10, pady=5)

        self.columnas = ["Tarea", "Etapa", "Rol", "Estado", "Depende de", "Acción sugerida", "Datos publicados"]
        self.tree = ttk.Treeview(self.frame, columns=self.columnas, show="headings", height=12)
        for col in self.columnas:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=100, anchor="center")
        self.tree.column("Tarea", width=200)
        self.tree.column("Etapa", width=90)
        self.tree.column("Acción sugerida", width=250, anchor="w")
        self.tree.column("Datos publicados", width=150)
        self.tree.column("Resultado", width=100)
        scroll = ttk.Scrollbar(self.frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True, pady=5)
        scroll.pack(side="right", fill="y", pady=5)

        info = ttk.LabelFrame(self.frame, text="Estado por Rol")
        info.pack(fill="x", pady=(0, 5))

        self.rol_status_labels = {}
        roles_frame = ttk.Frame(info)
        roles_frame.pack(fill="x", padx=5, pady=5)
        for i, rol in enumerate(ROLES):
            lbl = ttk.Label(roles_frame, text=f"{rol}: ⏳")
            lbl.grid(row=i // 3, column=i % 3, padx=10, pady=2, sticky="w")
            self.rol_status_labels[rol] = lbl

        broadcast_frame = ttk.LabelFrame(self.frame, text="Últimos eventos")
        broadcast_frame.pack(fill="both", expand=True)

        self.event_text = tk.Text(broadcast_frame, height=6, font=("Consolas", 9), state="disabled")
        scroll_e = ttk.Scrollbar(broadcast_frame, orient="vertical", command=self.event_text.yview)
        self.event_text.configure(yscrollcommand=scroll_e.set)
        self.event_text.pack(side="left", fill="both", expand=True, padx=3, pady=3)
        scroll_e.pack(side="right", fill="y", pady=3)

    def refresh(self):
        engine = self.central.coordinacion
        if not engine:
            return

        for item in self.tree.get_children():
            self.tree.delete(item)

        for t in engine.tareas:
            estado = t.estado
            color = self.COLORES.get(estado, "#fff")
            datos_str = json.dumps(t.datos_publicados) if t.datos_publicados else "-"
            accion_str = (t.accion_sugerida or "-")[:80]
            self.tree.insert("", "end", values=(
                t.id,
                t.etapa.upper() if t.etapa else "-",
                t.rol,
                estado.upper(),
                ", ".join(t.depends_on) if t.depends_on else "-",
                accion_str,
                datos_str,
            ))
            try:
                self.tree.tag_configure(estado, background=color)
            except:
                pass

        for rol in ROLES:
            tarea = engine.get_tarea_actual(rol)
            if tarea:
                self.rol_status_labels[rol].configure(
                    text=f"{rol}: {tarea.estado.upper()} - {tarea.descripcion[:40]}"
                )
            else:
                completadas = [t for t in engine.tareas if t.rol == rol and t.estado == "completada"]
                total = len([t for t in engine.tareas if t.rol == rol])
                self.rol_status_labels[rol].configure(
                    text=f"{rol}: ✅ {len(completadas)}/{total} completadas"
                )

    def add_evento(self, texto):
        self.event_text.configure(state="normal")
        self.event_text.insert("1.0", f"{time.strftime('%H:%M:%S')} {texto}\n")
        if int(self.event_text.index("end-1c").split(".")[0]) > 100:
            self.event_text.delete("100.0", "end-1c")
        self.event_text.configure(state="disabled")

    def _reset_pipeline(self):
        if messagebox.askyesno("Reiniciar", "¿Reiniciar todas las tareas del pipeline?"):
            self.central.coordinacion = CoordinationEngine(self.central.pipeline_config)
            self.central.coordinacion.add_listener(self.central._coordination_listener)
            self.refresh()
            self.central._schedule_status("Pipeline reiniciado")


class CentralGUI:
    def __init__(self, pipeline_config="pipeline_config.json", web_port=WEB_SERVER_PORT):
        self.pipeline_config = pipeline_config
        self.coordinacion = CoordinationEngine(pipeline_config)
        self.coordinacion.add_listener(self._coordination_listener)

        self.root = tk.Tk()
        self.root.title("Central - Vientos Sin Fronteras")
        self.root.geometry("1500x950")
        self.root.minsize(1200, 700)

        self.agents = {}
        self.agent_panels = {}
        self.websocket_server = None
        self.loop = None
        self.cmd_queue = queue.Queue()
        self._broadcast_queue = queue.Queue()

        self._build_ui()
        self._start_server()
        self._start_web_server(web_port)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._process_queue)
        self.root.after(1000, self._refresh_pipeline)

    def _build_ui(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True)

        mon_tab = ttk.Frame(self.notebook)
        self.notebook.add(mon_tab, text="Monitoreo en Vivo")

        main_frame = ttk.Frame(mon_tab)
        main_frame.pack(fill="both", expand=True, padx=5, pady=5)

        grid_frame = ttk.Frame(main_frame)
        grid_frame.pack(fill="both", expand=True)
        for i in range(3):
            grid_frame.columnconfigure(i, weight=1, uniform="col")
        for i in range(2):
            grid_frame.rowconfigure(i, weight=1, uniform="row")

        positions = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1)]

        for rol, (r, c) in zip(ROLES, positions):
            panel = AgentPanel(grid_frame, rol, r, c, self)
            self.agent_panels[rol] = panel

        empty = ttk.Frame(grid_frame)
        empty.grid(row=1, column=2, sticky="nsew")

        bottom_frame = ttk.Frame(mon_tab)
        bottom_frame.pack(fill="x", padx=5, pady=(0, 5))

        global_frame = ttk.LabelFrame(bottom_frame, text="Control Global")
        global_frame.pack(fill="x")

        controls = ttk.Frame(global_frame)
        controls.pack(fill="x", padx=5, pady=5)

        ttk.Label(controls, text="Rol destino:").pack(side="left")
        self.target_var = tk.StringVar()
        self.target_combo = ttk.Combobox(
            controls, textvariable=self.target_var,
            values=ROLES, state="readonly", width=20
        )
        self.target_combo.pack(side="left", padx=5)

        ttk.Label(controls, text="Comando:").pack(side="left", padx=(10, 0))
        self.cmd_var = tk.StringVar()
        self.cmd_combo = ttk.Combobox(
            controls, textvariable=self.cmd_var,
            values=["click", "type", "hotkey", "press", "coordination_event"],
            state="readonly", width=15
        )
        self.cmd_combo.pack(side="left", padx=5)
        self.cmd_combo.set("click")

        ttk.Label(controls, text="X Y:").pack(side="left", padx=(10, 0))
        self.cx_var = tk.StringVar(value="500")
        self.cy_var = tk.StringVar(value="300")
        ttk.Entry(controls, textvariable=self.cx_var, width=5).pack(side="left", padx=2)
        ttk.Entry(controls, textvariable=self.cy_var, width=5).pack(side="left", padx=2)

        ttk.Label(controls, text="Valor:").pack(side="left", padx=(10, 0))
        self.val_var = tk.StringVar(value="")
        ttk.Entry(controls, textvariable=self.val_var, width=12).pack(side="left", padx=2)

        ttk.Button(controls, text="Enviar", command=self._send_command).pack(side="left", padx=10)

        coord_tab = ttk.Frame(self.notebook)
        self.notebook.add(coord_tab, text="Pipeline / Coordinación")

        self.pipeline_panel = PipelinePanel(coord_tab, self)

        status_frame = ttk.Frame(self.root)
        status_frame.pack(fill="x", side="bottom")

        self.status_bar = ttk.Label(status_frame, text="Iniciando servidor...", relief="sunken", anchor="w")
        self.status_bar.pack(fill="x", side="left", expand=True)

        self.coord_status = ttk.Label(status_frame, text="Pipeline: ⏳", relief="sunken", anchor="w", width=40)
        self.coord_status.pack(side="right")

    def _start_server(self):
        self.loop = asyncio.new_event_loop()

        def run_loop():
            asyncio.set_event_loop(self.loop)
            self.loop.run_until_complete(self._serve())

        threading.Thread(target=run_loop, daemon=True).start()
        self._schedule_status("Servidor WebSocket iniciado en puerto 8765")

    def _start_web_server(self, port=WEB_SERVER_PORT):
        try:
            from servidor_web import run_server as start_web
            local_ip = get_local_ip()
            t = threading.Thread(
                target=start_web,
                args=(self, port),
                daemon=True
            )
            t.start()
            self._schedule_status(
                f"Servidor web: http://{local_ip}:{port}  |  "
                f"WS: ws://{local_ip}:8765"
            )
        except Exception as e:
            print(f"[central] No se pudo iniciar servidor web: {e}")
            self._schedule_status("Web server no disponible (ejecuta servidor_web.py aparte)")

    async def _serve(self):
        async def handler(ws, path):
            remote = ws.remote_address
            print(f"[central] Nueva conexión de {remote}")
            self._schedule_status(f"Cliente conectado desde {remote}")
            rol = "desconocido"
            try:
                async for message in ws:
                    try:
                        msg = json.loads(message)
                        msg_type = msg.get("type", "")
                        if msg_type == "register":
                            rol = msg.get("rol", "desconocido")
                            pc = msg.get("pc", "")
                            self.agents[rol] = {"ws": ws, "pc": pc, "connected": True}
                            self._schedule_panel_update(rol, True)
                            self._schedule_status(f"{rol} ({pc}) conectado")
                            self._schedule_refresh_targets()
                            self._send_initial_tasks(rol)
                        elif msg_type == "readings":
                            self._schedule_readings(rol, msg.get("data", {}))
                        elif msg_type == "screenshot_thumb":
                            self._schedule_screenshot(rol, msg.get("data", ""))
                        elif msg_type == "trigger":
                            self._schedule_status(
                                f"Trigger: {rol} - {msg.get('region')} = {msg.get('event')} "
                                f"({msg.get('detail', '')})"
                            )
                        elif msg_type in ("task_started", "task_complete", "task_failed", "data_published"):
                            self._schedule_coordination_event(rol, msg_type, msg)
                            self._broadcast_to_all(msg_type, msg, exclude=rol)
                    except json.JSONDecodeError:
                        pass
            except websockets.exceptions.ConnectionClosed:
                pass
            finally:
                if rol in self.agents:
                    self.agents[rol]["connected"] = False
                    self._schedule_panel_update(rol, False)
                    self._schedule_status(f"{rol} desconectado")

        self.websocket_server = await websockets.serve(
            handler, "0.0.0.0", 8765, ping_interval=10, ping_timeout=30
        )
        await self.websocket_server.wait_closed()

    def _send_initial_tasks(self, rol):
        tareas = self.coordinacion.get_tareas_por_rol(rol)
        listas = [t.to_dict() for t in tareas if t.estado in ("lista", "pendiente")]
        if listas and rol in self.agents and self.agents[rol].get("connected"):
            msg = {"type": "pipeline_init", "rol": rol, "tareas": listas}
            ws = self.agents[rol]["ws"]
            asyncio.run_coroutine_threadsafe(ws.send(json.dumps(msg)), self.loop)

    def _broadcast_to_all(self, event_type, msg, exclude=None):
        for rol, agent in list(self.agents.items()):
            if rol == exclude:
                continue
            if agent.get("connected"):
                broadcast_msg = {
                    "type": "coordination_broadcast",
                    "from": msg.get("rol", msg.get("from", "")),
                    "event_type": event_type,
                    "data": msg,
                }
                ws = agent["ws"]
                asyncio.run_coroutine_threadsafe(
                    ws.send(json.dumps(broadcast_msg)), self.loop
                )

    def _coordination_listener(self, event_type, data):
        if event_type == "rol_broadcast":
            self._schedule_pipeline_event(
                f"📢 {data.get('from')}: {json.dumps(data.get('datos', {}))} "
                f"{data.get('mensaje', '')}"
            )
        elif event_type == "task_required":
            self._schedule_pipeline_event(
                f"➡️ Tarea para {data.get('rol')}: {data.get('task', {}).get('descripcion', '')}"
            )
        elif event_type == "task_updated":
            t = data
            self._schedule_pipeline_event(
                f"[{t.get('estado','').upper()}] {t.get('rol')} - {t.get('id')}"
            )
        elif event_type == "task_ready":
            self._schedule_pipeline_event(
                f"✅ {data.get('rol')}: {data.get('id')} lista para ejecutar"
            )
        elif event_type == "rol_data_updated":
            self._schedule_pipeline_event(
                f"📊 {data.get('rol')} publicó datos: {json.dumps(data.get('datos', {}))}"
            )

    def _schedule_coordination_event(self, rol, event_type, msg):
        self.coordinacion.on_event(rol, event_type, msg)
        self.cmd_queue.put(("pipeline_refresh", None))

    def _schedule_pipeline_event(self, texto):
        self.cmd_queue.put(("pipeline_event", texto))

    def _schedule_panel_update(self, rol, connected):
        self.cmd_queue.put(("panel_connect", (rol, connected)))

    def _schedule_readings(self, rol, data):
        self.cmd_queue.put(("readings", (rol, data)))

    def _schedule_screenshot(self, rol, b64):
        self.cmd_queue.put(("screenshot", (rol, b64)))

    def _schedule_status(self, text):
        self.cmd_queue.put(("status", text))

    def _schedule_refresh_targets(self):
        self.cmd_queue.put(("refresh_targets", None))

    def _refresh_pipeline(self):
        if hasattr(self, 'pipeline_panel'):
            self.pipeline_panel.refresh()
        resumen = self.coordinacion.get_resumen()
        self.coord_status.configure(
            text=f"Pipeline: {resumen['completadas']}/{resumen['total_tareas']} tareas "
                 f"({resumen['en_progreso']} en curso)"
        )
        self.root.after(2000, self._refresh_pipeline)

    def _process_queue(self):
        try:
            while True:
                cmd, data = self.cmd_queue.get_nowait()
                if cmd == "panel_connect":
                    rol, connected = data
                    if rol in self.agent_panels:
                        self.agent_panels[rol].update_connection(connected)
                elif cmd == "readings":
                    rol, d = data
                    if rol in self.agent_panels:
                        self.agent_panels[rol].update_readings(d)
                elif cmd == "screenshot":
                    rol, b64 = data
                    if rol in self.agent_panels:
                        self.agent_panels[rol].update_screenshot(b64)
                elif cmd == "status":
                    self.status_bar.configure(text=str(data))
                elif cmd == "refresh_targets":
                    connected = [r for r, p in self.agent_panels.items() if p.connected]
                    self.target_combo["values"] = connected
                    if connected and self.target_var.get() not in connected:
                        self.target_var.set(connected[0])
                elif cmd == "pipeline_refresh":
                    self.pipeline_panel.refresh()
                elif cmd == "pipeline_event":
                    self.pipeline_panel.add_evento(str(data))
        except queue.Empty:
            pass
        self.root.after(100, self._process_queue)

    def _send_command(self):
        target = self.target_var.get()
        if not target or target not in self.agent_panels or not self.agent_panels[target].connected:
            messagebox.showwarning("Atención", "Rol no conectado")
            return

        cmd_type = self.cmd_var.get()
        msg = {"type": cmd_type}

        if cmd_type == "coordination_event":
            event_type = self.cmd_combo.get()
            msg = {
                "type": event_type,
                "task_id": self.val_var.get(),
                "resultado": "ok",
                "datos": {},
            }
        elif cmd_type == "click":
            try:
                msg["x"] = int(self.cx_var.get())
                msg["y"] = int(self.cy_var.get())
            except ValueError:
                messagebox.showerror("Error", "X e Y deben ser números")
                return
        elif cmd_type == "type":
            msg["text"] = self.val_var.get()
        elif cmd_type == "hotkey":
            msg["keys"] = [v.strip() for v in self.val_var.get().split("+")]
        elif cmd_type == "press":
            msg["key"] = self.val_var.get()

        self._send_to_agent(target, msg)
        self._schedule_status(f"Comando {cmd_type} enviado a {target}")

    def _send_to_agent(self, rol, msg):
        if rol in self.agents and self.agents[rol].get("connected"):
            ws = self.agents[rol]["ws"]
            asyncio.run_coroutine_threadsafe(
                ws.send(json.dumps(msg)), self.loop
            )

    def _focus_agent(self, rol):
        if rol not in self.agent_panels or not self.agent_panels[rol].connected:
            return
        self._schedule_status(f"Enfocado en: {rol}")
        self.target_var.set(rol)

    def _on_close(self):
        if self.loop:
            self.loop.call_soon_threadsafe(self.loop.stop)
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    import sys
    config = "config/pipeline_config.json"
    if len(sys.argv) > 2 and sys.argv[1] == "--pipeline":
        config = sys.argv[2]
    app = CentralGUI(pipeline_config=config)
    app.run()


if __name__ == "__main__":
    main()
