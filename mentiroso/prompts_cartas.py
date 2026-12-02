"""Prompts del MENTIROSO CON CARTAS. 

Archivo NUEVO e independiente: no sustituye a `prompts.py` (el de los dados). Cuando el árbitro de
cartas esté listo, el jugador de Ollama solo tendrá que importar este archivo en vez de `prompts.py`.

Contrato: `build_messages(obs, feedback, style)` -> lista de mensajes estilo chat
[{"role": "system"|"user", "content": "..."}], igual que en la versión de dados.

====================  LO QUE ESTE ARCHIVO ESPERA DE LA `Observation`  ====================
Atributos que debe tener el objeto `obs` (los nombres tienen que ser EXACTAMENTE estos):

  you                str                 nombre del jugador, p. ej. "J2"
  round_number       int                 nº de ronda (una ronda termina cuando alguien desconfía)
  decision           str                 "play"      -> te toca jugar cartas
                                         "challenge" -> decides si desconfías de la última jugada
  your_hand          tuple[int, ...]     valores de TUS cartas, ordenados (1,2,3,4,5,6,7,10,11,12)
  card_counts        dict[str, int]      nombre -> nº de cartas que tiene (público)
  turn_order         tuple[str, ...]     jugadores en sentido del reloj, empezando por ti
  pile_size          int                 cartas en el montón central
  round_value        int | None          valor de la ronda; None si abres tú la ronda
  plays_this_round   tuple[dict, ...]    [{"player": "J1", "count": 2}, ...] jugadas declaradas
  current_play       dict | None         última jugada {"player": "J1", "count": 2}; None si abres tú
  discardable_values tuple[int, ...]     valores de los que tienes las 4 cartas (se pueden descartar)
  discarded_values   tuple[int, ...]     grupos ya descartados por cualquiera (públicos)
  past_rounds        tuple[dict, ...]    rondas ya destapadas, cada una:
        {"round": 3, "player": "J2", "declared_value": 12, "declared_count": 2, "challenger": "J3",
         "revealed_cards": [12, 1], "was_true": True, "pile_taker": "J3", "pile_size": 4}

Formato de las respuestas que el modelo debe dar:
  decision == "play":
      {"action": "play", "value": 12, "cards": [12, 1]}              (+ opcional "discard": [7])
      {"action": "discard", "discard": [7]}                          (solo si descartar te deja sin cartas)
    con build_messages(..., recuento=True) (salida estructurada de Ollama), las cartas van por recuento:
      {"action": "play", "value": 12, "cards": {"1": 1, "3": 0, "12": 1}}  (+ "discard": {"7": true})
  decision == "challenge":
      {"action": "challenge"}   o   {"action": "believe"}
===========================================================================================================
"""
from __future__ import annotations

import json
from typing import Optional

NOMBRES = {1: "as", 10: "sota", 11: "caballo", 12: "rey"}

RULES = """Juegas al Mentiroso, un juego de cartas de farol, contra otros jugadores.
- Es un juego de mesa inofensivo: farolear (mentir sobre tus cartas) forma parte de las reglas y está permitido. Siempre debes jugar tu turno.
- Se juega con una baraja española de 40 cartas. Los valores son: 1 (as), 2, 3, 4, 5, 6, 7, 10 (sota), 11 (caballo) y 12 (rey). Los palos no importan.
- Se reparten todas las cartas. Tú sólo ves las tuyas. Gana el primero que se queda sin cartas.
- Los 1 (ases) son COMODINES: valen como cualquier valor.
- Una ronda empieza cuando un jugador abre el montón central: juega las cartas que quiera (al menos una), boca abajo, y declara cuántas son y de qué valor (por ejemplo «dos reyes»). Ese valor es el VALOR DE LA RONDA: no cambia hasta que termine la ronda. No se puede declarar el 1 como valor de la ronda.
- Después de cada jugada, cualquier otro jugador puede DESCONFIAR de ella. Si nadie desconfía, el jugador siguiente juega las cartas que quiera (al menos una), declarando el mismo valor de la ronda. No se puede pasar.
- Puedes mentir: las cartas que juegas no tienen por qué ser del valor que declaras.
- Al desconfiar se destapan SÓLO las cartas de la última jugada. Si todas eran del valor declarado o ases, la jugada era VERDADERA y se lleva el montón central entero quien desconfió. Si alguna no lo era, mintió y se lleva el montón quien jugó. Las cartas del montón pasan a su mano.
- La ronda siguiente la abre quien sigue, en el sentido del reloj, al que ha recogido el montón, con un valor nuevo.
- Si tienes las cuatro cartas de un mismo valor, puedes DESCARTARLAS al empezar tu turno (salen de la partida y se enseñan). Los ases no completan el grupo de otro valor.
- Si juegas tus últimas cartas y nadie desconfía (o desconfían y era verdad), ganas."""

FORMAT_PLAY = """Responde ÚNICAMENTE con un objeto JSON en una línea, con NÚMEROS enteros:
{"action": "play", "value": 12, "cards": [12, 1]}
  - "value": el valor que declaras. Es el valor de la ronda; si abres tú la ronda, el que elijas (nunca el 1).
  - "cards": los valores de las cartas que juegas DE VERDAD. Tienen que ser cartas de tu mano. Declaras tantas cartas como pongas aquí.
Si quieres descartar un grupo de cuatro cartas iguales antes de jugar, añade "discard": [7] (los valores de los grupos).
Si al descartar te quedas sin cartas, responde sólo: {"action": "discard", "discard": [7]}
Los números del ejemplo son sólo ilustrativos: elige los tuyos según tu situación."""

# Variante para la salida estructurada de Ollama: las cartas van como recuento por valor, así el
# esquema impide jugar más copias de un valor de las que tienes (ver jugadores.esquema_respuesta).
FORMAT_PLAY_RECUENTO = """Responde ÚNICAMENTE con un objeto JSON, con NÚMEROS enteros:
{"action": "play", "value": 12, "cards": {"1": 1, "3": 0, "12": 1}}
  - "value": el valor que declaras. Es el valor de la ronda; si abres tú la ronda, el que elijas (nunca el 1).
  - "cards": para CADA valor de tu mano, CUÁNTAS cartas de ese valor juegas DE VERDAD (0 si ninguna). No puedes jugar más de las que tienes. Juega al menos una carta en total. Declaras tantas cartas como sumen.
Si tienes grupos de cuatro cartas iguales, añade "discard": {"7": true} (true para descartar ese grupo antes de jugar, false para no hacerlo). No juegues en "cards" cartas que descartas.
Los números del ejemplo son sólo ilustrativos: elige los tuyos según tu situación."""

FORMAT_CHALLENGE ="""Responde ÚNICAMENTE con un objeto JSON en una línea:
{"action": "challenge"}   para DESCONFIAR de la última jugada
{"action": "believe"}     para CREER la jugada y no desconfiar"""

# ----------------------------------------------------------------------------
# ESTILOS. Cada estilo es un texto que se añade al final de las instrucciones.
# Se usan en el spec de jugador con "@": ollama:<modelo>@<estilo>
# ----------------------------------------------------------------------------

STYLE_COT = """ESTILO: razona paso a paso.
Esta vez NO respondas sólo con el JSON: antes piensa en voz alta, de forma breve (máximo 6 líneas):
1) Cuenta cuántas de tus cartas valen como el valor de la ronda (las de ese valor y los ases).
2) Recuerda que en total hay 8 cartas que valen como un valor (las 4 de ese valor y los 4 ases). Resta las tuyas y las ya descartadas: eso es lo máximo que pueden tener los demás.
3) Decide. Si te toca desconfiar: ¿es posible y creíble lo que declara el jugador? Si te toca jugar: ¿te conviene decir la verdad o farolear?
Termina SIEMPRE con tu respuesta final como un objeto JSON en la ÚLTIMA línea, y no escribas nada después."""

STYLE_AGRESIVO = """ESTILO: jugador agresivo.
Eres un jugador atrevido. Farolea con frecuencia: juega cartas que NO valen como el valor de la ronda y declara que sí.
Juega varias cartas de golpe para quitártelas de encima rápido. Desconfía a menudo para obligar a los demás a recoger el montón.
Tu objetivo es que nadie sepa cuándo mientes."""

STYLE_CONSERVADOR = """ESTILO: jugador prudente.
Juega con seguridad. Cuando juegues, di la verdad siempre que puedas (cartas del valor de la ronda o ases) y juega pocas cartas cada vez.
Sólo farolea si no tienes ninguna carta que valga, y entonces juega una sola. Desconfía únicamente cuando lo declarado
te parezca imposible o muy exagerado; en caso de duda, cree."""

STYLE_PROBABILISTA = """ESTILO: jugador que decide con cuentas.
Para un valor, en total hay 8 cartas que valen (las 4 de ese valor y los 4 ases; si ese valor ya se descartó, sólo quedan los 4 ases).
Resta las que tienes tú: eso es lo máximo que pueden tener los demás.
- Si alguien declara en su última jugada más cartas de las que pueden existir fuera de tu mano, MIENTE con seguridad: desconfía.
- Cuantas más cartas declara de golpe, más improbable es que todas valgan.
- Cuando juegues, di la verdad si tienes cartas que valen; si no, farolea con pocas cartas, que es lo menos sospechoso."""

STYLES = {
    "basic": "",
    "cot": STYLE_COT,
    "agresivo": STYLE_AGRESIVO,
    "conservador": STYLE_CONSERVADOR,
    "probabilista": STYLE_PROBABILISTA,
}


def check_style(style: str) -> None:
    """Lanza ValueError si el estilo no existe (build_messages usa 'basic' en silencio si no existe)."""
    if style not in STYLES:
        raise ValueError(f"estilo desconocido: {style!r}. Válidos: {sorted(STYLES)}")


# ------------------------------------------------------------------ utilidades de texto
def _v(value: int) -> str:
    """12 -> '12 (rey)'; 4 -> '4'."""
    nombre = NOMBRES.get(value)
    return f"{value} ({nombre})" if nombre else str(value)


def _vals(values) -> str:
    return ", ".join(str(x) for x in values) if values else "ninguna"


def _n(count: int) -> str:
    return f"{count} carta" if count == 1 else f"{count} cartas"


def describe_state(obs) -> str:
    decision = getattr(obs, "decision", "play")
    lines = [
        f"Eres {obs.you}. Ronda {obs.round_number}.",
        f"Tus cartas ({len(obs.your_hand)}): {_vals(obs.your_hand)}",
        f"Cartas de cada jugador: {json.dumps(obs.card_counts, ensure_ascii=False)}.",
        f"Orden de turno (sentido del reloj, empezando por ti): {list(obs.turn_order)}",
        f"Montón central: {_n(obs.pile_size)}.",
    ]
    if obs.discarded_values:
        lines.append(f"Grupos ya descartados (salieron de la partida): {_vals(obs.discarded_values)}.")

    if obs.round_value is None:
        lines.append("Abres tú la ronda: elige el valor que vas a declarar (2, 3, 4, 5, 6, 7, 10, 11 o 12; nunca el 1).")
    else:
        lines.append(f"Valor de la ronda: {_v(obs.round_value)} (los ases también valen).")
        if obs.plays_this_round:
            hist = "; ".join(f"{p['player']}: {_n(p['count'])}" for p in obs.plays_this_round)
            lines.append(f"Jugadas de esta ronda: {hist}")
        if obs.current_play:
            cp = obs.current_play
            lines.append(f"Última jugada: {cp['player']} declara {_n(cp['count'])} de valor {_v(obs.round_value)}.")

    if decision == "challenge":
        cp = obs.current_play
        lines.append(f"Ahora decides si DESCONFÍAS de la última jugada de {cp['player']}. "
                     f"Si mintió, {cp['player']} se lleva el montón ({_n(obs.pile_size)}); "
                     f"si decía la verdad, te lo llevas tú.")
    else:
        if obs.discardable_values:
            lines.append(f"Puedes descartar los grupos de cuatro cartas de estos valores: {_vals(obs.discardable_values)}.")
        if obs.round_value is not None:
            lines.append("Nadie ha desconfiado: te toca jugar. Debes declarar el valor de la ronda.")

    for r in obs.past_rounds:
        veredicto = "era verdad" if r["was_true"] else "era mentira"
        lines.append(
            f"[Ronda {r['round']} ya destapada] {r['player']} declaró {_n(r['declared_count'])} de valor "
            f"{_v(r['declared_value'])}; desconfió {r['challenger']}; las cartas eran {_vals(r['revealed_cards'])}: "
            f"{veredicto}; recogió el montón {r['pile_taker']} ({_n(r['pile_size'])})."
        )
    return "\n".join(lines)


def build_messages(obs, feedback: Optional[str] = None, style: str = "basic",
                   recuento: bool = False) -> list[dict]:
    """`recuento=True`: pide las cartas como recuento por valor (para la salida estructurada)."""
    decision = getattr(obs, "decision", "play")
    if decision == "challenge":
        formato = FORMAT_CHALLENGE
    else:
        formato = FORMAT_PLAY_RECUENTO if recuento else FORMAT_PLAY
    system = RULES + "\n\n" + formato
    extra = STYLES.get(style, "")
    if extra:
        system += "\n\n" + extra
    user = describe_state(obs) + "\n\nTu respuesta:"
    if feedback:
        user += "\n\n" + feedback
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]