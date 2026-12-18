# Symbiosis developer map

[Srpski (latinica)](DEVELOPMENT.sr.md) · [Run Studio](../README.md) · [Agent instructions](../AGENTS.md) · [Build packages](../packaging/README.md)

**New to the project?** Start with [one working migration](#first-run) and follow [the call path](#trace). **Investigating a bug?** Jump to [the symptom index](#symptoms) or [error diagnosis](#debug). For a handoff, use the [report template](#handoff).

<a id="first-run"></a>
## 1. Run one migration

From the repository root, use Python 3.11+ and an unused test directory. On the original Windows distribution, replace `python` with `.\runtime\python\python.exe` if needed. The sample uses [a local plan](../examples/plan.json) and [five synthetic rows](../examples/materials.csv). No ERP connection is required.

```sh
git status --short --branch
python -m symbiosis --data .dev-sample --plan examples/plan.json
python -m symbiosis --data .dev-sample --port 0 --no-scheduler
```

The preview should return `valid=5`, `rejected=0`. The first item stays `000000000000001204` and its unit becomes `PCE`. The last command opens Studio on a free port. Try **Migrations → SAP materials → Validate all rows**, then start a new migration with **Invalid records** from [checks.csv](../examples/checks.csv). A rejected row should block the export. Stop the server with Ctrl+C. For phone pairing, use port 8765 instead of 0.

## 2. Read in this order

Steps 01–04 cover the usual migration. Pick the relevant module from 05 and its test from 06. Go to 07–08 for the old consoles, separate C# workers or delivery. Repeated directories group related tasks. The numbers indicate the suggested reading order.

```text
Symbiosis/
|-- 01  README.md + AGENTS.md
|       examples/plan.json -> examples/materials.csv
|-- 02  symbiosis/__main__.py -> httpd.py -> workspace.py
|-- 03  symbiosis/ui/
|       |-- index.html -> studio.js + studio.css
|       |-- translations.js -> preferences.js + preferences.css
|       |-- tools.js                 ERP / RPA / ZIP
|       |-- editor.js                Python / SQL / C# / JS / Bash / PowerShell
|       |-- assistant.js + assistant.css
|       +-- legacy.js + legacy-strings.js + legacy.css
|-- 04  symbiosis/
|       |-- database.py              SQL
|       |-- erp.py + erp_catalog.json
|       |-- conversion.py -> targets.py
|       +-- bundles.py               ZIP / manifest.json
|-- 05  symbiosis/
|       |-- cron.py + automation.py
|       |-- scripts.py
|       |-- conversations.py -> attachments.py / ollama.py
|       +-- pairing.py
|-- 06  tests/
|       |-- test_studio.py + test_integrations.py
|       |-- test_assistant.py + test_pairing.py
|       +-- smoke.py -> browser.cjs      live_ollama.py
|-- 07  symbiosis/portable.py + symbiosis/legacy_ui.py
|       worker/WorkerHost.cs -> {RawMaterials,Storage,Workplace}/Program.cs
+-- 08  packaging/README.md
        |-- windows/Studio.cs + build.py + Installer.nsi
        |-- linux/desktop.py + build.py
        |-- android/app/build.gradle -> src/main/AndroidManifest.xml
        +-- organize.py + index.html
```

- **Startup** — [main](../symbiosis/__main__.py) parses flags and initializes [Workspace](../symbiosis/workspace.py). The CLI plan path exits before starting HTTP. The browser path calls [create_server](../symbiosis/httpd.py).
- **UI** — [index.html](../symbiosis/ui/index.html) defines the script order. [studio.js](../symbiosis/ui/studio.js) owns navigation and the migration draft. [studio.css](../symbiosis/ui/studio.css) defines layout. Edit these sources in the checkout. Copies in `Releases/` are build outputs.
- **State** — under the directory passed to `--data`, inspect `studio/inbox/`, `studio/state.sqlite` and `studio/exports/`. Tables `jobs` and `runs` record schedules and results. Use only an isolated workspace for debugging.
- **Other hosts** — [Windows](../packaging/windows/Studio.cs) starts a Python process. [Linux](../packaging/linux/desktop.py) starts the server in-process. [Android](../packaging/android/app/src/main/AndroidManifest.xml) uses the desktop backend. For containers check [Compose](../compose.yaml), [Dockerfile](../Dockerfile) and [.dockerignore](../.dockerignore).
- **SAP to ARAS workers** — follow [WorkerHost.cs · Main](../worker/WorkerHost.cs) into `Transfer` in [RawMaterials](../worker/RawMaterials/Program.cs), [Storage](../worker/Storage/Program.cs) or [Workplace](../worker/Workplace/Program.cs). These executables can write to the target. Review the [configuration template](../worker/Worker.example.config) and [build script](../worker/build.bat) separately.

<a id="trace"></a>
## 3. Trace a preview and export

```text
ui/studio.js   act -> plan -> request("preview", ...)
                                     |
                            POST /studio/preview
                                     v
httpd.py       Handler.handle_route -> route -> action
                                                |
workspace.py                            Workspace.preview
                                         |            |
                                    format=zip    format!=zip
                                         v            v
                                bundles.process   Workspace.rows
                                                 /      |      \
                                     file_rows()   table_rows()   erp.rows()
                                          \             |          /
conversion.py                              process(rows, plan)
                                           |                |
                                     valid, rejected      digest
                                                            |
ui/studio.js                       POST /studio/export <----+
                                                |
httpd.py                                  route -> action
                                                v
workspace.py                    Workspace.run -> .part
                                             /          \
                                  blocked / failed     _publish
                                          |                |
                                       _record        ready -> _record
                                          |                |
                                       runs.note     studio/exports/
```

For a single plan, set breakpoints at `act`, `httpd.action`, `Workspace.preview` and `conversion.process`. Follow the same plan into `Workspace.run` on export. Compare the column order, rejected count and digest at each boundary. Export reads the source again. A changed digest requires a fresh preview. A job can return `skipped` when the last output is still available and unchanged.

**Example change** — to add a transform, start with a failing case in [test_studio.py](../tests/test_studio.py). Check `TRANSFORMS`, `rules` and `convert` in [conversion.py](../symbiosis/conversion.py), then `Workspace.catalog`, `mappingView` and both languages. Verify that the same input works in the CLI, preview and exported file.

<a id="symptoms"></a>
## 4. Choose a starting point by symptom

| Symptom | Read or break here | First check | Test |
| --- | --- | --- | --- |
| Blank view or missing control | [index.html](../symbiosis/ui/index.html) → [studio.js](../symbiosis/ui/studio.js) `navigate`, `render`, `act` → [httpd.py](../symbiosis/httpd.py) `STATIC` | Check the first console error and asset URL. Register new assets in `STATIC`. | [Edge](../tests/browser.cjs) |
| Wrong language or theme | [translations.js](../symbiosis/ui/translations.js) → [preferences.js](../symbiosis/ui/preferences.js) `apply`, `localizedMessage` → [preferences.css](../symbiosis/ui/preferences.css) | Switch EN/RS and both themes. Reload on the same port and check typed text. | [Edge](../tests/browser.cjs) |
| Classic console | [portable.py](../symbiosis/portable.py) `load` → [legacy_ui.py](../symbiosis/legacy_ui.py) `page` → [legacy.js](../symbiosis/ui/legacy.js) / [legacy-strings.js](../symbiosis/ui/legacy-strings.js) / [legacy.css](../symbiosis/ui/legacy.css) | Check `/classic` and `/erp` through Studio with `--portable`. | [Edge + 6.0](../tests/smoke.py) |
| Rows or keys rejected | [workspace.py](../symbiosis/workspace.py) `rows` → [conversion.py](../symbiosis/conversion.py) `rules`, `convert`, `process` | Compare headings, field order, leading zeros and duplicate keys. | [test_studio](../tests/test_studio.py) |
| Database connection | [database.py](../symbiosis/database.py) `capabilities` → `probe` → `table_rows` | Separate missing drivers, authentication, TLS and table permissions. Start with SQLite. | [test_studio](../tests/test_studio.py) |
| ERP read or pagination | [examples/connectors.json](../examples/connectors.json) → [erp.py](../symbiosis/erp.py) `profiles`, `rows`, `pages` / `sap` | Compare the response shape and continuation link with a fixture. Use only example credentials. | [test_integrations](../tests/test_integrations.py) |
| M3 or AML output | [tools.js](../symbiosis/ui/tools.js) `targetHint` → [erp_catalog.json](../symbiosis/erp_catalog.json) → [targets.py](../symbiosis/targets.py) `M3`, `Aras` | Inspect required fields, mappings and the generated record before import. | [test_integrations](../tests/test_integrations.py) |
| ZIP or bot retry | [bundles.py](../symbiosis/bundles.py) `steps`, `process` / [automation.py](../symbiosis/automation.py) `dispatch` → `Workspace.run` | Check each plan, the manifest, allowed IDs and preview digest. Bot runs use 201 ready, 200 skipped, 409 blocked, 422 failed. | [test_integrations](../tests/test_integrations.py) |
| Schedule missed or repeated | `httpd.schedule` → `Workspace.tick` → [cron.py](../symbiosis/cron.py) `due`, `Dispatch.start` → `Workspace._scheduled` | Check the running service, local clock, `enabled`, `last_slot` and `--no-scheduler`. Use clock tests first. | [test_studio](../tests/test_studio.py) |
| Editor or script | [editor.js](../symbiosis/ui/editor.js) → [scripts.py](../symbiosis/scripts.py) `Library.save`, `Library.run` | Distinguish version saving from execution. Check runtime and `--allow-scripts` on a trusted desktop. | [test_integrations](../tests/test_integrations.py) |
| Ollama, file or stream | [assistant.js](../symbiosis/ui/assistant.js) → [conversations.py](../symbiosis/conversations.py) → [attachments.py](../symbiosis/attachments.py) `extract` / [ollama.py](../symbiosis/ollama.py) `search`, `stream` | Check selected documents, model capabilities, cloud consent and the final stream event. | [test_assistant](../tests/test_assistant.py) |
| Android pairing | [MainActivity.java](../packaging/android/app/src/main/java/studio/symbiosis/mobile/MainActivity.java) → `pairScreen` → `Handler.route` → [pairing.py](../symbiosis/pairing.py) | Use port 8765 and the USB tunnel. Check expiry, replay and revocation. | [test_pairing](../tests/test_pairing.py) |

<a id="debug"></a>
## 5. Find the first difference

1. **Reproduce** with the smallest synthetic input. Compare the same plan in the CLI and browser. If both fail, inspect the source reader and conversion first.
2. **Inspect the browser** in Developer Tools → Console and Network. If clicking produces no request, check the event and `act`. If it does, record the method, route, HTTP status and response fields without secrets.
3. **Inspect the server** at `Handler.route`. For 401 check the current launch session. For 403 check the origin, mobile restrictions or bot policy. For 400 inspect the request shape. For 404 check the route, file and bridge mode. A 2xx response may still contain `rejected`, `blocked` or a streamed error.
4. **Stop before error redaction** in `Handler.handle_route` or `Workspace.run`. Break on the raised exception locally, before `public_error` formats it. Keep the public response sanitized.
5. **Verify the fix** with the failing test first, then the suite. Use `git grep -n "def process" -- symbiosis` to locate a definition after edits. Use `python -m unittest tests.test_pairing -v` as a pattern for any test module above.

```sh
python -m unittest tests.test_studio.WorkspaceCase.test_materials -v
python -m unittest tests.test_studio.WorkspaceCase.test_schema_drift_and_changed_content -v
python -m unittest discover -s tests -v
git diff --check
```

For UI changes run `python -m tests.smoke` with Edge, Node.js and Playwright available. Add `--portable` for the verified Windows 6.0.0 distribution with Python 3.11. Check EN and RS, both themes, narrow screens and typed values. The [live Ollama test](../tests/live_ollama.py) starts a local service and requires installed models. It is separate from mocked tests.

### Debug a blocked export in the terminal

This test modifies a temporary CSV after preview. Locate the comparison and start Python's debugger.

```sh
git grep -n "if expected is not None" -- symbiosis/workspace.py
python -m pdb -m unittest tests.test_studio.WorkspaceCase.test_schema_drift_and_changed_content
```

Replace `N` with the line number from the first command. At the `(Pdb)` prompt enter one command at a time.

```text
b symbiosis/workspace.py:N
c
p result['rejected']
p expected == digest
c
q
```

Expect `0` and `False`. Every row passes validation, but the data changed after preview. The first run returns `blocked`. The same test then changes the column order and expects `failed`. Neither run should publish a file. Use `q` after the test finishes.

<a id="handoff"></a>
## 6. Save a reproducible report

Use this template for bug reports and handoffs to another developer or agent. Include a synthetic regression case and what still needs verification. Omit session links, cookies, pairing codes, tokens, credentials, real records and unredacted network captures.

```text
Branch / commit     |
OS / Python / mode  |
Steps / fixture     |
Expected / actual   |
Route / HTTP / run  |
First divergence    | file -> symbol
Fix / regression    | test -> result
Unverified / next   |
```
