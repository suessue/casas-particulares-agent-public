"""Persistencia básica en archivos locales (.data/), sin base de datos.

Tres niveles, con distinta sensibilidad:

1. Caché normativo (AUTOMÁTICO): hechos de fuentes oficiales públicas por período+contexto,
   con vencimiento. No contiene datos del empleador ni del trabajador.
2. Rastro de trazas (AUTOMÁTICO): solo nombres de herramientas, estados, latencias y tokens
   (ver tracing.py). Sin importes ni texto del usuario.
3. Checkpoint de sesión (SOLO POR ACCIÓN EXPLÍCITA del usuario): caso, datos cargados, chat
   y resumen aprobado. Un único archivo que se sobreescribe; se puede borrar desde la app.
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from ..logging_setup import get_logger
from ..schemas import ResearchResult, ResearchStatus

log = get_logger("store")

CACHE_TTL = timedelta(hours=24)
TRACE_RETENTION_DAYS = 30   # los rastros más viejos se borran solos
TRACE_MAX_FILES = 200       # y nunca quedan más que estos, aunque sean recientes
_TRACE_ID = re.compile(r"[0-9a-f]{12}")


def data_dir() -> Path:
    return Path(os.getenv("CASAS_DATA_DIR") or Path(__file__).resolve().parents[2] / ".data")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)  # escritura atómica


def _read_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as e:  # ilegible o dañado: se ignora, pero queda registrado
        log.warning("No se pudo leer %s (%s); se ignora su contenido.", path.name, type(e).__name__)
        return None


class PersistentResearchCache:
    """Caché normativo con la misma interfaz mínima que un dict (in / [] / get).

    Solo se persisten resultados VERIFICADO o PARCIAL no vencidos: una búsqueda fallida
    (SIN_FUENTES) nunca queda guardada. La clave incluye el período, por lo que un mes
    jamás reutiliza la normativa de otro.
    """

    def __init__(self, path: Path | None = None, now=datetime.now):
        self.path = path or data_dir() / "research_cache.json"
        self._now = now
        self._mem: dict[tuple, ResearchResult] = {}
        self._load()

    @staticmethod
    def _k(key: tuple) -> str:
        return json.dumps(list(key), ensure_ascii=False)

    def _fresh(self, res: ResearchResult) -> bool:
        try:
            return self._now() - datetime.fromisoformat(res.checked_at) < CACHE_TTL
        except ValueError:
            return False

    def _entry_fresh(self, raw: Any) -> bool:
        try:
            return self._now() - datetime.fromisoformat(raw["checked_at"]) < CACHE_TTL
        except (KeyError, TypeError, ValueError):
            return False

    def _load(self) -> None:
        raw = _read_json(self.path) or {}
        skipped = 0
        for ks, val in raw.items():
            try:
                res = ResearchResult.model_validate(val)
            except Exception:  # noqa: BLE001 — archivo dañado: se ignora la entrada
                skipped += 1
                continue
            if self._fresh(res) and res.status in (ResearchStatus.VERIFICADO, ResearchStatus.PARCIAL):
                self._mem[tuple(json.loads(ks))] = res
        if skipped:
            log.warning("Caché normativo: %d entrada(s) dañadas ignoradas.", skipped)

    def _save(self) -> None:
        """Agrega lo propio a lo que ya haya en disco: otra sesión pudo guardar otros períodos."""
        try:
            data = _read_json(self.path)
            data = data if isinstance(data, dict) else {}
            data = {k: v for k, v in data.items() if self._entry_fresh(v)}  # no se acumulan entradas vencidas
            data.update({self._k(k): v.model_dump(mode="json") for k, v in self._mem.items()
                         if v.status in (ResearchStatus.VERIFICADO, ResearchStatus.PARCIAL)})
            _write_json(self.path, data)
        except OSError as e:
            log.warning("No se pudo guardar el caché normativo (%s); queda solo en memoria.", type(e).__name__)

    def _live(self, key: tuple) -> ResearchResult | None:
        """El vencimiento también rige para una sesión que queda abierta más de 24 h."""
        res = self._mem.get(key)
        if res is not None and not self._fresh(res):
            del self._mem[key]
            return None
        return res

    def __contains__(self, key: tuple) -> bool:
        return self._live(key) is not None

    def __getitem__(self, key: tuple) -> ResearchResult:
        res = self._live(key)
        if res is None:
            raise KeyError(key)
        return res

    def get(self, key: tuple, default: Any = None) -> Any:
        res = self._live(key)
        return default if res is None else res

    def __setitem__(self, key: tuple, value: ResearchResult) -> None:
        self._mem[key] = value
        if value.status in (ResearchStatus.VERIFICADO, ResearchStatus.PARCIAL):
            self._save()

    def __len__(self) -> int:
        return len(self._mem)

    def clear(self) -> None:
        self._mem.clear()
        self.path.unlink(missing_ok=True)


# ------------------------------------------------------------------ checkpoint (opt-in)

def checkpoint_path() -> Path:
    return data_dir() / "checkpoint.json"


def save_checkpoint(state: dict) -> Path:
    """Guarda el estado de la sesión SOLO cuando el usuario lo pide."""
    p = checkpoint_path()
    _write_json(p, {"saved_at": datetime.now().isoformat(timespec="seconds"), **state})
    return p


def load_checkpoint() -> dict | None:
    return _read_json(checkpoint_path())


def delete_checkpoint() -> bool:
    p = checkpoint_path()
    existed = p.exists()
    p.unlink(missing_ok=True)
    return existed


def trace_path(session_id: str) -> Path:
    return data_dir() / "traces" / f"{session_id}.jsonl"


def list_traces() -> list[str]:
    """Ids de las sesiones con rastro, la más reciente primero."""
    try:
        files = [p for p in (data_dir() / "traces").glob("*.jsonl") if _TRACE_ID.fullmatch(p.stem)]
        return [p.stem for p in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)]
    except OSError:
        return []


def read_trace(session_id: str) -> list[dict]:
    """Eventos de un rastro guardado. El id se valida: solo se lee dentro de la carpeta de rastros."""
    if not _TRACE_ID.fullmatch(session_id or ""):
        return []
    events: list[dict] = []
    try:
        for line in trace_path(session_id).read_text(encoding="utf-8").splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # una línea cortada (cierre abrupto) no invalida el resto
    except OSError:
        return []
    return events


def prune_traces(keep: str | None = None, max_age_days: int = TRACE_RETENTION_DAYS,
                 max_files: int = TRACE_MAX_FILES, now: float | None = None) -> int:
    """Borra los rastros vencidos y los que excedan el máximo (los más viejos primero). Devuelve cuántos borró.
    `keep` es la sesión en curso: nunca se toca."""
    cutoff = (now if now is not None else time.time()) - max_age_days * 86400
    removed = 0
    try:
        files = [p for p in (data_dir() / "traces").glob("*.jsonl") if p.stem != keep]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)  # recientes primero
        # El máximo cuenta también la sesión en curso, que ocupa un lugar.
        room = max_files - (1 if keep else 0)
        for i, p in enumerate(files):
            if i >= room or p.stat().st_mtime < cutoff:
                p.unlink(missing_ok=True)
                removed += 1
    except OSError as e:
        log.warning("No se pudieron limpiar los rastros antiguos (%s).", type(e).__name__)
    if removed:
        log.info("Rastros antiguos borrados: %d", removed)
    return removed
