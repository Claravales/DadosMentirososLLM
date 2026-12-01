"""Pruebas de la interfaz web: el servidor solo envuelve el árbitro de mentiroso/ sin cambiarlo."""
import threading

import web_app
from mentiroso.jugadores import JugadorAleatorio


def _jugar(seed=3):
    eventos = []
    jugadores = {f"J{i + 1}": JugadorAleatorio(seed=i) for i in range(3)}
    resultado = web_app.PartidaWeb(jugadores, seed=seed, emit=eventos.append, stop=threading.Event()).jugar()
    return resultado, eventos


def test_la_partida_web_emite_los_eventos_que_dibuja_la_interfaz():
    resultado, eventos = _jugar()
    tipos = [e["evento"] for e in eventos]
    assert tipos[0] == "inicio" and tipos[-1] == "fin"
    assert {"jugada", "desconfianza"} <= set(tipos)
    assert eventos[0]["manos_iniciales"].keys() == {"J1", "J2", "J3"}
    assert eventos[-1]["ganador"] == resultado["ganador"]


def test_el_resultado_es_el_mismo_que_con_el_arbitro_original():
    from mentiroso.juego import Partida
    jugadores = lambda: {f"J{i + 1}": JugadorAleatorio(seed=i) for i in range(3)}  # noqa: E731
    original = Partida(jugadores(), seed=3, verbose=False).jugar()
    assert _jugar(seed=3)[0] == original


def test_parar_interrumpe_la_partida():
    stop = threading.Event()
    stop.set()
    jugadores = {f"J{i + 1}": JugadorAleatorio(seed=i) for i in range(2)}
    try:
        web_app.PartidaWeb(jugadores, seed=1, emit=lambda e: None, stop=stop).jugar()
    except web_app.Stopped:
        return
    raise AssertionError("debía lanzar Stopped")


def test_start_rechaza_jugadores_invalidos():
    assert web_app.start({"players": ["aleatorio"]}, True)[0] == 400            # faltan jugadores
    assert web_app.start({"players": ["aleatorio", "humano"]}, True)[0] == 400  # humano solo por consola
    assert web_app.start({"players": ["aleatorio", "marciano"]}, True)[0] == 400
