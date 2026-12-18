# Symbiosis mapa za razvoj i otklanjanje grešaka

[English](DEVELOPMENT.md) · [Pokretanje Studija](../README.md) · [Uputstvo za agente](../AGENTS.md) · [Priprema paketa](../packaging/README.md)

**Prvi put otvaraš projekat?** Pokreni [probnu migraciju](#first-run) i isprati [tok poziva](#trace). **Istražuješ kvar?** Kreni od [simptoma](#symptoms) ili [postupka za debagovanje](#debug). Za nastavak rada u timu koristi [šablon prijave](#handoff).

<a id="first-run"></a>
## 1. Pokreni probnu migraciju

Otvori terminal u korenu repozitorijuma. Koristi Python 3.11+ i nov folder za probne podatke. U originalnoj Windows distribuciji po potrebi zameni `python` sa `.\runtime\python\python.exe`. Primer koristi [lokalni plan](../examples/plan.json) i [pet probnih redova](../examples/materials.csv). Veza sa ERP sistemom nije potrebna.

```sh
git status --short --branch
python -m symbiosis --data .dev-sample --plan examples/plan.json
python -m symbiosis --data .dev-sample --port 0 --no-scheduler
```

Očekivani rezultat provere je `valid=5`, `rejected=0`. Prva šifra ostaje `000000000000001204`, a jedinica mere postaje `PCE`. Poslednja komanda otvara Studio na slobodnom portu. Izaberi **Migracije → SAP materijali → Proveri sve redove**. Zatim pokreni novu migraciju i izaberi **Neispravni zapisi** iz [checks.csv](../examples/checks.csv). Jedan odbijeni red treba da blokira ceo izvoz. Zaustavi servis sa Ctrl+C. Za uparivanje telefona koristi port 8765 umesto 0.

## 2. Redosled čitanja fajlova

Koraci 01–04 pokrivaju tipičnu migraciju. U koraku 05 izaberi modul koji menjaš, a u 06 odgovarajući test. Koraci 07–08 vode do starih konzola, zasebnih C# programa i pakovanja. Brojevi označavaju preporučeni redosled čitanja. Isti folder se pojavljuje više puta radi grupisanja srodnih zadataka.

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

- **Pokretanje** — [main](../symbiosis/__main__.py) čita argumente i kreira [Workspace](../symbiosis/workspace.py). Kada proslediš plan iz terminala, program završava rad pre pokretanja HTTP servisa. Za rad iz pregledača poziva [create_server](../symbiosis/httpd.py).
- **Interfejs** — [index.html](../symbiosis/ui/index.html) određuje redosled učitavanja skripti. [studio.js](../symbiosis/ui/studio.js) upravlja navigacijom i nacrtom migracije. [studio.css](../symbiosis/ui/studio.css) određuje raspored elemenata. Menjaj izvorne fajlove u repozitorijumu. Kopije u `Releases/` nastaju pri pakovanju.
- **Podaci** — u folderu zadatom kroz `--data` proveri `studio/inbox/`, `studio/state.sqlite` i `studio/exports/`. Tabele `jobs` i `runs` čuvaju rasporede i rezultate. Za debagovanje koristi izdvojeni radni prostor.
- **Platforme** — [Windows](../packaging/windows/Studio.cs) pokreće zaseban Python proces. [Linux](../packaging/linux/desktop.py) pokreće servis u istom procesu. [Android](../packaging/android/app/src/main/AndroidManifest.xml) koristi servis na računaru. Za kontejnere proveri [Compose](../compose.yaml), [Dockerfile](../Dockerfile) i [.dockerignore](../.dockerignore).
- **SAP → ARAS** — od [WorkerHost.cs · Main](../worker/WorkerHost.cs) prati poziv do `Transfer` u [RawMaterials](../worker/RawMaterials/Program.cs), [Storage](../worker/Storage/Program.cs) ili [Workplace](../worker/Workplace/Program.cs). Ovi programi mogu da upisuju podatke u ciljni sistem. Posebno proveri [primer konfiguracije](../worker/Worker.example.config) i [skriptu za kompilaciju](../worker/build.bat).

<a id="trace"></a>
## 3. Prati proveru i izvoz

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

Za jedan plan postavi prekidne tačke u `act`, `httpd.action`, `Workspace.preview` i `conversion.process`. Pri izvozu prati isti plan do `Workspace.run`. Uporedi redosled kolona, broj odbijenih redova i kontrolni zbir na svakom koraku. Izvoz ponovo čita izvor. Ako se kontrolni zbir promenio, ponovi proveru. Zakazani posao može dobiti status `skipped` kada prethodni izlaz još postoji i sadržaj je isti.

**Primer izmene** — za novu transformaciju prvo napiši test u [test_studio.py](../tests/test_studio.py) koji pokazuje šta nedostaje. Proveri `TRANSFORMS`, `rules` i `convert` u [conversion.py](../symbiosis/conversion.py), zatim `Workspace.catalog`, `mappingView` i prevode na oba jezika. Uporedi rezultat za isti ulaz u terminalu, pregledu i izvezenom fajlu.

<a id="symptoms"></a>
## 4. Od simptoma do fajla i testa

| Simptom | Gde da čitaš kod ili zaustaviš izvršavanje | Prva provera | Test |
| --- | --- | --- | --- |
| Prazan ekran ili nedostaje kontrola | [index.html](../symbiosis/ui/index.html) → [studio.js](../symbiosis/ui/studio.js) `navigate`, `render`, `act` → [httpd.py](../symbiosis/httpd.py) `STATIC` | Proveri prvu grešku u konzoli i URL resursa. Dodaj nove resurse u `STATIC`. | [Edge](../tests/browser.cjs) |
| Pogrešan jezik ili tema | [translations.js](../symbiosis/ui/translations.js) → [preferences.js](../symbiosis/ui/preferences.js) `apply`, `localizedMessage` → [preferences.css](../symbiosis/ui/preferences.css) | Promeni jezik i obe teme. Osveži stranicu na istom portu i proveri ručno unet tekst. | [Edge](../tests/browser.cjs) |
| Stara konzola | [portable.py](../symbiosis/portable.py) `load` → [legacy_ui.py](../symbiosis/legacy_ui.py) `page` → [legacy.js](../symbiosis/ui/legacy.js) / [legacy-strings.js](../symbiosis/ui/legacy-strings.js) / [legacy.css](../symbiosis/ui/legacy.css) | Proveri `/classic` i `/erp` iz Studija uz `--portable`. | [Edge + 6.0](../tests/smoke.py) |
| Odbijeni redovi ili ključevi | [workspace.py](../symbiosis/workspace.py) `rows` → [conversion.py](../symbiosis/conversion.py) `rules`, `convert`, `process` | Uporedi zaglavlja, redosled polja, vodeće nule i ponovljene ključeve. | [test_studio](../tests/test_studio.py) |
| Veza sa bazom | [database.py](../symbiosis/database.py) `capabilities` → `probe` → `table_rows` | Proveri redom drajver, prijavu, TLS i dozvole nad tabelom. Počni sa SQLite bazom. | [test_studio](../tests/test_studio.py) |
| ERP čitanje ili straničenje | [examples/connectors.json](../examples/connectors.json) → [erp.py](../symbiosis/erp.py) `profiles`, `rows`, `pages` / `sap` | Uporedi strukturu odgovora i vezu za sledeću stranu sa probnim primerom. Koristi izmišljene podatke za prijavu. | [test_integrations](../tests/test_integrations.py) |
| M3 ili AML izlaz | [tools.js](../symbiosis/ui/tools.js) `targetHint` → [erp_catalog.json](../symbiosis/erp_catalog.json) → [targets.py](../symbiosis/targets.py) `M3`, `Aras` | Proveri obavezna polja, mapiranje i generisani zapis pre uvoza. | [test_integrations](../tests/test_integrations.py) |
| ZIP ili ponovljeni zahtev robota | [bundles.py](../symbiosis/bundles.py) `steps`, `process` / [automation.py](../symbiosis/automation.py) `dispatch` → `Workspace.run` | Proveri svaki plan, manifest, dozvoljene identifikatore i kontrolni zbir. Kod robota 201 znači spremno, 200 preskočeno, 409 blokirano, 422 neuspešno. | [test_integrations](../tests/test_integrations.py) |
| Propušten ili ponovljen posao | `httpd.schedule` → `Workspace.tick` → [cron.py](../symbiosis/cron.py) `due`, `Dispatch.start` → `Workspace._scheduled` | Proveri rad servisa, lokalno vreme, `enabled`, `last_slot` i `--no-scheduler`. Prvo pokreni testove sata. | [test_studio](../tests/test_studio.py) |
| Uređivač ili skripta | [editor.js](../symbiosis/ui/editor.js) → [scripts.py](../symbiosis/scripts.py) `Library.save`, `Library.run` | Razdvoji čuvanje verzije od izvršavanja. Proveri izvršno okruženje i `--allow-scripts` na pouzdanom računaru. | [test_integrations](../tests/test_integrations.py) |
| Ollama, prilog ili tok odgovora | [assistant.js](../symbiosis/ui/assistant.js) → [conversations.py](../symbiosis/conversations.py) → [attachments.py](../symbiosis/attachments.py) `extract` / [ollama.py](../symbiosis/ollama.py) `search`, `stream` | Proveri izabrane priloge, mogućnosti modela, saglasnost za oblak i završni događaj u toku odgovora. | [test_assistant](../tests/test_assistant.py) |
| Uparivanje telefona | [MainActivity.java](../packaging/android/app/src/main/java/studio/symbiosis/mobile/MainActivity.java) → `pairScreen` → `Handler.route` → [pairing.py](../symbiosis/pairing.py) | Koristi port 8765 i USB tunel. Proveri istek, ponovno korišćenje koda i opoziv. | [test_pairing](../tests/test_pairing.py) |

<a id="debug"></a>
## 5. Pronađi prvo odstupanje

1. **Ponovi problem** sa najmanjim mogućim probnim ulazom. Uporedi isti plan u terminalu i pregledaču. Ako oba načina daju grešku, prvo proveri čitanje izvora i konverziju.
2. **U pregledaču** otvori razvojne alate → Console i Network. Ako klik ne pošalje zahtev, proveri događaj i `act`. Ako je zahtev poslat, zabeleži metod, putanju, HTTP status i nazive polja odgovora bez poverljivih vrednosti.
3. **Na serveru** kreni od `Handler.route`. Za 401 proveri aktivnu sesiju. Za 403 proveri poreklo zahteva, ograničenja za mobilni uređaj ili dozvole robota. Za 400 proveri strukturu zahteva. Za 404 proveri putanju, fajl i režim za stare konzole. I uz status 2xx odgovor može sadržati `rejected`, `blocked` ili grešku tokom slanja odgovora.
4. **Zaustavi izvršavanje pre obrade greške** u `Handler.handle_route` ili `Workspace.run`. Lokalno pregledaj izuzetak pre nego što ga `public_error` pretvori u poruku za korisnika. Poverljivi detalji treba da ostanu van javnog odgovora.
5. **Proveri ispravku** prvo testom koji je otkrio kvar, zatim celim skupom testova. Posle izmena pronađi definiciju pomoću `git grep -n "def process" -- symbiosis`. Pojedinačni modul iz tabele pokrećeš po obrascu `python -m unittest tests.test_pairing -v`.

```sh
python -m unittest tests.test_studio.WorkspaceCase.test_materials -v
python -m unittest tests.test_studio.WorkspaceCase.test_schema_drift_and_changed_content -v
python -m unittest discover -s tests -v
git diff --check
```

Za izmene interfejsa pokreni `python -m tests.smoke` uz instalirane Edge, Node.js i Playwright. Dodaj `--portable` za proverenu Windows distribuciju 6.0.0 sa Pythonom 3.11. Proveri EN i RS, obe teme, uzak ekran i ručno unete vrednosti. [Test sa pravim Ollama modelima](../tests/live_ollama.py) pokreće lokalni servis i zahteva instalirane modele. Pokreće se odvojeno od testova sa simuliranim odgovorima.

### Kako da ispitaš blokiran izvoz iz terminala

Ovaj test menja privremeni CSV posle provere. Pronađi poređenje kontrolnih zbirova i pokreni Python debager.

```sh
git grep -n "if expected is not None" -- symbiosis/workspace.py
python -m pdb -m unittest tests.test_studio.WorkspaceCase.test_schema_drift_and_changed_content
```

Umesto `N` upiši broj reda iz rezultata prve komande. Kada se pojavi `(Pdb)`, unosi naredbe jednu po jednu.

```text
b symbiosis/workspace.py:N
c
p result['rejected']
p expected == digest
c
q
```

Očekuj `0` i `False`. Svi redovi su ispravni, ali su podaci promenjeni posle provere. Prvo izvršavanje vraća `blocked`. Isti test zatim menja redosled kolona i očekuje `failed`. U oba slučaja izlazni folder treba da ostane prazan. Unesi `q` po završetku testa.

<a id="handoff"></a>
## 6. Zabeleži kako se problem ponavlja

Kopiraj ovaj šablon u prijavu greške ili zadatak za sledećeg programera ili agenta. Priloži mali probni primer i navedi šta još treba proveriti. Izostavi linkove sesija, kolačiće, kodove za uparivanje, tokene, pristupne podatke, stvarne poslovne zapise i neobrađene snimke mrežnog saobraćaja.

```text
Grana / commit       |
OS / Python / režim  |
Koraci / primer      |
Očekivano / dobijeno |
Ruta / HTTP / status |
Prvo odstupanje      | fajl -> funkcija
Izmena / provera     | test -> rezultat
Neprovereno / dalje  |
```
