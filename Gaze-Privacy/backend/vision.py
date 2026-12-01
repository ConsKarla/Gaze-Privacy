"""

Pipeline clássico de visão computacional (OpenCV + NumPy).

"""

import cv2
import numpy as np

from backend.config import CAM_HEIGHT, CAM_WIDTH


def abrir_camera():
    """Abre a webcam com baixa latência."""
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_HEIGHT)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


def carregar_detector_facial():
    """Carrega o classificador clássico Haar Cascade"""
    return cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )


def criar_kernel_disco(diametro):
    """
    Gera um kernel circular normalizado (filtro casado) com o diâmetro aproximado da íris.
    """
    # Diâmetro ímpar (>= 5) para existir um pixel central exato
    d = max(5, int(diametro) | 1)
    r = d // 2
    yy, xx = np.ogrid[-r : r + 1, -r : r + 1]
    kernel = ((xx * xx + yy * yy) <= r * r).astype(np.float32)

    # Normaliza para soma = 1
    kernel /= kernel.sum()
    return kernel, d


def processar_olho(eye_gray, face_w, clahe, pct_limiar):
    """
    Localiza o centro da íris/pupila na ROI de um olho:
    CLAHE -> GaussianBlur -> Convolução com disco -> Limiar por percentil -> Momentos
    Retorna (cx, cy, x_local, y_local, imagem_debug)
    """
    h, w = eye_gray.shape
    if h < 12 or w < 12:
        return None, None, None, None, None

    # Equalização
    eq = clahe.apply(eye_gray)
    blur = cv2.GaussianBlur(eq, (5, 5), 0)

    # Descarte de sobrancelha, pálpebra inferior e sombras dos cantos
    my_top = int(h * 0.22)
    my_bot = int(h * 0.86)
    mx = int(w * 0.14)

    orig_bgr = cv2.cvtColor(eye_gray, cv2.COLOR_GRAY2BGR)
    cv2.rectangle(orig_bgr, (mx, my_top), (w - mx, my_bot), (255, 180, 0), 1)
    bin_canvas = np.full((h, w), 255, dtype=np.uint8)

    if my_bot - my_top < 5 or (w - 2 * mx) < 5:
        debug = np.vstack([orig_bgr, cv2.cvtColor(bin_canvas, cv2.COLOR_GRAY2BGR)])
        return None, None, None, None, debug

    # Filtro casado circular
    diam_iris = min(int(face_w * 0.065), max(5, (min(h, w) // 2) | 1))
    kernel_disco, d = criar_kernel_disco(diam_iris)
    mapa_disco = cv2.filter2D(blur.astype(np.float32), -1, kernel_disco)

    miolo = mapa_disco[my_top:my_bot, mx : w - mx]
    min_val, max_val, min_loc, _ = cv2.minMaxLoc(miolo)

    # Baixo contraste local indica olho fechado ou ocluído
    if (max_val - min_val) < 7.0:
        debug = np.vstack([orig_bgr, cv2.cvtColor(bin_canvas, cv2.COLOR_GRAY2BGR)])
        return None, None, None, None, debug

    px = min_loc[0] + mx
    py = min_loc[1] + my_top

    # Subjanela local (patch) ao redor do mínimo para limiarização isolada
    win = max(5, int(d * 0.85))
    x1, x2 = max(0, px - win), min(w, px + win + 1)
    y1, y2 = max(0, py - win), min(h, py + win + 1)
    patch = blur[y1:y2, x1:x2]

    cv2.rectangle(orig_bgr, (x1, y1), (x2 - 1, y2 - 1), (0, 255, 255), 1)
    if patch.size < 9:
        debug = np.vstack([orig_bgr, cv2.cvtColor(bin_canvas, cv2.COLOR_GRAY2BGR)])
        return None, None, None, None, debug

    # Limiarização adaptativa por percentil + fechamento morfológico para cobrir reflexos
    limiar_local = np.percentile(patch, pct_limiar)
    thresh_local = (patch <= limiar_local).astype(np.uint8) * 255
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    thresh_local = cv2.morphologyEx(thresh_local, cv2.MORPH_CLOSE, k_close)

    bin_canvas[y1:y2, x1:x2] = cv2.bitwise_not(thresh_local)
    bin_bgr = cv2.cvtColor(bin_canvas, cv2.COLOR_GRAY2BGR)

    # Centro de massa subpixel via momentos de imagem
    M = cv2.moments(thresh_local)
    if M["m00"] == 0:
        cx, cy = float(px), float(py)
    else:
        cx = x1 + (M["m10"] / M["m00"])
        cy = y1 + (M["m01"] / M["m00"])

    ix, iy = int(round(cx)), int(round(cy))
    for img in (orig_bgr, bin_bgr):
        cv2.line(img, (ix, 0), (ix, h), (0, 0, 255), 1)
        cv2.line(img, (0, iy), (w, iy), (0, 0, 255), 1)
        cv2.circle(img, (ix, iy), 2, (0, 255, 0), -1)

    x_local = (cx - mx) / float(max(1, (w - mx) - mx))
    y_local = (cy - my_top) / float(max(1, my_bot - my_top))
    return cx, cy, x_local, y_local, np.vstack([orig_bgr, bin_bgr])