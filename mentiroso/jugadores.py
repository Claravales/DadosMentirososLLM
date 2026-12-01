"""Jugadores del Mentiroso. Todos tienen el método `actuar(obs, feedback) -> dict | str`.

  - JugadorAleatorio  -> bot sencillo, sin modelo (para probar)
  - JugadorHumano     -> juegas tú por consola
  - JugadorOllama     -> un modelo local servido por Ollama, usando prompts_cartas.py

Spec de jugador (para `crear_jugador`):  humano | aleatorio | ollama:<modelo>[@<estilo>]
"""
from __future__ import annotations

import json
import random
import urllib.request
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


class JugadorOllama:
    """Pregunta a un modelo local de Ollama (http://localhost:11434) con los prompts de prompts_cartas."""

    def __init__(self, modelo: str, estilo: str = "basic", host: str = "http://127.0.0.1:11434",
                 temperature: float = 0.7, timeout: float = 120.0):
        prompts_cartas.check_style(estilo)
        self.modelo, self.estilo, self.host = modelo, estilo, host.rstrip("/")
        self.temperature, self.timeout = temperature, timeout

    def actuar(self, obs: Observation, feedback: Optional[str] = None) -> str:
        payload = {
            "model": self.modelo,
            "messages": prompts_cartas.build_messages(obs, feedback, self.estilo),
            "stream": False,
            "options": {"temperature": self.temperature},
        }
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
