"""Onde ficam os arquivos do Race Control.

Rodando do codigo-fonte (os .bat de sempre), tudo continua na raiz do projeto.
Rodando dentro do app desktop, o app define PADDOCK_DATA_DIR (pasta do
usuario em %APPDATA%) e os recursos estaticos vem de dentro do executavel.
"""

import os
import sys
from pathlib import Path

_SRC_ROOT = Path(__file__).resolve().parent.parent

# recursos somente leitura (site legado). No PyInstaller ficam em _MEIPASS.
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", _SRC_ROOT))

# dados do usuario (banco, config, audios importados)
DATA_DIR = Path(os.environ.get("PADDOCK_DATA_DIR") or _SRC_ROOT)
DATA_DIR.mkdir(parents=True, exist_ok=True)

WEB_DIR = RESOURCE_DIR / "web"
DB_PATH = Path(os.environ.get("PADDOCK_DB") or (DATA_DIR / "racecontrol.db"))
CONFIG_PATH = DATA_DIR / "config.json"
# audios importados do CrewChief: sempre em pasta gravavel
AUDIO_DIR = (DATA_DIR / "audio") if os.environ.get("PADDOCK_DATA_DIR") else (WEB_DIR / "audio")
