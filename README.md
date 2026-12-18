# Symbiosis Migration Studio

Symbiosis prepares ERP migrations on a trusted workstation. Inspect a file, read a database or ERP service, map fields, validate every row and export a reviewed dataset. Reuse plans through local schedules or a restricted automation API. Optional Ollama conversations help with mappings, exceptions and script reviews.

Project author: Dimitrije Vasov

## Developer navigation

Open the **[English project map](docs/DEVELOPMENT.md)** or the **[Serbian project map](docs/DEVELOPMENT.sr.md)** for the reading order, breakpoints and tests. To debug an existing issue, start with the [symptom index](docs/DEVELOPMENT.md#symptoms). Automated contributors can start with [AGENTS.md](AGENTS.md).

```text
Browser    symbiosis/ui/studio.js -> httpd.py ----+
CLI        symbiosis/__main__.py -----------------+-> workspace.py
Schedule   httpd.schedule -> Workspace.tick ------+       |
                                                         +-- rows -> conversion.py -> targets.py
                                                         +-- ZIP  -> bundles.py
                                                         +-- runs -> studio/state.sqlite
```

## Quick start

Run the following in a Python 3.11+ checkout. The core file workflow and SQLite use the standard library.

```sh
python -m symbiosis --data test-data --no-scheduler
```

Open **Migrations → SAP materials → Validate all rows** to check five synthetic records. **Invalid records** demonstrates a blocked export. Use **EN** or **RS** to select English or Serbian Latin. The sun or moon changes the theme. The browser remembers these choices for the current origin.

The normal command is `python -m symbiosis`. The local server opens a private browser session on port 8765. Use `--no-browser` to display its link, `--port 0` to choose a free port and Ctrl+C to stop. Keep the link private. On Windows with the original 6.0.0 distribution, use `Symbiosis Migration Studio.cmd` for the Studio interface and compatible consoles. Running the original `Symbiosis.exe` directly opens the previous application. Use only one instance per data directory.

## Distribution guide

The [packaging source](packaging/README.md) contains build and installation instructions. Release files are generated locally under `Releases/`. Machine-specific binaries, the original 6.0.0 distribution, test signing keys and business data are excluded from Git.

| Directory | Use |
| --- | --- |
| `01 Desktop/Windows` | Per-user NSIS installer, x64 WinForms host and WebView2. Installed workspace in `%LOCALAPPDATA%\Symbiosis Migration Studio\data`. |
| `01 Desktop/Linux` | Debian package and tar archive. GTK and WebKitGTK host. Workspace under `$XDG_DATA_HOME` or `~/.local/share/symbiosis-migration-studio`. |
| `02 Android` | USB companion for Android 8+. A paired desktop runs the backend, connectors and models. |
| `03 Portable/Symbiosis Migration Studio portable` | Extract the complete Windows folder to a writable location and run `Symbiosis Migration Studio.exe`. Data remains beside the launcher. |

Close the desktop window to stop its local service. Schedules need an active service. Keep your portable installation private. Copying it after use can include data, credentials, browser state and history. Back up the data directory separately before upgrading. The optional [Docker Compose](compose.yaml) configuration starts a local service through `docker compose up --build`. It binds the published port to loopback and uses its own named data volume. Treat container logs as confidential. Keep the container network private. Docker includes attachment readers and SQLite. Add any required network drivers and confirm the container time zone before scheduling.

### Android pairing

1. Start Studio on the computer using port 8765. Connect your own trusted Android device by USB, enable USB debugging and authorize the computer.
2. With Android Platform Tools installed, run `adb reverse tcp:8765 tcp:8765` on the computer. See [Android port forwarding](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server).
3. Click the phone icon in Studio. Open the companion and enter the eight-digit code within 90 seconds. The pairing attempt expires after five incorrect entries.
4. A paired phone has access to the workspace, including files, plans and chats, for up to an hour. The companion cannot launch scripts, access either old console or issue a pairing code. Revoke access from the desktop phone dialog and run `adb reverse --remove tcp:8765` after use. Turn off debugging when finished.

The companion needs the desktop service. It uses local HTTP over the USB tunnel. The web manifest and 192/512 icons are included for web clients. Keep the application off the public internet. A shared deployment would require user authentication, isolated workspaces, permission management, durable storage and separate job processing.

## Data and validation

| Location relative to the workspace | Content |
| --- | --- |
| `studio/inbox` | Local input copies. Duplicate uploads receive distinct names. |
| `studio/exports` | Validated CSV, JSON, JSON Lines, SQLite, M3 JSON, AML and ZIP exports. The SQLite table is named `records`. |
| `studio/state.sqlite` | Plans, runs, Studio connection profiles, script versions, conversations and processed attachments. |
| `studio/connectors.json` | Optional ERP configuration with references to server environment variables. |
| `connections.csv`, `mappings.csv`, `scripts.csv`, `versions.csv` | Existing 6.0 profiles and templates. Stored 6.0 credentials require the compatible Windows bridge. |

Limit filesystem access to the owner. Workspace data persists until removed. Use encrypted storage and your own retention policy. The app does not automatically redact business information or encrypt every stored document.

- Inputs include CSV, TSV, TXT, flat JSON arrays and JSON Lines. Browser uploads support up to 64 MiB. Use the inbox for larger CSV or JSON Lines files. JSON arrays are limited to 16 MiB. The limits are 256 columns and 65,536 characters per cell.
- Text identifiers retain leading zeros. Rules include trimming, case conversion, decimal separators, booleans, ISO dates and value lookups such as `{"EA":"PCE","KG":"KGM"}`. Dates accept YYYYMMDD or YYYY-MM-DD. SAP value 00000000 becomes blank. Empty fields and null values become empty text.
- Key columns must be populated and jointly unique. Validation displays up to five sample rows and the first 100 errors. Row counts exclude headers. Duplicate checking uses memory proportional to unique keys. Enable the spreadsheet option to prefix potential CSV formulas with an apostrophe.
- Validation and export both read the source. Invalid rows, schema changes or a changed checksum block publication. Stable ordering matters for database reads. The migration workflow stages files locally. Review and authorize any subsequent import separately.

For target-specific procedures consult the [SAP Migration Cockpit](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/29193bf0ebdd4583930b2176cb993268/2f0dbe4111214bcf9b2d57eca26f0525.html), [Oracle FBDI](https://docs.oracle.com/en/cloud/saas/supply-chain-and-manufacturing/26b/faipr/import-data-using-fbdi.html) and [Infor ION mapping](https://docs.infor.com/inforos/2026.10/en-us/useradminlib_cloud/iondeskceug/lsm1436532182496.html).

## Connectors

Open **Connections → Add a verified connection**. Use an absolute path to an existing SQLite file. For a network database, put the password in an environment variable such as `SYMBIOSIS_DB_ERP` before launch. Enter only its name. Studio saves new profiles after a successful query. Driver availability alone does not establish connectivity. Use read-only database accounts, exact identifier case and `schema.table` names. Create a view for more complex queries.

| Database | Requirements |
| --- | --- |
| SQLite | Existing local file, opened read-only |
| PostgreSQL | psycopg2 and verified TLS with a trusted root certificate |
| Oracle | python-oracledb, TCPS, service name and verified certificate |
| SAP HANA | hdbcli, native pyhdbcli and verified TLS |
| SQL Server | pyodbc, Microsoft ODBC Driver 18 or 17 and a valid TLS certificate |

Select the drivers you need from [requirements-drivers.txt](requirements-drivers.txt). On the original Windows distribution, install additional packages into `.drivers` with the bundled interpreter. For example, run `uv pip install --python runtime/python/python.exe --target .drivers --only-binary :all: hdbcli==2.31.22`.

### ERP API

Copy the relevant profiles from [examples/connectors.json](examples/connectors.json) to the workspace's `studio/connectors.json`. Replace all reserved example hosts and field names. Set the referenced `SYMBIOSIS_ERP_*` variables in the server environment. Open **Migrations → ERP API** and refresh profiles. Loading columns requests a sample from the configured service.

| Source | Configuration |
| --- | --- |
| SAP and ARAS OData | HTTPS, token or Basic credentials. OData v2/v4 continuation links must use the same HTTPS host and port. |
| SAP RFC | SNC, the SAP NetWeaver RFC SDK and compatible PyRFC. [PyRFC has been archived](https://github.com/SAP-archive/PyRFC). Consider OData for new integrations. Use RFC_READ_TABLE or a catalogued read BAPI with `bapi`, `params` and `result_key`. |
| Oracle Fusion | REST collections using `items`, `limit`, `offset` and `hasMore`. Supply a stable sort order and fields for your service version. |
| Infor ION | Set `ionapi_env` to the environment variable holding service-account JSON, or use `token_env`. Configure `rows_key`. |
| REST | Flat array or a named array field. Other paging protocols and nested structures require adaptation. |

Mapping templates and catalog descriptions are starting points. Check every key, length, code, transaction and unit against the target tenant. For M3 select a compatible entity template and the MI JSON format. Items, bills of materials, warehouses, inventory and work centers have staging templates. ARAS AML prepares Part records with the add action. Use a test tenant to verify compatibility before a live import.

## Ollama

Install [attachment readers](requirements-attachments.txt) in the source environment using `python -m pip install -r requirements-attachments.txt`. For the Windows bridge use `uv pip install --python runtime/python/python.exe --target .drivers --only-binary :all: -r requirements-attachments.txt`. Text files require no extra packages.

- Start Ollama or launch it from Studio if the CLI is available. The local endpoint uses port 11434, overridden by `SYMBIOSIS_OLLAMA_PORT`. Docker resolves `host.docker.internal`. Prefer desktop mode when the host service listens only on loopback. Do not expose port 11434 publicly.
- Studio filters remote models and disables cloud features on local services it starts. Set `OLLAMA_NO_CLOUD=1` on an independently managed Ollama process for strict offline use. Local requests have no automatic cloud fallback.
- For [Ollama Cloud](https://docs.ollama.com/api/authentication), set `OLLAMA_API_KEY` before launch. Cloud mode loads the hosted catalog and requires confirmation for every message, recent conversation context and selected attachments. Keep secrets and restricted data out of prompts. Check your provider's limits and costs.
- Attach up to eight files, 12 MiB each and 32 MiB total. Supported inputs include UTF-8/UTF-16 text and source code, text PDFs up to 100 pages, DOCX, XLSX, PPTX, PNG, JPEG and WebP. Images require a vision model and are limited to 16 megapixels. Excel uses stored values. Documents are limited to 160,000 characters each.
- Direct context supports up to 12,000 characters. Local embedding search, for example with `nomic-embed-text:latest`, ranks up to 160 passages and sends at most six. Exact ERP identifiers receive priority. Expand the passages under an answer to verify its evidence. Deleting an attachment removes its passage previews. Previous messages can retain quotes until the chat is deleted.
- Studio processes one model request at a time and may include up to eight previous exchanges. Mapping, validation and script review open editable prompts. Verify suggestions before acting. The assistant never executes code automatically.

## Scripts and automation

The script editor saves versioned copies. Existing 6.0 scripts can be opened and copied without overwriting their source. Enable execution only on a trusted workstation using `python -m symbiosis --allow-scripts` or pass the flag to the desktop launcher. Code has your system permissions and network access. The working directory is temporary. The main process has a 45-second timeout and output previews are capped at 64 KiB. The original Windows consoles have separate execution and write capabilities.

Python uses the current interpreter. C# uses the bundled Roslyn compiler or the .NET 10 SDK. PowerShell, Node.js and Bash require their corresponding runtimes. SQL supports read-only SQLite and up to 100 displayed rows.

A local five-field cron expression such as `0 8 * * 1-5` runs at 08:00 on weekdays. Sunday is 0 or 7. Check older schedules for weekday numbering. Studio checks every ten seconds and skips missed runs. A pause does not interrupt an active job. In bridge mode enabled 6.0 jobs are also scheduled. Use `--no-scheduler` to disable both schedulers. Replace recurring inputs by atomic rename after the writer has finished.

Download a JSON plan for command-line automation. Preview output may contain sensitive data. A successful run returns 0, a blocked or failed plan returns 2 and startup failure returns 1.

```powershell
$preview = python -m symbiosis --plan examples/plan.json | ConvertFrom-Json
if ($LASTEXITCODE -eq 0 -and $preview.digest -and $preview.rejected -eq 0) {
    python -m symbiosis --plan examples/plan.json --export $preview.digest
}
```

**RPA and ETL** groups 2–20 saved plans into an ordered ZIP with numbered outputs and a manifest. A failure blocks the entire archive. Plans keep separate schedules. Independent source systems do not share one database transaction.

For a local bot, set `SYMBIOSIS_RPA_PLANS` to comma-separated approved plan IDs and `SYMBIOSIS_RPA_TOKEN` to at least 32 random ASCII characters. Store the token in a secret manager. Use `Authorization: Bearer <token>` in the server-side client. The UI provides a PowerShell example.

| POST endpoint | JSON body | Response |
| --- | --- | --- |
| `/automation/v1/plans/<id>/preview` | `{}` | Totals, rejected count and digest without data samples |
| `/automation/v1/plans/<id>/run` | `{"digest":"<preview value>"}` | 201 created, 200 unchanged, 409 blocked or 422 failed |

The token cannot open consoles or run arbitrary scripts. Pausing a schedule does not revoke bot access. Remove its ID and restart Studio to revoke access. Publication is serialized within an instance. Retrieve the file locally from `exports`.

## 6.0 compatibility and development

The optional Windows bridge checks the SHA-256 of the known 6.0.0 executable and requires Python 3.11. The repository supplies standalone Studio source. Several original 6.0 modules were distributed only in compiled form and the separate classic consoles still need that verified distribution. Changes to embedded console presentation are applied in memory by Studio.

The [C# workers](worker) target a specific ARAS schema. Building them requires MSBuild, .NET Framework 4.8 targeting pack, SAP NCo x64 in `worker/lib/sapnco/x64` and IOM.dll and Aras.Ark.Common.dll in `worker/lib/aras`. Prepare local project configurations from [Worker.example.config](worker/Worker.example.config) before running `worker/build.bat`. Use HTTPS and set `SYMBIOSIS_ARAS_PASSWORD`. Verify identifiers, material and plant filters, units, lifecycle and permissions in a test system. Earlier writes may persist after a later failure.

```sh
python -m unittest discover -s tests -v
node --check symbiosis/ui/studio.js
python -m tests.smoke
python -m tests.live_ollama
```

The browser test requires Edge, Node and Playwright. Add `--portable` for classic console integration. Tests use isolated synthetic data. Network connector fixtures do not certify a production ERP connection. The optional live test runs a local Ollama service with installed `llama3.2:3b` and `nomic-embed-text:latest` models. Override them with `--model` and `--embedding`.
