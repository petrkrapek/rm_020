# Release Manager (RM) — NIS Chameleon

Interní webová aplikace pro evidenci testování nových verzí **NIS Chameleon** před nasazením. Spravuje skupiny a testovací scénáře, matici hlavních testerů a zástupů, hlavní i přírůstkové verze, dvojí slepou kontrolu, přehled aktuální verze a dynamický export souhrnného PDF reportu.

## Rychlé spuštění v Dockeru

```bash
docker compose up -d --build
```

Aplikace poběží na `http://localhost:8080` (port lze změnit proměnnou `RM_PORT`).

### Výchozí administrátorský účet
Při prvním spuštění s prázdnou databází se založí lokální účet administrátora:
- **Uživatelské jméno:** `admin` (`RM_ADMIN_USERNAME`)
- **Heslo:** `ChameleonAdmin2026!` (`RM_ADMIN_PASSWORD`, min. 12 znaků)

Doporučujeme před nasazením do produkce nastavit vlastní silné heslo přes proměnnou prostředí `RM_ADMIN_PASSWORD` nebo je hned po prvním přihlášení změnit.

### Ukázková data (volitelně)
Pro rychlé vyzkoušení všech workflow (skupiny, verze 678 + přírůstková 679, blokry, dvojí slepá kontrola, rozpory, po termínu):

```bash
RM_SEED_DEMO=true docker compose up -d --build
```

Ukázkové účty (všechna hesla mají nejméně 12 znaků):
| Uživatelské jméno | Heslo | Role |
|---|---|---|
| `admin` | `ChameleonAdmin2026!` | Administrátor + Tester (změna výsledků) |
| `novakova` | `TesterNovakova2026!` | Tester (hlavní tester, změna výsledků) |
| `dvorak` | `TesterDvorak2026!` | Tester (zástup) |
| `svobodova` | `TesterSvobodova2026!` | Tester (hlavní tester) |
| `prochazka` | `TesterProchazka2026!` | Tester (zástup / delegát) |
| `dohled` | `DohledChameleon2026!` | Dohled (náhled + export PDF) |

## Proměnné prostředí

| Proměnná | Výchozí hodnota | Popis |
|---|---|---|
| `RM_PORT` | `8080` | Externí port v `docker-compose.yml` |
| `RM_DATA_DIR` | `/data` (lokálně `./data`) | Adresář pro SQLite databázi a přílohy |
| `RM_DB_PATH` | `<RM_DATA_DIR>/rm.db` | Volitelná explicitní cesta k SQLite DB |
| `RM_UPLOAD_DIR` | `<RM_DATA_DIR>/uploads` | Volitelný adresář pro snímky obrazovky |
| `RM_ADMIN_USERNAME` | `admin` | Přihlašovací jméno výchozího administrátora |
| `RM_ADMIN_PASSWORD` | `ChameleonAdmin2026!` | Heslo výchozího administrátora (min. 12 znaků) |
| `RM_ADMIN_NAME` | `Administrátor RM` | Celé jméno výchozího administrátora |
| `RM_SESSION_HOURS` | `12` | Platnost přihlašovací session (hodiny) |
| `RM_COOKIE_SECURE` | `false` | Nastavit `true` za HTTPS reverse proxy |
| `RM_SEED_DEMO` | `false` | Při `true` naplní prázdnou DB ukázkovými daty |
| `TZ` | `Europe/Prague` | Časové pásmo pro zobrazení datumů a PDF |

## Role a oprávnění

- **Administrátor** — správa uživatelů a obnovy hesel, skupin, scénářů a matice hlavních testerů / zástupů, zakládání hlavních a přírůstkových verzí, aktivace dvojí slepé kontroly a ad hoc delegací, změna závažnosti chyb (blokr), udělení práva změny potvrzeného výsledku, označení verze za nasazenou / zamítnutou / staženou, export PDF.
- **Tester** — testování scénářů svých skupin (potvrzení jedním kliknutím, povinný odkaz na HD u chyby, označení blokru, volitelná poznámka a snímky obrazovky), přidávání scénářů do své skupiny (bez možnosti mazání), rozhodování rozporů dvojí kontroly podle pravidel.
- **Dohled** — náhled na přehled aktuální verze a export PDF reportu.

## Data a PDF reporty

- Veškerá perzistentní data (SQLite databáze `rm.db` a složka příloh `uploads/`) jsou uložena ve svazku `./data` namapovaném na `/data`. Pro zálohování stačí zálohovat tento adresář (zálohování samotné je mimo rozsah aplikace).
- Vyexportované **PDF reporty** se generují dynamicky v paměti pomocí PangoCairo s písmem DejaVu Sans (plná podpora české diakritiky) a v aplikaci se nikde neukládají.
- Data starších verzí se z databáze nemažou; při smazání scénáře/skupiny dojde k archivaci.

## Vzhled a texty

- [Designový systém](docs/design-system.md): tokeny, komponenty, stavy a pravidla použití
- [Texty v aplikaci](docs/ux-copy.md): pravidla psaní a slovník pojmů

Písmo je přibalené v `static/fonts`, aplikace nenačítá nic z internetu.

## Lokální vývoj a testy

```bash
# Spuštění serveru s ukázkovými daty
RM_DATA_DIR=./data RM_SEED_DEMO=true uvicorn app.main:app --reload --port 8000

# Spuštění automatizovaných testů (pouze Python stdlib)
python3 -m unittest discover -s tests -v
```
