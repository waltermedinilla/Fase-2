import cv2
import numpy as np


def template_match(region_img, template_path, threshold=0.8):
    template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
    if template is None:
        return False, 0, None
    if len(region_img.shape) == 3:
        gray = cv2.cvtColor(region_img, cv2.COLOR_BGR2GRAY)
    else:
        gray = region_img
    res = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    matched = max_val >= threshold
    center = None
    if matched:
        cx = max_loc[0] + template.shape[1] // 2
        cy = max_loc[1] + template.shape[0] // 2
        center = (cx, cy)
    return matched, float(max_val), center


def color_detect(region_img, target_color, tolerance=30):
    if isinstance(target_color, list):
        target_color = tuple(target_color)
    lower = np.array([max(0, c - tolerance) for c in target_color], dtype=np.uint8)
    upper = np.array([min(255, c + tolerance) for c in target_color], dtype=np.uint8)
    mask = cv2.inRange(region_img, lower, upper)
    percentage = float(np.sum(mask > 0) / mask.size)
    return percentage > 0.1, percentage


def ocr_match(region_img, target_text, ocr_func):
    if ocr_func is None:
        return False, ""
    actual_text = ocr_func(region_img)
    return target_text.lower() in actual_text.lower(), actual_text


def detectar_cambio(region_img_actual, region_img_anterior, threshold=0.95):
    if region_img_anterior is None:
        return True, 0
    if region_img_actual.shape != region_img_anterior.shape:
        return True, 0
    res = cv2.matchTemplate(region_img_actual, region_img_anterior, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, _ = cv2.minMaxLoc(res)
    return float(max_val) < threshold, float(max_val)


def encontrar_posicion(region_img, template_path, threshold=0.8):
    template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
    if template is None:
        return None, 0
    if len(region_img.shape) == 3:
        gray = cv2.cvtColor(region_img, cv2.COLOR_BGR2GRAY)
    else:
        gray = region_img
    res = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    if max_val >= threshold:
        cx = max_loc[0] + template.shape[1] // 2
        cy = max_loc[1] + template.shape[0] // 2
        return (cx, cy), float(max_val)
    return None, float(max_val)
