import time
import threading

import mss
import numpy as np

from region_config import Region
from matcher import template_match, color_detect, ocr_match
from acciones import ejecutar_accion


class TriggerEngine:
    def __init__(self, config, ocr_func=None):
        self.config = config
        self.ocr_func = ocr_func
        self.running = False
        self.thread = None
        self.last_triggered = {}
        self.callback_trigger = None
        self.callback_lectura = None
        self.callback_error = None

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def _get_region_img(self, sct, region, monitor):
        mon = {
            "left": monitor["left"] + region.x,
            "top": monitor["top"] + region.y,
            "width": region.w,
            "height": region.h,
        }
        img = sct.grab(mon)
        return np.array(img)[:, :, :3]

    def _loop(self):
        with mss.mss() as sct:
            monitor = sct.monitors[self.config.monitor_idx + 1]
            while self.running:
                lecturas = {}
                for region in self.config.regiones:
                    try:
                        img = self._get_region_img(sct, region, monitor)
                        if region.tipo == "monitor":
                            if self.ocr_func:
                                texto = self.ocr_func(img)
                                lecturas[region.nombre] = texto
                                if self.callback_lectura:
                                    self.callback_lectura(region.nombre, texto)
                        elif region.tipo == "trigger":
                            self._evaluate(region, img)
                    except Exception as e:
                        if self.callback_error:
                            self.callback_error(region.nombre, str(e))
                if lecturas and self.callback_lectura:
                    self.callback_lectura("__todas__", lecturas)
                time.sleep(self.config.capture_interval)

    def _evaluate(self, region, img):
        now_ms = time.time() * 1000
        last = self.last_triggered.get(region.nombre, 0)
        if now_ms - last < region.cooldown_ms:
            return

        matched = False
        detail = None
        try:
            if region.trigger_type == "template" and region.template_path:
                matched, score, pos = template_match(
                    img, region.template_path, region.trigger_threshold
                )
                detail = f"score={score:.3f}"
            elif region.trigger_type == "color" and region.color_target:
                matched, pct = color_detect(img, region.color_target)
                detail = f"pct={pct:.1%}"
            elif region.trigger_type == "ocr" and self.ocr_func and region.texto_target:
                matched, text = ocr_match(img, region.texto_target, self.ocr_func)
                detail = f"text='{text}'"
        except Exception as e:
            if self.callback_error:
                self.callback_error(region.nombre, f"trigger eval: {e}")
            return

        if matched and region.action_on_match:
            self.last_triggered[region.nombre] = now_ms
            ejecutar_accion(region.action_on_match)
            if self.callback_trigger:
                self.callback_trigger(region.nombre, "match", detail)
        elif not matched and region.action_on_mismatch:
            self.last_triggered[region.nombre] = now_ms
            ejecutar_accion(region.action_on_mismatch)
            if self.callback_trigger:
                self.callback_trigger(region.nombre, "mismatch", detail)
