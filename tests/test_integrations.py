import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

from symbiosis import erp, automation
from symbiosis.scripts import Library
from symbiosis.workspace import Workspace, EXAMPLES


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ws = Workspace(directory.name)
        self.plan = json.loads((EXAMPLES / "plan.json").read_text("utf-8"))

    def test_odata_mixed_versions_and_projection(self):
        cfg = {
            "kind": "sap_odata",
            "url": "https://example.invalid/materials",
            "fields": ["code", "unit"],
            "token_env": "SYMBIOSIS_ERP_TEST",
        }
        (self.ws.home / "connectors.json").write_text(json.dumps({"SAP": cfg}))
        public = self.ws.catalog()
        self.assertEqual(public["erp_profiles"], {"SAP": "sap_odata"})
        self.assertNotIn("example.invalid", json.dumps(public))
        rows = [
            {"d": {"results": [{"code": "0001", "unit": "EA", "nested": {}}], "__next": "?skip=1"}},
            {"value": [{"unit": "KG", "code": "0002"}]},
        ]
        with (
            patch.dict(os.environ, {"SYMBIOSIS_ERP_TEST": "token"}),
            patch.object(erp, "fetch", side_effect=rows) as get,
        ):
            data = self.ws.inspect({"kind": "erp", "id": "SAP"})
            self.assertEqual(data["sample"], [["0001", "EA"], ["0002", "KG"]])
            self.assertEqual(
                get.call_args.args,
                ("https://example.invalid/materials?skip=1", {"Authorization": "Bearer token"}),
            )

    def test_cross_origin_pagination_rejected_before_sending_credentials(self):
        cfg = {
            "kind": "aras_odata",
            "url": "https://a.invalid/odata",
            "token_env": "SYMBIOSIS_ERP_TEST",
        }
        with (
            patch.dict(os.environ, {"SYMBIOSIS_ERP_TEST": "token"}),
            patch.object(
                erp, "fetch", return_value={"value": [], "@odata.nextLink": "//b.invalid/page"}
            ) as get,
        ):
            with self.assertRaises(ValueError):
                list(erp.pages(cfg))
            self.assertEqual(get.call_count, 1)
        with self.assertRaises(ValueError):
            erp.endpoint("http://example.invalid")
        with self.assertRaises(ValueError):
            erp.secret("OLLAMA_API_KEY")

    def test_oracle_limit_offset_and_ion_token(self):
        cfg = {
            "kind": "oracle_fusion",
            "url": "https://a.invalid/path?orderBy=Id",
            "token_env": "SYMBIOSIS_ERP_TEST",
        }
        rows = [{"items": [{"Id": 1}], "hasMore": True}, {"items": [{"Id": 2}], "hasMore": False}]
        with (
            patch.dict(os.environ, {"SYMBIOSIS_ERP_TEST": "token"}),
            patch.object(erp, "fetch", side_effect=rows) as get,
        ):
            self.assertEqual(list(erp.pages(cfg)), [{"Id": 1}, {"Id": 2}])
            self.assertIn("offset=1", get.call_args.args[0])
        cfg = {
            "kind": "infor_ion",
            "url": "https://a.invalid/tenant/api",
            "ionapi_env": "SYMBIOSIS_ERP_TEST",
        }
        info = dict(
            iu="https://a.invalid",
            pu="https://auth.invalid/",
            ot="token",
            saak="service",
            sask="secret",
            ci="client",
            cs="key",
        )
        with (
            patch.dict(os.environ, {"SYMBIOSIS_ERP_TEST": json.dumps(info)}),
            patch.object(erp, "fetch", return_value={"access_token": "test"}) as get,
        ):
            self.assertEqual(erp.headers(cfg), {"Authorization": "Bearer test"})
            self.assertEqual(get.call_args.args[0], "https://auth.invalid/token")

    def test_erp_staging(self):
        plan = dict(self.plan, format="m3", entity="items", columns=self.plan["columns"][:-1])
        check = self.ws.preview(plan)
        result = self.ws.run("item", plan, check["digest"])
        self.assertEqual(result["status"], "ready")
        output = json.loads((self.ws.outputs / result["filename"]).read_text("utf8"))
        self.assertEqual(output["program"], "MMS200MI")
        self.assertEqual(len(output["transactions"]), 5)
        self.assertTrue(output["transactions"][0]["record"]["ITNO"].startswith("000"))
        with self.assertRaises(ValueError):
            self.ws.preview(dict(plan, columns=plan["columns"][:1]))
        with self.assertRaises(ValueError):
            self.ws.preview(dict(plan, columns=self.plan["columns"]))
        name = self.ws.upload("parts.csv", b"nr,part\n0007,Steel & <wood>\n")
        plan = dict(
            source=dict(kind="file", name=name),
            fields=["nr", "part"],
            format="aml",
            columns=[
                dict(source="nr", op="text", target="item_number"),
                dict(source="part", op="text", target="name"),
            ],
        )
        result = self.ws.run("aras", plan, self.ws.preview(plan)["digest"])
        root = ElementTree.parse(self.ws.outputs / result["filename"])
        self.assertEqual(root.findtext("./Item/name"), "Steel & <wood>")
        plan["columns"][1]["target"] = "id><Action"
        with self.assertRaises(ValueError):
            self.ws.preview(plan)

    def test_approved_bot_preview_stale_and_parallel_retries(self):
        digest = self.ws.preview(self.plan)["digest"]
        key = self.ws.save("Example", self.plan, "", digest)["id"]
        url = f"/automation/v1/plans/{key}/"
        token = "a" * 40
        auth = {"Authorization": "Bearer " + token}

        def call(action, data=None, headers=None):
            return automation.dispatch(
                self.ws,
                auth if headers is None else headers,
                url + action,
                lambda limit: json.dumps(data or {}).encode(),
            )

        with patch.dict(os.environ, SYMBIOSIS_RPA_TOKEN=token, SYMBIOSIS_RPA_PLANS=""):
            self.assertEqual(call("preview")[1], 403)
            os.environ["SYMBIOSIS_RPA_PLANS"] = key
            self.assertEqual(call("preview", headers={})[1], 403)
            self.assertEqual(
                call("preview", headers={**auth, "Origin": "http://127.0.0.1"})[1], 403
            )
            check, code = call("preview")
            self.assertEqual(code, 200)
            self.assertEqual(check, dict(total=5, valid=5, rejected=0, digest=digest))
            self.assertEqual(call("run")[1], 400)
            self.assertEqual(call("run", dict(digest="0" * 64))[1], 409)
            with ThreadPoolExecutor(2) as pool:
                statuses = list(
                    pool.map(lambda _: call("run", dict(digest=digest))[0]["status"], range(2))
                )
            self.assertCountEqual(statuses, ["ready", "skipped"])
            self.assertEqual(len(list(self.ws.outputs.iterdir())), 1)

    def test_zip_bundle_atomicity_and_manifest(self):
        second = dict(self.plan, format="sqlite")
        ids = [
            self.ws.save("Test", plan, "", self.ws.preview(plan)["digest"])["id"]
            for plan in [self.plan, second]
        ]
        plan = dict(format="zip", jobs=ids)
        check = self.ws.preview(plan)
        self.assertEqual(check["total"], 10)
        self.assertEqual(self.ws.run("zip", plan, "0" * 64)["status"], "blocked")
        self.assertEqual(list(self.ws.outputs.iterdir()), [])
        result = self.ws.run("zip", plan, check["digest"])
        self.assertEqual(result["status"], "ready")
        with ZipFile(self.ws.outputs / result["filename"]) as archive:
            self.assertEqual(
                archive.namelist(), ["01-csv.csv", "02-sqlite.sqlite", "manifest.json"]
            )
            self.assertEqual(json.loads(archive.read("manifest.json")), check["steps"])
        nested = self.ws.save("zip", plan, "", check["digest"])["id"]
        for jobs in [[ids[0], ids[0]], [nested, ids[0]]]:
            with self.assertRaises(ValueError):
                self.ws.preview(dict(format="zip", jobs=jobs))

    def test_versioned_script_policy(self):
        library = Library(self.ws)
        result = library.save("test", "sql", "SELECT 42")
        key = result["id"]
        with self.assertRaises(ValueError):
            library.run(key, 1)
        library = Library(self.ws, enabled=True)
        result = library.save("test", "sql", "SELECT 43", key, 1)
        self.assertEqual(result["revision"], 2)
        with self.assertRaises(ValueError):
            library.save("test", "sql", "SELECT 999", key, 1)
        self.assertIn("42", library.run(key, 1)["output"])
        self.assertIn("43", library.run(key, 2)["output"])
        with self.assertRaises(ValueError):
            library.query("DELETE FROM test", None)
        with patch.dict(os.environ, OLLAMA_API_KEY="private", SYMBIOSIS_RPA_TOKEN="private"):
            key = library.save(
                "test",
                "python",
                "import os\nprint(os.getenv('OLLAMA_API_KEY'),os.getenv('SYMBIOSIS_RPA_TOKEN'))",
            )["id"]
            self.assertEqual(library.run(key, 1)["output"].strip(), "None None")
