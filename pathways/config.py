"""Settings loaded from config/settings.yaml, with paths resolved from the project root."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"

PROGRAM_ORDER = ["school_adoption", "skilling", "impact_hiring"]


@dataclass
class Settings:
    as_of: dt.date
    raw_dir: Path
    masters_dir: Path
    db_path: Path
    model_path: Path
    answer_key: Path
    auto_link: float
    review_floor: float
    predict_floor: float
    min_same_labels_to_retrain: int
    programs: dict = field(default_factory=dict)

    def program_label(self, program: str) -> str:
        return self.programs.get(program, {}).get("label", program)

    def default_sheet_paths(self) -> dict[str, Path]:
        return {p: self.raw_dir / cfg["file"] for p, cfg in self.programs.items()}


def _resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def load_settings(path: Path | None = None, **overrides) -> Settings:
    path = path or CONFIG_DIR / "settings.yaml"
    raw = yaml.safe_load(path.read_text())
    as_of = raw["as_of"]
    if isinstance(as_of, str):
        as_of = dt.date.fromisoformat(as_of)
    paths, m = raw["paths"], raw["matching"]
    s = Settings(
        as_of=as_of,
        raw_dir=_resolve(paths["raw_dir"]),
        masters_dir=_resolve(paths["masters_dir"]),
        db_path=_resolve(paths["db"]),
        model_path=_resolve(paths["model"]),
        answer_key=_resolve(paths["answer_key"]),
        auto_link=float(m["auto_link"]),
        review_floor=float(m["review_floor"]),
        predict_floor=float(m["predict_floor"]),
        min_same_labels_to_retrain=int(m.get("min_same_labels_to_retrain", 20)),
        programs=raw["programs"],
    )
    for k, v in overrides.items():
        if v is not None:
            setattr(s, k, _resolve(v) if isinstance(getattr(s, k), Path) else v)
    return s


@lru_cache(maxsize=1)
def settings() -> Settings:
    return load_settings()
