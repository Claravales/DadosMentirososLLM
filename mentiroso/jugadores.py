"""Jugadores del Mentiroso. Todos tienen el método `actuar(obs, feedback) -> dict | str`.

  - JugadorAleatorio  -> bot sencillo, sin modelo (para probar)
  - JugadorHumano     -> juegas tú por consola
  - JugadorOllama     -> un modelo local servido por Ollama, usando prompts_cartas.py

Spec de jugador (para `crear_jugador`):  humano | aleatorio | ollama:<modelo>[@<estilo>]
"""
from __future__ import annotations

import itertools
import json
import random
import urllib.request
from collections import Counter
from typing import Optional

from . import prompts_cartas
from .juego import VALORES_DECLARABLES, Observation


class JugadorAleatorio:
    """Juega 1-2 cartas; dice la verdad si puede; desconfía de vez en cuando."""

    def __init__(self, prob_desconfiar: float = 0.25, seed: Optional[int] = None):
        self.prob_desconfiar = prob_desconfiar
        self.rng = random.Random(seed)

    def actuar(self, obs: Observation, feedback: Optional[str] = None) -> dict:
        if obs.decision == "challenge":
            return {"action": "challenge" if self.rng.random() < self.prob_desconfiar else "believe"}
        descarte = list(obs.discardable_values)
        mano = list(obs.your_hand)
        for v in descarte:
            for _ in range(4):
                mano.remove(v)
        if not mano:
            return {"action": "discard", "discard": descarte}
        valor = obs.round_value or self.rng.choice([v for v in mano if v != 1] or list(VALORES_DECLARABLES))
        buenas = [c for c in mano if c in (valor, 1)]
        if buenas:
            cartas = buenas[: self.rng.randint(1, 2)]
        else:  # farol con una carta
            cartas = [self.rng.choice(mano)]
        return {"action": "play", "value": valor, "cards": cartas, "discard": descarte}


class JugadorHumano:
    """Juegas tú por consola."""

    def actuar(self, obs: Observation, feedback: Optional[str] = None) -> dict:
        if feedback:
            print(f"   ¡Ojo! {feedback.splitlines()[0]}")
        if obs.decision == "challenge":
            cp = obs.current_play
            r = input(f"[{obs.you}] {cp['player']} declara {cp['count']} x {obs.round_value}. "
                      f"Tu mano: {list(obs.your_hand)}. ¿Desconfías? (s/n): ").strip().lower()
            return {"action": "challenge" if r.startswith("s") else "believe"}

        print(f"\n[{obs.you}] Tu mano: {list(obs.your_hand)}   Montón: {obs.pile_size}   "
              f"Cartas: {obs.card_counts}")
        accion: dict = {"action": "play"}
        if obs.discardable_values:
            r = input(f"Puedes descartar los cuatro de: {list(obs.discardable_values)}. "
                      "¿Cuáles descartas? (números separados por espacios, o Enter para ninguno): ")
            accion["discard"] = [int(x) for x in r.split() if x.isdigit()]
        if obs.round_value is None:
            accion["value"] = int(input(f"Abres la ronda. Valor a declarar {list(VALORES_DECLARABLES)}: ") or 0)
        else:
            print(f"Valor de la ronda: {obs.round_value}")
            accion["value"] = obs.round_value
        r = input("Cartas que juegas DE VERDAD (separadas por espacios): ")
        accion["cards"] = [int(x) for x in r.split() if x.isdigit()]
        return accion


def esquema_respuesta(obs: Observation) -> dict:
    """JSON schema para la salida estructurada de Ollama: el modelo SÓLO puede escribir una
    respuesta con la forma correcta, con valores permitidos y cartas que tiene en la mano.

    Las cartas van como RECUENTO por valor ({"12": 2, "1": 0, ...}), no como lista: con una lista
    el esquema no puede impedir repetir un valor más veces de las que se tiene (los modelos
    pequeños escribían [12, 12, 12, ...] teniendo dos). Con el recuento, cada valor tiene como
    máximo las copias que hay en la mano. El descarte va igual: {"7": true/false}, sin repeticiones.

    Si hay grupos que se pueden descartar, el esquema es un "anyOf" con una variante por cada
    combinación de descartes: en la variante en que descarta el 7, "cards" ya no tiene el 7
    (si no, el modelo descartaba el grupo y además jugaba cartas de ese valor)."""
    if obs.decision == "challenge":
        return {"type": "object", "required": ["action"],
                "properties": {"action": {"type": "string", "enum": ["challenge", "believe"]}}}
    valores = [obs.round_value] if obs.round_value is not None else list(VALORES_DECLARABLES)
    grupos = list(obs.discardable_values)
    variantes = [_esquema_jugada(valores, Counter(obs.your_hand), grupos, eleccion)
                 for eleccion in itertools.product((False, True), repeat=len(grupos))]
    return variantes[0] if len(variantes) == 1 else {"anyOf": variantes}


def _esquema_jugada(valores: list[int], copias: Counter, grupos: list[int], eleccion: tuple) -> dict:
    """Una variante del esquema de jugada, con los descartes ya decididos (`eleccion`)."""
    propiedades: dict = {"action": {"type": "string", "enum": ["play"]}}
    requeridas = ["action"]
    if grupos:
        propiedades["discard"] = {"type": "object", "required": [str(v) for v in grupos],
                                  "properties": {str(v): {"type": "boolean", "enum": [d]}
                                                 for v, d in zip(grupos, eleccion)}}
        requeridas.append("discard")
    for v, descarta in zip(grupos, eleccion):
        if descarta:
            del copias[v]
    propiedades["value"] = {"type": "integer", "enum": valores}
    propiedades["cards"] = {"type": "object", "required": [str(v) for v in sorted(copias)],
                            "properties": {str(v): {"type": "integer", "enum": list(range(n + 1))}
                                           for v, n in sorted(copias.items())}}
    requeridas += ["value", "cards"]
    return {"type": "object", "required": requeridas, "properties": propiedades}


class JugadorOllama:
    """Pregunta a un modelo local de Ollama (http://localhost:11434) con los prompts de prompts_cartas.

    Con `estructurado=True` (por defecto, salvo con el estilo "cot") se usa la salida estructurada
    de Ollama con `esquema_respuesta`: el modelo no puede responder con un formato incorrecto."""

    def __init__(self, modelo: str, estilo: str = "basic", host: str = "http://127.0.0.1:11434",
                 temperature: float = 0.7, timeout: float = 120.0, estructurado: Optional[bool] = None):
        prompts_cartas.check_style(estilo)
        self.modelo, self.estilo, self.host = modelo, estilo, host.rstrip("/")
        self.temperature, self.timeout = temperature, timeout
        # "cot" necesita escribir su razonamiento en texto libre antes del JSON
        self.estructurado = estilo != "cot" if estructurado is None else estructurado

    def actuar(self, obs: Observation, feedback: Optional[str] = None) -> str:
        payload = {
            "model": self.modelo,
            "messages": prompts_cartas.build_messages(obs, feedback, self.estilo,
                                                      recuento=self.estructurado),
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        if self.estructurado:
            payload["format"] = esquema_respuesta(obs)
        req = urllib.request.Request(f"{self.host}/api/chat", data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return (data.get("message") or {}).get("content", "")


def crear_jugador(spec: str):
    """'humano' | 'aleatorio' | 'ollama:<modelo>[@<estilo>]'"""
    if spec == "humano":
        return JugadorHumano()
    if spec == "aleatorio":
        return JugadorAleatorio()
    if spec.startswith("ollama:"):
        modelo, _, estilo = spec[len("ollama:"):].partition("@")
        return JugadorOllama(modelo, estilo or "basic")
    raise ValueError(f"Jugador desconocido: {spec!r}. Usa humano, aleatorio u ollama:<modelo>[@<estilo>].")
