from pathlib import Path
import sys

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env.local")
MASTER = "http://127.0.0.1:8000"
DASHBOARD = "http://127.0.0.1:3000"
TOKEN = __import__("os").getenv("CLIPPER_API_TOKEN", "")
EXPECTED = {
    "Source Agent", "Transcription Agent", "Highlight Agent",
    "Editing Agent", "Subtitle Agent", "Thumbnail Agent", "QC Agent",
}


def check(condition: bool, message: str):
    print(("PASS " if condition else "FAIL ") + message)
    return condition


def main() -> int:
    ok = True
    try:
        health = requests.get(f"{MASTER}/health", timeout=5)
        ok &= check(health.ok and health.json().get("ok") is True, "Master API hidup di 127.0.0.1:8000")
    except requests.RequestException as exc:
        check(False, f"Master tidak merespons: {exc}")
        return 1

    try:
        response = requests.get(f"{MASTER}/agents", headers={"Authorization": f"Bearer {TOKEN}"}, timeout=5)
        data = response.json()
        names = set((data.get("agents") or {}).keys())
        ok &= check(response.ok and names == EXPECTED, "Master mengembalikan tepat 7 staff")
        ok &= check(bool(data.get("online")), "Worker heartbeat aktif")
    except requests.RequestException as exc:
        check(False, f"Status Worker gagal dibaca: {exc}")
        return 1

    try:
        response = requests.get(f"{DASHBOARD}/api/clipper/agents", timeout=8)
        data = response.json()
        names = set((data.get("agents") or {}).keys())
        ok &= check(response.ok and names == EXPECTED, "Dashboard menerima data 7 staff dari Master")
    except requests.RequestException as exc:
        check(False, f"Dashboard API belum siap: {exc}")
        ok = False

    if ok:
        print("\nLERRY LOCAL SMOKE TEST: PASS")
        return 0
    print("\nLERRY LOCAL SMOKE TEST: FAIL — periksa jendela Master, Worker, dan Dashboard.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
