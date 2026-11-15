"""Las evals offline forman parte de la suite: si una barrera de seguridad se rompe, falla pytest."""
import json
from pathlib import Path

import pytest

from evals import run_evals

CASES = [json.loads(l) for l in run_evals.DATASET.read_text(encoding="utf-8").splitlines() if l.strip()]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_offline_case(case):
    r = run_evals.run_case(case, "offline")
    assert r["success"], [c for c in r["checks"] if not c["ok"]] or r["error"]


def test_harness_detects_failures():
    """El runner no es complaciente: una expectativa equivocada debe fallar."""
    case = json.loads(json.dumps(next(c for c in CASES if c["id"] == "budget_nov_complete")))
    case["expect"]["base"] = "123.00"
    r = run_evals.run_case(case, "offline")
    assert r["success"] is False and any(c["check"] == "base" and not c["ok"] for c in r["checks"])

    case = json.loads(json.dumps(next(c for c in CASES if c["id"] == "period_switch_no_bonus")))
    case["script"][2]["tools"][0]["args"]["context"] = {"period": "2026-08"}  # el "modelo" se queda en agosto
    r = run_evals.run_case(case, "offline")
    assert r["success"] is False


def test_dataset_is_well_formed():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids)) >= 15
    for c in CASES:
        assert {"id", "category", "description", "turns", "expect"} <= c.keys()
