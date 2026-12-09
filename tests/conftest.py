import shutil

import pytest

import pathways.config as config


@pytest.fixture(scope="session")
def project(tmp_path_factory):
    """A throwaway project: small synthetic sheets, answer key, DB and model in a temp dir.

    The real data/ folder is never touched.
    """
    root = tmp_path_factory.mktemp("pathways")
    real = config.load_settings()
    shutil.copytree(real.masters_dir, root / "masters")
    s = config.load_settings()
    s.raw_dir = root / "raw"
    s.masters_dir = root / "masters"
    s.db_path = root / "pathways.duckdb"
    s.model_path = root / "model.json"
    s.answer_key = root / "answer_key.csv"

    original = config.load_settings
    config.load_settings = lambda *a, **k: s
    config.settings.cache_clear()

    from pathways.synth import generate
    generate(n_people=220, seed=7)
    yield s
    config.load_settings = original
    config.settings.cache_clear()


@pytest.fixture(scope="session")
def built(project):
    from pathways.pipeline import run_pipeline
    metrics = run_pipeline(retrain=True)
    return metrics
