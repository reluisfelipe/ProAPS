import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
CSV_EXAMPLE = DATA_DIR / "busca_ativa_pec_exemplo.csv"
FRONTEND_DIR = ROOT / "frontend" / "dist"


def demo_credentials():
    user = os.getenv("DEMO_USER", "")
    password = os.getenv("DEMO_PASSWORD", "")
    hosted = os.getenv("PROAPS_HOSTED", "").lower() in {"true", "1"}
    if user or password or hosted:
        if not user or ":" in user or len(password) < 16:
            raise RuntimeError("O acesso protegido exige DEMO_USER e DEMO_PASSWORD com pelo menos 16 caracteres.")
        return user, password
    return None
