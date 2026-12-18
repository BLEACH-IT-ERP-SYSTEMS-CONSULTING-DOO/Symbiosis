# Symbiosis Migration Studio

Priprema ERP migracija, RPA automatizacija, verzionisanje skripti i Ollama u jednom lokalnom radnom prostoru. Učitaj tabelu, ERP izvor ili datoteku, mapiraj polja, proveri redove i napravi izlaz. Planove možeš pokrenuti pojedinačno ili spakovati u uređeni ZIP paket.

Izvor Studija radi samostalno. Izvorna distribucija 6.0.0 sadrži i kompajlirane module za koje u paketu nedostaje kompletan izvorni kod. Njihove specijalizovane konzole, stari tokovi, politike i skladište lozinki dostupni su preko lokalnog mosta. Novi Studio čuva svoje planove, skripte i razgovore odvojeno. Prvo isprobaj čistu instalaciju sa probnim podacima.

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
| `data/studio/state.sqlite` | Profili Studija bez lozinki, definicije planova, termini, istorija, skripte, razgovori i obrađeni prilozi. |
| `data/studio/connectors.json` | Opcioni ERP profili. Lozinke i tokene drži u okruženju procesa. |
| `data/connections.csv`, `data/mappings.csv` | Postojeći profili i šabloni. Režim 6.0 čita šifrovane lozinke preko postojećeg modula. |

Studio je namenjen jednom korisniku na lokalnom računaru. Server sluša samo na 127.0.0.1. Veza iz terminala daje pristup sesiji, uključujući lokalno izvršavanje koda kroz konzolu 6.0. Nemoj je deliti. Pokreći samo proverene skripte. Ograniči pristup folderu sa podacima. Ulazi, izlazi, šifarnici i istorija su lokalni fajlovi bez automatskog brisanja ili šifrovanja diska. Git ih izostavlja.

## Ollama i prilozi

1. U samostalnoj instalaciji za Office, PDF i slike upotrebi `python -m pip install -r requirements-attachments.txt` u virtuelnom okruženju. U portable instalaciji sa ugrađenim Pythonom možeš koristiti `uv pip install --python runtime/python/python.exe --target .drivers --only-binary :all: -r requirements-attachments.txt`. Čitanje tekstualnih priloga radi i bez tih paketa.
2. Pokreni lokalnu Ollamu i izaberi model u **Ollama asistentu**. Ako je CLI u PATH, možeš pokrenuti servis i iz Studija. Studio koristi `127.0.0.1:11434` ili port iz `SYMBIOSIS_OLLAMA_PORT`. Dugme za pokretanje postavlja `OLLAMA_NO_CLOUD=1` za proces koji Studio pokreće. Za strogo lokalni rad postavi istu opciju i za već pokrenuti servis. Studio filtrira udaljene modele i nema automatskog prelaza na cloud.
3. **Dodaj priloge** ili ih prevuci u razgovor. Dozvoljeno je do 8 fajlova, 12 MiB po fajlu i ukupno 32 MiB. Tekst je ograničen na 160.000 znakova po dokumentu. Podržani su UTF-8/UTF-16 tekst i kod, PDF do 100 stranica sa tekstualnim slojem, DOCX, XLSX, PPTX i slike PNG, JPEG ili WebP do 16 megapiksela. Za slike je potreban model sa vidom. Excel čita sačuvane vrednosti. Formule se ne izvršavaju.
4. Za kratke priloge koristi direktan kontekst do 12.000 znakova. Za duže dokumente izaberi lokalni embedding model kao `nomic-embed-text:latest`. Pretraga rangira do 160 odlomaka, daje prednost tačnim šiframa od najmanje četiri znaka koje sadrže cifru i šalje do šest rezultata. Otvori **Odlomci poslati modelu** da proveriš osnov odgovora. Vektori se privremeno čuvaju u memoriji. Brisanjem priloga uklanjaju se i prikazi njegovih odlomaka. Raniji odgovori mogu sadržati citate sve dok ne obrišeš razgovor.
5. **Predlog mapiranja**, **Analiziraj proveru** i **Pregled uz Ollamu** otvaraju nacrt lokalnog pitanja. Pregledaj ga i ukloni tajne. Model ne pokreće skripte, ne menja plan i ne upisuje u ERP.

Za [Ollama Cloud](https://docs.ollama.com/api/authentication) postavi `OLLAMA_API_KEY` na serveru pre pokretanja. Cloud kartica čita katalog sa `ollama.com`. Svaka poruka zahteva potvrdu za pitanje, istoriju tog razgovora i označene priloge. Studio može uključiti do osam ranijih parova poruka. Lokalni i cloud razgovori su odvojeni. Prilozi i istorija ostaju u lokalnoj bazi i posle gašenja. U svakom trenutku obrađuje se jedan AI zahtev. Poštuj pravila organizacije za iznošenje podataka i proveri cenu modela.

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

### ERP API i formati

Kopiraj samo potrebne profile iz `examples/connectors.json` u `data/studio/connectors.json`. Primeri sadrže rezervisane adrese `.invalid`. Izmeni URL, izbor polja i nazive promenljivih `SYMBIOSIS_ERP_*`. U **Migracije → ERP API** osveži profile i učitaj kolone. Tek tada Studio čita uzorak. Proveri sva polja, uključujući redosled i obavezna ovlašćenja, u testnom tenant-u.

| Izvor | Podešavanje |
| --- | --- |
| SAP i ARAS OData | HTTPS, token ili Basic, OData v2/v4. Nastavak mora imati isti HTTPS host i port. |
| SAP RFC | Potrebni su SAP NetWeaver RFC SDK, odgovarajući PyRFC i SNC. [PyRFC je arhiviran](https://github.com/SAP-archive/PyRFC). Za novu integraciju prvo proveri OData. Podržani su RFC_READ_TABLE i odabrani BAPI pozivi čitanja sa `bapi`, `params` i `result_key`. Počni sa malim izborom polja i proveri stabilnost redosleda. |
| Oracle Fusion | REST kolekcija `items` sa `limit`, `offset` i `hasMore`. Navedi stabilan redosled u URL-u i atribute svoje verzije servisa. |
| Infor ION | `ionapi_env` označava promenljivu koja sadrži kompletan JSON servisnog naloga, ili koristi `token_env`. Podesi `rows_key` prema odgovoru servisa. |
| REST | Ravni JSON niz ili niz u zadatom ključu. Za nestandardne oblike odgovora i paginaciju potreban je poseban adapter. |

ERP katalog i početna mapiranja predstavljaju predloge. Za **Infor M3** izaberi šablon odgovarajućeg entiteta, npr. `SAP → Infor · items`, pa format MI JSON. Dostupni su artikli, sastavnice, skladišta, stanje zaliha i radni centri. **ARAS Part AML** priprema XML sa akcijom `add`. Pre uvoza proveri dužine, programske transakcije, ključeve, jedinice i kodove svoje instalacije. Studio nema direktan proizvodni upis preko ovih adaptera.

## Skripte

U **Skripte** sačuvaj novu verziju, učitaj stariju ili napravi kopiju. Postojeće podržane skripte iz `scripts.csv` i `versions.csv` otvaraju se za kopiranje. Za izvršavanje iz novog editora na računaru od poverenja koristi `python -m symbiosis --allow-scripts` ili `"Symbiosis Studio.cmd" --allow-scripts`. Originalna konzola 6.0 ima zasebnu kontrolu izvršavanja.

Python koristi trenutni interpreter. C# koristi ugrađeni Roslyn u portable izdanju ili .NET 10 SDK. Za ostale jezike instaliraj odgovarajući PowerShell, Node.js ili Bash. Skripte se izvršavaju kao lokalni korisnik sa pristupom njegovim fajlovima i mreži. Radna fascikla je privremena. Ograničenje glavnog procesa je 45 sekundi, prikaz izlaza do 64 KiB. SQL editor koristi memorijsku ili izabranu SQLite bazu za čitanje, najviše 100 redova. Za druge baze koristi Konekcije ili postojeću konzolu 6.0.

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

### Paketi i RPA

U **RPA i ETL** poređaj od 2 do 20 sačuvanih planova, proveri paket i izvezi ili sačuvaj raspored. ZIP sadrži numerisane izlaze i `manifest.json` sa redosledom, brojem zapisa i kontrolnim zbirom svakog plana i njegovih transformisanih vrednosti. Greška ili promena posle provere blokira ceo ZIP. Rasporedi pojedinačnih planova ostaju nezavisni. Paket ne pruža zajedničku transakciju na izvornim serverima.

Za lokalni robot koristi PowerShell primer iz istog ekrana. Pre pokretanja Studija postavi `SYMBIOSIS_RPA_PLANS` na listu dozvoljenih ID vrednosti odvojenih zarezom i `SYMBIOSIS_RPA_TOKEN` na nasumičnu tajnu od najmanje 32 ASCII znaka. Za generisanje koristi `python -c "import secrets; print(secrets.token_urlsafe(32))"` i čuvaj rezultat u menadžeru tajni. Robot dobija isti token. Ne unosi ga u skriptu ili razgovor.

| HTTP POST | JSON telo | Rezultat |
| --- | --- | --- |
| `/automation/v1/plans/<id>/preview` | `{}` | `total`, `valid`, `rejected` i `digest` bez uzorka podataka |
| `/automation/v1/plans/<id>/run` | `{"digest":"<vrednost iz preview>"}` | 201 za fajl, 200 za preskočen duplikat, 409 za blokiran izvoz, 422 za neuspeh |

Koristi `Authorization: Bearer <token>` iz serverskog klijenta. Bot nema pristup razgovorima, komandnoj liniji, proizvoljnim izvorima ili konzoli 6.0. Pauza rasporeda ne opoziva dozvolu robota. Opozovi ID uklanjanjem iz liste i restartom. Za isti plan u jednoj instanci publikovanje se serijalizuje. Izlaz preuzmi lokalno iz `exports`.

## Lokalni Docker i Android

`docker compose up --build` koristi sopstveni direktorijum podataka u imenovanom volumenu, port `127.0.0.1:8765` i izostavlja lokalne fajlove iz konteksta izgradnje. Veza sa novim ključem sesije ispisuje se u privatnom logu. Režim `--container` je namenjen isključivo kontejneru na izolovanoj mreži. Interfejs unutar kontejnera sluša na svim adresama. Ne izlaži port internetu i ne deli logove. Slika uključuje SQLite i čitače priloga. Po potrebi dodaj mrežne drajvere i njihove sistemske biblioteke. Proveri vremensku zonu kontejnera pre zakazivanja.

Studio u kontejneru pokušava da nađe Ollamu preko `host.docker.internal`. Ako Ollama sluša samo na loopback adresi računara, koristi desktop Studio ili zasebno obezbeđenu privatnu mrežu. Nemoj javno otvarati port 11434.

Za probu na sopstvenom Android uređaju uz USB i odobren Android Debug Bridge upotrebi `adb reverse tcp:8765 tcp:8765` i otvori lokalnu adresu Studija sa ključem iz terminala na telefonu. Nakon rada koristi `adb reverse --remove tcp:8765`. [Android dokumentacija](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server) opisuje prosleđivanje portova. Koristi probne podatke i isključi izvršavanje skripti. Veb manifest i ikone su uključeni. Za samostalan Android paket preko [Bubblewrap](https://developer.chrome.com/docs/android/trusted-web-activity/quick-start) potrebni su verifikovan domen, HTTPS i potpisivanje. Ne postoji offline kopija ERP podataka u browser kešu.

Za deljeni servis potrebno je unapred projektovati autentikaciju, uloge, izolaciju organizacija, trajnu bazu i skladište priloga, red poslova, centralni raspoređivač i privatnu vezu sa ERP mrežom. Trenutna verzija koristi jednu privatnu sesiju i lokalnu bazu.

## Portable 6.0 i C# radnici

Most u `symbiosis/portable.py` proverava SHA-256 lokalnog originalnog izdanja i zahteva Python 3.11. Učitava postojeće module iz tog izdanja u memoriju. Originalni EXE, njegov bajtkod, DLL-ovi i lokalne konfiguracije nisu u repozitorijumu. Drugi build zahteva posebnu proveru kompatibilnosti. Izvorni kod Studija radi nezavisno. Zaštićene putanje konzole kroz Studio zahtevaju novu sesiju pregledača. Za automatizaciju Studija koristi CLI.

C# radnici su specifični za ARAS šemu sa GAG svojstvima. Za kompilaciju su potrebni MSBuild, .NET Framework 4.8 targeting pack, x64 SAP NCo biblioteke u `worker/lib/sapnco/x64` i `IOM.dll` i `Aras.Ark.Common.dll` u `worker/lib/aras`. Za svaki projekat pripremi lokalni App.config prema `worker/Worker.example.config`, zatim pokreni `worker/build.bat`. Sačuvaj postojeće konfiguracije pre ponovne izgradnje.

ARAS URL mora koristiti HTTPS. Lozinka se čita iz `SYMBIOSIS_ARAS_PASSWORD` ako je dostupna procesu radnika, inače iz njegove lokalne konfiguracije. Workplace koristi `Plants`, Storage koristi `Plants` i `Warehouses`, a RawMaterials koristi `ClassName`, `ClassNumber` i `MaterialNumbers`. Liste razdvoji zarezom. Obavezno potvrdi ID-jeve, mapiranje, jedinice mere, životni ciklus i ovlašćenja u test sistemu. Ranije izvršeni upisi ne vraćaju se automatski pri grešci. Radnici vraćaju 1 pri grešci prenosa i 2 pri grešci konfiguracije.

## Provere za razvoj

```powershell
python -m unittest discover -s tests -v
node --check symbiosis/ui/studio.js
```

Za testove čitača priloga prethodno instaliraj `requirements-attachments.txt`. Opcioni `python -m tests.live_ollama` pokreće zaseban lokalni servis na slobodnom portu i proverava odgovor na sintetički CSV koristeći već instalirane `llama3.2:3b` i `nomic-embed-text:latest`. Modeli se mogu zadati argumentima `--model` i `--embedding`. Testovi mrežnih ERP protokola koriste kontrolisane odgovore. Potvrda stvarne veze zahteva test sistem.

Opcioni test u Edge-u traži Node.js i Playwright dostupan kroz Node rezoluciju modula. Pokreni `python -m tests.smoke` ili `runtime\python\python.exe -m tests.smoke --portable`. Test koristi privremenu bazu i lokalne primere. Proverava i pristup sesiji, neispravne redove, datoteku izvoza, proveru konekcije, plan i pauziranje. Portable test proverava i pozive adaptera bez naloga, šifrovanje probne lozinke, paralelne upise i pokretanje Python, SQL i C# primera. Ne pristupa produkcionim sistemima.
