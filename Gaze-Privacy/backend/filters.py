"""

Filtros de processamento de sinais temporais.

"""

import numpy as np


class OneEuroFilter:
    """
    Filtro passa-baixa exponencial adaptativo:
    - Velocidade baixa (olho parado lendo uma linha) -> corte baixo (suaviza jitter).
    - Velocidade alta (salto para outro parágrafo) -> corte alto (resposta rápida).

    """

    def __init__(self, min_cutoff=0.35, beta=1.8, d_cutoff=1.0):
        # min_cutoff: frequência de corte mínima em Hz
        # beta: ganho proporcional à velocidade
        # d_cutoff: frequência de corte fixa para suavizar a estimativa de velocidade
        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)
        self.x_prev = None
        self.dx_prev = 0.0

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2.0 * np.pi * max(1e-4, cutoff))
        return 1.0 / (1.0 + tau / max(1e-4, dt))

    def __call__(self, x, dt):
        x = float(x)
        if self.x_prev is None:
            self.x_prev = x
            self.dx_prev = 0.0
            return x

        dt = max(1e-4, float(dt))

        # Estima e suaviza a derivada para não reagir a ruído fino
        dx = (x - self.x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self.dx_prev

        # Adapta a frequência de corte conforme velocidade
        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)

        x_hat = a * x + (1.0 - a) * self.x_prev

        self.x_prev = x_hat
        self.dx_prev = dx_hat
        return x_hat

    def reset(self):
        self.x_prev = None
        self.dx_prev = 0.0