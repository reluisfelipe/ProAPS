import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
CSV_EXAMPLE = DATA_DIR / "busca_ativa_pec_exemplo.csv"
TERRITORIAL_EXAMPLE = DATA_DIR / "extracao_sus_100_ubs_jardim_do_pequi_ensaio.csv"
FRONTEND_DIR = ROOT / "frontend" / "dist"


def hosted_demo():
    return os.getenv("PROAPS_HOSTED", "").lower() in {"true", "1"}


def demo_credentials():
    user = os.getenv("DEMO_USER", "")
    password = os.getenv("DEMO_PASSWORD", "")
    if user or password or hosted_demo():
        if not user or ":" in user or len(password) < 4:
            raise RuntimeError("O acesso protegido exige DEMO_USER e DEMO_PASSWORD com pelo menos 4 caracteres.")
        return user, password
    return None
