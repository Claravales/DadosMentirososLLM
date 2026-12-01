"""Juega una partida del Mentiroso con cartas.

Ejemplos:
  python jugar.py humano aleatorio aleatorio
  python jugar.py aleatorio ollama:llama3.2@cot ollama:llama3.2@agresivo --seed 7
Los jugadores se llaman J1, J2, ... en el orden indicado (sentido de las agujas del reloj).
"""
import argparse

from mentiroso.juego import Partida
from mentiroso.jugadores import crear_jugador


def main() -> None:
    parser = argparse.ArgumentParser(description="Mentiroso con cartas")
    parser.add_argument("jugadores", nargs="+", help="humano | aleatorio | ollama:<modelo>[@<estilo>]")
    parser.add_argument("--seed", type=int, default=None, help="semilla para repetir el reparto")
    args = parser.parse_args()

    jugadores = {f"J{i + 1}": crear_jugador(spec) for i, spec in enumerate(args.jugadores)}
    resultado = Partida(jugadores, seed=args.seed).jugar()
    print(resultado)


if __name__ == "__main__":
    main()
