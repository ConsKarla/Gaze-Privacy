"""

Constantes e hiperparâmetros do pipeline Gaze-Privacy.

"""

# Servidor WebSocket
WS_HOST = "localhost"
WS_PORT = 8765
WS_SEND_INTERVAL = 0.025  # ~40 Hz

# Câmera
CAM_WIDTH = 640
CAM_HEIGHT = 480

# Estabilização de rosto e piscadas
FACE_DEADZONE_PX = 3.5      # Ignora oscilações de quantização do Haar Cascade
MAX_FRAMES_SEM_ROSTO = 8    # Reseta filtros do rosto após perder detecção
MAX_FRAMES_PISCADA = 15     # ~0,5 s a 30 FPS: tolera piscadas naturais
MEDIAN_WINDOW = 5           # Janela do filtro de mediana (remove outliers)

# Fusão ponderada (olho + cabeça)
WEIGHT_EYE_X = 0.65
WEIGHT_HEAD_X = 1.00
WEIGHT_EYE_Y = 0.55
WEIGHT_HEAD_Y = 1.15

# Calibração em 5 pontos e limites de desvio
CAL_SAMPLES = 14            # Amostras válidas coletadas por ponto
MIN_CAL_SPAN = 0.02         # Amplitude mínima exigida para calibração válida
MARGIN_OUT_X = 0.45         # Margem de tolerância lateral (45% da amplitude)
MARGIN_OUT_Y = 0.65         # Margem de tolerância vertical (65% da amplitude)

# Coordenadas proporcionais dos alvos no index.html (p_min, p_mid, p_max)
TARGET_X_POINTS = (0.07, 0.50, 0.93)
TARGET_Y_POINTS = (0.10, 0.50, 0.90)