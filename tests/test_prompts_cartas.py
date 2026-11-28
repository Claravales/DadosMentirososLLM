"""Tests de los prompts del Mentiroso con cartas (archivo de M2).

Usan una observación FALSA (SimpleNamespace) con los campos acordados, así que funcionan
aunque el árbitro de cartas todavía no exista.
"""
from types import SimpleNamespace

import pytest

from liars_dice import prompts_cartas as pc


def obs(**kw):
    base = dict(
        you="J2", round_number=3, decision="play", your_hand=(1, 3, 3, 7, 12),
        card_counts={"J1": 9, "J2": 5, "J3": 8}, turn_order=("J2", "J3", "J1"), pile_size=4,
        round_value=12, plays_this_round=({"player": "J1", "count": 2},), current_play={"player": "J1", "count": 2},
        discardable_values=(), discarded_values=(), past_rounds=(),
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_estilos_registrados():
    assert set(pc.STYLES) == {"basic", "cot", "agresivo", "conservador", "probabilista"}


def test_check_style():
    pc.check_style("cot")
    with pytest.raises(ValueError):
        pc.check_style("agresiov")


def test_mensajes_de_jugar():
    msgs = pc.build_messages(obs())
    assert [m["role"] for m in msgs] == ["system", "user"]
    system, user = msgs[0]["content"], msgs[1]["content"]
    assert '"action": "play"' in system and '"action": "challenge"' not in system
    assert "Tus cartas (5): 1, 3, 3, 7, 12" in user
    assert "Valor de la ronda: 12 (rey)" in user
    assert "Montón central: 4 cartas" in user


def test_mensajes_de_desconfiar():
    msgs = pc.build_messages(obs(decision="challenge"))
    assert '"action": "challenge"' in msgs[0]["content"] and '"action": "play"' not in msgs[0]["content"]
    assert "DESCONFÍAS de la última jugada de J1" in msgs[1]["content"]


def test_abrir_ronda():
    user = pc.build_messages(obs(round_value=None, plays_this_round=(), current_play=None, pile_size=0))[1]["content"]
    assert "Abres tú la ronda" in user and "nunca el 1" in user
    assert "Valor de la ronda" not in user


def test_descarte_visible_y_grupos_descartados():
    user = pc.build_messages(obs(discardable_values=(7,), discarded_values=(4,)))[1]["content"]
    assert "Puedes descartar los grupos" in user and "7" in user
    assert "Grupos ya descartados" in user


def test_historial_de_rondas():
    r = {"round": 2, "player": "J3", "declared_value": 10, "declared_count": 1, "challenger": "J1",
         "revealed_cards": [5], "was_true": False, "pile_taker": "J3", "pile_size": 3}
    user = pc.build_messages(obs(past_rounds=(r,)))[1]["content"]
    assert "[Ronda 2 ya destapada]" in user and "era mentira" in user and "10 (sota)" in user


@pytest.mark.parametrize("style", ["cot", "agresivo", "conservador", "probabilista"])
def test_el_estilo_aparece_en_el_mensaje_de_sistema(style):
    system = pc.build_messages(obs(), style=style)[0]["content"]
    assert pc.STYLES[style] in system
    assert pc.STYLES[style] not in pc.build_messages(obs(), style="basic")[0]["content"]


def test_feedback_se_anade_al_final():
    user = pc.build_messages(obs(), feedback="Tu respuesta anterior fue RECHAZADA")[1]["content"]
    assert user.rstrip().endswith("RECHAZADA")


def test_no_filtra_cartas_ajenas():
    # solo aparecen las cartas de J2 (12 y 7 y 3...), nunca una mano ajena: el prompt no recibe nada más que obs
    user = pc.build_messages(obs())[1]["content"]
    assert "J1" in user and "revealed_hands" not in user