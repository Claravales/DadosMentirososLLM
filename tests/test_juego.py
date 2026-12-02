"""Tests del árbitro del Mentiroso con cartas."""
import random

import pytest

from mentiroso import prompts_cartas as pc
from mentiroso.juego import (Observation, Partida, crear_baraja, parse_respuesta, repartir,
                             validar_desconfianza, validar_jugada)
from mentiroso.jugadores import JugadorAleatorio, crear_jugador


class Guion:
    """Jugador de prueba que responde lo que le digamos, en orden."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.vistas = []

    def actuar(self, obs, feedback=None):
        self.vistas.append((obs, feedback))
        return self.respuestas.pop(0)


def obs(**kw):
    base = dict(you="J1", round_number=1, decision="play", your_hand=(1, 3, 7, 7, 7, 7, 12),
                card_counts={"J1": 7, "J2": 7}, turn_order=("J1", "J2"), pile_size=0, round_value=None,
                plays_this_round=(), current_play=None, discardable_values=(7,), discarded_values=(),
                past_rounds=())
    base.update(kw)
    return Observation(**base)


# ------------------------------------------------------------------ baraja y reparto
def test_baraja_de_40_sin_8_ni_9():
    baraja = crear_baraja()
    assert len(baraja) == 40
    assert {v for v, _ in baraja} == {1, 2, 3, 4, 5, 6, 7, 10, 11, 12}


@pytest.mark.parametrize("n, por_jugador", [(2, 20), (3, 13), (4, 10), (6, 6)])
def test_reparto_a_partes_iguales(n, por_jugador):
    manos, _ = repartir([f"J{i}" for i in range(n)], random.Random(0))
    assert all(len(m) == por_jugador for m in manos.values())


# ------------------------------------------------------------------ lectura y validación
def test_parse_coge_el_ultimo_json_y_quita_think():
    texto = '<think>{"action": "believe"}</think> pienso... {"action": "play"} al final {"action": "challenge"}'
    assert parse_respuesta(texto) == {"action": "challenge"}
    assert parse_respuesta("nada") is None


def test_jugada_valida_abriendo_ronda():
    jugada, error = validar_jugada({"action": "play", "value": 12, "cards": [12, 1]}, obs())
    assert error is None and jugada["cards"] == [12, 1] and jugada["value"] == 12


@pytest.mark.parametrize("accion, trozo_error", [
    ({"action": "play", "value": 1, "cards": [1]}, "nunca el 1"),
    ({"action": "play", "value": 12, "cards": [12, 12]}, "no están en tu mano"),
    ({"action": "play", "value": 12, "cards": []}, "al menos una"),
    ({"action": "play", "value": 12, "cards": [7], "discard": [7]}, "no están en tu mano"),
    ({"action": "play", "value": 12, "cards": [12], "discard": [3]}, "No puedes descartar"),
    ({"action": "discard", "discard": [7]}, "Sólo puedes responder"),
    ({"action": "bid"}, "'action'"),
])
def test_jugadas_invalidas(accion, trozo_error):
    jugada, error = validar_jugada(accion, obs())
    assert jugada is None and trozo_error in error


def test_hay_que_declarar_el_valor_de_la_ronda():
    _, error = validar_jugada({"action": "play", "value": 5, "cards": [3]}, obs(round_value=12))
    assert "tiene que ser 12" in error


def test_descartar_y_quedarse_sin_cartas():
    jugada, error = validar_jugada({"action": "discard", "discard": [7]}, obs(your_hand=(7, 7, 7, 7)))
    assert error is None and jugada["cards"] == []


def test_validar_desconfianza():
    assert validar_desconfianza({"action": "challenge"}) == (True, None)
    assert validar_desconfianza({"action": "believe"}) == (False, None)
    assert validar_desconfianza({"action": "dudo"})[0] is None


# ------------------------------------------------------------------ partida
def partida_preparada(j1, j2, j3, manos):
    p = Partida({"J1": j1, "J2": j2, "J3": j3}, seed=0, verbose=False)
    p.manos = {k: list(v) for k, v in manos.items()}
    p.turno = "J1"
    return p


def test_mentira_descubierta_se_lleva_el_monton_quien_jugo():
    j1 = Guion({"action": "play", "value": 12, "cards": [12, 5]})
    j2 = Guion({"action": "challenge"})
    p = partida_preparada(j1, j2, Guion(), {"J1": [12, 5, 3], "J2": [4, 4], "J3": [6]})
    p.jugar_turno()
    assert sorted(p.manos["J1"]) == [3, 5, 12]
    assert p.past_rounds[-1]["was_true"] is False and p.past_rounds[-1]["pile_taker"] == "J1"
    assert p.turno == "J2" and p.round_value is None and p.monton == []


def test_verdad_con_as_se_lleva_el_monton_quien_desconfio():
    j1 = Guion({"action": "play", "value": 12, "cards": [12, 1]})
    j2 = Guion({"action": "believe"})
    j3 = Guion({"action": "challenge"})
    p = partida_preparada(j1, j2, j3, {"J1": [12, 1, 3], "J2": [4], "J3": [6]})
    p.jugar_turno()
    assert sorted(p.manos["J3"]) == [1, 6, 12]
    assert p.turno == "J1"  # el siguiente a J3 en el sentido del reloj


def test_gana_si_juega_sus_ultimas_cartas_y_nadie_desconfia():
    j1 = Guion({"action": "play", "value": 5, "cards": [3]})
    p = partida_preparada(j1, Guion({"action": "believe"}), Guion({"action": "believe"}),
                          {"J1": [3], "J2": [4], "J3": [6]})
    p.jugar_turno()
    assert p.ganador == "J1"


def test_respuesta_invalida_recibe_feedback_y_reintenta():
    j1 = Guion("no sé", {"action": "play", "value": 5, "cards": [3]})
    p = partida_preparada(j1, Guion({"action": "believe"}), Guion({"action": "believe"}),
                          {"J1": [3, 4], "J2": [4], "J3": [6]})
    p.jugar_turno()
    assert "RECHAZADA" in j1.vistas[1][1] and p.errores["J1"] == 1


def test_la_observacion_no_filtra_cartas_ajenas_y_sirve_para_los_prompts():
    p = Partida({"J1": JugadorAleatorio(), "J2": JugadorAleatorio()}, seed=1, verbose=False)
    o = p.observacion("J2", "play")
    assert list(o.your_hand) == sorted(p.manos["J2"]) and o.turn_order == ("J2", "J1")
    msgs = pc.build_messages(o)
    assert [m["role"] for m in msgs] == ["system", "user"]


@pytest.mark.parametrize("n", [2, 3, 4, 6])
def test_partidas_completas_entre_bots(n):
    jugadores = {f"J{i + 1}": JugadorAleatorio(seed=i) for i in range(n)}
    resultado = Partida(jugadores, seed=n, verbose=False).jugar()
    assert resultado["turnos"] <= 500
    total = sum(len(m) for m in Partida(jugadores, seed=n, verbose=False).manos.values())
    assert total == 40 - 40 % n


def test_crear_jugador():
    assert crear_jugador("ollama:llama3.2@cot").estilo == "cot"
    with pytest.raises(ValueError):
        crear_jugador("ollama:llama3.2@inventado")
    with pytest.raises(ValueError):
        crear_jugador("dados")


def test_la_partida_se_guarda_en_logs(tmp_path):
    import json
    j1 = Guion("no sé", {"action": "play", "value": 5, "cards": [3]})
    p = Partida({"J1": j1, "J2": Guion({"action": "believe"}), "J3": Guion({"action": "believe"})},
                seed=0, verbose=False, log_dir=tmp_path)
    p.manos = {"J1": [3], "J2": [4], "J3": [6]}
    p.turno = "J1"
    p.jugar()
    eventos = [json.loads(l) for l in p.log_jsonl.read_text(encoding="utf-8").splitlines()]
    tipos = [e["evento"] for e in eventos]
    assert tipos[0] == "inicio" and tipos[-1] == "fin" and "jugada" in tipos
    rechazada = next(e for e in eventos if e["evento"] == "respuesta" and not e["valida"])
    assert rechazada["respuesta"] == "no sé" and rechazada["error"]
    assert "GANA" in p.log_txt.read_text(encoding="utf-8")


def test_esquema_limita_valores_y_cartas_de_la_mano():
    from mentiroso.jugadores import esquema_respuesta
    # mano (1, 3, 7, 7, 7, 7, 12) con el grupo de 7 descartable: una variante sin descartar y otra descartando
    no_descarta, descarta = esquema_respuesta(obs(round_value=12))["anyOf"]
    assert no_descarta["properties"]["value"]["enum"] == [12]
    assert no_descarta["properties"]["discard"]["properties"]["7"]["enum"] == [False]
    cartas = no_descarta["properties"]["cards"]
    assert cartas["required"] == ["1", "3", "7", "12"]
    # cada valor como mucho las copias que hay en la mano
    assert cartas["properties"]["7"]["enum"] == [0, 1, 2, 3, 4]
    assert cartas["properties"]["12"]["enum"] == [0, 1]
    # si descarta los 7, ya no puede jugarlos
    assert descarta["properties"]["discard"]["properties"]["7"]["enum"] == [True]
    assert descarta["properties"]["cards"]["required"] == ["1", "3", "12"]
    sin_grupos = esquema_respuesta(obs(discardable_values=()))
    assert "anyOf" not in sin_grupos and "discard" not in sin_grupos["properties"]
    assert len(esquema_respuesta(obs(your_hand=(7,) * 4 + (12,) * 4, discardable_values=(7, 12)))["anyOf"]) == 4
    assert esquema_respuesta(obs(decision="challenge"))["properties"]["action"]["enum"] == ["challenge", "believe"]
    assert crear_jugador("ollama:x@cot").estructurado is False and crear_jugador("ollama:x").estructurado is True


def test_formato_recuento_de_la_salida_estructurada():
    texto = '{"action": "play", "discard": {"7": false}, "value": 12, "cards": {"1": 1, "3": 0, "7": 0, "12": 1}}'
    jugada, error = validar_jugada(parse_respuesta(texto), obs())
    assert error is None and jugada == {"discard": [], "value": 12, "cards": [1, 12]}
    jugada, error = validar_jugada({"action": "play", "discard": {"7": True}, "value": 3,
                                    "cards": {"3": 1}}, obs())
    assert error is None and jugada["discard"] == [7] and jugada["cards"] == [3]
    _, error = validar_jugada({"action": "play", "value": 12, "cards": {"12": 0}}, obs())
    assert "al menos una" in error


def test_error_de_cartas_dice_cuantas_tienes():
    _, error = validar_jugada({"action": "play", "value": 12, "cards": [12, 12, 12]}, obs())
    assert "pusiste 3 de valor 12 y tienes 1" in error


def test_prompt_recuento_solo_en_modo_estructurado():
    assert pc.FORMAT_PLAY_RECUENTO in pc.build_messages(obs(), recuento=True)[0]["content"]
    assert pc.FORMAT_PLAY_RECUENTO not in pc.build_messages(obs())[0]["content"]
    assert pc.FORMAT_CHALLENGE in pc.build_messages(obs(decision="challenge", current_play={"player": "J2", "count": 1},
                                                        round_value=12), recuento=True)[0]["content"]


def test_desconfiar_en_espanol():
    assert validar_desconfianza({"action": "desconfiar"}) == (True, None)
