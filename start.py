#!/usr/bin/env python3
"""ServerGuard IoT: единый запуск бэкенда и фронтенда для Windows и Ubuntu/Linux.

Запуск на Windows:      двойной клик на start.bat (или python start.py)
Запуск на Ubuntu/Linux: ./start.sh (или python3 start.py)
Остановка:              Ctrl+C
Требуется:              Python 3.10+ и Node.js 18+ (LTS).
"""
import hashlib
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "serverguard-backend"
FRONTEND = ROOT / "IoT-frontend"
ROOT_ENV = ROOT / ".env"
ROOT_ENV_EXAMPLE = ROOT / ".env.example"
API_PORT = 8000
UI_PORT = 5173
PLACEHOLDER_KEYS = {"", "your_strong_secret_key_here"}
IS_WIN = os.name == "nt"


def say(msg: str) -> None:
    print(f"[start] {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"\n[start] ОШИБКА: {msg}", flush=True)
    sys.exit(1)


def check_tools() -> None:
    if sys.version_info < (3, 10):
        fail(f"нужен Python 3.10 или новее, сейчас {sys.version.split()[0]}")
    if not shutil.which("node") or not shutil.which("npm"):
        fail("не найден Node.js. Установите Node.js LTS (https://nodejs.org) и перезапустите терминал")
    if not BACKEND.exists():
        fail(f"не найдена папка бэкенда: {BACKEND}")
    if not FRONTEND.exists():
        fail(f"не найдена папка фронтенда: {FRONTEND}")


def read_env(path: Path) -> dict:
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip()
    return values


def write_env_value(path: Path, key: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    out, found = [], False
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#") and line.split("=", 1)[0].strip() == key:
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def ensure_root_env() -> None:
    if not ROOT_ENV.exists():
        if ROOT_ENV_EXAMPLE.exists():
            shutil.copy(ROOT_ENV_EXAMPLE, ROOT_ENV)
        else:
            ROOT_ENV.write_text("", encoding="utf-8")

    env = read_env(ROOT_ENV)
    key = env.get("SERVERGUARD_API_KEY", "")
    if key in PLACEHOLDER_KEYS:
        key = secrets.token_hex(32)
        write_env_value(ROOT_ENV, "SERVERGUARD_API_KEY", key)
        say("Сгенерирован новый SERVERGUARD_API_KEY и записан в корневой .env")

    if not env.get("VITE_PROXY"):
        write_env_value(ROOT_ENV, "VITE_PROXY", f"http://localhost:{API_PORT}")

    if not env.get("TELEGRAM_BOT_TOKEN") or env.get("TELEGRAM_BOT_TOKEN", "").startswith("your_"):
        say("ВНИМАНИЕ: Telegram не настроен, тревоги будут только в журнале. Заполните TELEGRAM_BOT_TOKEN в корневом .env")


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if IS_WIN else "bin/python")


def prepare_backend() -> str:
    say("Бэкенд: окружение и зависимости")
    venv = BACKEND / ".venv"
    py = venv_python(venv)
    if not py.exists():
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    req = BACKEND / "requirements.txt"
    marker = venv / ".deps-sha"
    digest = hashlib.sha256(req.read_bytes() + b"greenlet").hexdigest()
    if not marker.exists() or marker.read_text() != digest:
        subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                        "-r", str(req), "greenlet"], check=True)
        marker.write_text(digest)
    return str(py)


def prepare_frontend() -> None:
    say("Фронтенд: пакеты и настройки")
    if not (FRONTEND / "node_modules").exists():
        npm = shutil.which("npm")
        subprocess.run([npm, "install", "--no-audit", "--no-fund", "--loglevel=error"], cwd=FRONTEND, check=True, shell=IS_WIN)


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def stream(proc: subprocess.Popen, tag: str) -> None:
    for line in proc.stdout:
        print(f"[{tag}] {line.rstrip()}", flush=True)


def wait_api(timeout: int = 40) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{API_PORT}/api/status", timeout=2):
                return True
        except Exception:
            time.sleep(0.8)
    return False


def main() -> None:
    check_tools()
    ensure_root_env()
    py = prepare_backend()
    prepare_frontend()

    say("Запуск бэкенда")
    api = subprocess.Popen([py, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", str(API_PORT)],
                           cwd=BACKEND, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                           errors="replace")
    threading.Thread(target=stream, args=(api, "api"), daemon=True).start()
    if not wait_api():
        api.terminate()
        fail("бэкенд не ответил на порту 8000. Смотрите строки [api] выше")

    say("Запуск фронтенда")
    ui = subprocess.Popen([shutil.which("npm"), "run", "dev", "--", "--host", "0.0.0.0", "--port", str(UI_PORT), "--strictPort"],
                          cwd=FRONTEND, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace", shell=IS_WIN)
    threading.Thread(target=stream, args=(ui, "ui"), daemon=True).start()

    ip = lan_ip()
    time.sleep(2)
    print("\n" + "=" * 62, flush=True)
    print("  ServerGuard IoT запущен", flush=True)
    print(f"  Конфиг окружения:          {ROOT_ENV}", flush=True)
    print(f"  Дашборд на этом ПК:        http://localhost:{UI_PORT}", flush=True)
    print(f"  Дашборд с телефона и т.п.: http://{ip}:{UI_PORT}", flush=True)
    print(f"  Адрес для прошивки шлюза:  BACKEND_URL \"http://{ip}:{API_PORT}\"", flush=True)
    print("  Остановить: Ctrl+C", flush=True)
    print("=" * 62 + "\n", flush=True)

    try:
        while api.poll() is None and ui.poll() is None:
            time.sleep(1)
        say("один из процессов завершился, останавливаю второй")
    except KeyboardInterrupt:
        say("остановка")
    finally:
        for p in (ui, api):
            if p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()
