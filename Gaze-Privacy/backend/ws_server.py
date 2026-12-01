"""

Servidor WebSocket assíncrono e estado compartilhado thread-safe
"""

import asyncio
import json
import threading

import websockets

from backend.calibration import CalibrationManager
from backend.config import WS_HOST, WS_PORT, WS_SEND_INTERVAL


class SharedContext:
    """Agrupa o estado compartilhado entre a thread do OpenCV e a thread do WebSocket"""

    def __init__(self):
        self.lock = threading.Lock()
        self.calibration = CalibrationManager()
        self.gaze_state = {
            "x_ratio": 0.5,
            "y_ratio": 0.5,
            "signal_x": 0.5,
            "signal_y": 0.5,
            "status": "ok",          # "ok", "occluded", "out_x", "out_y"
            "eyes": 0,
            "fps": 0,
            "calibrated": False,
            "cal_collecting": None,
            "cal_done_id": 0,
            "cal_error": "",
        }


def iniciar_servidor_ws(shared_ctx):
    """Inicia o servidor WebSocket em uma thread daemon paralela."""

    async def ws_handler(websocket, *args):
        async def enviar():
            while True:
                with shared_ctx.lock:
                    payload = json.dumps(shared_ctx.gaze_state)
                await websocket.send(payload)
                await asyncio.sleep(WS_SEND_INTERVAL)

        async def receber():
            async for msg in websocket:
                try:
                    dados = json.loads(msg)
                    if dados.get("cmd") == "cal_capture":
                        etapa = dados.get("step")
                        req_id = int(dados.get("req_id", 0))
                        with shared_ctx.lock:
                            shared_ctx.calibration.iniciar_coleta(etapa, req_id)
                            shared_ctx.calibration.sincronizar_estado(shared_ctx.gaze_state)
                except (json.JSONDecodeError, ValueError):
                    pass

        # Executa envio e recebimento em paralelo 
        # cancela ambos ao desconectar
        t1 = asyncio.create_task(enviar())
        t2 = asyncio.create_task(receber())
        try:
            await asyncio.wait([t1, t2], return_when=asyncio.FIRST_COMPLETED)
        finally:
            t1.cancel()
            t2.cancel()

    async def runner():
        async with websockets.serve(ws_handler, WS_HOST, WS_PORT):
            print(f"Servidor WebSocket ativo em ws://{WS_HOST}:{WS_PORT}")
            await asyncio.Future()

    def thread_target():
        asyncio.run(runner())

    thread = threading.Thread(target=thread_target, daemon=True)
    thread.start()
    return thread