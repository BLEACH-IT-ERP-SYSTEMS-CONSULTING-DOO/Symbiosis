"""Extract bounded content from explicit chat uploads. No embedded code or external resources."""

import base64
import io
import re
from pathlib import Path
from zipfile import ZipFile

MAX_FILE = 12 * 1024 * 1024
MAX_TEXT = 160_000
MAX_FILES = 8
TEXT_TYPES = set(
    "txt md csv tsv json jsonl ndjson xml aml xsd xsl sql py cs js ps1 sh log yaml yml abap edifact idoc".split()
)
IMAGE_TYPES = {"png", "jpg", "jpeg", "webp"}


def _office(raw, ext):
    from defusedxml.ElementTree import fromstring

    with ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 1500 or sum(i.file_size for i in entries) > 32 * 1024 * 1024:
            raise ValueError("Dokument je prevelik nakon raspakivanja.")
        names = archive.namelist()

        def xml(name):
            data = archive.read(name)
            if len(data) > 12_000_000:
                raise ValueError("Prevelika XML komponenta dokumenta.")
            return fromstring(data, forbid_dtd=True)

        def text(element):
            return "".join(t.text or "" for t in element.findall(".//{*}t"))

        if ext == "xlsx":
            strings = []
            if "xl/sharedStrings.xml" in names:
                strings = [text(item) for item in xml("xl/sharedStrings.xml")]
            for name in sorted(names):
                if not re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name):
                    continue
                yield name
                for row in xml(name).iterfind(".//{*}row"):
                    fields = []
                    for c in row.findall("{*}c"):
                        value = c.findtext("{*}v") or ""
                        if c.get("t") == "s":
                            value = strings[int(value)]
                        if c.get("t") == "inlineStr":
                            value = text(c)
                        fields.append(f"{c.get('r', '')}={value}")
                    yield "\t".join(fields)
        else:
            for name in sorted(names):
                if (ext == "docx" and name == "word/document.xml") or (
                    ext == "pptx" and re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
                ):
                    yield name
                    for para in xml(name).iterfind(".//{*}p"):
                        yield text(para)


def _pdf(raw):
    from pypdf import PdfReader

    pdf = PdfReader(io.BytesIO(raw))
    if pdf.is_encrypted or len(pdf.pages) > 100:
        raise ValueError("Izaberi nezaštićen PDF sa najviše 100 stranica.")
    for idx, page in enumerate(pdf.pages, 1):
        content = page.extract_text() or ""
        if content.strip():
            yield f"[{idx}]\n{content}"


def _image(raw):
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as image:
        if image.width * image.height > 16_000_000:
            raise ValueError("Slika prelazi 16 megapiksela.")
        image.thumbnail((1600, 1600))
        reduced = ImageOps.exif_transpose(image).convert("RGB")
        buf = io.BytesIO()
        reduced.save(buf, "JPEG", quality=88)
        return base64.b64encode(buf.getvalue()).decode("ascii")


def extract(name, raw):
    if not raw or len(raw) > MAX_FILE or len(name) > 180 or re.search(r"[/\\\x00-\x1f]", name):
        raise ValueError("Prilog mora imati jednostavno ime i do 12 MiB.")
    ext = Path(name).suffix.lower()[1:]
    try:
        if ext in IMAGE_TYPES:
            return "image", _image(raw)
        if ext in TEXT_TYPES:
            encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            value = raw.decode(encoding)
            if "\x00" in value:
                raise ValueError("Binarni sadržaj nije podržan.")
            chunks = [value]
        elif ext in ("xlsx", "docx", "pptx"):
            chunks = _office(raw, ext)
        elif ext == "pdf":
            chunks = _pdf(raw)
        else:
            raise ValueError("Nepodržan tip priloga.")
        parts, count = [], 0
        for chunk in chunks:
            count += len(chunk) + 1
            if count > MAX_TEXT:
                raise ValueError("Podeli dokument na delove do 160.000 znakova.")
            parts.append(chunk)
        text = "\n".join(parts).strip()
        if not text:
            raise ValueError(
                "Nema čitljivog teksta. Za sken koristi sliku i model sa podrškom za vid."
            )
        return "text", text
    except ImportError:
        raise ValueError("Instaliraj zavisnosti iz requirements-attachments.txt.") from None
    except UnicodeError:
        raise ValueError("Sačuvaj tekst kao UTF-8 ili UTF-16.") from None
    except ValueError:
        raise
    except Exception:
        raise ValueError("Dokument je neispravan ili format ne odgovara ekstenziji.") from None
