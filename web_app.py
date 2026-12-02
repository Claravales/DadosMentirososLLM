#!/usr/bin/env python3
"""Interfaz web del Mentiroso con cartas (se abre en el navegador, todo en local).

Uso:  python web_app.py [--port 8765] [--no-browser] [--logs logs]

Solo usa la librería estándar y el paquete `mentiroso/` tal cual está: NO modifica el árbitro ni los jugadores.
La partida real la juega `mentiroso.juego.Partida`; aquí solo se recogen sus eventos para dibujarlos.
El servidor escucha únicamente en 127.0.0.1 y se cierra solo al cerrar la pestaña.
Cada partida se guarda en logs/ (narración .txt y detalle .jsonl), igual que con jugar.py.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from mentiroso.juego import SEMILLA_MAX, Partida
from mentiroso.jugadores import crear_jugador
from mentiroso.prompts_cartas import STYLES

ROOT = Path(__file__).parent
INDEX = ROOT / "web" / "index.html"
LOGS = ROOT / "logs"
APP_ID = "mentiroso-cartas"
IDLE_TIMEOUT = 120  # s sin señales de la pestaña antes de cerrar (las pestañas ocultas se ralentizan)
BYE_GRACE = 5       # s de espera tras cerrar la pestaña (por si solo era un F5)
DEFAULT_OLLAMA = "http://127.0.0.1:11434"


class Stopped(Exception):
    """El usuario pulsó Parar."""


def say(text: str) -> None:
    if sys.stdout:
        print(text)


# ------------------------------------------------------------------ estado de la ejecución
class Run:
    """Lista de eventos que el navegador va consumiendo."""

    def __init__(self):
        self.lock = threading.Lock()
        self.events: list[dict] = []
        self.running = False
        self.error: str | None = None
        self.stop = threading.Event()

    def push(self, ev: dict) -> None:
        with self.lock:
            self.events.append(ev)

    def snapshot(self, since: int) -> dict:
        with self.lock:
            return {"events": self.events[since:], "next": len(self.events),
                    "running": self.running, "error": self.error}


RUN = Run()
LAST_SEEN = {"t": time.monotonic(), "bye": None}


class PartidaWeb(Partida):
    """La Partida de siempre, pero cada evento que registra también se manda a la interfaz."""

    def __init__(self, *args, emit, stop: threading.Event, **kwargs):
        self._emit, self._stop = emit, stop  # antes del super(): __init__ ya registra el evento "inicio"
        super().__init__(*args, verbose=False, **kwargs)

    def registrar(self, evento: dict) -> None:
        super().registrar(evento)
        self._emit(evento)

    def jugar_turno(self) -> None:
        if self._stop.is_set():
            raise Stopped()
        super().jugar_turno()


# ------------------------------------------------------------------ Ollama
def _ollama_tags(host: str = DEFAULT_OLLAMA, timeout: float = 3) -> list[dict] | None:
    """Modelos instalados ([{name, size}]), o None si el servidor no responde."""
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=timeout) as r:
            return json.load(r).get("models", [])
    except Exception:
        return None


def _start_ollama() -> bool:
    """Intenta arrancar Ollama en local. Devuelve False si no lo encuentra."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        if sys.platform == "win32":
            exe = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"
            if exe.exists():
                subprocess.Popen([str(exe)], creationflags=flags)
                return True
        elif sys.platform == "darwin" and Path("/Applications/Ollama.app").exists():
            subprocess.Popen(["open", "-a", "Ollama"])
            return True
        binary = shutil.which("ollama")
        if binary:
            subprocess.Popen([binary, "serve"], creationflags=flags,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    except OSError:
        pass
    return False


def _model_of(spec: str) -> str:
    return spec[len("ollama:"):].partition("@")[0]


def _ensure_ollama(specs: list[str], stop: threading.Event, push) -> None:
    """Si hay modelos de Ollama: lo arranca si hace falta y comprueba que estén instalados."""
    wanted = [_model_of(s) for s in specs if s.startswith("ollama:")]
    if not wanted:
        return
    tags = _ollama_tags()
    if tags is None:
        push({"type": "notice", "text": "Ollama no está en marcha. Intentando arrancarlo…"})
        if not _start_ollama():
            raise RuntimeError("No se puede conectar con Ollama. Ábrelo (icono de Ollama) y vuelve a intentarlo.")
        for _ in range(60):  # hasta ~60 s: la primera carga detecta la GPU
            time.sleep(1)
            if stop.is_set():
                raise Stopped()
            tags = _ollama_tags()
            if tags is not None:
                break
        else:
            raise RuntimeError("Se intentó arrancar Ollama pero no responde. Ábrelo a mano y vuelve a intentarlo.")
    installed = [m["name"] for m in tags]
    for model in wanted:
        if (model if ":" in model else model + ":latest") not in installed:
            raise RuntimeError(f"El modelo '{model}' no está instalado en Ollama "
                               f"(instalados: {', '.join(installed) or 'ninguno'}). Instálalo con:  ollama pull {model}")


# ------------------------------------------------------------------ ejecución
def _worker(cfg: dict, stop: threading.Event) -> None:
    """Una ejecución (varias partidas seguidas). `stop` es propio de ESTA ejecución."""
    def push(ev: dict) -> None:
        if not stop.is_set():
            RUN.push(ev)

    try:
        specs, n = cfg["players"], len(cfg["players"])
        _ensure_ollama(specs, stop, push)
        for g in range(cfg["games"]):
            if stop.is_set():
                raise Stopped()
            order = specs[g % n:] + specs[:g % n] if cfg["rotate"] else specs  # rotar asientos entre partidas
            seats = {f"J{i + 1}": s for i, s in enumerate(order)}
            # semilla aleatoria: un reparto nuevo en cada partida (se guarda en el log y se muestra para repetirla)
            seed = random.randrange(SEMILLA_MAX + 1) if cfg["random_seed"] else cfg["seed"] + g
            meta = {"_g": g + 1, "_total": cfg["games"], "_specs": seats, "_seed": seed}
            partida = PartidaWeb({name: crear_jugador(s) for name, s in seats.items()}, seed=seed,
                                 log_dir=None if cfg["no_log"] else str(LOGS),
                                 emit=lambda ev, meta=meta: push({**ev, **meta}), stop=stop)
            partida.jugar()
    except Stopped:
        pass  # el aviso «Detenido» ya lo puso /api/stop
    except Exception as exc:  # noqa: BLE001 - se muestra en la interfaz
        if not stop.is_set():
            RUN.error = f"{type(exc).__name__}: {exc}"
    finally:
        if RUN.stop is stop:  # si ya hay otra ejecución nueva, no le toques su estado
            RUN.running = False


def stop_run() -> None:
    with RUN.lock:
        if RUN.running:
            RUN.stop.set()
            RUN.running = False
            RUN.events.append({"type": "notice", "text": "Detenido."})


def start(body: dict, no_log: bool) -> tuple[int, dict]:
    if RUN.running:
        return 409, {"error": "Ya hay una ejecución en marcha."}
    try:
        players = [str(p).strip() for p in body.get("players", []) if str(p).strip()]
        cfg = {"players": players, "games": max(1, min(int(body.get("games", 5)), 500)),
               "seed": int(body.get("seed", 0)), "random_seed": bool(body.get("random_seed", False)),
               "rotate": bool(body.get("rotate", True)), "no_log": no_log}
    except (TypeError, ValueError) as exc:
        return 400, {"error": f"Parámetros inválidos: {exc}"}
    if not 2 <= len(players) <= 6:
        return 400, {"error": "El Mentiroso se juega de 2 a 6 jugadores."}
    for spec in players:
        if spec == "humano":
            return 400, {"error": "El jugador «humano» solo funciona por consola (python jugar.py humano ...)."}
        try:
            crear_jugador(spec)
        except ValueError as exc:
            return 400, {"error": str(exc)}
    with RUN.lock:
        RUN.events, RUN.error = [], None
    RUN.stop = stop = threading.Event()
    RUN.running = True
    threading.Thread(target=_worker, args=(cfg, stop), daemon=True).start()
    return 200, {"ok": True}


# ------------------------------------------------------------------ servidor HTTP
class Handler(BaseHTTPRequestHandler):
    no_log = False

    def log_message(self, *_):  # silencio
        pass

    def _send(self, code: int, payload, ctype: str = "application/json") -> None:
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _trusted(self) -> bool:
        """Solo aceptamos peticiones de nuestra propia página (evita CSRF / DNS rebinding desde otra web)."""
        hostname = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        if hostname not in ("127.0.0.1", "localhost"):
            return False
        origin = self.headers.get("Origin")
        return origin is None or urlparse(origin).hostname in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._trusted():
            return self._send(403, {"error": "prohibido"})
        url = urlparse(self.path)
        LAST_SEEN["t"], LAST_SEEN["bye"] = time.monotonic(), None
        if url.path in ("/", "/index.html"):
            self._send(200, INDEX.read_bytes(), "text/html")
        elif url.path == "/api/ping":
            self._send(200, {"app": APP_ID})
        elif url.path == "/api/models":
            tags = _ollama_tags(timeout=2)
            self._send(200, {"ollama": tags is not None, "styles": list(STYLES),
                             "models": [{"name": m["name"], "gb": round(m.get("size", 0) / 1e9, 1)} for m in tags or []]})
        elif url.path == "/api/events":
            try:
                since = int(parse_qs(url.query).get("since", ["0"])[0])
            except ValueError:
                since = 0
            self._send(200, RUN.snapshot(max(0, since)))
        else:
            self._send(404, {"error": "no encontrado"})

    def do_POST(self):
        if not self._trusted():
            return self._send(403, {"error": "prohibido"})
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "JSON inválido"})
        if url.path == "/api/start":
            code, payload = start(body, self.no_log)
            self._send(code, payload)
        elif url.path == "/api/stop":
            stop_run()
            self._send(200, {"ok": True})
        elif url.path == "/api/bye":  # la pestaña se está cerrando
            LAST_SEEN["bye"] = time.monotonic()
            self._send(200, {"ok": True})
        elif url.path == "/api/open_logs":
            LOGS.mkdir(parents=True, exist_ok=True)
            try:
                if sys.platform == "win32":
                    os.startfile(LOGS)  # type: ignore[attr-defined]
                else:
                    subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(LOGS)])
                self._send(200, {"ok": True})
            except Exception:
                self._send(200, {"ok": False, "path": str(LOGS)})
        else:
            self._send(404, {"error": "no encontrado"})


def _watchdog(server: ThreadingHTTPServer) -> None:
    """Cierra la aplicación cuando ya no hay ninguna pestaña abierta."""
    while True:
        time.sleep(1)
        now, bye = time.monotonic(), LAST_SEEN["bye"]
        if (bye and now - bye > BYE_GRACE) or now - LAST_SEEN["t"] > IDLE_TIMEOUT:
            stop_run()
            RUN.stop.set()
            server.shutdown()
            return


def _already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as r:
            return json.load(r).get("app") == APP_ID
    except Exception:
        return False


def main(argv: list[str] | None = None) -> int:
    global LOGS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--logs", default=str(LOGS), help="carpeta donde se guardan las partidas (por defecto: logs)")
    ap.add_argument("--sin-log", action="store_true", help="no guardar las partidas")
    args = ap.parse_args(argv)
    LOGS = Path(args.logs)
    Handler.no_log = args.sin_log
    if _already_running(args.port):  # segundo arranque: solo vuelve a abrir la pestaña
        if not args.no_browser:
            webbrowser.open(f"http://127.0.0.1:{args.port}")
        return 0
    server = None
    for port in range(args.port, args.port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        say("No hay ningún puerto libre.")
        return 1
    url = f"http://127.0.0.1:{server.server_address[1]}"
    say(f"Mentiroso con cartas en {url}  (Ctrl+C para salir)")
    LAST_SEEN["t"] = time.monotonic()
    threading.Thread(target=_watchdog, args=(server,), daemon=True).start()
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
