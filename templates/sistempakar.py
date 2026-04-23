"""Launcher lokal untuk backend Flask pada api/index.py."""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import app


if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    base_port = int(os.getenv("FLASK_PORT", os.getenv("PORT", "5050")))

    for port in [base_port + i for i in range(0, 10)] + [8000, 8080]:
        try:
            print(f"Mencoba menjalankan server di http://{host}:{port}")
            app.run(debug=True, host=host, port=port, use_reloader=False)
            break
        except OSError as exc:
            winerror = getattr(exc, "winerror", None)
            if winerror in (10013, 10048):
                print(f"Port {port} tidak tersedia ({winerror}). Mencoba port berikutnya...")
                continue
            raise