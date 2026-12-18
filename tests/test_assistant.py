import io
import json
import tempfile
import unittest
from contextlib import contextmanager
from importlib.util import find_spec
from unittest.mock import Mock, patch
from zipfile import ZipFile

from symbiosis.attachments import extract, MAX_FILE
from symbiosis.conversations import Conversations
from symbiosis.ollama import Ollama, is_remote
from symbiosis.workspace import Workspace


class AssistantTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ws = Workspace(directory.name)
        self.client = Mock()
        self.client.capabilities.return_value = {"completion"}
        self.client.stream.return_value = ["0001", " EA"]
        self.chat = Conversations(self.ws, self.client)
        self.local = self.chat.new("local")["current"]["id"]
        self.cloud = self.chat.new("cloud")["current"]["id"]

    def query(self, **kwargs):
        payload = dict(id=self.local, model="test", provider="local", question="unit?")
        payload.update(kwargs)
        return list(self.chat.ask(payload))

    def test_cloud_consent_is_per_request_and_documents_are_private(self):
        doc = self.chat.upload(self.local, "code.csv", b"0001,EA")["documents"][0]["id"]
        with self.assertRaises(ValueError):
            self.query(id=self.cloud, provider="cloud")
        with self.assertRaises(ValueError):
            self.query(provider="cloud", consent=True)
        with self.assertRaises(ValueError):
            self.query(id=self.cloud, provider="cloud", consent=True, documents=[doc])
        self.client.stream.assert_not_called()
        self.query(id=self.cloud, provider="cloud", consent=True)
        with self.assertRaises(ValueError):
            self.query(id=self.cloud, provider="cloud")
        self.assertEqual(self.client.stream.call_count, 1)
        self.assertNotIn("0001", str(self.client.stream.call_args))
        self.assertEqual(self.chat.state(self.local)["turns"], [])

    def test_selection_delete_and_history(self):
        doc = self.chat.upload(self.local, "code.csv", b"0001,EA")["documents"][0]["id"]
        self.query()
        self.assertNotIn("code.csv", str(self.client.stream.call_args))
        parts = self.query(documents=[doc])
        self.assertIn("code.csv", str(self.client.stream.call_args))
        self.assertTrue(parts[-1]["done"])
        self.assertEqual(parts[-1]["history"], 1)
        self.assertEqual(self.chat.state(self.local)["turns"][-1]["answer"], "0001 EA")
        self.chat.remove(self.local)
        with self.ws.db() as db:
            for table in ("documents", "turns"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)

    def test_concurrency_partial_stream_and_rag(self):
        data = dict(id=self.local, model="model", provider="local", question="uom")
        pending = self.chat.ask(data)
        next(pending)
        with self.assertRaises(ValueError):
            self.query()
        pending.close()
        self.assertFalse(self.chat.state(self.local)["turns"])
        doc = self.chat.upload(self.local, "units.md", b"uom " * 4600)["documents"][0]["id"]
        with self.assertRaises(ValueError):
            self.query(documents=[doc])
        self.client.search.side_effect = lambda model, q, chunks: chunks[2:3]
        self.query(documents=[doc], embedding="embed")
        evidence = self.chat.state(self.local)["turns"][0]["evidence"]
        self.assertEqual([e["section"] for e in evidence], [3])
        self.chat.remove(self.local, doc)
        self.assertEqual(self.chat.state(self.local)["turns"][0]["evidence"], [])

    def test_cached_embeddings_rank_exact_material_first(self):
        client = Ollama()
        chunks = ["[doc]\n0001,EA", "[doc]\n0002,KG"]

        def respond(provider, route, body=None, **kwargs):
            if route == "tags":
                return {"models": [{"name": "m", "digest": "tag"}]}
            return {
                "embeddings": [[1, 0] if "KG" not in text else [0, 1] for text in body["input"]]
            }

        with (
            patch.object(client, "capabilities", return_value={"embedding"}),
            patch.object(client, "json", side_effect=respond) as request,
        ):
            self.assertEqual(client.search("m", "0002?", chunks)[0], chunks[1])
            client.search("m", "0001?", chunks)
            self.assertEqual(len(request.call_args.args[2]["input"]), 1)

    def test_remote_tags_in_local_mode_and_missing_key(self):
        for item in (
            {"name": "large:cloud"},
            {"name": "m:7b-cloud"},
            {"remote_host": "remote"},
            {"remote_model": "abc"},
        ):
            self.assertTrue(is_remote(item))
        client = Ollama()
        with patch.object(
            client,
            "json",
            side_effect=[{"models": [{"name": "plain"}]}, {"models": []}, {"remote_model": "abc"}],
        ):
            with self.assertRaises(ValueError):
                client.capabilities("local", "plain")
        with patch.dict("os.environ", {"OLLAMA_API_KEY": ""}):
            with self.assertRaises(ValueError):
                list(client.stream("cloud", "model", [], set()))

    def test_stream_requires_completion_and_never_includes_thinking(self):
        client = Ollama()

        @contextmanager
        def api(*args, **kwargs):
            yield io.BytesIO(
                json.dumps(dict(message=dict(thinking="secret", content="abc"))).encode() + b"\n"
            )

        with patch.object(client, "api", api):
            response = client.stream("local", "model", [], set())
            self.assertEqual(next(response), "abc")
            with self.assertRaises(ValueError):
                next(response)

    def test_extract_and_limits(self):
        self.assertEqual(extract("code.sql", "č".encode("utf-16")), ("text", "č"))
        for name, raw in (
            ("../file.csv", b"x"),
            ("a.exe", b"x"),
            ("a.csv", b"\x00"),
            ("a.csv", b"x" * (MAX_FILE + 1)),
        ):
            with self.assertRaises(ValueError):
                extract(name, raw)
        for n in range(8):
            self.chat.upload(self.local, f"file{n}.txt", b"test")
        with self.assertRaises(ValueError):
            self.chat.upload(self.local, "ninth.csv", b"0001,EA")

    @unittest.skipUnless(find_spec("defusedxml"), "requires optional Office reader")
    def test_spreadsheet_and_office(self):
        for name, path, data in [
            (
                "codes.xlsx",
                "xl/worksheets/sheet1.xml",
                '<row><c r="A5" t="inlineStr"><is><t>0001</t></is></c></row>',
            ),
            ("codes.docx", "word/document.xml", "<p><t>0001</t></p>"),
            ("codes.pptx", "ppt/slides/slide1.xml", "<p><t>0001</t></p>"),
        ]:
            buf = io.BytesIO()
            with ZipFile(buf, "w") as z:
                z.writestr(path, "<document>" + data + "</document>")
            self.assertIn("0001", extract(name, buf.getvalue())[1])

    @unittest.skipUnless(find_spec("PIL"), "requires Pillow")
    def test_image_requires_vision(self):
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (4, 4)).save(buf, "PNG")
        doc = self.chat.upload(self.local, "test.png", buf.getvalue())["documents"][0]["id"]
        with self.assertRaises(ValueError):
            self.query(documents=[doc])
        self.client.capabilities.return_value = {"completion", "vision"}
        self.query(documents=[doc])
        self.assertTrue(self.client.stream.call_args.args[2][-1]["images"])

    @unittest.skipUnless(find_spec("pypdf"), "requires pypdf")
    def test_pdf(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject

        writer = PdfWriter()
        page = writer.add_blank_page(200, 200)
        font = DictionaryObject(
            {
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F 10 Tf 12 100 Td (Sample KG) Tj ET")
        page[NameObject("/Contents")] = stream
        buf = io.BytesIO()
        writer.write(buf)
        self.assertIn("Sample KG", extract("sample.pdf", buf.getvalue())[1])
