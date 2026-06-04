import json
import os


class Region:
    def __init__(self, nombre, x, y, w, h, tipo="monitor", **kwargs):
        self.nombre = nombre
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.tipo = tipo

        self.ocr_lang = kwargs.get("ocr_lang", "spa")

        self.template_path = kwargs.get("template_path", None)
        self.color_target = kwargs.get("color_target", None)
        self.texto_target = kwargs.get("texto_target", None)
        self.trigger_type = kwargs.get("trigger_type", "template")
        self.trigger_threshold = kwargs.get("trigger_threshold", 0.8)
        self.cooldown_ms = kwargs.get("cooldown_ms", 2000)
        self.action_on_match = kwargs.get("action_on_match", None)
        self.action_on_mismatch = kwargs.get("action_on_mismatch", None)

        self.action_type = kwargs.get("action_type", "click")
        self.action_value = kwargs.get("action_value", "")

        self.send_to_central = kwargs.get("send_to_central", True)

    def to_dict(self):
        return self.__dict__

    @classmethod
    def from_dict(cls, d):
        return cls(**d)


class Config:
    def __init__(self, rol="", monitor_idx=0):
        self.rol = rol
        self.monitor_idx = monitor_idx
        self.monitor_left = 0
        self.monitor_top = 0
        self.regiones = []
        self.hotkeys = {}
        self.server_host = "localhost"
        self.server_port = 8765
        self.capture_interval = 0.5

    def add_region(self, region):
        self.regiones.append(region)

    def remove_region(self, nombre):
        self.regiones = [r for r in self.regiones if r.nombre != nombre]

    def get_region(self, nombre):
        for r in self.regiones:
            if r.nombre == nombre:
                return r
        return None

    def save(self, path):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump({
                "rol": self.rol,
                "monitor_idx": self.monitor_idx,
                "monitor_left": self.monitor_left,
                "monitor_top": self.monitor_top,
                "regiones": [r.to_dict() for r in self.regiones],
                "hotkeys": self.hotkeys,
                "server_host": self.server_host,
                "server_port": self.server_port,
                "capture_interval": self.capture_interval,
            }, f, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, path):
        if not os.path.exists(path):
            return cls()
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        cfg = cls(data.get("rol", ""), data.get("monitor_idx", 0))
        cfg.monitor_left = data.get("monitor_left", 0)
        cfg.monitor_top = data.get("monitor_top", 0)
        cfg.regiones = [Region.from_dict(r) for r in data.get("regiones", [])]
        cfg.hotkeys = data.get("hotkeys", {})
        cfg.server_host = data.get("server_host", "localhost")
        cfg.server_port = data.get("server_port", 8765)
        cfg.capture_interval = data.get("capture_interval", 0.5)
        return cfg
