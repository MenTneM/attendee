#!/usr/bin/env python3
"""Hook subagentStart (failClosed: true) para Grok Build / Cursor en MenTneM.

Bloquea (exit 2) cualquier intento de lanzar un subagente que:
- No use el modelo permitido (grok-4.6-medium, o grok-4.6 con effort=medium).
- Intente activar fast=true.
- Envíe un payload JSON mal formado o vacío (política fail-closed).
"""

from __future__ import annotations

import json
import sys
from typing import Any

MODELOS_EXACTOS_OK = {"grok-4.6-medium"}
MODELOS_BASE_OK = {"grok-4.6"}
EFFORT_OK = "medium"


def evaluar_payload(payload: dict[str, Any]) -> tuple[bool, str]:
    if not isinstance(payload, dict):
        return False, "Payload de subagentStart inválido (fail-closed)."

    modelo_raw = (
        payload.get("subagent_model")
        or payload.get("model")
        or (payload.get("model_params") or {}).get("model")
        or ""
    )
    modelo = str(modelo_raw).strip().lower()

    model_params = payload.get("model_params")
    if not isinstance(model_params, dict):
        model_params = {}

    effort_raw = payload.get("effort") or model_params.get("effort") or ""
    effort = str(effort_raw).strip().lower()

    fast_flag = payload.get("fast")
    if fast_flag is None:
        fast_flag = model_params.get("fast", False)
    if isinstance(fast_flag, str):
        fast_flag = fast_flag.strip().lower() in ("true", "1", "yes", "sí", "si")
    else:
        fast_flag = bool(fast_flag)

    if fast_flag:
        return False, "BLOQUEADO (Regla 13): fast=true está estrictamente prohibido en Grok Build."

    if not modelo:
        return False, "BLOQUEADO (Regla 13, fail-closed): no se especificó modelo de subagente."

    if modelo in MODELOS_EXACTOS_OK:
        if effort and effort != EFFORT_OK:
            return False, f"BLOQUEADO (Regla 13): effort='{effort}' no permitido; debe ser 'medium'."
        return True, "OK: modelo grok-4.6-medium con fast=false verificado."

    if modelo in MODELOS_BASE_OK:
        if effort == EFFORT_OK:
            return True, "OK: modelo grok-4.6 (effort=medium) con fast=false verificado."
        return (
            False,
            f"BLOQUEADO (Regla 13): grok-4.6 exige effort='medium' (recibido effort='{effort or 'vacío'}').",
        )

    return (
        False,
        f"BLOQUEADO (Regla 13): modelo '{modelo}' prohibido; solo se permite grok-4.6-medium sin Fast.",
    )


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        print("BLOQUEADO (fail-closed): stdin vacío en subagentStart.", file=sys.stderr)
        return 2
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"BLOQUEADO (fail-closed): JSON inválido en subagentStart ({exc}).", file=sys.stderr)
        return 2

    ok, msg = evaluar_payload(payload)
    if not ok:
        print(msg, file=sys.stderr)
        return 2
    print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
