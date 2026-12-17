"""Integracao com o F1 25 instalado: le e ajusta a telemetria UDP do jogo.

O jogo guarda a configuracao em
    Documentos\\My Games\\F1 25\\hardwaresettings\\hardware_settings_config.xml
numa tag <udp ... />. Ajustamos so os atributos que ja existem nessa tag (os
nomes variam entre edicoes do jogo), sempre com backup, e nunca com o jogo
aberto: ele reescreve o arquivo ao salvar as configuracoes.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

GAME_EXES = ("F1_25.exe", "F1_25_dx12.exe")
REL_PATH = Path("My Games") / "F1 25" / "hardwaresettings" / "hardware_settings_config.xml"

# valor desejado por nome de atributo (aceita variacoes de nome)
DESEJADO = {
    "enabled": "true",
    "broadcast": "false",
    "ip": "127.0.0.1",
    "sendRate": "20",
    "format": "2025",
}
# formatos que o Paddock le. Se o jogo ja esta num deles, nao mexe: o 2026 so
# existe com o 2026 Season Pack, e forcar 2026 num jogo sem ele quebraria.
FORMATOS_OK = {"2025", "2026"}

UDP_TAG = re.compile(r"<udp\b[^>]*/?>", re.IGNORECASE)
ATTR = re.compile(r'(\w+)\s*=\s*"([^"]*)"')


class TelemetryConfigError(Exception):
    pass


def _documentos() -> list[Path]:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    cands = [home / "Documents", home / "OneDrive" / "Documents",
             home / "OneDrive" / "Documentos", home / "Documentos"]
    return [c for c in cands if c.exists()]


def _ler(p: Path) -> tuple[str, str]:
    """Texto e codificacao do arquivo, respeitando BOM."""
    raw = p.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    return raw.decode("utf-8", errors="replace"), "utf-8"


def find_config() -> Path | None:
    for d in _documentos():
        p = d / REL_PATH
        if p.exists():
            return p
    return None


def game_running() -> bool:
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return False
    texto = out.stdout.lower()
    return any(f'"{exe.lower()}"' in texto for exe in GAME_EXES)


def _ler_udp(xml: str) -> dict | None:
    m = UDP_TAG.search(xml)
    if not m:
        return None
    return dict(ATTR.findall(m.group(0)))


def _ajustes(attrs: dict, porta: int, broadcast: bool = False) -> dict:
    """{atributo: (atual, desejado)} só do que precisa mudar.

    broadcast=True (porta compartilhada): o jogo manda pra rede inteira e o IP
    deixa de importar, entao nao mexe nele."""
    desejado = dict(DESEJADO, port=str(porta))
    if broadcast:
        desejado["broadcast"] = "true"
        del desejado["ip"]
    mudar = {}
    lower = {k.lower(): k for k in attrs}
    for nome, valor in desejado.items():
        real = lower.get(nome.lower())
        if real is None:
            continue
        if nome == "format" and attrs[real] in FORMATOS_OK:
            continue
        if attrs[real].lower() != valor.lower():
            mudar[real] = (attrs[real], valor)
    return mudar


def quem_usa_porta(porta: int) -> str | None:
    """Nome do programa que segura a porta UDP (so Windows), ex.: 'SimHubWPF.exe'."""
    if sys.platform != "win32":
        return None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "UDP"], capture_output=True,
                             text=True, timeout=5, creationflags=flags).stdout
    except Exception:
        return None
    pids = []
    for linha in out.splitlines():
        partes = linha.split()
        # UDP    0.0.0.0:20777    *:*    1234
        if len(partes) >= 4 and partes[0].upper() == "UDP" \
                and partes[1].rsplit(":", 1)[-1] == str(porta) \
                and partes[-1].isdigit() and int(partes[-1]) != os.getpid():
            pids.append(partes[-1])
    nomes = []
    for pid in dict.fromkeys(pids):
        try:
            r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                               capture_output=True, text=True, timeout=5,
                               creationflags=flags).stdout.strip()
        except Exception:
            continue
        if r.startswith('"'):
            nomes.append(r.split('","')[0].strip('"'))
    return ", ".join(nomes) or None


def telemetry_status(porta: int, broadcast: bool = False) -> dict:
    p = find_config()
    base = {"config_encontrada": bool(p), "caminho": str(p) if p else None,
            "jogo_aberto": game_running(), "porta_app": porta}
    if not p:
        return base | {"ok": False,
                       "mensagem": "Não achei o arquivo de config do F1 25. Abra o jogo "
                                   "uma vez ou ajuste a telemetria pelo menu."}
    attrs = _ler_udp(_ler(p)[0])
    if attrs is None:
        return base | {"ok": False, "mensagem": "O arquivo não tem a seção de UDP."}
    mudar = _ajustes(attrs, porta, broadcast)
    return base | {"ok": not mudar, "atual": attrs,
                   "pendente": {k: {"atual": a, "desejado": d} for k, (a, d) in mudar.items()},
                   "mensagem": "Telemetria pronta" if not mudar
                   else "A telemetria do jogo precisa de ajuste"}


def configure_telemetry(porta: int, broadcast: bool = False) -> dict:
    if game_running():
        raise TelemetryConfigError("Feche o F1 25 antes: o jogo sobrescreve esse "
                                   "arquivo enquanto está aberto.")
    p = find_config()
    if not p:
        raise TelemetryConfigError("Arquivo de configuração do F1 25 não encontrado.")
    xml, codificacao = _ler(p)
    m = UDP_TAG.search(xml)
    if not m:
        raise TelemetryConfigError("O arquivo não tem a seção de UDP.")
    attrs = dict(ATTR.findall(m.group(0)))
    mudar = _ajustes(attrs, porta, broadcast)
    if not mudar:
        return {"alterado": False, "mensagem": "Já estava tudo certo."}
    tag = m.group(0)
    for nome, (_atual, valor) in mudar.items():
        tag = re.sub(rf'(\b{re.escape(nome)}\s*=\s*")[^"]*(")', rf"\g<1>{valor}\g<2>", tag)
    backup = p.with_suffix(p.suffix + f".paddock-{time.strftime('%Y%m%d-%H%M%S')}.bak")
    shutil.copy2(p, backup)
    p.write_text(xml[:m.start()] + tag + xml[m.end():], encoding=codificacao)
    return {"alterado": True, "backup": str(backup),
            "mudancas": {k: {"de": a, "para": d} for k, (a, d) in mudar.items()},
            "mensagem": "Telemetria configurada. Abra o jogo normalmente."}
