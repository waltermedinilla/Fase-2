import time
import subprocess
import os

import pyautogui

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.02


def click(x, y, button="left", clicks=1):
    pyautogui.moveTo(x, y, duration=0.05)
    pyautogui.click(button=button, clicks=clicks, interval=0.03)


def type_text(texto, interval=0.005):
    pyautogui.typewrite(str(texto), interval=interval)


def hotkey(*teclas):
    pyautogui.hotkey(*teclas)


def press(tecla):
    pyautogui.press(tecla)


def mover_mouse(x, y, duration=0.05):
    pyautogui.moveTo(x, y, duration=duration)


def scroll(clicks):
    pyautogui.scroll(clicks)


def ejecutar_accion(accion):
    if not accion:
        return
    tipo = accion.get("tipo", "click")
    try:
        if tipo == "click":
            click(
                accion["x"], accion["y"],
                accion.get("button", "left"),
                accion.get("clicks", 1)
            )
        elif tipo == "type":
            type_text(accion.get("texto", ""), accion.get("interval", 0.005))
        elif tipo == "hotkey":
            hotkey(*accion.get("teclas", []))
        elif tipo == "press":
            press(accion.get("tecla", ""))
        elif tipo == "mover":
            mover_mouse(accion["x"], accion["y"], accion.get("duration", 0.05))
        elif tipo == "scroll":
            scroll(accion.get("clicks", 1))
        elif tipo == "esperar":
            time.sleep(accion.get("segundos", 0.5))
        elif tipo == "ejecutar":
            subprocess.Popen(accion.get("comando", ""), shell=True)
        elif tipo == "abrir_url":
            os.startfile(accion.get("url", ""))
    except Exception as e:
        print(f"[acciones] Error ejecutando {tipo}: {e}")
