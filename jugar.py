"""Juega una partida del Mentiroso con cartas.

Ejemplos:
  python jugar.py humano aleatorio aleatorio
  python jugar.py aleatorio ollama:llama3.2@cot ollama:llama3.2@agresivo --seed 7
Los jugadores se llaman J1, J2, ... en el orden indicado (sentido de las agujas del reloj).
Cada partida se guarda en logs/partida_<fecha>.txt (narración) y .jsonl (detalle, con errores).
"""
import argparse
import random

from mentiroso.juego import SEMILLA_MAX, Partida
from mentiroso.jugadores import crear_jugador


def main() -> None:
    parser = argparse.ArgumentParser(description="Mentiroso con cartas")
    parser.add_argument("jugadores", nargs="+", help="humano | aleatorio | ollama:<modelo>[@<estilo>]")
    parser.add_argument("--seed", type=int, default=None, help="semilla para repetir el reparto (si no la pones, se elige una al azar y se muestra)")
    parser.add_argument("--logs", default="logs", help="carpeta donde se guarda cada partida (por defecto: logs)")
    parser.add_argument("--sin-log", action="store_true", help="no guardar la partida")
    args = parser.parse_args()

    jugadores = {f"J{i + 1}": crear_jugador(spec) for i, spec in enumerate(args.jugadores)}
    seed = args.seed if args.seed is not None else random.randrange(SEMILLA_MAX + 1)
    if args.seed is None:
        print(f"Semilla aleatoria: {seed}  (para repetir esta partida: --seed {seed})")
    resultado = Partida(jugadores, seed=seed, log_dir=None if args.sin_log else args.logs).jugar()
    print(resultado)


if __name__ == "__main__":
    main()
