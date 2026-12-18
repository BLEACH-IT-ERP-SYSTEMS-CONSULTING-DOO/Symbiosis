"""Ordered multi-plan exports. Publish one ZIP after all stages pass validation."""

from contextlib import closing, nullcontext
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from . import conversion


def extension(fmt):
    return {"aml": "xml", "m3": "json"}.get(fmt, fmt)


def steps(ws, plan):
    ids = plan["jobs"]
    if not isinstance(ids, list) or not 2 <= len(ids) <= 20 or len(set(ids)) != len(ids):
        raise ValueError("Izaberi 2 do 20 različitih planova.")
    with ws.db() as db:
        for key in ids:
            row = db.execute("SELECT name,plan FROM jobs WHERE id=?", (key,)).fetchone()
            if not row:
                raise ValueError("Nedostaje plan za paket.")
            saved = json.loads(row["plan"])
            if saved["format"] not in conversion.FORMATS:
                raise ValueError("Paket ne može da sadrži drugi paket.")
            yield row["name"], saved


def process(ws, plan, destination=None):
    total = rejected = 0
    manifest = []
    errors = []
    tasks = list(steps(ws, plan))
    archive = ZipFile(destination, "w", compression=ZIP_DEFLATED) if destination else nullcontext()
    with archive as output:
        for n, (name, child) in enumerate(tasks, 1):
            fmt = child["format"]
            filename = f"{n:02d}-{fmt}.{extension(fmt)}"
            if not output:
                result = ws.preview(child)
            else:
                with tempfile.TemporaryDirectory(dir=ws.outputs) as temp:
                    path = Path(temp) / filename
                    with (
                        closing(ws.rows(child["source"])) as rows,
                        ws._destination(path, fmt) as stream,
                    ):
                        result = conversion.process(rows, child, stream)
                    if not result["rejected"]:
                        output.write(path, filename)
            total += result["total"]
            rejected += result["rejected"]
            for error in result["errors"][: max(0, 100 - len(errors))]:
                errors.append({**error, "field": name + " · " + error["field"]})
            manifest.append(
                dict(
                    name=name,
                    filename=filename,
                    rows=result["total"],
                    rejected=result["rejected"],
                    digest=result["digest"],
                )
            )
        if output:
            output.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    digest = hashlib.sha256(conversion.encoded([plan, manifest]).encode()).hexdigest()
    return dict(
        total=total,
        valid=total - rejected,
        rejected=rejected,
        errors=errors,
        steps=manifest,
        digest=digest,
    )
