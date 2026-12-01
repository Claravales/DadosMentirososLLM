"""Árbitro del Mentiroso con cartas (reglas en README._REGLAS_MentirosoCartas.md).

Piezas:
  - crear_baraja / repartir   -> baraja española de 40 cartas y reparto a partes iguales
  - Observation               -> lo que ve UN jugador (campos exactos que espera prompts_cartas.py)
  - parse_respuesta           -> saca el JSON de la respuesta (texto libre de un modelo o dict)
  - validar_jugada / validar_desconfianza -> comprueban que la acción es legal
  - Partida                   -> el bucle del juego
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from typing import Optional

VALORES = (1, 2, 3, 4, 5, 6, 7, 10, 11, 12)
VALORES_DECLARABLES = tuple(v for v in VALORES if v != 1)  # el as es comodín: no se declara
PALOS = ("oros", "copas", "espadas", "bastos")
MAX_TURNOS = 500          # límite de seguridad (ver "Decisiones de implementación")
MAX_INTENTOS = 3          # respuestas inválidas seguidas antes de jugar por el jugador
HISTORIAL_MAX = 10        # rondas destapadas que se pasan en la observación (para no alargar el prompt)


# ------------------------------------------------------------------ baraja y reparto
def crear_baraja() -> list[tuple[int, str]]:
    return [(v, p) for p in PALOS for v in VALORES]


def repartir(nombres: list[str], rng: random.Random) -> tuple[dict[str, list[int]], Optional[str]]:
    """Reparte toda la baraja a partes iguales. Devuelve (manos, quien_tiene_el_3_de_oros).
    Las cartas que sobran se retiran al azar sin que nadie las vea."""
    baraja = crear_baraja()
    rng.shuffle(baraja)
    por_jugador = len(baraja) // len(nombres)
    manos, primero = {}, None
    for i, nombre in enumerate(nombres):
        cartas = baraja[i * por_jugador:(i + 1) * por_jugador]
        if (3, "oros") in cartas:
            primero = nombre
        manos[nombre] = sorted(v for v, _ in cartas)
    return manos, primero


# ------------------------------------------------------------------ observación
@dataclass(frozen=True)
class Observation:
    you: str
    round_number: int
    decision: str                       # "play" | "challenge"
    your_hand: tuple
    card_counts: dict
    turn_order: tuple
    pile_size: int
    round_value: Optional[int]
    plays_this_round: tuple
    current_play: Optional[dict]
    discardable_values: tuple
    discarded_values: tuple
    past_rounds: tuple


def grupos_de_cuatro(mano) -> tuple[int, ...]:
    return tuple(sorted(v for v, n in Counter(mano).items() if n == 4))


# ------------------------------------------------------------------ lectura de respuestas
_THINK_RE = re.compile(r"<think>.*?(</think>|$)", re.DOTALL | re.IGNORECASE)
_JSON_RE = re.compile(r"\{[^{}]*\}")


def parse_respuesta(respuesta) -> Optional[dict]:
    """Devuelve el ÚLTIMO objeto JSON válido de la respuesta (o el dict tal cual)."""
    if isinstance(respuesta, dict):
        return respuesta
    if not respuesta:
        return None
    texto = _THINK_RE.sub(" ", str(respuesta))
    for trozo in reversed(_JSON_RE.findall(texto)):
        try:
            obj = json.loads(trozo)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "action" in obj:
            return obj
    return None


def _entero(x) -> Optional[int]:
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, str) and x.strip().isdigit():
        return int(x)
    return None


def _lista_enteros(x) -> Optional[list[int]]:
    if x is None:
        return []
    if not isinstance(x, list):
        x = [x]
    nums = [_entero(v) for v in x]
    return None if any(n is None for n in nums) else nums


def _contiene(mano, cartas) -> bool:
    return not (Counter(cartas) - Counter(mano))


def validar_jugada(accion: Optional[dict], obs: Observation) -> tuple[Optional[dict], Optional[str]]:
    """Comprueba una respuesta de decision == "play".
    Devuelve (jugada_normalizada, None) o (None, mensaje_de_error).
    jugada_normalizada = {"discard": [...], "value": int | None, "cards": [...]}"""
    if accion is None:
        return None, "No encontré ningún objeto JSON con la clave \"action\"."
    tipo = str(accion.get("action", "")).strip().lower()
    if tipo not in ("play", "discard"):
        return None, f"'action' debe ser \"play\" (o \"discard\"), no {accion.get('action')!r}."

    descarte = _lista_enteros(accion.get("discard"))
    if descarte is None:
        return None, "'discard' debe ser una lista de números enteros."
    for v in descarte:
        if v not in obs.discardable_values:
            return None, f"No puedes descartar el {v}: no tienes las cuatro cartas de ese valor."
    if len(set(descarte)) != len(descarte):
        return None, "No repitas valores en 'discard'."
    mano = list(obs.your_hand)
    for v in descarte:
        for _ in range(4):
            mano.remove(v)

    if not mano:  # descartar le deja sin cartas: gana, no hace falta jugar
        return {"discard": descarte, "value": None, "cards": []}, None
    if tipo == "discard":
        return None, "Sólo puedes responder \"discard\" si al descartar te quedas sin cartas. Usa \"play\"."

    valor = _entero(accion.get("value"))
    if obs.round_value is not None:
        if valor != obs.round_value:
            return None, f"El valor de la ronda es {obs.round_value}: 'value' tiene que ser {obs.round_value}."
    elif valor not in VALORES_DECLARABLES:
        return None, f"'value' tiene que ser uno de {list(VALORES_DECLARABLES)} (nunca el 1)."

    cartas = _lista_enteros(accion.get("cards"))
    if not cartas:
        return None, "'cards' debe ser una lista con al menos una carta de tu mano."
    if not _contiene(mano, cartas):
        return None, f"Las cartas {cartas} no están en tu mano {sorted(mano)}."
    return {"discard": descarte, "value": valor, "cards": cartas}, None


def validar_desconfianza(accion: Optional[dict]) -> tuple[Optional[bool], Optional[str]]:
    """Devuelve (True si desconfía / False si cree, None) o (None, error)."""
    if accion is None:
        return None, "No encontré ningún objeto JSON con la clave \"action\"."
    tipo = str(accion.get("action", "")).strip().lower()
    if tipo == "challenge":
        return True, None
    if tipo == "believe":
        return False, None
    return None, f"'action' debe ser \"challenge\" o \"believe\", no {accion.get('action')!r}."


# ------------------------------------------------------------------ partida
class Partida:
    def __init__(self, jugadores: dict, seed: Optional[int] = None, verbose: bool = True,
                 max_turnos: int = MAX_TURNOS):
        if not 2 <= len(jugadores) <= 6:
            raise ValueError("El Mentiroso se juega de 2 a 6 jugadores.")
        self.jugadores = jugadores                    # nombre -> jugador (con método actuar)
        self.nombres = list(jugadores)                # orden de las agujas del reloj
        self.rng = random.Random(seed)
        self.verbose, self.max_turnos = verbose, max_turnos
        self.manos, primero = repartir(self.nombres, self.rng)
        self.turno = primero or self.rng.choice(self.nombres)
        self.round_number = 1
        self.monton: list[int] = []
        self.round_value: Optional[int] = None
        self.plays_this_round: list[dict] = []
        self.discarded_values: list[int] = []
        self.past_rounds: list[dict] = []
        self.errores = {n: 0 for n in self.nombres}   # respuestas inválidas por jugador
        self.ganador: Optional[str] = None

    # ---------------------------------------------------------- utilidades
    def decir(self, texto: str) -> None:
        if self.verbose:
            print(texto)

    def siguiente(self, nombre: str) -> str:
        return self.nombres[(self.nombres.index(nombre) + 1) % len(self.nombres)]

    def observacion(self, nombre: str, decision: str) -> Observation:
        i = self.nombres.index(nombre)
        mano = tuple(sorted(self.manos[nombre]))
        return Observation(
            you=nombre,
            round_number=self.round_number,
            decision=decision,
            your_hand=mano,
            card_counts={n: len(self.manos[n]) for n in self.nombres},
            turn_order=tuple(self.nombres[i:] + self.nombres[:i]),
            pile_size=len(self.monton),
            round_value=self.round_value,
            plays_this_round=tuple(dict(p) for p in self.plays_this_round),
            current_play=dict(self.plays_this_round[-1]) if self.plays_this_round else None,
            discardable_values=grupos_de_cuatro(mano) if decision == "play" else (),
            discarded_values=tuple(self.discarded_values),
            past_rounds=tuple(self.past_rounds[-HISTORIAL_MAX:]),
        )

    def preguntar(self, nombre: str, obs: Observation, validar):
        """Pide una acción al jugador y la valida; reintenta con feedback si es inválida."""
        feedback = None
        for _ in range(MAX_INTENTOS):
            try:
                respuesta = self.jugadores[nombre].actuar(obs, feedback)
            except Exception as exc:  # p. ej. Ollama caído: cuenta como respuesta inválida
                respuesta, error = None, f"error del jugador: {exc}"
            else:
                resultado, error = validar(parse_respuesta(respuesta))
                if error is None:
                    return resultado
            self.errores[nombre] += 1
            self.decir(f"   ({nombre}: respuesta inválida -> {error})")
            feedback = (f"Tu respuesta anterior fue RECHAZADA: {error}\n"
                        "Responde de nuevo con el formato pedido.")
        return None  # el árbitro decide por él

    # ---------------------------------------------------------- un turno
    def jugar_turno(self) -> None:
        nombre = self.turno
        obs = self.observacion(nombre, "play")
        jugada = self.preguntar(nombre, obs, lambda a: validar_jugada(a, obs))
        if jugada is None:  # jugada por defecto: una carta al azar, declarando el valor de la ronda
            valor = self.round_value or self.rng.choice(VALORES_DECLARABLES)
            jugada = {"discard": [], "value": valor, "cards": [self.rng.choice(self.manos[nombre])]}
            self.decir(f"   ({nombre} no dio una jugada válida: el árbitro juega una carta por él)")

        for v in jugada["discard"]:
            for _ in range(4):
                self.manos[nombre].remove(v)
            self.discarded_values.append(v)
            self.decir(f"{nombre} descarta los cuatro {v} (boca arriba).")
        if not self.manos[nombre]:
            self.ganador = nombre
            return

        if self.round_value is None:
            self.round_value = jugada["value"]
        for c in jugada["cards"]:
            self.manos[nombre].remove(c)
        self.monton.extend(jugada["cards"])
        self.plays_this_round.append({"player": nombre, "count": len(jugada["cards"])})
        ultima = list(jugada["cards"])
        self.decir(f"{nombre} juega {len(ultima)} carta(s) y declara: {len(ultima)} x {self.round_value}. "
                   f"(le quedan {len(self.manos[nombre])})")

        # ¿alguien desconfía? Se pregunta en el sentido del reloj, empezando por el siguiente
        otro = self.siguiente(nombre)
        while otro != nombre:
            obs_c = self.observacion(otro, "challenge")
            if self.preguntar(otro, obs_c, validar_desconfianza):
                self.resolver(nombre, otro, ultima)
                return
            otro = self.siguiente(otro)

        if not self.manos[nombre]:  # se quedó sin cartas y nadie desconfió
            self.ganador = nombre
            return
        self.turno = self.siguiente(nombre)

    def resolver(self, jugador: str, desconfiado_por: str, ultima: list[int]) -> None:
        era_verdad = all(c == self.round_value or c == 1 for c in ultima)
        recoge = desconfiado_por if era_verdad else jugador
        self.decir(f"¡{desconfiado_por} desconfía! Cartas destapadas: {ultima} -> "
                   f"{'era VERDAD' if era_verdad else 'era MENTIRA'}. {recoge} recoge {len(self.monton)} carta(s).")
        self.past_rounds.append({
            "round": self.round_number, "player": jugador, "declared_value": self.round_value,
            "declared_count": len(ultima), "challenger": desconfiado_por, "revealed_cards": list(ultima),
            "was_true": era_verdad, "pile_taker": recoge, "pile_size": len(self.monton),
        })
        self.manos[recoge].extend(self.monton)
        self.monton = []
        self.round_value = None
        self.plays_this_round = []
        self.round_number += 1
        if era_verdad and not self.manos[jugador]:  # jugó sus últimas cartas y decía la verdad
            self.ganador = jugador
            return
        self.turno = self.siguiente(recoge)

    # ---------------------------------------------------------- partida completa
    def jugar(self) -> dict:
        self.decir(f"Jugadores: {', '.join(self.nombres)}. Empieza {self.turno}.")
        turnos = 0
        while self.ganador is None and turnos < self.max_turnos:
            turnos += 1
            self.jugar_turno()
        if self.ganador:
            self.decir(f"\n*** ¡{self.ganador} se queda sin cartas y GANA! ({turnos} turnos) ***")
        else:
            self.decir(f"\nLímite de {self.max_turnos} turnos alcanzado: partida no terminada.")
        return {"ganador": self.ganador, "terminada": self.ganador is not None,
                "turnos": turnos, "rondas": self.round_number, "errores": dict(self.errores)}
