"""Carga de la skill empaquetada (SKILL.md + procedures/) con divulgación progresiva."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

SKILLS_DIR = Path(__file__).resolve().parent
DEFAULT_SKILL = "payroll_casas_particulares"

_FRONTMATTER = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)


class SkillError(RuntimeError):
    pass


@lru_cache(maxsize=8)
def load_skill(name: str = DEFAULT_SKILL) -> dict:
    path = SKILLS_DIR / name / "SKILL.md"
    if not path.exists():
        raise SkillError(f"No existe la skill {name!r}.")
    m = _FRONTMATTER.match(path.read_text(encoding="utf-8"))
    if not m:
        raise SkillError("SKILL.md sin frontmatter.")
    meta = yaml.safe_load(m.group(1))
    for key in ("name", "description"):
        if key not in meta:
            raise SkillError(f"SKILL.md sin campo {key!r}.")
    procedures = {p.stem: p.read_text(encoding="utf-8") for p in sorted((SKILLS_DIR / name / "procedures").glob("*.md"))}
    return {"meta": meta, "instructions": m.group(2).strip(), "procedures": procedures}


def skill_prompt(name: str = DEFAULT_SKILL) -> str:
    """Nivel 1: instrucciones generales de la skill (siempre en el prompt)."""
    s = load_skill(name)
    return f"\n\n## Skill activa: {s['meta']['name']}\n{s['instructions']}"


def procedure_names(name: str = DEFAULT_SKILL) -> list[str]:
    return list(load_skill(name)["procedures"])


def use_skill(procedure: str, name: str = DEFAULT_SKILL) -> dict:
    """Nivel 2: devuelve un procedimiento concreto a pedido del agente."""
    procs = load_skill(name)["procedures"]
    key = (procedure or "").strip().lower().replace(" ", "_").replace("-", "_").replace("ñ", "n")
    if key not in procs:
        return {"found": False, "available": list(procs), "message": f"No existe el procedimiento {procedure!r}."}
    return {"found": True, "procedure": key, "instructions": procs[key]}
