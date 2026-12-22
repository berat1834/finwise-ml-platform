"""Project-wide model artifact constants."""

import os

_BACKEND_DIR = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)


def _artifact_path(env_name: str, default: str) -> str:
    """Path from the environment; relative values are resolved against backend/."""
    return os.path.join(_BACKEND_DIR, os.getenv(env_name, "").strip() or default)


PRODUCTION_MODEL_PATH = _artifact_path("MODEL_PATH", "production_model.joblib")
PRODUCTION_META_PATH = _artifact_path("MODEL_META_PATH", "production_model_meta.json")
PRODUCTION_THRESHOLD_PATH = os.path.join(_BACKEND_DIR, "threshold_config_final.pkl")
