"""Processo de fundo do Paddock: captura UDP + API + sync da carreira.

O app desktop (Tauri) inicia este executavel como sidecar:

    paddock-backend --port 47820 --data-dir "%APPDATA%\\Paddock"

Tambem roda direto do codigo-fonte pra desenvolvimento:

    python paddock_backend.py --data-dir ./dados-dev
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import time
from pathlib import Path


def _args():
    p = argparse.ArgumentParser(description="Backend do Paddock")
    p.add_argument("--port", type=int, default=47820, help="porta HTTP da API local")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--udp-port", type=int, default=None,
                   help="porta UDP da telemetria (padrao: a das configuracoes, 20777)")
    p.add_argument("--udp-host", default="0.0.0.0",
                   help="0.0.0.0 aceita PS5/Xbox na rede; 127.0.0.1 so o PC")
    p.add_argument("--data-dir", default=None, help="pasta do banco e configuracoes")
    p.add_argument("--no-capture", action="store_true", help="nao escuta UDP")
    p.add_argument("--parent-pid", type=int, default=None,
                   help="encerra sozinho se o processo do app morrer")
    return p.parse_args()


def _vigiar_pai(pid: int):
    """Se o app fechar sem matar o sidecar, o backend nao fica orfao."""
    if sys.platform == "win32":
        import ctypes
        SYNCHRONIZE = 0x00100000
        h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if not h:
            return
        ctypes.windll.kernel32.WaitForSingleObject(h, 0xFFFFFFFF)
        os._exit(0)
    while True:
        try:
            os.kill(pid, 0)
        except OSError:
            os._exit(0)
        time.sleep(2)


def main():
    a = _args()
    if a.data_dir:
        os.environ["PADDOCK_DATA_DIR"] = str(Path(a.data_dir).resolve())

    # imports depois de definir a pasta de dados: paths.py le o ambiente
    from racecontrol import paths
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(paths.DATA_DIR / "backend.log", encoding="utf-8")]
        + ([logging.StreamHandler()] if sys.stderr else []))
    log = logging.getLogger("paddock")

    import uvicorn
    from fastapi.middleware.cors import CORSMiddleware

    from racecontrol import api, career, career_api, db, listener, radio, system

    career_api.bind(api.conn)
    api.app.include_router(career_api.router)
    # o webview do Tauri tem origem propria (tauri://localhost / http://tauri.localhost)
    api.app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                           allow_headers=["*"])

    def config_udp() -> tuple[int, list, bool]:
        cfg = career.get_settings(api.conn)
        porta = a.udp_port or int(cfg["udp_porta"])
        try:
            destinos = listener.parse_destinos(cfg.get("udp_repassar", ""), porta)
        except ValueError as e:
            log.error("repasse UDP ignorado: %s", e)
            destinos = []
        return porta, destinos, cfg.get("udp_compartilhar") == "1"

    if not a.no_capture:
        def captura():
            ultimo_erro = None
            while True:
                udp_port, destinos, compartilhar = config_udp()
                try:
                    log.info("captura UDP em %s:%s repasse=%s compartilhada=%s",
                             a.udp_host, udp_port, destinos, compartilhar)
                    ultimo_erro = None
                    listener.run(port=udp_port, host=a.udp_host, verbose=False,
                                 repasse=destinos, compartilhar=compartilhar)
                    log.info("captura reiniciada (configuracao mudou)")
                except listener.PortaOcupada:
                    dono = system.quem_usa_porta(udp_port)
                    listener.estado["dono"] = dono
                    listener.estado["erro"] = listener.mensagem_porta_ocupada(
                        udp_port, dono, compartilhar)
                    if listener.estado["erro"] != ultimo_erro:
                        ultimo_erro = listener.estado["erro"]
                        log.error("captura UDP: %s. Tentando de novo a cada 5s.",
                                  ultimo_erro)
                    _esperar_reinicio(5)
                except OSError as e:
                    listener.estado["erro"] = f"falha ao abrir a porta {udp_port}: {e}"
                    log.error("captura UDP falhou (%s). Tentando de novo em 10s.", e)
                    _esperar_reinicio(10)
                except Exception:
                    log.exception("captura caiu; reiniciando em 3s")
                    time.sleep(3)

        def _esperar_reinicio(seg: float):
            # acorda antes se o usuario mudar a porta nas configuracoes
            listener._reiniciar.wait(seg)
            listener._reiniciar.clear()

        threading.Thread(target=captura, name="captura", daemon=True).start()

    def sincronizar():
        while True:
            try:
                for ev in career_api.sync_once():
                    log.info("carreira: %s", ev)
            except Exception:
                log.exception("sync da carreira falhou")
            time.sleep(3)
    threading.Thread(target=sincronizar, name="sync", daemon=True).start()

    if radio.disponivel() and not a.no_capture:
        career_api.iniciar_radio(db.connect())

    if a.parent_pid:
        threading.Thread(target=_vigiar_pai, args=(a.parent_pid,), daemon=True).start()

    log.info("API em http://%s:%s  dados em %s  banco %s", a.host, a.port,
             paths.DATA_DIR, db.DB_PATH)
    uvicorn.run(api.app, host=a.host, port=a.port, log_level="warning",
                log_config=None)


if __name__ == "__main__":
    main()
