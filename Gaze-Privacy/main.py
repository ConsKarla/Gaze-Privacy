"""Ponto de entrada do Gaze-Privacy: captura de vídeo e orquestração do pipeline."""

import time
from collections import deque

import cv2
import numpy as np

from backend.config import (
    FACE_DEADZONE_PX,
    MAX_FRAMES_PISCADA,
    MAX_FRAMES_SEM_ROSTO,
    MEDIAN_WINDOW,
    WEIGHT_EYE_X,
    WEIGHT_EYE_Y,
    WEIGHT_HEAD_X,
    WEIGHT_HEAD_Y,
)
from backend.filters import OneEuroFilter
from backend.vision import abrir_camera, carregar_detector_facial, processar_olho
from backend.ws_server import SharedContext, iniciar_servidor_ws


def main():
    shared = SharedContext()
    iniciar_servidor_ws(shared)

    face_cascade = carregar_detector_facial()
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))

    cap = abrir_camera()
    if not cap.isOpened():
        print("Erro: webcam não encontrada.")
        return

    janela = "Pipeline CV - Gaze Privacy"
    cv2.namedWindow(janela)
    cv2.createTrackbar("Area Iris %", janela, 25, 50, lambda x: None)
    cv2.createTrackbar("Ajuste Y", janela, 20, 40, lambda x: None)

    # Filtros One Euro para caixa do rosto e para as coordenadas finais da tela
    face_filters = [OneEuroFilter(min_cutoff=0.25, beta=0.012, d_cutoff=1.0) for _ in range(4)]
    filtro_x_tela = OneEuroFilter(min_cutoff=0.35, beta=1.8, d_cutoff=1.0)
    filtro_y_tela = OneEuroFilter(min_cutoff=0.28, beta=1.6, d_cutoff=1.0)

    hist_x = deque(maxlen=MEDIAN_WINDOW)
    hist_y = deque(maxlen=MEDIAN_WINDOW)
    face_suave = None
    frames_sem_rosto = 0
    frames_sem_olhos = 0

    t_anterior = time.perf_counter()
    fps_suave = 0.0

    print("Rodando com Filtro One Euro! Abra frontend/index.html e faça a calibração em 5 pontos.")

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        agora = time.perf_counter()
        dt = max(1e-4, agora - t_anterior)
        t_anterior = agora
        fps_suave = 0.85 * fps_suave + 0.15 * (1.0 / dt)

        frame = cv2.flip(frame, 1)
        frame_h, frame_w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        pct_limiar = max(10, cv2.getTrackbarPos("Area Iris %", janela))
        desloc_y = (cv2.getTrackbarPos("Ajuste Y", janela) - 20) * 0.008

        # Detecção facial em resolução reduzida (320x240) para alto desempenho na CPU
        small_gray = cv2.resize(gray, (0, 0), fx=0.5, fy=0.5)
        faces_small = face_cascade.detectMultiScale(
            small_gray, scaleFactor=1.15, minNeighbors=5, minSize=(50, 50)
        )

        x_locals = []
        y_locals = []
        debug_esq = None
        debug_dir = None
        x_head = 0.5
        y_head = 0.5

        if len(faces_small) > 0:
            frames_sem_rosto = 0
            novo_face = np.array(
                max(faces_small, key=lambda r: r[2] * r[3]), dtype=float
            ) * 2.0

            if face_suave is not None and np.max(np.abs(novo_face - face_suave)) <= FACE_DEADZONE_PX:
                alvo_face = face_suave
            else:
                alvo_face = novo_face

            face_suave = np.array(
                [face_filters[i](alvo_face[i], dt) for i in range(4)], dtype=float
            )
        else:
            frames_sem_rosto += 1
            if frames_sem_rosto > MAX_FRAMES_SEM_ROSTO:
                face_suave = None
                for f in face_filters:
                    f.reset()

        if face_suave is not None:
            fx, fy, fw, fh = np.round(face_suave).astype(int)
            cv2.rectangle(frame, (fx, fy), (fx + fw, fy + fh), (0, 255, 0), 2)

            x_head = (fx + fw * 0.5) / float(frame_w)
            y_head = (fy + fh * 0.38) / float(frame_h)

            # Recorte geométrico proporcional das ROIs dos olhos
            ey1 = max(0, fy + int(fh * (0.28 + desloc_y)))
            ey2 = min(frame_h, fy + int(fh * (0.48 + desloc_y)))
            lx1, lx2 = max(0, fx + int(fw * 0.15)), fx + int(fw * 0.45)
            rx1, rx2 = fx + int(fw * 0.55), min(frame_w, fx + int(fw * 0.85))

            cv2.rectangle(frame, (lx1, ey1), (lx2, ey2), (255, 255, 0), 1)
            cv2.rectangle(frame, (rx1, ey1), (rx2, ey2), (255, 255, 0), 1)

            roi_esq = gray[ey1:ey2, lx1:lx2]
            roi_dir = gray[ey1:ey2, rx1:rx2]

            cx_e, cy_e, xl_e, yl_e, debug_esq = processar_olho(roi_esq, fw, clahe, pct_limiar)
            cx_d, cy_d, xl_d, yl_d, debug_dir = processar_olho(roi_dir, fw, clahe, pct_limiar)

            if xl_e is not None:
                x_locals.append(xl_e)
                y_locals.append(yl_e)
                cv2.circle(frame, (int(round(lx1 + cx_e)), int(round(ey1 + cy_e))), 3, (0, 0, 255), -1)

            if xl_d is not None:
                x_locals.append(xl_d)
                y_locals.append(yl_d)
                cv2.circle(frame, (int(round(rx1 + cx_d)), int(round(ey1 + cy_d))), 3, (0, 0, 255), -1)

        with shared.lock:
            state = shared.gaze_state
            cal = shared.calibration
            state["fps"] = int(round(fps_suave))

            if len(x_locals) > 0:
                frames_sem_olhos = 0

                # Fusão ponderada (média binocular dos olhos + posição da cabeça)
                sinal_x_bruto = WEIGHT_EYE_X * float(np.mean(x_locals)) + WEIGHT_HEAD_X * x_head
                sinal_y_bruto = WEIGHT_EYE_Y * float(np.mean(y_locals)) + WEIGHT_HEAD_Y * y_head

                # Filtro de mediana elimina picos isolados (outliers)
                hist_x.append(sinal_x_bruto)
                hist_y.append(sinal_y_bruto)
                med_x = float(np.median(hist_x))
                med_y = float(np.median(hist_y))

                state["signal_x"] = round(med_x, 4)
                state["signal_y"] = round(med_y, 4)
                state["eyes"] = len(x_locals)

                # Alimenta a calibração caso alguma etapa esteja em andamento
                if cal.processar_amostra(med_x, med_y):
                    filtro_x_tela.reset()
                    filtro_y_tela.reset()
                cal.sincronizar_estado(state)

                # Mapeia para [0.0, 1.0] e aplica o filtro One Euro final
                raw_x, raw_y = cal.mapear(med_x, med_y)
                state["x_ratio"] = float(np.clip(filtro_x_tela(raw_x, dt), 0.0, 1.0))
                state["y_ratio"] = float(np.clip(filtro_y_tela(raw_y, dt), 0.0, 1.0))
                state["status"] = cal.avaliar_status(med_x, med_y)
            else:
                frames_sem_olhos += 1
                state["eyes"] = 0
                if frames_sem_olhos > MAX_FRAMES_PISCADA:
                    state["status"] = "occluded"

            info_txt = (
                f"FPS:{state['fps']} | Olhos:{state['eyes']} | "
                f"X:{state['x_ratio']:.2f} Y:{state['y_ratio']:.2f} | {state['status']}"
            )

        cv2.putText(frame, info_txt, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 0), 2)
        cv2.imshow(janela, frame)

        if debug_esq is not None and debug_dir is not None:
            e_res = cv2.resize(debug_esq, (200, 180), interpolation=cv2.INTER_NEAREST)
            d_res = cv2.resize(debug_dir, (200, 180), interpolation=cv2.INTER_NEAREST)
            cv2.imshow(
                "Debug Olhos",
                np.hstack([e_res, np.full((180, 8, 3), 40, dtype=np.uint8), d_res]),
            )

        if (cv2.waitKey(1) & 0xFF) == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()