"""Botoes "UDP Action" do volante/controle, vindos do evento BUTN do jogo.

No F1 25 da pra mapear ate 12 botoes como "UDP Action 1..12". O jogo manda
um evento BUTN toda vez que o estado dos botoes muda; o listener detecta
quais acabaram de ser apertados e registra aqui. A API le (o app nativo
consulta pra mostrar/esconder o overlay, o overlay usa a contagem pra trocar
de pagina).

Fica em memoria: e um canal de comando ao vivo, nao historico.
"""

from __future__ import annotations

import threading
import time
from collections import deque

_lock = threading.Lock()
_eventos: deque = deque(maxlen=64)
_seq = 0
_contagem: dict[int, int] = {}


def registrar(acao: int) -> int:
    """Anota que a UDP Action `acao` (1 a 12) foi apertada. Retorna o seq."""
    global _seq
    with _lock:
        _seq += 1
        _eventos.append({"seq": _seq, "acao": acao, "em": time.time()})
        _contagem[acao] = _contagem.get(acao, 0) + 1
        return _seq


def desde(seq: int) -> tuple[int, list[dict]]:
    """Eventos com seq maior que `seq`, e o seq mais recente."""
    with _lock:
        return _seq, [dict(e) for e in _eventos if e["seq"] > seq]


def contagem(acao: int) -> int:
    with _lock:
        return _contagem.get(acao, 0)


def ultimo() -> dict | None:
    with _lock:
        return dict(_eventos[-1]) if _eventos else None


def _reset():  # so pros testes
    global _seq
    with _lock:
        _eventos.clear()
        _contagem.clear()
        _seq = 0
