# Symbiosis Migration Studio

Lokalni alat za pripremu ERP migracija. Učitaj tabelu ili datoteku, mapiraj polja, proveri redove i napravi izlaz. Plan možeš pokrenuti iz interfejsa, iz skripte ili po rasporedu.

## Prvo pokretanje

- **Windows portable 6.0** — pokreni `Symbiosis Studio.cmd` iz foldera u kojem je originalni `Symbiosis.exe`. Otvara se Studio sa vezama do konzole za skripte i ERP konzole. Originalni EXE i dalje pokreće staru verziju. Nemoj istovremeno pokretati oba programa nad istim podacima.
- **Samostalno iz GitHub repozitorijuma** — Python 3.11 ili noviji i `python -m symbiosis`. Za datoteke i SQLite dovoljna je standardna biblioteka. Originalni editor skripti i ERP konzola zahtevaju lokalni portable paket.
- **Proba bez zakazanih poslova** — `python -m symbiosis --data test-data --no-scheduler`. Zaustavi server sa Ctrl+C. Podrazumevani port je 8765. Argument `--port 0` bira slobodan port, a `--no-browser` ispisuje lokalnu vezu bez otvaranja pregledača.

U meniju **Migracije** izaberi **SAP materijali** i zatim **Proveri sve redove**. Primer ima pet ispravnih zapisa. Primer **Neispravni zapisi** demonstrira zaustavljanje izvoza zbog tri neispravna zapisa. Primeri su sintetički.

## Šta se čuva

| Lokacija | Sadržaj |
| --- | --- |
| `data/studio/inbox` | Lokalne kopije ulaznih datoteka. Ponovna otpremanja istog naziva dobijaju novi naziv. |
| `data/studio/exports` | Zasebni provereni CSV, JSON, JSONL i SQLite izlazi. SQLite tabela se zove `records`. |
| `data/studio/state.sqlite` | Profili Studija bez lozinki, definicije planova, termini i istorija. |
| `data/connections.csv`, `data/mappings.csv` | Postojeći profili i šabloni. Režim 6.0 čita šifrovane lozinke preko postojećeg modula. |

Studio je namenjen jednom korisniku na lokalnom računaru. Server sluša samo na 127.0.0.1. Veza iz terminala daje pristup sesiji, uključujući lokalno izvršavanje koda kroz konzolu 6.0. Nemoj je deliti. Pokreći samo proverene skripte. Ograniči pristup folderu sa podacima. Ulazi, izlazi, šifarnici i istorija su lokalni fajlovi bez automatskog brisanja ili šifrovanja diska. Git ih izostavlja.

## Mapiranje i provera

- Ulazi su CSV, TSV, TXT, niz ravnih JSON objekata i JSON Lines. Učitavanje iz pregledača podržava do 64 MiB. Za veće CSV i JSONL izvore koristi `inbox`. JSON niz je ograničen na 16 MiB. Podržano je do 256 kolona i 65.536 znakova po polju.
- Tekst čuva vodeće nule. Biraj normalizaciju razmaka i veličine slova, decimalnu tačku ili zarez bez separatora hiljada, logičke vrednosti, datume ili šifarnik poput `{"EA":"PCE","KG":"KGM"}`. Za datum se prihvataju YYYYMMDD i YYYY-MM-DD. Vrednost 00000000 daje prazno polje.
- Polja ključa zajedno moraju biti popunjena i jedinstvena. CSV i JSONL se obrađuju redom. Za proveru jedinstvenosti memorija raste sa brojem ključeva. Pregled prikazuje do pet ispravnih zapisa i prvih 100 grešaka. Broj zapisa ne uključuje zaglavlje.
- Izvoz u Studiju je priprema podataka. Ako ima neispravnih redova, promenjenih kolona ili se promeni sadržaj izlaza nakon pregleda, konačna datoteka se ne objavljuje. Čuvaju se tekstualne vrednosti, uključujući decimalnu preciznost. Prazno polje i null postaju prazan tekst. Za pregled CSV-a u programu za tabele postoji opcija dodavanja apostrofa ispred mogućih formula.
- Predlozi za Infor, Oracle i ARAS služe kao početna mapiranja. Uskladi imena polja, redosled, ključeve, šifre i zavisnosti sa konkretnim objektom. Konačni unos potvrđuje ciljni sistem. Studio sam ne pravi Oracle FBDI paket, ION BOD ili SAP transport.

Za proveru ciljne procedure pogledaj [SAP Migration Cockpit](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/29193bf0ebdd4583930b2176cb993268/2f0dbe4111214bcf9b2d57eca26f0525.html), [Oracle FBDI](https://docs.oracle.com/en/cloud/saas/supply-chain-and-manufacturing/26b/faipr/import-data-using-fbdi.html) i [Infor ION mapiranje dokumenata](https://docs.infor.com/inforos/2026.10/en-us/useradminlib_cloud/iondeskceug/lsm1436532182496.html).

## Konekcije

Otvori **Konekcije → Dodaj proverenu konekciju**. Za postojeći SQLite fajl unesi apsolutnu putanju. Za mrežni profil pre pokretanja Studija postavi lozinku kroz lokalno okruženje, na primer pod imenom `SYMBIOSIS_DB_ERP`, i u formu unesi samo naziv promenljive. Profil se čuva tek kada uspe probni upit. Nove profile koristi Studio. Stari editor upravlja profilima 6.0.

| Izvor | Potrebno |
| --- | --- |
| SQLite | Postojeća baza, otvorena samo za čitanje |
| PostgreSQL | psycopg2, TLS verify-full i pouzdani korenski sertifikat |
| Oracle | python-oracledb, TCPS, naziv servisa i provera sertifikata |
| SAP HANA | hdbcli i izvorni pyhdbcli, TLS i provera sertifikata |
| SQL Server | pyodbc i sistemski Microsoft ODBC Driver 18 ili 17, validan sertifikat |

Za samostalni režim instaliraj potrebne pakete iz `requirements-drivers.txt` u virtuelnom okruženju. Za ovaj portable paket dodatni HANA drajver instalira se sa `uv pip install --python runtime/python/python.exe --target .drivers --only-binary :all: hdbcli==2.31.22`. SDK za SAP RFC, NCo i ARAS biblioteke nabavljaju se zasebno. Status drajvera označava lokalni import. Dostupnost baze zahteva zaseban uspešan upit.

U Studiju koristi namenski nalog sa SELECT pravom. Unesi tačno ime tabele ili `šema.tabela`, sa odgovarajućom veličinom slova i ASCII identifikatorima. Za složene upite koristi unapred pripremljen pogled. Provera prati i redosled rezultata. Baza bez stabilnog redosleda može zahtevati ponovnu proveru. Proizvoljni SQL u konzoli 6.0 i posebni ERP klijenti imaju zasebne mogućnosti i podešavanja, uključujući operacije upisa.

## Raspored i automatizacija

Raspored koristi lokalno vreme i pet cron polja. `0 8 * * 1-5` znači radnim danima u 08:00. Nedelja je 0 ili 7. Proveri ranije rasporede zbog ispravke brojeva dana u nedelji. Dok je Studio pokrenut, proverava termine na deset sekundi. U portable režimu pokreće i omogućene poslove verzije 6.0. Opcija `--no-scheduler` isključuje oba raspoređivača.

Za periodičnu obradu zameni datoteku u inbox-u pod istim imenom atomskim preimenovanjem po završetku pisanja. Svaki termin ponovo proverava podatke. Isti plan se ne pokreće paralelno u jednoj instanci. Studio beleži zauzeti termin i preskače nepromenjen izlaz ako prethodna datoteka postoji. Propušteni termini se ne nadoknađuju. Aktivni poslovi mogu nastaviti rad posle zahteva za pauzu. Ovo nije distribuirani raspoređivač sa garancijom isporuke.

Dugme **Preuzmi JSON plan** daje definiciju za komandnu liniju. Primer za PowerShell koristi istu proveru i uslovni izvoz kao interfejs.

```powershell
$preview = python -m symbiosis --plan examples/plan.json | ConvertFrom-Json
if ($LASTEXITCODE -eq 0 -and $preview.digest -and $preview.rejected -eq 0) {
    python -m symbiosis --plan examples/plan.json --export $preview.digest
}
```

Za izvore iz lokalne instalacije koristi `runtime\python\python.exe -m symbiosis --portable` uz iste argumente. Izlazni kod je 0 za uspeh, 2 za blokiran ili neuspešan rezultat plana i 1 za grešku pri pokretanju ili čitanju. Pregled može sadržati poverljive vrednosti.

## Portable 6.0 i C# radnici

Most u `symbiosis/portable.py` proverava SHA-256 lokalnog originalnog izdanja i zahteva Python 3.11. Učitava postojeće module iz tog izdanja u memoriju. Originalni EXE, njegov bajtkod, DLL-ovi i lokalne konfiguracije nisu u repozitorijumu. Drugi build zahteva posebnu proveru kompatibilnosti. Izvorni kod Studija radi nezavisno. Zaštićene putanje konzole kroz Studio zahtevaju novu sesiju pregledača. Za automatizaciju Studija koristi CLI.

C# radnici su specifični za ARAS šemu sa GAG svojstvima. Za kompilaciju su potrebni MSBuild, .NET Framework 4.8 targeting pack, x64 SAP NCo biblioteke u `worker/lib/sapnco/x64` i `IOM.dll` i `Aras.Ark.Common.dll` u `worker/lib/aras`. Za svaki projekat pripremi lokalni App.config prema `worker/Worker.example.config`, zatim pokreni `worker/build.bat`. Sačuvaj postojeće konfiguracije pre ponovne izgradnje.

ARAS URL mora koristiti HTTPS. Lozinka se čita iz `SYMBIOSIS_ARAS_PASSWORD` ako je dostupna procesu radnika, inače iz njegove lokalne konfiguracije. Workplace koristi `Plants`, Storage koristi `Plants` i `Warehouses`, a RawMaterials koristi `ClassName`, `ClassNumber` i `MaterialNumbers`. Liste razdvoji zarezom. Obavezno potvrdi ID-jeve, mapiranje, jedinice mere, životni ciklus i ovlašćenja u test sistemu. Ranije izvršeni upisi ne vraćaju se automatski pri grešci. Radnici vraćaju 1 pri grešci prenosa i 2 pri grešci konfiguracije.

## Provere za razvoj

```powershell
python -m unittest discover -s tests -v
node --check symbiosis/ui/studio.js
```

Opcioni test u Edge-u traži Node.js i Playwright dostupan kroz Node rezoluciju modula. Pokreni `python -m tests.smoke` ili `runtime\python\python.exe -m tests.smoke --portable`. Test koristi privremenu bazu i lokalne primere. Proverava i pristup sesiji, neispravne redove, datoteku izvoza, proveru konekcije, plan i pauziranje. Portable test proverava i pozive adaptera bez naloga, šifrovanje probne lozinke, paralelne upise i pokretanje Python, SQL i C# primera. Ne pristupa produkcionim sistemima.
