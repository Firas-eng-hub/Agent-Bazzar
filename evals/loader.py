"""Import the pure domain modules of several services side by side.

Every service has a top-level package named `app`, so two services cannot be imported in one
process the usual way. load() imports the modules of one service, then removes `app*` from
sys.modules so the next service can be loaded. The loaded modules keep working: they hold
their own references. Only pure modules are loaded (domain logic, seed data), never a
FastAPI app or a Dapr client.
"""

import importlib
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent
SERVICES = ROOT / "services"


def _app_modules() -> list[str]:
    return [k for k in sys.modules if k == "app" or k.startswith("app.")]


def load(service: str, *names: str) -> list[ModuleType]:
    """load("seller-agent", "domain.strategy") -> [services/seller-agent/app/domain/strategy.py]"""
    path = str(SERVICES / service)
    saved = {k: sys.modules.pop(k) for k in _app_modules()}
    sys.path.insert(0, path)
    importlib.invalidate_caches()
    try:
        return [importlib.import_module(f"app.{name}") for name in names]
    finally:
        sys.path.remove(path)
        for k in _app_modules():
            del sys.modules[k]
        sys.modules.update(saved)
