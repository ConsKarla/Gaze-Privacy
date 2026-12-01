"""
Módulo de calibração em 5 pontos, mapeamento de eixos e detecção de desvio do olhar.

Responsabilidades:
1. Coletar amostras estáveis para os 5 alvos exibidos na tela (centro, topo, base,
   esquerda e direita) sincronizando cada etapa com o frontend via IDs de requisição.
2. Converter o sinal bruto combinado (olho + cabeça) para coordenadas normalizadas
   da tela [0.0, 1.0] usando interpolação linear por partes.
3. Detectar quando o olhar ultrapassa as bordas calibradas do monitor.
"""

import numpy as np

from backend.config import (
    CAL_SAMPLES,
    MARGIN_OUT_X,
    MARGIN_OUT_Y,
    MIN_CAL_SPAN,
    TARGET_X_POINTS,
    TARGET_Y_POINTS,
)

VALID_STEPS = ("center", "top", "bottom", "left", "right")


def mapear_eixo(sinal, v_min, v_mid, v_max, p_min, p_mid, p_max):
    """
    Converte um sinal bruto de rastreamento para a escala normalizada da tela [0.0, 1.0]
    por meio de interpolação linear por partes (piecewise linear) em 3 pontos.

    Parâmetros:
        sinal: valor atual do sinal filtrado (med_x ou med_y).
        v_min, v_mid, v_max: valores de sinal medidos na calibração nos 3 pontos do eixo.
        p_min, p_mid, p_max: posições reais (0.0 a 1.0) onde os 3 alvos apareceram na tela

    """
    # Garantia de monotonicidade crescente:
    # A função np.interp exige estritamente que o vetor de entrada (xp) esteja em ordem
    # crescente. Caso o eixo do sinal esteja invertido em relação à tela (v_max < v_min),
    # multiplicar todos os valores por -1 inverte a orientação preservando exatamente as
    # distâncias relativas e o vínculo com p_min, p_mid e p_max.
    if v_max < v_min:
        sinal, v_min, v_mid, v_max = -sinal, -v_min, -v_mid, -v_max

    # Proteção contra ponto central inconsistente:
    # Se uma piscada ou movimento brusco na etapa "center" fizer v_mid cair fora do
    # intervalo (v_min, v_max), a lista xp deixaria de ser crescente e quebraria a
    # interpolação. Nesse caso, substitui-se pelo ponto médio aritmético como fallback.
    if not (v_min < v_mid < v_max):
        v_mid = (v_min + v_max) / 2.0

    # Extrapolação linear até as bordas físicas da tela (0.0 e 1.0):
    
    d_low = max(1e-4, v_mid - v_min)
    d_high = max(1e-4, v_max - v_mid)
    v0 = v_min - d_low * (p_min / max(1e-4, p_mid - p_min))
    v1 = v_max + d_high * ((1.0 - p_max) / max(1e-4, p_max - p_mid))

    # Interpolação linear por partes com saturação automática (clamping):
    # Qualquer valor de sinal abaixo de v0 retorna 0.0 e acima de v1 retorna 1.0.
    xp = [v0, v_min, v_mid, v_max, v1]
    fp = [0.0, p_min, p_mid, p_max, 1.0]
    return float(np.interp(sinal, xp, fp))


def fora_dos_limites(sinal, v_a, v_b, fator_margem):
    """
    Avalia se o usuário desviou o olhar para fora da região calibrada do monitor.

    Usa uma margem de tolerância proporcional à amplitude calibrada (span * fator_margem)
    para que olhar próximo às bordas da tela não dispare bloqueios falsos, exigindo um
    desvio deliberado além dos extremos calibrados.

    """
    # Ordena os extremos para funcionar independentemente de o sinal crescer ou decrescer
    low, high = (v_a, v_b) if v_a < v_b else (v_b, v_a)

    # Piso mínimo de 0.025 na amplitude impede que uma calibração estreita gere uma margem
    # minúscula e deixe o sistema hipersensível a qualquer micro-oscilação.
    span = max(0.025, high - low)
    margem = span * fator_margem
    return sinal < (low - margem) or sinal > (high + margem)


class CalibrationManager:
    """
    Gerencia o ciclo de vida, os buffers e a validação da calibração em 5 pontos.

    """

    def __init__(self):
        # Valores iniciais genéricos usados apenas antes de o usuário calibrar
        self.points = {
            "x_left": 0.65,
            "x_mid": 0.82,
            "x_right": 1.00,
            "y_top": 0.65,
            "y_mid": 0.80,
            "y_bottom": 0.95,
        }

        self.buffer_x = []
        self.buffer_y = []

        self.collecting = None
        self.req_id_atual = 0
        self.done_id = 0
        self.calibrated = False
        self.error = ""

    def iniciar_coleta(self, etapa, req_id):
        """Prepara os buffers para coletar uma nova etapa disparada pelo frontend."""
        if etapa not in VALID_STEPS:
            return
        self.buffer_x.clear()
        self.buffer_y.clear()
        self.req_id_atual = req_id
        self.collecting = etapa
        self.error = ""

        if etapa == "center":
            self.calibrated = False

    def processar_amostra(self, med_x, med_y):
        """
        Consome uma amostra já filtrada por mediana durante uma etapa ativa de calibração.

        Retorna True somente no instante em que a 5ª etapa ("right") conclui e passa na
        validação de amplitude mínima — sinalizando ao main.py para resetar os filtros
        One Euro de saída e evitar transição lenta a partir das coordenadas antigas.

        """
        if self.collecting is None:
            return False

        self.buffer_x.append(med_x)
        self.buffer_y.append(med_y)

        # Aguarda acumular o número mínimo de frames
        if len(self.buffer_x) < CAL_SAMPLES:
            return False

        # Usa a mediana das 14 amostras coletadas
        vx = float(np.median(self.buffer_x))
        vy = float(np.median(self.buffer_y))
        etapa = self.collecting
        concluiu_ok = False

        # Cada etapa atualiza apenas o eixo que está calibrando
        if etapa == "center":
            self.points["x_mid"] = vx
            self.points["y_mid"] = vy
            print(f"[Calibração] Centro: X={vx:.4f}, Y={vy:.4f}")
        elif etapa == "top":
            self.points["y_top"] = vy
            print(f"[Calibração] Topo: Y={vy:.4f}")
        elif etapa == "bottom":
            self.points["y_bottom"] = vy
            print(f"[Calibração] Base: Y={vy:.4f}")
        elif etapa == "left":
            self.points["x_left"] = vx
            print(f"[Calibração] Esquerda: X={vx:.4f}")
        elif etapa == "right":
            self.points["x_right"] = vx
            print(f"[Calibração] Direita: X={vx:.4f}")

            # Validação final na 5ª etapa:
            span_x = abs(self.points["x_right"] - self.points["x_left"])
            span_y = abs(self.points["y_bottom"] - self.points["y_top"])

            if span_x < MIN_CAL_SPAN or span_y < MIN_CAL_SPAN:
                eixo_fraco = "horizontal" if span_x < MIN_CAL_SPAN else "vertical"
                self.error = (
                    f"Variação {eixo_fraco} muito pequena. Olhe bem para cada ponto e tente novamente."
                )
                self.calibrated = False
            else:
                self.calibrated = True
                concluiu_ok = True
                print(f"[Calibração 5 pts OK] Amplitude X={span_x:.4f} | Y={span_y:.4f}")

        # Finaliza a etapa atual e confirma o req_id para liberar o handshake no navegador
        self.collecting = None
        self.done_id = self.req_id_atual
        self.buffer_x.clear()
        self.buffer_y.clear()
        return concluiu_ok

    def mapear(self, med_x, med_y):
        """
        Aplica o mapeamento linear por partes aos eixos X e Y usando os pontos calibrados.
        O operador '*' desempacota as tuplas (p_min, p_mid, p_max) definidas em config.py.
        """
        raw_x = mapear_eixo(
            med_x,
            self.points["x_left"],
            self.points["x_mid"],
            self.points["x_right"],
            *TARGET_X_POINTS,
        )
        raw_y = mapear_eixo(
            med_y,
            self.points["y_top"],
            self.points["y_mid"],
            self.points["y_bottom"],
            *TARGET_Y_POINTS,
        )
        return raw_x, raw_y

    def avaliar_status(self, med_x, med_y):
        """
        Classifica o olhar como "ok", "out_x" ou "out_y".
        A checagem só fica ativa após calibração válida e fora de coletas em andamento,
        evitando falsos bloqueios enquanto o usuário ainda não calibrou.
        """
        if not (self.calibrated and self.collecting is None):
            return "ok"

        if fora_dos_limites(med_x, self.points["x_left"], self.points["x_right"], MARGIN_OUT_X):
            return "out_x"
        if fora_dos_limites(med_y, self.points["y_top"], self.points["y_bottom"], MARGIN_OUT_Y):
            return "out_y"
        return "ok"

    def sincronizar_estado(self, gaze_state):
        """Espelha o estado interno de calibração no dicionário JSON enviado pelo WebSocket.
        """
        gaze_state["calibrated"] = self.calibrated
        gaze_state["cal_collecting"] = self.collecting
        gaze_state["cal_done_id"] = self.done_id
        gaze_state["cal_error"] = self.error