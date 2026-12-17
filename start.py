"""One-command launcher for Relay AI (FastAPI backend + Vite React frontend)."""
import argparse
import os
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
FRONTEND_DIR = ROOT / "frontend"


def _python_exe() -> str:
    return str(VENV_PY) if VENV_PY.is_file() else sys.executable


def _port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _wait_ready(url: str, proc: subprocess.Popen, timeout: float = 25.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            r = httpx.get(url, timeout=2.0, trust_env=False)
            if r.status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Start Relay AI backend and frontend")
    parser.add_argument("--database", default=os.environ.get("DATABASE_PATH", "demo.db"))
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--frontend-port", type=int, default=5173)
    parser.add_argument("--seed", action="store_true", help="Seed synthetic demo data before starting")
    parser.add_argument("--open-browser", action="store_true", help="Open frontend URL in default browser")
    parser.add_argument("--check", action="store_true", help="Start both servers, verify HTTP 200, then exit")
    parser.add_argument("--with-n8n", action="store_true", help="Start the isolated local n8n runtime if installed")
    args = parser.parse_args()

    py = _python_exe()
    if not (FRONTEND_DIR / "node_modules").is_dir():
        print("Missing frontend/node_modules. Run: Set-Location frontend; npm install", file=sys.stderr)
        return 1

    env = os.environ.copy()
    env["DATABASE_PATH"] = args.database
    env["RELAY_API_TARGET"] = f"http://127.0.0.1:{args.backend_port}"
    if args.with_n8n:
        env.setdefault("N8N_ENABLED", "true")
    if not env.get("WORKFLOW_REVIEWER_TOKEN"):
        from app.config import load_settings
        existing = load_settings().workflow_reviewer_token.get_secret_value()
        if existing:
            env["WORKFLOW_REVIEWER_TOKEN"] = existing
        else:
            print("[Relay AI] Staff tools require WORKFLOW_REVIEWER_TOKEN in the local .env file.")

    if args.seed or (args.database == "demo.db" and not (ROOT / "demo.db").exists()):
        print(f"[Relay AI] Seeding database: {args.database}")
        subprocess.run([py, "-m", "scripts.seed_demo", "--database", args.database], cwd=ROOT, env=env, check=True)

    api_cmd = [
        py, "-m", "uvicorn", "app.main:create", "--factory",
        "--host", "127.0.0.1", "--port", str(args.backend_port),
    ]
    if os.name == "nt":
        fe_cmd = ["cmd", "/c", f"npx vite --port {args.frontend_port} --host 127.0.0.1"]
    else:
        fe_cmd = ["npx", "vite", "--port", str(args.frontend_port), "--host", "127.0.0.1"]

    if _port_in_use(args.backend_port):
        print(
            f"[Relay AI] Port {args.backend_port} is already in use (stop the older backend process first, or pass --backend-port).",
            file=sys.stderr,
            flush=True,
        )
        return 1
    if _port_in_use(args.frontend_port):
        print(
            f"[Relay AI] Port {args.frontend_port} is already in use (stop the older Vite process first, or pass --frontend-port).",
            file=sys.stderr,
            flush=True,
        )
        return 1

    print(f"[Relay AI] Starting FastAPI on http://127.0.0.1:{args.backend_port} (Swagger: /docs)", flush=True)
    print(f"[Relay AI] Starting Vite UI on http://127.0.0.1:{args.frontend_port}", flush=True)

    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    api_proc = subprocess.Popen(api_cmd, cwd=ROOT, env=env, creationflags=flags)
    fe_proc = subprocess.Popen(fe_cmd, cwd=FRONTEND_DIR, env=env, creationflags=flags)
    owned = [fe_proc, api_proc]

    if args.with_n8n:
        n8n = ROOT / "relay-n8n" / "runtime" / "node_modules" / "n8n" / "bin" / "n8n"
        if _port_in_use(5678) or _port_in_use(5679):
            print("[Relay AI] n8n port is occupied. Existing application remains available in direct mode.", flush=True)
        elif (not n8n.is_file() or not (n8n.parent.parent / "package.json").is_file()
              or not (n8n.parent.parent.parent / "n8n-nodes-base" / "package.json").is_file()):
            print("[Relay AI] Isolated n8n is not installed. Existing application remains available in direct mode.", flush=True)
        else:
            n8n_env = env.copy()
            n8n_env.update({"N8N_HOST": "127.0.0.1", "N8N_PORT": "5678", "N8N_LISTEN_ADDRESS": "127.0.0.1",
                            "N8N_USER_FOLDER": str(ROOT / "relay-n8n" / "runtime" / ".n8n"),
                            "N8N_DIAGNOSTICS_ENABLED": "false",
                            "N8N_PERSONALIZATION_ENABLED": "false",
                            "N8N_VERSION_NOTIFICATIONS_ENABLED": "false"})
            try:
                proc = subprocess.Popen(["node", str(n8n), "start"], cwd=ROOT, env=n8n_env, creationflags=flags)
                owned.append(proc)
                if _wait_ready("http://127.0.0.1:5678/healthz", proc, timeout=90):
                    print("[Relay AI] n8n server reachable. Import and publish the authenticated workflow separately.", flush=True)
                else:
                    print("[Relay AI] n8n did not become ready. Direct mode remains available.", flush=True)
            except OSError:
                print("[Relay AI] Unable to start n8n. Direct mode remains available.", flush=True)

    def _shutdown(*_args):
        for proc in owned:
            if proc.poll() is None:
                if os.name == "nt":
                    try:
                        subprocess.run(
                            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, timeout=5, check=False,
                        )
                    except Exception:
                        pass
                try:
                    proc.kill()
                except Exception:
                    pass

    signal.signal(signal.SIGINT, lambda s, f: (_shutdown(), sys.exit(0)))
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, lambda s, f: (_shutdown(), sys.exit(0)))

    try:
        api_ok = _wait_ready(f"http://127.0.0.1:{args.backend_port}/health", api_proc)
        fe_ok = _wait_ready(f"http://127.0.0.1:{args.frontend_port}/", fe_proc)
        if not (api_ok and fe_ok):
            print(f"[Relay AI] Startup failed (api_ok={api_ok}, fe_ok={fe_ok})", file=sys.stderr, flush=True)
            return 1

        print(f"[Relay AI] Ready -> http://127.0.0.1:{args.frontend_port}", flush=True)
        if args.check:
            rt = httpx.get(f"http://127.0.0.1:{args.backend_port}/api/v1/settings/runtime", timeout=3.0, trust_env=False)
            proxy = httpx.get(f"http://127.0.0.1:{args.frontend_port}/api/v1/settings/runtime", timeout=10.0, trust_env=False)
            reviewer_token = env.get("WORKFLOW_REVIEWER_TOKEN")
            evaluation_status = None
            if reviewer_token:
                evaluation_status = httpx.get(
                    f"http://127.0.0.1:{args.backend_port}/api/v1/evaluation/summary",
                    headers={"Authorization": f"Bearer {reviewer_token}"},
                    timeout=3.0,
                    trust_env=False,
                ).status_code
            evaluation_label = evaluation_status or "skipped (staff token unset)"
            print(
                f"[Relay AI] Check -> API /health 200 | /settings/runtime {rt.status_code} "
                f"| /evaluation/summary {evaluation_label} | UI 200 | UI proxy {proxy.status_code}",
                flush=True,
            )
            return 0 if (rt.status_code == proxy.status_code == 200 and evaluation_status in (None, 200)) else 1

        if args.open_browser:
            webbrowser.open(f"http://127.0.0.1:{args.frontend_port}")

        while api_proc.poll() is None and fe_proc.poll() is None:
            time.sleep(0.5)
        return 0
    finally:
        _shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
