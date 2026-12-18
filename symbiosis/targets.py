"""Prepare files for a reviewed import. No ERP write or implicit network call."""

from datetime import date
import json
import re
from xml.sax.saxutils import escape

from .erp import CATALOG


class Aras:
    def __init__(self, plan, names, stream):
        self.names = names
        self.stream = stream
        if "item_number" not in names or any(
            not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", n)
            or n.lower() in ("relationships", "item", "aml", "id")
            for n in names
        ):
            raise ValueError("ARAS Part zahteva item_number i važeće nazive svojstava.")
        if stream:
            stream.write('<?xml version="1.0" encoding="utf-8"?>\n<AML>\n')

    def validate(self, name, value):
        if name == "item_number" and not value.strip():
            raise ValueError("Nedostaje broj dela.")
        if re.search(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", value):
            raise ValueError("Nedozvoljeni znak u XML dokumentu.")
        return value

    def row(self, values):
        self.stream.write('  <Item type="Part" action="add">\n')
        for key, value in zip(self.names, values):
            self.stream.write(f"    <{key}>{escape(value)}</{key}>\n")
        self.stream.write("  </Item>\n")

    def finish(self):
        self.stream.write("</AML>\n")


class M3:
    def __init__(self, plan, names, stream):
        self.stream = stream
        self.names = names
        self.first = True
        entity = plan["entity"]
        target = CATALOG["infor"][entity]
        self.fields = {f["name"]: f for f in target["fields"]}
        if any(not re.fullmatch("[A-Z0-9]+", f["m3"]) for f in self.fields.values()):
            raise ValueError("Mapiranje M3 partnera zavisi od uloge. Koristi CSV.")
        missing = [k for k, f in self.fields.items() if f["required"] and k not in names]
        if missing:
            raise ValueError("Obavezna M3 polja: " + ", ".join(missing))
        for name in names:
            if name not in self.fields:
                raise ValueError(f"Nepoznato M3 polje {name}. Proveri šablon za {entity}.")
        self.transaction = target["m3_transaction"]
        if stream:
            stream.write('{"program":' + json.dumps(target["m3_program"]) + ',"transactions":[\n')

    def validate(self, name, value):
        field = self.fields[name]
        if not value.strip():
            if field["required"]:
                raise ValueError("Obavezno M3 polje.")
            return ""
        if len(value) > field["len"]:
            raise ValueError(f"Najviše {field['len']} znakova.")
        kind = field["type"]
        if kind == "num" and not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", value):
            raise ValueError("Koristi decimalnu tačku.")
        if kind == "int" and not re.fullmatch("[0-9]+", value):
            raise ValueError("Očekivan je ceo broj.")
        if kind == "date":
            if not re.fullmatch(r"\d{8}|\d{4}-\d{2}-\d{2}", value):
                raise ValueError("Koristi YYYYMMDD ili YYYY-MM-DD.")
            return date.fromisoformat(value).strftime("%Y%m%d")
        return value

    def row(self, values):
        if not self.first:
            self.stream.write(",\n")
        record = {self.fields[k]["m3"]: v for k, v in zip(self.names, values) if v}
        json.dump(
            dict(transaction=self.transaction, record=record), self.stream, ensure_ascii=False
        )
        self.first = False

    def finish(self):
        self.stream.write("\n]}\n")


TARGETS = {"aml": Aras, "m3": M3}
