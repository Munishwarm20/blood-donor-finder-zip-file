import os
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SITE_DIR = PROJECT_ROOT / "blood_donor_site"
sys.path.insert(0, str(SITE_DIR))

from app import app


if __name__ == "__main__":
    host = os.environ.get("BLOOD_DONOR_HOST", "127.0.0.1")
    port = int(os.environ.get("BLOOD_DONOR_PORT", "5002"))
    app.run(host=host, port=port, debug=False, threaded=True)
