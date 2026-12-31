#!/usr/bin/env python3
"""Ambiente nativo do Prescripta: check, setup, start, status, test e reset-demo.

Só biblioteca padrão. Use pelos atalhos scripts/prescripta.ps1 e scripts/prescripta.sh.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
WINDOWS = os.name == "nt"
VENV_PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
DEMO_DATABASE = BACKEND / "prescripta.db"
MIN_PYTHON = (3, 12)
MIN_NODE = 24


class Problem(Exception):
    """Erro com orientação para quem está instalando; não mostra traceback."""


def npm() -> str:
    found = shutil.which("npm")
    if not found:
        raise Problem("npm não encontrado. Instale o Node.js 24 ou mais novo e reabra o terminal.")
    return found


def run(command: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    print(f"> {' '.join(command)}", flush=True)
    result = subprocess.run(command, cwd=cwd, env=env, check=False)
    if result.returncode:
        raise Problem(f"O comando acima falhou com código {result.returncode}.")


def read_env_file(path: Path) -> dict[str, str]:
    """Lê KEY=VALUE do .env. Linhas vazias e comentários são ignorados."""

    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise Problem(f"{path.name}, linha {number}: esperado NOME=valor.")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def environment() -> dict[str, str]:
    """O que já está no terminal vence o .env; valor vazio no .env mantém o padrão do código."""

    from_file = {key: value for key, value in read_env_file(ROOT / ".env").items() if value}
    return {**from_file, **os.environ}


def port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if not WINDOWS:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def http_status(url: str) -> int | None:
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return None


def node_major() -> int | None:
    node = shutil.which("node")
    if not node:
        return None
    output = subprocess.run([node, "--version"], capture_output=True, text=True, check=False).stdout
    match = re.match(r"v(\d+)", output)
    return int(match.group(1)) if match else None


def check(_: argparse.Namespace) -> None:
    node = node_major()
    checks = [
        ("Node.js 24 ou mais novo", node is not None and node >= MIN_NODE, "instale o Node.js 24+"),
        ("npm", shutil.which("npm") is not None, "vem com o Node.js; reabra o terminal"),
        ("Ambiente Python (.venv)", VENV_PYTHON.is_file(), "rode o comando setup"),
        ("Dependências da interface", (FRONTEND / "node_modules").is_dir(), "rode o comando setup"),
    ]
    if VENV_PYTHON.is_file():
        imports = subprocess.run(
            [str(VENV_PYTHON), "-c", "import fastapi, sqlalchemy, uvicorn, sqlglot, sklearn"],
            capture_output=True,
            check=False,
        )
        checks.append(("Dependências da API", imports.returncode == 0, "rode o comando setup"))
    failed = False
    print(f"OK    Python {sys.version.split()[0]}")
    for label, ok, hint in checks:
        print(f"{'OK   ' if ok else 'FALTA'} {label}{'' if ok else f': {hint}'}")
        failed |= not ok
    if failed:
        raise Problem("A instalação está incompleta.")


def setup(args: argparse.Namespace) -> None:
    node = node_major()
    if node is None or node < MIN_NODE:
        raise Problem("Instale o Node.js 24 ou mais novo antes do setup.")
    if not VENV_PYTHON.is_file():
        run([sys.executable, "-m", "venv", str(ROOT / ".venv")], ROOT)
    requirements = ["requirements.txt"] + ([] if args.runtime_only else ["requirements-dev.txt"])
    for name in requirements:
        pip = [str(VENV_PYTHON), "-m", "pip", "install", "--disable-pip-version-check"]
        run([*pip, "-r", name], BACKEND)
    try:
        run([str(VENV_PYTHON), "-m", "app.cli.ocr_data"], BACKEND)
    except Problem:
        print("AVISO os dados da leitura de imagem não foram baixados. O resto funciona; para tentar")
        print("      de novo, rode python -m app.cli.ocr_data na pasta backend.")
    run([npm(), "ci", "--no-audit", "--no-fund"], FRONTEND)
    env_file = ROOT / ".env"
    if not env_file.exists():
        shutil.copyfile(ROOT / ".env.example", env_file)
        print("Arquivo .env criado a partir de .env.example.")
    print("Ambiente pronto. Próximo passo: start.")


def stop_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False
        )
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def interrupt(*_: object) -> None:
    raise KeyboardInterrupt


def start(args: argparse.Namespace) -> None:
    if not VENV_PYTHON.is_file() or not (FRONTEND / "node_modules").is_dir():
        raise Problem("Rode o comando setup antes de iniciar.")
    node = shutil.which("node")
    if not node:
        raise Problem("Node.js não encontrado. Rode o comando check.")
    for name, port, option in (
        ("API", args.backend_port, "--backend-port"),
        ("interface", args.frontend_port, "--frontend-port"),
    ):
        if not port_is_free(port):
            raise Problem(f"A porta {port} ({name}) está ocupada. Escolha outra com {option}.")

    api = f"http://127.0.0.1:{args.backend_port}"
    web = f"http://127.0.0.1:{args.frontend_port}"
    env = environment()
    env["PRESCRIPTA_CORS_ORIGINS"] = f"{web},http://localhost:{args.frontend_port}"
    env["VITE_API_URL"] = f"{api}/api"
    group = {} if WINDOWS else {"start_new_session": True}
    processes: list[subprocess.Popen[bytes]] = []
    # Um pedido de término também precisa encerrar os filhos, não só Ctrl+C.
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupt)
    try:
        processes.append(
            subprocess.Popen(
                [str(VENV_PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                 "--port", str(args.backend_port), *(["--reload"] if args.reload else [])],
                cwd=BACKEND, env=env, **group,
            )
        )
        deadline = time.monotonic() + 90
        while http_status(f"{api}/ready") != 200:
            if processes[0].poll() is not None:
                raise Problem("A API parou durante a inicialização. A causa está no log acima.")
            if time.monotonic() > deadline:
                raise Problem(f"A API não ficou pronta em 90 s. Consulte {api}/ready.")
            time.sleep(0.5)
        processes.append(
            subprocess.Popen(
                [node, str(FRONTEND / "node_modules/vite/bin/vite.js"), "--host", "127.0.0.1",
                 "--port", str(args.frontend_port), "--strictPort"],
                cwd=FRONTEND, env=env, **group,
            )
        )
        while http_status(web) != 200:
            if processes[1].poll() is not None:
                raise Problem("A interface parou ao iniciar. A causa está no log acima.")
            if time.monotonic() > deadline:
                raise Problem("A interface não respondeu a tempo.")
            time.sleep(0.5)
        print(f"\nInterface:    {web}\nAPI (docs):   {api}/docs", flush=True)
        print("Ctrl+C encerra os dois.", flush=True)
        if args.open:
            webbrowser.open(web)
        while all(process.poll() is None for process in processes):
            time.sleep(1)
        raise Problem("Um dos processos parou. A causa está no log acima.")
    except KeyboardInterrupt:
        print("\nEncerrando.")
    finally:
        for process in reversed(processes):
            stop_tree(process)


def status(args: argparse.Namespace) -> None:
    api = f"http://127.0.0.1:{args.backend_port}"
    live, ready = http_status(f"{api}/health"), http_status(f"{api}/ready")
    web = http_status(f"http://127.0.0.1:{args.frontend_port}")
    print(f"API no ar:             {'sim' if live == 200 else 'não'}")
    print(f"API pronta (banco ok): {'sim' if ready == 200 else 'não'}")
    print(f"Interface no ar:       {'sim' if web == 200 else 'não'}")
    if not (live == ready == web == 200):
        raise SystemExit(1)


def test(_: argparse.Namespace) -> None:
    run([str(VENV_PYTHON), "-m", "ruff", "check", ".", "--no-cache"], BACKEND)
    run([str(VENV_PYTHON), "-m", "pytest", "-q"], BACKEND)
    for script in ("lint", "typecheck", "test:i18n"):
        run([npm(), "run", script], FRONTEND)
    run([npm(), "run", "test:coverage"], FRONTEND)


def reset_demo(args: argparse.Namespace) -> None:
    if not VENV_PYTHON.is_file():
        raise Problem("Rode o comando setup antes.")
    print(f"Isto apaga e recria somente o banco demonstrativo local: {DEMO_DATABASE}")
    if not args.yes and input("Digite RECRIAR para continuar: ").strip() != "RECRIAR":
        raise Problem("Cancelado. Nada foi alterado.")
    try:
        DEMO_DATABASE.unlink(missing_ok=True)
    except PermissionError as error:
        raise Problem("O banco está em uso. Encerre a API e tente de novo.") from error
    env = {
        **os.environ,
        "PRESCRIPTA_ENV": "development",
        "PRESCRIPTA_DATABASE_URL": f"sqlite:///{DEMO_DATABASE.as_posix()}",
    }
    code = (
        "from app.database.session import init_db, SessionLocal;"
        "from app.database.seed import seed_demo_data;"
        "init_db(); db = SessionLocal(); seed_demo_data(db); db.commit(); db.close()"
    )
    run([str(VENV_PYTHON), "-c", code], BACKEND, env)
    print("Banco demonstrativo recriado.")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="prescripta", description="Ambiente nativo local.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="confere o que está instalado").set_defaults(run=check)
    command = commands.add_parser("setup", help="cria .venv, instala dependências e cria .env")
    command.add_argument("--runtime-only", action="store_true", help="sem ferramentas de teste")
    command.set_defaults(run=setup)
    for name, action, text in (
        ("start", start, "inicia API e interface; Ctrl+C encerra"),
        ("status", status, "diz se API, banco e interface respondem"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--backend-port", type=int, default=8000)
        command.add_argument("--frontend-port", type=int, default=5173)
        command.set_defaults(run=action)
        if name == "start":
            command.add_argument("--open", action="store_true", help="abre o navegador")
            command.add_argument("--reload", action="store_true", help="recarrega a API ao editar")
    commands.add_parser("test", help="lint, tipos e testes rápidos").set_defaults(run=test)
    command = commands.add_parser("reset-demo", help="recria o banco SQLite demonstrativo")
    command.add_argument("--yes", action="store_true", help="não pergunta")
    command.set_defaults(run=reset_demo)
    args = parser.parse_args()
    if sys.version_info < MIN_PYTHON:
        print("Python 3.12 ou mais novo é necessário.", file=sys.stderr)
        return 1
    try:
        args.run(args)
    except Problem as problem:
        print(f"\n{problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
