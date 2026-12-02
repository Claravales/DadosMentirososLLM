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
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

VALORES = (1, 2, 3, 4, 5, 6, 7, 10, 11, 12)
VALORES_DECLARABLES = tuple(v for v in VALORES if v != 1)  # el as es comodín: no se declara
PALOS = ("oros", "copas", "espadas", "bastos")
MAX_TURNOS = 500          # límite de seguridad (ver "Decisiones de implementación")
MAX_INTENTOS = 3          # respuestas inválidas seguidas antes de jugar por el jugador
SEMILLA_MAX = 9999        # semillas aleatorias entre 0 y este valor (igual que el selector de la web)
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
_DECODER = json.JSONDecoder()


def parse_respuesta(respuesta) -> Optional[dict]:
    """Devuelve el ÚLTIMO objeto JSON válido con "action" de la respuesta (o el dict tal cual).
    Admite objetos anidados, p. ej. {"action": "play", "cards": {"12": 2}}."""
    if isinstance(respuesta, dict):
        return respuesta
    if not respuesta:
        return None
    texto = _THINK_RE.sub(" ", str(respuesta))
    encontrado = None
    for m in re.finditer(r"\{", texto):
        try:
            obj, _ = _DECODER.raw_decode(texto, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict) and "action" in obj:
            encontrado = obj
    return encontrado


def _entero(x) -> Optional[int]:
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, str) and x.strip().isdigit():
        return int(x)
    return None


def _lista_enteros(x) -> Optional[list[int]]:
    """Lista de enteros. Acepta también el formato por recuento de la salida estructurada:
    {"12": 2, "1": 1} -> [1, 12, 12]   y   {"7": true, "10": false} -> [7]."""
    if x is None:
        return []
    if isinstance(x, dict):
        nums = []
        for k, n in x.items():
            v = _entero(k)
            if v is None:
                return None
            if isinstance(n, bool):
                n = int(n)
            n = _entero(n)
            if n is None:
                return None
            nums.extend([v] * n)
        return sorted(nums)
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
        return None, ("'cards' debe tener al menos una carta de tu mano "
                      "(en el formato por recuento, al menos un valor con 1 o más).")
    if not _contiene(mano, cartas):
        tienes, pones = Counter(mano), Counter(cartas)
        detalle = "; ".join(f"pusiste {pones[v]} de valor {v} y tienes {tienes[v]}"
                            for v in sorted(pones) if pones[v] > tienes[v])
        return None, f"Las cartas {cartas} no están en tu mano {sorted(mano)} ({detalle})."
    return {"discard": descarte, "value": valor, "cards": cartas}, None


def validar_desconfianza(accion: Optional[dict]) -> tuple[Optional[bool], Optional[str]]:
    """Devuelve (True si desconfía / False si cree, None) o (None, error)."""
    if accion is None:
        return None, "No encontré ningún objeto JSON con la clave \"action\"."
    tipo = str(accion.get("action", "")).strip().lower()
    if tipo in ("challenge", "desconfiar", "desconfío", "desconfio"):  # aceptamos también el español
        return True, None
    if tipo in ("believe", "creer", "creo"):
        return False, None
    return None, f"'action' debe ser \"challenge\" o \"believe\", no {accion.get('action')!r}."


# ------------------------------------------------------------------ partida
def describir_jugador(jugador) -> dict:
    """Tipo de jugador y, si es un modelo, cuál y con qué estilo (para el log)."""
    datos = {"tipo": type(jugador).__name__}
    for attr in ("modelo", "estilo"):
        if hasattr(jugador, attr):
            datos[attr] = getattr(jugador, attr)
    return datos


class Partida:
    def __init__(self, jugadores: dict, seed: Optional[int] = None, verbose: bool = True,
                 max_turnos: int = MAX_TURNOS, log_dir: Optional[str] = None):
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
        self.log_jsonl = self.log_txt = None
        if log_dir:
            self._abrir_log(Path(log_dir))
        self.registrar({"evento": "inicio", "seed": seed, "primero": self.turno,
                        "jugadores": {n: describir_jugador(j) for n, j in jugadores.items()},
                        "manos_iniciales": {n: sorted(m) for n, m in self.manos.items()}})

    # ---------------------------------------------------------- registro (logs)
    def _abrir_log(self, carpeta: Path) -> None:
        """Crea logs/partida_<fecha>.jsonl (detalle) y .txt (narración legible)."""
        carpeta.mkdir(parents=True, exist_ok=True)
        base = f"partida_{datetime.now():%Y%m%d-%H%M%S}"
        n, nombre = 1, base
        while (carpeta / f"{nombre}.jsonl").exists():
            n += 1
            nombre = f"{base}_{n}"
        self.log_jsonl = carpeta / f"{nombre}.jsonl"
        self.log_txt = carpeta / f"{nombre}.txt"

    def registrar(self, evento: dict) -> None:
        if self.log_jsonl:
            with open(self.log_jsonl, "a", encoding="utf-8") as f:
                f.write(json.dumps(evento, ensure_ascii=False, default=str) + "\n")

    # ---------------------------------------------------------- utilidades
    def decir(self, texto: str) -> None:
        if self.verbose:
            print(texto)
        if self.log_txt:
            with open(self.log_txt, "a", encoding="utf-8") as f:
                f.write(texto + "\n")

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
        for intento in range(1, MAX_INTENTOS + 1):
            t0 = time.perf_counter()
            resultado = None
            try:
                respuesta = self.jugadores[nombre].actuar(obs, feedback)
            except Exception as exc:  # p. ej. Ollama caído: cuenta como respuesta inválida
                respuesta, error = None, f"error del jugador: {type(exc).__name__}: {exc}"
            else:
                resultado, error = validar(parse_respuesta(respuesta))
            self.registrar({"evento": "respuesta", "ronda": self.round_number, "jugador": nombre,
                            "decision": obs.decision, "intento": intento, "respuesta": respuesta,
                            "valida": error is None, "error": error,
                            "segundos": round(time.perf_counter() - t0, 3)})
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
            self.registrar({"evento": "jugada_por_defecto", "ronda": self.round_number, "jugador": nombre})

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
        self.registrar({"evento": "jugada", "ronda": self.round_number, "jugador": nombre,
                        "descarta": jugada["discard"], "valor_declarado": self.round_value,
                        "cantidad": len(ultima), "cartas_reales": ultima,
                        "es_verdad": all(c in (self.round_value, 1) for c in ultima),
                        "le_quedan": len(self.manos[nombre])})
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
        self.registrar({"evento": "desconfianza", **self.past_rounds[-1]})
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
        resultado = {"ganador": self.ganador, "terminada": self.ganador is not None,
                     "turnos": turnos, "rondas": self.round_number, "errores": dict(self.errores)}
        self.registrar({"evento": "fin", **resultado,
                        "manos_finales": {n: sorted(m) for n, m in self.manos.items()}})
        if self.log_jsonl:
            print(f"Partida guardada en: {self.log_txt}  y  {self.log_jsonl}")
        return resultado
