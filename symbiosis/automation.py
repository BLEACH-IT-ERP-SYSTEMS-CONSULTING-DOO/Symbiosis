"""Narrow bot API for saved, operator-approved ETL plans."""

import hmac
import json
import os
import re


def token():
    value = os.environ.get("SYMBIOSIS_RPA_TOKEN", "")
    return value if len(value) >= 32 and value.isascii() and value.isprintable() else ""


def allowed():
    return {
        value.strip()
        for value in os.getenv("SYMBIOSIS_RPA_PLANS", "").split(",")
        if re.fullmatch("[a-f0-9]{32}", value.strip())
    }


def status():
    return dict(configured=bool(token()), plans=sorted(allowed()))


def dispatch(ws, headers, path, read_input):
    key = token()
    if (
        not key
        or "Origin" in headers
        or "Referer" in headers
        or not hmac.compare_digest(
            headers.get("Authorization", "").encode(), ("Bearer " + key).encode()
        )
    ):
        return {"error": "Bot access denied"}, 403
    match = re.fullmatch(r"/automation/v1/plans/([0-9a-f]{32})/(preview|run)", path)
    if not match or match[1] not in allowed():
        return {"error": "Plan not enabled"}, 403
    job, action = match.groups()
    with ws.db() as db:
        row = db.execute("SELECT plan,name FROM jobs WHERE id=?", (job,)).fetchone()
    if not row:
        return {"error": "Plan missing"}, 404
    try:
        data = json.loads(read_input(512))
        plan = json.loads(row["plan"])
        if action == "preview" and data == {}:
            check = ws.preview(plan)
            return {k: check[k] for k in ("total", "valid", "rejected", "digest")}, 200
        if (
            action == "run"
            and isinstance(data, dict)
            and set(data) == {"digest"}
            and re.fullmatch("[a-f0-9]{64}", data["digest"])
        ):
            result = ws.run(row["name"], plan, expected=data["digest"], job=job)
            code = {"ready": 201, "blocked": 409, "failed": 422, "skipped": 200}[result["status"]]
            return {k: result[k] for k in ("id", "status", "total", "filename")}, code
    except Exception:
        return {"error": "Check the saved plan in Studio"}, 422
    return {"error": "Use {} for preview or the preview digest for run"}, 400
