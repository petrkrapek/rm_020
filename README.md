# Release Manager (RM) — NIS Chameleon

Interní webová aplikace pro evidenci testování nových verzí **NIS Chameleon** před nasazením. Spravuje skupiny a testovací scénáře, matici hlavních testerů a zástupů, hlavní i přírůstkové verze, dvojí slepou kontrolu, přehled aktuální verze a dynamický export souhrnného PDF reportu.

## Rychlé spuštění v Dockeru

```bash
cp .env.example .env
```

V souboru `.env` nastavte `RM_ADMIN_PASSWORD` na vlastní heslo o nejméně 12 znacích. Bez něj se aplikace s prázdnou databází nespustí.

```bash
docker compose up -d --build
```

Aplikace poběží na `http://localhost:8080`. Přihlaste se jako `admin` heslem z `.env`. Aplikace hned po přihlášení vyžádá vlastní heslo a do jeho změny nic dalšího nepovolí. Potom můžete `RM_ADMIN_PASSWORD` z `.env` smazat, při dalších startech už se nepoužívá.

### Přístup z vnitřní sítě

Compose ve výchozím stavu zveřejňuje port jen na místním rozhraní serveru (`RM_BIND=127.0.0.1`). Pro přístup z vnitřní sítě zvolte jednu z možností:

- před aplikaci postavte interní reverzní proxy s HTTPS, nastavte `RM_COOKIE_SECURE=true` a do `FORWARDED_ALLOW_IPS` zapište adresu proxy, aby aplikace znala skutečné adresy klientů,
- nebo nastavte `RM_BIND` na vnitřní adresu serveru.

Aplikaci nezveřejňujte mimo vnitřní síť.

### Ukázková data (volitelně)

Pro vyzkoušení všech postupů (skupiny, verze 678 a přírůstková 679, blokry, dvojí slepá kontrola, rozpory, testy po termínu):

```bash
RM_SEED_DEMO=true docker compose up -d --build
```

Ukázkové účty mají veřejně známá hesla, proto ukázková data nikdy nezapínejte v instalaci pro skutečné testování.

| Uživatelské jméno | Heslo | Role |
|---|---|---|
| `admin` | hodnota `RM_ADMIN_PASSWORD` | Administrátor + Tester (změna výsledků) |
| `novakova` | `TesterNovakova2026!` | Tester (hlavní tester, změna výsledků) |
| `dvorak` | `TesterDvorak2026!` | Tester (zástup) |
| `svobodova` | `TesterSvobodova2026!` | Tester (hlavní tester) |
| `prochazka` | `TesterProchazka2026!` | Tester (zástup / delegát) |
| `dohled` | `DohledChameleon2026!` | Dohled (náhled + export PDF) |

## Proměnné prostředí

| Proměnná | Výchozí hodnota | Popis |
|---|---|---|
| `RM_ADMIN_PASSWORD` | žádná | Heslo pro první přihlášení administrátora (min. 12 znaků). Povinné jen při startu s prázdnou databází |
| `RM_ADMIN_USERNAME` | `admin` | Přihlašovací jméno prvního administrátora |
| `RM_ADMIN_NAME` | `Administrátor RM` | Celé jméno prvního administrátora |
| `RM_BIND` | `127.0.0.1` | Rozhraní serveru, na kterém Compose zveřejní port |
| `RM_PORT` | `8080` | Port v `docker-compose.yml` |
| `RM_COOKIE_SECURE` | `false` | Nastavte `true` za reverzní proxy s HTTPS |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Adresa reverzní proxy, které aplikace věří hlavičku `X-Forwarded-For` |
| `RM_SESSION_HOURS` | `12` | Platnost přihlášení v hodinách |
| `RM_API_DOCS` | `false` | Při `true` zpřístupní popis API na `/docs` a `/openapi.json` |
| `RM_SEED_DEMO` | `false` | Při `true` naplní prázdnou databázi ukázkovými daty |
| `RM_DATA_DIR` | `/data` (lokálně `./data`) | Adresář pro databázi SQLite a přílohy |
| `RM_DB_PATH` | `<RM_DATA_DIR>/rm.db` | Volitelná cesta k databázi |
| `RM_UPLOAD_DIR` | `<RM_DATA_DIR>/uploads` | Volitelný adresář pro snímky obrazovky |
| `TZ` | `Europe/Prague` | Časové pásmo pro zobrazení dat a PDF |

## Zabezpečení

- **Hesla:** nejméně 12 znaků. Heslo, které nastaví administrátor (nový účet, obnova hesla), je dočasné: uživatel si po přihlášení zvolí vlastní a do té doby server jiné požadavky odmítá.
- **Přihlášení:** po 10 neúspěšných pokusech ze stejné adresy na stejné jméno se další pokusy na pět minut zastaví. Omezení se počítá na dvojici jméno a adresa, cizí pokusy tedy majiteli účtu přihlášení z jeho počítače nezablokují.
- **Záznam přihlášení:** úspěšná i odmítnutá přihlášení se zapisují do výstupu aplikace (`docker compose logs rm`).
- **Hlavičky:** aplikace posílá Content-Security-Policy a další ochranné hlavičky, rozhraní načítá jen vlastní soubory.
- **Popis API** je bez `RM_API_DOCS=true` vypnutý.

## Role a oprávnění

- **Administrátor** — správa uživatelů a obnovy hesel, skupin, scénářů a matice hlavních testerů / zástupů, zakládání hlavních a přírůstkových verzí, aktivace dvojí slepé kontroly a ad hoc delegací, změna závažnosti chyb (blokr), udělení práva změny potvrzeného výsledku, označení verze za nasazenou / zamítnutou / staženou, export PDF.
- **Tester** — testování scénářů svých skupin (potvrzení jedním kliknutím, povinný odkaz na HD u chyby, označení blokru, volitelná poznámka a snímky obrazovky), přidávání scénářů do své skupiny (bez možnosti mazání), rozhodování rozporů dvojí kontroly podle pravidel.
- **Dohled** — náhled na přehled aktuální verze a export PDF reportu.

## Data a PDF reporty

- Databáze SQLite (`rm.db`) a přílohy (`uploads/`) jsou v pojmenovaném svazku Dockeru `rm_data`, připojeném jako `/data`. Zastavujte příkazem `docker compose down` bez přepínače `-v`, ten by svazek s daty smazal. Zálohování je mimo rozsah aplikace; zálohuje se obsah svazku.
- Pokud chcete data ve složce hostitele, nahraďte v `docker-compose.yml` svazek cestou (např. `./data:/data`) a složce předem nastavte vlastníka `10001:10001`. Aplikace v kontejneru neběží jako root a do cizí složky nezapíše.
- Vyexportované **PDF reporty** se generují v paměti pomocí PangoCairo s písmem DejaVu Sans (plná podpora české diakritiky) a aplikace je neukládá.
- Data starších verzí se z databáze nemažou; při smazání scénáře nebo skupiny dojde k archivaci.
- **Změny struktury databáze** se provádějí samy při startu: seznam převodů je v `app/database.py` (`MIGRATIONS`) a databáze si pamatuje, které už má. Novou změnu přidejte na konec seznamu s dalším číslem.

## Pravidla, která hlídá server

- U neúspěšného testu je povinný odkaz na požadavek v helpdesku ve tvaru adresy `https://…` (nebo `http://…`).
- Dvojí slepou kontrolu nejde u scénáře vypnout, jakmile má zapsaný výsledek. Výsledek prvního testera tak zůstane skrytý, dokud test nepotvrdí druhý.
- Zápisy výsledků probíhají po jednom. Když tentýž test odešlou dva testeři současně, uloží se první a druhý dostane zprávu, že test mezitím dokončil někdo jiný.
- Uzavřením hlavní verze (nasazená, zamítnutá, stažená) se ve stejném stavu uzavřou i její otevřené přírůstkové verze.

## Vzhled a texty

- [Designový systém](docs/design-system.md): tokeny, komponenty, stavy a pravidla použití
- [Texty v aplikaci](docs/ux-copy.md): pravidla psaní a slovník pojmů

Písmo je přibalené v `static/fonts`, aplikace nenačítá nic z internetu.

## Lokální vývoj a testy

```bash
# Spuštění serveru s ukázkovými daty
RM_DATA_DIR=./data RM_ADMIN_PASSWORD='heslo-pro-prvni-prihlaseni' RM_SEED_DEMO=true uvicorn app.main:app --reload --port 8000

# Spuštění automatizovaných testů (pouze Python stdlib)
python3 -m unittest discover -s tests -v
```
