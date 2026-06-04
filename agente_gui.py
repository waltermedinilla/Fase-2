import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, colorchooser, filedialog
import threading
import time
import os
import json

import mss
from PIL import Image, ImageTk, ImageDraw
import numpy as np

from region_config import Config, Region


CANVAS_W = 900
CANVAS_H = 620


class AgentGUI:
    def __init__(self, config_path="config_rol.json"):
        self.config_path = config_path
        self.config = Config.load(config_path)

        self.root = tk.Tk()
        self.root.title(f"Agente - Configuración ({self.config.rol or 'Sin rol'})")
        self.root.geometry("1300x750")

        self.sct = mss.mss()
        monitor_count = len(self.sct.monitors) - 1
        self.mon_idx = min(self.config.monitor_idx, monitor_count - 1)
        self.monitor = self.sct.monitors[self.mon_idx + 1]
        self.config.monitor_idx = self.mon_idx
        self.config.monitor_left = self.monitor["left"]
        self.config.monitor_top = self.monitor["top"]

        self.screenshot_raw = None
        self.screenshot_pil = None
        self.screenshot_tk = None
        self.scale = 1.0
        self.offset_x = 0
        self.offset_y = 0

        self.drawing = False
        self.rect_start = None
        self.draw_rect_id = None
        self.selected_region = None

        self.capture_running = True
        self.template_dir = "templates"
        os.makedirs(self.template_dir, exist_ok=True)

        self._build_ui()
        self._refresh_monitors()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        top_frame = ttk.Frame(self.root)
        top_frame.pack(fill="x", padx=5, pady=5)

        ttk.Label(top_frame, text="Rol:").pack(side="left")
        self.rol_var = tk.StringVar(value=self.config.rol)
        self.rol_entry = ttk.Entry(top_frame, textvariable=self.rol_var, width=20)
        self.rol_entry.pack(side="left", padx=5)

        ttk.Label(top_frame, text="Monitor:").pack(side="left", padx=(15, 0))
        self.monitor_var = tk.IntVar(value=self.mon_idx)
        self.monitor_combo = ttk.Combobox(
            top_frame, textvariable=self.monitor_var, width=5, state="readonly"
        )
        self.monitor_combo.pack(side="left", padx=5)
        self.monitor_combo.bind("<<ComboboxSelected>>", self._on_monitor_change)

        ttk.Label(top_frame, text="Servidor:").pack(side="left", padx=(15, 0))
        self.server_var = tk.StringVar(value=self.config.server_host)
        ttk.Entry(top_frame, textvariable=self.server_var, width=15).pack(side="left", padx=5)
        ttk.Label(top_frame, text=":").pack(side="left")
        self.port_var = tk.IntVar(value=self.config.server_port)
        ttk.Entry(top_frame, textvariable=self.port_var, width=6).pack(side="left", padx=2)

        ttk.Button(top_frame, text="Guardar Config", command=self._save_config).pack(side="right", padx=5)
        ttk.Button(top_frame, text="Iniciar", command=self._start_agent).pack(side="right", padx=5)

        panes = ttk.PanedWindow(self.root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=5, pady=5)

        left_frame = ttk.Frame(panes)
        panes.add(left_frame, weight=3)

        self.canvas_frame = ttk.LabelFrame(left_frame, text="Vista previa - Arrastra para crear regiones")
        self.canvas_frame.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(self.canvas_frame, bg="#2b2b2b", width=CANVAS_W, height=CANVAS_H)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<Button-3>", self._on_right_click)

        right_frame = ttk.Frame(panes, width=320)
        panes.add(right_frame, weight=1)
        try:
            panes.pane(right_frame, width=320)
        except Exception:
            pass

        self.list_frame = ttk.LabelFrame(right_frame, text="Regiones")
        self.list_frame.pack(fill="both", expand=True, pady=(0, 5))

        list_btn_frame = ttk.Frame(self.list_frame)
        list_btn_frame.pack(fill="x", padx=3, pady=2)
        ttk.Button(list_btn_frame, text="+ Región", command=self._add_region_dialog).pack(side="left", padx=2)
        ttk.Button(list_btn_frame, text="- Eliminar", command=self._delete_selected).pack(side="left", padx=2)
        ttk.Button(list_btn_frame, text="Subir", command=self._move_up).pack(side="left", padx=2)
        ttk.Button(list_btn_frame, text="Bajar", command=self._move_down).pack(side="left", padx=2)

        self.region_listbox = tk.Listbox(self.list_frame, height=12)
        self.region_listbox.pack(fill="both", expand=True, padx=3, pady=3)
        self.region_listbox.bind("<<ListboxSelect>>", self._on_region_select)

        self.prop_frame = ttk.LabelFrame(right_frame, text="Propiedades")
        self.prop_frame.pack(fill="x", pady=(0, 5), padx=2)
        self.prop_labels = {}
        self._build_properties()

        btn_frame = ttk.Frame(right_frame)
        btn_frame.pack(fill="x", padx=2)
        ttk.Button(btn_frame, text="Capturar Template", command=self._capture_template).pack(fill="x", pady=1)
        ttk.Button(btn_frame, text="Configurar Acción Match", command=self._config_action_match).pack(fill="x", pady=1)
        ttk.Button(btn_frame, text="Configurar Acción No-Match", command=self._config_action_mismatch).pack(fill="x", pady=1)

        self._refresh_region_list()

    def _build_properties(self):
        fields = [
            ("Nombre:", "nombre"),
            ("Tipo:", "tipo"),
            ("X:", "x"),
            ("Y:", "y"),
            ("W:", "w"),
            ("H:", "h"),
            ("Trigger type:", "trigger_type"),
            ("Threshold:", "trigger_threshold"),
            ("Texto target:", "texto_target"),
            ("Cooldown (ms):", "cooldown_ms"),
            ("Enviar a Central:", "send_to_central"),
        ]
        for label, key in fields:
            f = ttk.Frame(self.prop_frame)
            f.pack(fill="x", padx=3, pady=1)
            ttk.Label(f, text=label, width=16, anchor="e").pack(side="left")
            v = tk.StringVar(value="")
            ttk.Entry(f, textvariable=v, state="readonly").pack(side="left", fill="x", expand=True)
            self.prop_labels[key] = v

    def _update_properties(self, region):
        if not region:
            for v in self.prop_labels.values():
                v.set("")
            return
        self.prop_labels["nombre"].set(region.nombre)
        self.prop_labels["tipo"].set(region.tipo)
        self.prop_labels["x"].set(str(region.x))
        self.prop_labels["y"].set(str(region.y))
        self.prop_labels["w"].set(str(region.w))
        self.prop_labels["h"].set(str(region.h))
        self.prop_labels["trigger_type"].set(region.trigger_type)
        self.prop_labels["trigger_threshold"].set(str(region.trigger_threshold))
        self.prop_labels["texto_target"].set(region.texto_target or "")
        self.prop_labels["cooldown_ms"].set(str(region.cooldown_ms))
        self.prop_labels["send_to_central"].set(str(region.send_to_central))

    def _refresh_monitors(self):
        monitors = self.sct.monitors[1:]
        self.monitor_combo["values"] = [f"{i} ({m['width']}x{m['height']})" for i, m in enumerate(monitors)]
        self.monitor_combo.current(self.mon_idx)

    def _on_monitor_change(self, event):
        self.mon_idx = self.monitor_var.get()
        self.monitor = self.sct.monitors[self.mon_idx + 1]
        self.config.monitor_idx = self.mon_idx
        self.config.monitor_left = self.monitor["left"]
        self.config.monitor_top = self.monitor["top"]
        self._capture_screenshot()

    def _capture_screenshot(self):
        try:
            img = self.sct.grab(self.monitor)
            self.screenshot_raw = Image.frombytes("RGB", img.size, img.rgb)
            self._update_canvas()
        except Exception as e:
            print(f"Error capturando: {e}")

    def _update_canvas(self):
        if self.screenshot_raw is None:
            return

        cw = self.canvas.winfo_width() or CANVAS_W
        ch = self.canvas.winfo_height() or CANVAS_H
        iw, ih = self.screenshot_raw.size

        scale_x = cw / iw
        scale_y = ch / ih
        self.scale = min(scale_x, scale_y, 1.0)

        new_w = int(iw * self.scale)
        new_h = int(ih * self.scale)
        resized = self.screenshot_raw.resize((new_w, new_h), Image.LANCZOS)

        self.offset_x = (cw - new_w) // 2
        self.offset_y = (ch - new_h) // 2

        self.screenshot_pil = resized.copy()
        draw = ImageDraw.Draw(resized)
        for r in self.config.regiones:
            rx = self.offset_x + int(r.x * self.scale)
            ry = self.offset_y + int(r.y * self.scale)
            rw = max(1, int(r.w * self.scale))
            rh = max(1, int(r.h * self.scale))
            color = "#00ff00" if r.tipo == "monitor" else "#ff8800" if r.tipo == "trigger" else "#ff0000"
            draw.rectangle([rx, ry, rx + rw, ry + rh], outline=color, width=2)
            draw.text((rx + 2, ry + 2), r.nombre, fill=color)

        self.screenshot_tk = ImageTk.PhotoImage(resized)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2, image=self.screenshot_tk)
        self.canvas.lower("all")

    def _canvas_to_screen(self, cx, cy):
        sx = int((cx - self.offset_x) / self.scale)
        sy = int((cy - self.offset_y) / self.scale)
        return sx, sy

    def _screen_to_canvas(self, sx, sy):
        cx = self.offset_x + int(sx * self.scale)
        cy = self.offset_y + int(sy * self.scale)
        return cx, cy

    def _on_mouse_down(self, event):
        self.drawing = True
        self.rect_start = (event.x, event.y)
        self.draw_rect_id = self.canvas.create_rectangle(
            event.x, event.y, event.x, event.y,
            outline="#ffff00", width=2, dash=(4, 2)
        )

    def _on_mouse_drag(self, event):
        if self.drawing and self.draw_rect_id:
            self.canvas.coords(self.draw_rect_id, self.rect_start[0], self.rect_start[1], event.x, event.y)

    def _on_mouse_up(self, event):
        if not self.drawing:
            return
        self.drawing = False
        if self.draw_rect_id:
            self.canvas.delete(self.draw_rect_id)
            self.draw_rect_id = None

        x1, y1 = self.rect_start
        x2, y2 = event.x, event.y
        if abs(x2 - x1) < 5 or abs(y2 - y1) < 5:
            return  # too small

        sx1, sy1 = self._canvas_to_screen(min(x1, x2), min(y1, y2))
        sx2, sy2 = self._canvas_to_screen(max(x1, x2), max(y1, y2))

        self._show_new_region_dialog(min(sx1, sx2), min(sy1, sy2), abs(sx2 - sx1), abs(sy2 - sy1))

    def _show_new_region_dialog(self, x, y, w, h):
        dialog = tk.Toplevel(self.root)
        dialog.title("Nueva Región")
        dialog.geometry("350x250")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Nombre:").pack(padx=10, pady=(10, 0), anchor="w")
        nombre_var = tk.StringVar(value=f"region_{len(self.config.regiones) + 1}")
        ttk.Entry(dialog, textvariable=nombre_var).pack(fill="x", padx=10)

        ttk.Label(dialog, text="Tipo:").pack(padx=10, pady=(5, 0), anchor="w")
        tipo_var = tk.StringVar(value="monitor")
        tipo_combo = ttk.Combobox(dialog, textvariable=tipo_var, values=["monitor", "trigger", "action_click", "action_type"], state="readonly")
        tipo_combo.pack(fill="x", padx=10)

        info = ttk.Label(dialog, text=f"Pos: ({x}, {y})  Tam: {w}x{h}", font=("", 9))
        info.pack(pady=10)

        def confirm():
            region = Region(
                nombre=nombre_var.get(),
                x=x, y=y, w=w, h=h,
                tipo=tipo_var.get(),
            )
            self.config.add_region(region)
            self._refresh_region_list()
            self._update_canvas()
            dialog.destroy()

        ttk.Button(dialog, text="Agregar", command=confirm).pack(pady=10)

    def _on_right_click(self, event):
        sx, sy = self._canvas_to_screen(event.x, event.y)
        for r in self.config.regiones:
            if r.x <= sx <= r.x + r.w and r.y <= sy <= r.y + r.h:
                self.selected_region = r
                self._select_in_list(r.nombre)
                menu = tk.Menu(self.root, tearoff=0)
                menu.add_command(label="Editar", command=lambda: self._edit_region(r))
                menu.add_command(label="Capturar Template", command=self._capture_template)
                menu.add_command(label="Eliminar", command=lambda: self._delete_region(r))
                menu.tk_popup(event.x_root, event.y_root)
                break

    def _add_region_dialog(self):
        self._show_new_region_dialog(100, 100, 200, 50)

    def _delete_selected(self):
        sel = self.region_listbox.curselection()
        if sel:
            idx = sel[0]
            if 0 <= idx < len(self.config.regiones):
                self.config.remove_region(self.config.regiones[idx].nombre)
                self._refresh_region_list()
                self._update_canvas()

    def _delete_region(self, region):
        self.config.remove_region(region.nombre)
        self._refresh_region_list()
        self._update_canvas()

    def _edit_region(self, region):
        self.selected_region = region
        self._select_in_list(region.nombre)
        self._update_properties(region)

    def _select_in_list(self, nombre):
        for i, r in enumerate(self.config.regiones):
            if r.nombre == nombre:
                self.region_listbox.selection_clear(0, tk.END)
                self.region_listbox.selection_set(i)
                self.region_listbox.activate(i)
                break

    def _move_up(self):
        sel = self.region_listbox.curselection()
        if sel and sel[0] > 0:
            idx = sel[0]
            self.config.regiones[idx], self.config.regiones[idx - 1] = \
                self.config.regiones[idx - 1], self.config.regiones[idx]
            self._refresh_region_list()
            self.region_listbox.selection_set(idx - 1)
            self._update_canvas()

    def _move_down(self):
        sel = self.region_listbox.curselection()
        if sel and sel[0] < len(self.config.regiones) - 1:
            idx = sel[0]
            self.config.regiones[idx], self.config.regiones[idx + 1] = \
                self.config.regiones[idx + 1], self.config.regiones[idx]
            self._refresh_region_list()
            self.region_listbox.selection_set(idx + 1)
            self._update_canvas()

    def _on_region_select(self, event):
        sel = self.region_listbox.curselection()
        if sel:
            idx = sel[0]
            if 0 <= idx < len(self.config.regiones):
                self.selected_region = self.config.regiones[idx]
                self._update_properties(self.selected_region)

    def _refresh_region_list(self):
        self.region_listbox.delete(0, tk.END)
        for r in self.config.regiones:
            self.region_listbox.insert(tk.END, f"{r.nombre} ({r.tipo})")

    def _capture_template(self):
        if not self.selected_region:
            messagebox.showinfo("Info", "Selecciona una región primero")
            return
        r = self.selected_region
        try:
            mon = {
                "left": self.monitor["left"] + r.x,
                "top": self.monitor["top"] + r.y,
                "width": r.w,
                "height": r.h,
            }
            img = self.sct.grab(mon)
            pil_img = Image.frombytes("RGB", img.size, img.rgb)
            fname = f"{r.nombre}.png"
            fpath = os.path.join(self.template_dir, fname)
            pil_img.save(fpath)
            r.template_path = fpath
            r.trigger_type = "template"
            messagebox.showinfo("OK", f"Template guardado: {fpath}")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo capturar: {e}")

    def _config_action_match(self):
        if not self.selected_region:
            messagebox.showinfo("Info", "Selecciona una región primero")
            return
        r = self.selected_region
        accion = self._ask_action("Acción al coincidir (MATCH)")
        if accion is not None:
            r.action_on_match = accion
            messagebox.showinfo("OK", f"Acción MATCH configurada: {accion.get('tipo')}")

    def _config_action_mismatch(self):
        if not self.selected_region:
            messagebox.showinfo("Info", "Selecciona una región primero")
            return
        r = self.selected_region
        accion = self._ask_action("Acción al NO coincidir (MISMATCH)")
        if accion is not None:
            r.action_on_mismatch = accion
            messagebox.showinfo("OK", f"Acción MISMATCH configurada: {accion.get('tipo')}")

    def _ask_action(self, title):
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.geometry("350x280")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Tipo de acción:").pack(padx=10, pady=(10, 0), anchor="w")
        tipo_var = tk.StringVar(value="click")
        tipo_combo = ttk.Combobox(
            dialog, textvariable=tipo_var,
            values=["click", "type", "hotkey", "press", "mover", "esperar", "scroll"],
            state="readonly"
        )
        tipo_combo.pack(fill="x", padx=10)

        ttk.Label(dialog, text="X (para click/mover):").pack(padx=10, pady=(5, 0), anchor="w")
        x_var = tk.StringVar(value="0")
        ttk.Entry(dialog, textvariable=x_var).pack(fill="x", padx=10)

        ttk.Label(dialog, text="Y (para click/mover):").pack(padx=10, pady=(2, 0), anchor="w")
        y_var = tk.StringVar(value="0")
        ttk.Entry(dialog, textvariable=y_var).pack(fill="x", padx=10)

        ttk.Label(dialog, text="Texto / Teclas:").pack(padx=10, pady=(2, 0), anchor="w")
        val_var = tk.StringVar(value="")
        ttk.Entry(dialog, textvariable=val_var).pack(fill="x", padx=10)

        def confirm():
            tipo = tipo_var.get()
            accion = {"tipo": tipo}
            if tipo in ("click", "mover"):
                accion["x"] = int(x_var.get())
                accion["y"] = int(y_var.get())
            elif tipo == "type":
                accion["texto"] = val_var.get()
            elif tipo == "hotkey":
                accion["teclas"] = [v.strip() for v in val_var.get().split("+")]
            elif tipo == "press":
                accion["tecla"] = val_var.get()
            elif tipo == "esperar":
                try:
                    accion["segundos"] = float(val_var.get())
                except ValueError:
                    accion["segundos"] = 0.5
            dialog.destroy()
            self._action_result = accion

        self._action_result = None
        ttk.Button(dialog, text="Confirmar", command=confirm).pack(pady=10)
        self.root.wait_window(dialog)
        return self._action_result

    def _save_config(self):
        self.config.rol = self.rol_var.get()
        self.config.server_host = self.server_var.get()
        self.config.server_port = self.port_var.get()
        self.config.save(self.config_path)
        messagebox.showinfo("OK", f"Configuración guardada en {self.config_path}")

    def _start_agent(self):
        self._save_config()
        self.capture_running = False
        self.root.destroy()
        from agente import AgentClient
        client = AgentClient(self.config)
        print(f"[agente] Iniciando agente: {self.config.rol}")
        try:
            client.start()
        except KeyboardInterrupt:
            client.stop()

    def _on_close(self):
        self.capture_running = False
        self.root.destroy()

    def run(self):
        self._capture_screenshot()

        def capture_loop():
            while self.capture_running:
                self._capture_screenshot()
                time.sleep(1)

        threading.Thread(target=capture_loop, daemon=True).start()
        self.root.mainloop()


def run_gui(config_path="config_rol.json"):
    app = AgentGUI(config_path)
    app.run()
