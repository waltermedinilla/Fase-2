import json
import os
import time


ESTADOS_TAREA = ["pendiente", "lista", "en_progreso", "completada", "fallida"]


class Tarea:
    def __init__(self, id, rol, descripcion, depends_on=None, **kwargs):
        self.id = id
        self.rol = rol
        self.descripcion = descripcion
        self.depends_on = depends_on or []
        self.estado = "pendiente"
        self.resultado = None
        self.datos_publicados = {}
        self.timestamp_inicio = None
        self.timestamp_fin = None
        self.etapa = ""
        self.criterios = kwargs.get("criterios", {})
        self.accion_sugerida = kwargs.get("accion_sugerida", None)

    def to_dict(self):
        return {
            "id": self.id,
            "rol": self.rol,
            "etapa": self.etapa,
            "descripcion": self.descripcion,
            "accion_sugerida": self.accion_sugerida,
            "depends_on": self.depends_on,
            "estado": self.estado,
            "resultado": self.resultado,
            "datos_publicados": self.datos_publicados,
            "timestamp_inicio": self.timestamp_inicio,
            "timestamp_fin": self.timestamp_fin,
        }


class CoordinationEngine:
    def __init__(self, config_path="config/pipeline_config.json"):
        self.config_path = config_path
        self.tareas = []
        self.datos_roles = {}
        self.event_log = []
        self._listeners = []
        self._load_config()

    def _load_config(self):
        if not os.path.exists(self.config_path):
            self._crear_ejemplo()
            return
        with open(self.config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.tareas = []
        known_fields = {"id", "rol", "descripcion", "depends_on", "criterios", "accion_sugerida"}
        for t in data.get("pipeline", []):
            filtered = {k: v for k, v in t.items() if k in known_fields}
            tarea = Tarea(**filtered)
            tarea.etapa = t.get("etapa", "")
            self.tareas.append(tarea)

    def _crear_ejemplo(self):
        ejemplo = {
            "pipeline": [
                {
                    "id": "panel_leer_estado",
                    "rol": "Operario Panel",
                    "descripcion": "Leer estado inicial del panel (viento, energía, transformador, alertas)",
                    "depends_on": [],
                    "criterios": {"lectura_ok": True},
                },
                {
                    "id": "tecnico_configurar_transformador",
                    "rol": "Técnico",
                    "descripcion": "Configurar transformador según manuales y fichas técnicas",
                    "depends_on": ["panel_leer_estado"],
                    "criterios": {"configuracion_correcta": True},
                },
                {
                    "id": "programador_activar_subestacion",
                    "rol": "Programador",
                    "descripcion": "Activar la subestación",
                    "depends_on": ["tecnico_configurar_transformador"],
                },
                {
                    "id": "programador_iniciar_aerogeneradores",
                    "rol": "Programador",
                    "descripcion": "Poner en funcionamiento los aerogeneradores usando el modelo ML",
                    "depends_on": ["programador_activar_subestacion"],
                },
                {
                    "id": "aerogenerador_ajustar_direccion",
                    "rol": "Operario Aerogenerador",
                    "descripcion": "Controlar dirección de aerogeneradores (reconocimiento de gestos)",
                    "depends_on": ["programador_iniciar_aerogeneradores"],
                },
                {
                    "id": "programador_ajustar_energia",
                    "rol": "Programador",
                    "descripcion": "Ajustar la cantidad de energía disponible",
                    "depends_on": ["aerogenerador_ajustar_direccion"],
                },
                {
                    "id": "distribuidor_repartir_energia",
                    "rol": "Distribuidor",
                    "descripcion": "Repartir energía entre las distintas zonas de la ciudad",
                    "depends_on": ["programador_ajustar_energia"],
                },
                {
                    "id": "panel_monitorear_alertas",
                    "rol": "Operario Panel",
                    "descripcion": "Monitorear alertas y reemplazar transformadores si sobrecarga",
                    "depends_on": ["distribuidor_repartir_energia"],
                    "criterios": {"loop": True},
                },
            ]
        }
        os.makedirs(os.path.dirname(self.config_path) or ".", exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(ejemplo, f, indent=2, ensure_ascii=False)
        print(f"[coordinacion] Ejemplo creado: {self.config_path}")
        for t in ejemplo["pipeline"]:
            self.tareas.append(Tarea(**t))

    def add_listener(self, callback):
        self._listeners.append(callback)

    def _notify(self, event_type, data):
        for cb in self._listeners:
            try:
                cb(event_type, data)
            except Exception as e:
                print(f"[coordinacion] Error en listener: {e}")

    def get_tareas_por_rol(self, rol):
        return [t for t in self.tareas if t.rol == rol]

    def get_tareas_listas(self, rol=None):
        result = [t for t in self.tareas if t.estado == "lista" and self._deps_met(t)]
        if rol:
            result = [t for t in result if t.rol == rol]
        return result

    def get_tarea_actual(self, rol):
        pendientes = [t for t in self.tareas if t.rol == rol and t.estado in ("pendiente", "lista")]
        if pendientes:
            return pendientes[0]
        return None

    def _deps_met(self, tarea):
        for dep_id in tarea.depends_on:
            dep = self._find_tarea(dep_id)
            if dep is None or dep.estado != "completada":
                return False
        return True

    def _find_tarea(self, tarea_id):
        for t in self.tareas:
            if t.id == tarea_id:
                return t
        return None

    def on_event(self, rol, event_type, data):
        ts = time.time()
        self.event_log.append({
            "timestamp": ts,
            "rol": rol,
            "type": event_type,
            "data": data,
        })
        if len(self.event_log) > 1000:
            self.event_log = self.event_log[-500:]

        if event_type == "data_published":
            self.datos_roles[rol] = data.get("datos", {})
            self._notify("rol_data_updated", {"rol": rol, "datos": self.datos_roles[rol]})
            broadcast = data.get("broadcast", False)
            if broadcast:
                self._notify("rol_broadcast", {
                    "from": rol,
                    "datos": self.datos_roles[rol],
                    "mensaje": data.get("mensaje", ""),
                })

        elif event_type == "task_started":
            task_id = data.get("task_id")
            tarea = self._find_tarea(task_id)
            if tarea:
                tarea.estado = "en_progreso"
                tarea.timestamp_inicio = ts
                self._notify("task_updated", tarea.to_dict())

        elif event_type == "task_complete":
            task_id = data.get("task_id")
            tarea = self._find_tarea(task_id)
            if tarea:
                tarea.estado = "completada"
                tarea.timestamp_fin = ts
                tarea.resultado = data.get("resultado", "ok")
                tarea.datos_publicados = data.get("datos", {})
                self.datos_roles[rol] = {**self.datos_roles.get(rol, {}), **tarea.datos_publicados}
                self._notify("task_updated", tarea.to_dict())
                self._notify("rol_broadcast", {
                    "from": rol,
                    "task_id": task_id,
                    "datos": tarea.datos_publicados,
                })
                self._check_pipeline()
                siguiente = self._proxima_tarea_para_rol(rol)
                if siguiente:
                    self._notify("task_required", {
                        "rol": siguiente.rol,
                        "task": siguiente.to_dict(),
                        "mensaje": f"{rol} completó {tarea.id}. Ahora {siguiente.rol} debe: {siguiente.descripcion}",
                    })

        elif event_type == "task_failed":
            task_id = data.get("task_id")
            tarea = self._find_tarea(task_id)
            if tarea:
                tarea.estado = "fallida"
                tarea.timestamp_fin = ts
                tarea.resultado = data.get("razon", "error")
                self._notify("task_updated", tarea.to_dict())
                self._notify("rol_broadcast", {
                    "from": rol,
                    "task_id": task_id,
                    "error": data.get("razon", ""),
                })

    def _check_pipeline(self):
        cambios = False
        for tarea in self.tareas:
            if tarea.estado == "pendiente" and self._deps_met(tarea):
                tarea.estado = "lista"
                cambios = True
                self._notify("task_ready", tarea.to_dict())
        return cambios

    def _proxima_tarea_para_rol(self, rol):
        for t in self.tareas:
            if t.rol == rol and t.estado in ("pendiente", "lista"):
                return t
        return None

    def get_resumen(self):
        return {
            "tareas": [t.to_dict() for t in self.tareas],
            "datos_roles": self.datos_roles,
            "total_tareas": len(self.tareas),
            "completadas": sum(1 for t in self.tareas if t.estado == "completada"),
            "pendientes": sum(1 for t in self.tareas if t.estado == "pendiente"),
            "en_progreso": sum(1 for t in self.tareas if t.estado == "en_progreso"),
        }
