"""Streaming, all-or-nothing ERP staging. Text identifiers keep their leading zeros."""

import csv
import hashlib
import json
import math
import re
from datetime import date
from decimal import Decimal
from itertools import chain
from .targets import TARGETS

MAX_COLUMNS = 256
MAX_CELL = 65536
MAX_JSON = 16 * 1024 * 1024
TRANSFORMS = (
    "text",
    "trim",
    "upper",
    "lower",
    "date",
    "decimal",
    "decimal_comma",
    "boolean",
    "lookup",
)
FORMATS = ("csv", "json", "jsonl", "sqlite", *TARGETS)
SEPARATORS = {"auto": None, "comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}


def validate_headers(values):
    names = [str(s).strip() for s in values]
    if not names or len(names) > MAX_COLUMNS:
        raise ValueError(f"Expected 1–{MAX_COLUMNS} columns")
    if any(not s or len(s) > 128 or any(ord(c) < 32 for c in s) for s in names):
        raise ValueError("Empty, too long or invalid column name")
    if len(set(s.casefold() for s in names)) != len(names):
        raise ValueError("Column names must be unique")
    return names


def unique_object(items):
    if len(dict(items)) != len(items):
        raise ValueError("Duplicate JSON field")
    return dict(items)


def invalid_constant(value):
    raise ValueError("JSON numbers must be finite")


def json_rows(records):
    first = next(records, None)
    if not isinstance(first, dict):
        raise ValueError("Provide a nonempty JSON array of objects or JSON Lines")
    fields = list(first)
    yield fields
    for i, row in enumerate(chain([first], records), 1):
        if not isinstance(row, dict) or row.keys() != first.keys():
            raise ValueError(f"JSON schema changed at record {i}")
        yield [row[field] for field in fields]


def file_rows(path, source):
    encoding = source.get("encoding", "utf-8-sig")
    if encoding not in ("utf-8-sig", "cp1250", "cp1252", "utf-16"):
        raise ValueError("Unsupported encoding")
    with path.open(encoding=encoding, newline="") as stream:
        extension = path.suffix.lower()
        options = dict(
            parse_float=Decimal,
            parse_int=Decimal,
            parse_constant=invalid_constant,
            object_pairs_hook=unique_object,
        )
        if extension == ".json":
            if path.stat().st_size > MAX_JSON:
                raise ValueError("For JSON above 16 MiB use JSON Lines")
            content = json.load(stream, **options)
            if not isinstance(content, list):
                raise ValueError("A JSON array of objects is required")
            yield from json_rows(iter(content))
        elif extension in (".jsonl", ".ndjson"):
            yield from json_rows(json.loads(line, **options) for line in stream if line.strip())
        else:
            option = source.get("delimiter", "auto")
            if option not in SEPARATORS:
                raise ValueError("Unknown separator")
            delimiter = SEPARATORS[option]
            if not delimiter:
                header = stream.readline(MAX_CELL)
                stream.seek(0)
                try:
                    delimiter = csv.Sniffer().sniff(header, delimiters=",;\t|").delimiter
                except csv.Error:
                    delimiter = ","
            yield from csv.reader(stream, delimiter=delimiter, strict=True)


def stringify(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list, bytes, bytearray, memoryview)):
        raise ValueError("Expected flat text or numeric fields")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite number")
    text = str(value)
    if len(text) > MAX_CELL or "\0" in text:
        raise ValueError("Invalid or oversized field")
    return text


def inspect(rows):
    fields = validate_headers(next(rows, []))
    sample = []
    for _ in range(5):
        row = next(rows, None)
        if row is None:
            break
        sample.append([stringify(value)[:160] for value in row[:MAX_COLUMNS]])
    return dict(fields=fields, sample=sample)


def rules(plan, headers):
    if headers != plan.get("fields"):
        raise ValueError("Source columns changed. Review the mapping again.")
    if plan.get("format") not in FORMATS:
        raise ValueError("Unknown output format")
    columns = plan.get("columns")
    if not isinstance(columns, list) or not 1 <= len(columns) <= MAX_COLUMNS:
        raise ValueError("Map at least one column")
    names = validate_headers([c["target"] for c in columns])
    compiled = []
    for column in columns:
        operation = column["op"]
        if operation not in TRANSFORMS or column["source"] not in headers:
            raise ValueError("Unknown transform or source column")
        if operation == "lookup":
            lookup = column.get("values")
            if (
                not isinstance(lookup, dict)
                or not lookup
                or not all(isinstance(v, str) for v in lookup.values())
            ):
                raise ValueError("Use a JSON dictionary of source and target codes")
        compiled.append((headers.index(column["source"]), column))
    return names, compiled


def convert(value, column):
    text = stringify(value)
    op = column["op"]
    stripped = text.strip()
    if not stripped:
        result = text if op == "text" else ""
    elif op == "text":
        result = text
    elif op == "trim":
        result = stripped
    elif op == "upper":
        result = stripped.upper()
    elif op == "lower":
        result = stripped.lower()
    elif op == "date":
        if stripped == "00000000":
            result = ""
        else:
            try:
                if not re.fullmatch(r"\d{8}|\d{4}-\d{2}-\d{2}", stripped):
                    raise ValueError
                result = date.fromisoformat(stripped).isoformat()
            except ValueError:
                raise ValueError("Expected YYYYMMDD or YYYY-MM-DD") from None
    elif op in ("decimal", "decimal_comma"):
        number = stripped.replace(",", ".") if op == "decimal_comma" else stripped
        if len(number) > 128 or not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", number):
            raise ValueError("Invalid decimal. Remove thousands separators.")
        result = format(Decimal(number), "f")
    elif op == "boolean":
        flag = stripped.casefold()
        if flag not in ("true", "false", "1", "0", "x", "yes", "no", "da", "ne"):
            raise ValueError("Invalid boolean")
        result = "true" if flag in ("true", "1", "x", "yes", "da") else "false"
    else:
        if stripped not in column["values"]:
            raise ValueError("Unmapped code")
        result = stringify(column["values"][stripped])
    if (column.get("required") or column.get("key")) and not result.strip():
        raise ValueError("Required value missing")
    return result


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def formula_like(value):
    return value.lstrip().startswith(("=", "+", "-", "@")) and not re.fullmatch(
        r"[+-]?[0-9]+(?:\.[0-9]+)?", value.strip()
    )


class Output:
    def __init__(self, plan, names, stream):
        self.names, self.stream, self.fmt = names, stream, plan["format"]
        self.safe = plan.get("spreadsheet", False)
        self.first = True
        if self.fmt == "csv":
            self.writer = csv.writer(stream)
            self.writer.writerow(self.csv_values(names))
        elif self.fmt == "json":
            stream.write("[")
        elif self.fmt == "sqlite":
            # Store as text so ERP keys and significant decimal places survive staging.
            columns = ", ".join('"' + name.replace('"', '""') + '" TEXT' for name in names)
            stream.execute(f"CREATE TABLE records ({columns})")
            self.insert_sql = "INSERT INTO records VALUES (" + ",".join("?" for _ in names) + ")"

    def csv_values(self, values):
        return ["'" + v if self.safe and formula_like(v) else v for v in values]

    def row(self, values):
        if self.fmt == "csv":
            self.writer.writerow(self.csv_values(values))
        elif self.fmt == "sqlite":
            self.stream.execute(self.insert_sql, values)
        else:
            if not self.first and self.fmt == "json":
                self.stream.write(",")
            self.stream.write(json.dumps(dict(zip(self.names, values)), ensure_ascii=False) + "\n")
        self.first = False

    def finish(self):
        if self.fmt == "json":
            self.stream.write("]\n")


def process(rows, plan, stream=None):
    """Validate every record in preview and execution. Caller publishes only clean results."""
    fields = validate_headers(next(rows, []))
    names, columns = rules(plan, fields)
    adapter = TARGETS.get(plan["format"])
    target = adapter(plan, names, stream) if adapter else None
    output = (target or Output(plan, names, stream)) if stream else None
    digest = hashlib.sha256(encoded(plan).encode())
    keys = [i for i, (_, c) in enumerate(columns) if c.get("key")]
    seen, errors, preview = {}, [], []
    total = rejected = 0
    risky = sum(formula_like(n) for n in names) if plan["format"] == "csv" else 0
    for total, row in enumerate(rows, 1):
        problems, values = [], []
        if len(row) != len(fields):
            problems.append(("—", f"Expected {len(fields)} fields, found {len(row)}"))
        else:
            for name, (idx, column) in zip(names, columns):
                try:
                    value = convert(row[idx], column)
                    values.append(target.validate(name, value) if target else value)
                except ValueError as exc:
                    problems.append((name, str(exc)))
            if not problems and keys:
                key = tuple(values[i] for i in keys)
                if key in seen:
                    problems.append(
                        (", ".join(names[i] for i in keys), f"Duplicate of record {seen[key]}")
                    )
                else:
                    seen[key] = total
        if problems:
            rejected += 1
            for field, message in problems:
                if len(errors) < 100:
                    errors.append(dict(record=total, field=field, message=message))
            continue
        if len(preview) < 5:
            shown = (
                ["'" + v if formula_like(v) else v for v in values]
                if (plan["format"] == "csv" and plan.get("spreadsheet"))
                else values
            )
            preview.append([v[:160] for v in shown])
        if plan["format"] == "csv":
            risky += sum(formula_like(v) for v in values)
        digest.update(encoded(values).encode())
        if output:
            output.row(values)
    if output:
        output.finish()
    if not total:
        raise ValueError("No data rows")
    return dict(
        total=total,
        valid=total - rejected,
        rejected=rejected,
        errors=errors,
        sample=preview,
        fields=names,
        risky=risky,
        digest=digest.hexdigest(),
    )
