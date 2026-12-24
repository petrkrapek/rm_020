from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.database import db_session, init_db
from app.security import hash_password


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_demo_data() -> None:
    """Vloží realistická ukázková data pro NIS Chameleon (spouští se jen při RM_SEED_DEMO=true nebo ručně)."""
    init_db()
    now = datetime.now(timezone.utc)

    with db_session() as conn:
        if conn.execute("SELECT COUNT(*) FROM test_groups").fetchone()[0] > 0:
            return

        # Helper to fetch or create user
        def ensure_user(
            username: str,
            full_name: str,
            password: str,
            is_admin: int = 0,
            is_tester: int = 0,
            is_supervisor: int = 0,
            can_edit: int = 0,
        ) -> int:
            row = conn.execute(
                "SELECT id FROM users WHERE username = ? COLLATE NOCASE", (username,)
            ).fetchone()
            if row:
                return int(row["id"])
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, full_name, password_hash,
                    is_admin, is_tester, is_supervisor,
                    can_edit_confirmed_results, is_active, must_change_password,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?)
                """,
                (username, full_name, hash_password(password), is_admin, is_tester, is_supervisor, can_edit, _iso(now), _iso(now)),
            )
            return int(cur.lastrowid)

        # Administrátora zakládá init_db() z RM_ADMIN_PASSWORD. Ukázková data žádný další
        # administrátorský účet se známým heslem nepřidávají.
        admin_id = int(
            conn.execute("SELECT id FROM users WHERE is_admin = 1 ORDER BY id ASC LIMIT 1").fetchone()["id"]
        )
        novakova_id = ensure_user("novakova", "MUDr. Jana Nováková", "TesterNovakova2026!", 0, 1, 0, 1)
        dvorak_id = ensure_user("dvorak", "Mgr. Tomáš Dvořák", "TesterDvorak2026!", 0, 1, 0, 0)
        svobodova_id = ensure_user("svobodova", "Ing. Eva Svobodová", "TesterSvobodova2026!", 0, 1, 0, 0)
        prochazka_id = ensure_user("prochazka", "Bc. Martin Procházka", "TesterProchazka2026!", 0, 1, 0, 0)
        ensure_user("dohled", "Ing. Karel Horák", "DohledChameleon2026!", 0, 0, 1, 0)

        # Create groups
        def add_group(name: str, desc: str, lead_id: int, deputies: list[int], order: int) -> int:
            cur = conn.execute(
                """
                INSERT INTO test_groups (name, description, lead_tester_id, sort_order, is_archived, created_by, created_at)
                VALUES (?, ?, ?, ?, 0, ?, ?)
                """,
                (name, desc, lead_id, order, admin_id, _iso(now - timedelta(days=30))),
            )
            gid = int(cur.lastrowid)
            for d_id in deputies:
                conn.execute("INSERT INTO group_deputies (group_id, user_id) VALUES (?, ?)", (gid, d_id))
            return gid

        g_prijem = add_group(
            "Příjem a evidence pacientů",
            "Hospitalizace, zakládání epizod, ověření pojištěnce a překlady mezi odděleními.",
            novakova_id,
            [dvorak_id],
            1,
        )
        g_medikace = add_group(
            "Medikace a dekurz",
            "Ordinační list, elektronické podání léků, alergie a denní lékařský dekurz.",
            novakova_id,
            [dvorak_id, prochazka_id],
            2,
        )
        g_lab = add_group(
            "Laboratorní žádanky a výsledky",
            "Objednávání laboratorních vyšetření, příjem výsledků a patologické hodnoty.",
            svobodova_id,
            [prochazka_id],
            3,
        )
        g_vyuct = add_group(
            "Vyúčtování pojišťovnám",
            "Kódování výkonů, DRG dávky, K-dávky a kontrola chybových protokolů.",
            svobodova_id,
            [dvorak_id],
            4,
        )

        # Create scenarios
        def add_scenario(gid: int, title: str, desc: str, steps: str, expected: str, order: int) -> int:
            cur = conn.execute(
                """
                INSERT INTO test_scenarios (
                    group_id, title, description, steps, expected_result,
                    sort_order, is_archived, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (gid, title, desc, steps, expected, order, admin_id, _iso(now - timedelta(days=20))),
            )
            return int(cur.lastrowid)

        s_p1 = add_scenario(
            g_prijem,
            "Založení nové hospitalizace z testovacího registru",
            "Ověří založení hospitalizace na lůžkovém oddělení s načtením údajů testovacího pacienta.",
            "1. Otevřít modul Příjem.\n2. Vyhledat testovacího pacienta (RČ 800101/0009).\n3. Vybrat oddělení Interna A a potvrdit příjem.",
            "Hospitalizace se uloží pod novým číslem epizody a zobrazí se v přehledu oddělení.",
            1,
        )
        s_p2 = add_scenario(
            g_prijem,
            "Překlad pacienta mezi odděleními vč. diety",
            "Kontrola převodu epizody na jiné oddělení se zachováním nutričních omezení.",
            "1. Otevřít aktivní testovací hospitalizaci.\n2. Spustit akci Překlad na oddělení.\n3. Zvolit Chirurgie B a uložit.",
            "Epizoda je převedena, dieta i předchozí záznamy zůstávají beze změny.",
            2,
        )
        s_p3 = add_scenario(
            g_prijem,
            "Tisk propouštěcí zprávy s QR kódem",
            "Ověření generování PDF propouštěcí zprávy se správným kódováním české diakritiky.",
            "1. V modulu Propuštění vybrat testovací epizodu.\n2. Zvolit Náhled propouštěcí zprávy.\n3. Vygenerovat tiskovou sestavu.",
            "Sestava obsahuje korektní diakritiku, rodné číslo testovacího pacienta a čitelný QR kód.",
            3,
        )

        s_m1 = add_scenario(
            g_medikace,
            "Nová ordinace léčiva s kontrolou interakcí",
            "Kritický scénář bezpečnosti medikace s hlídáním závažné interakce a alergie.",
            "1. Otevřít ordinační list testovacího pacienta s alergií na penicilin.\n2. Přidat léčivo ze skupiny penicilinů.\n3. Sledovat upozornění systému.",
            "NIS Chameleon zobrazí červené varování na alergii a vyžaduje vědomé potvrzení lékaře.",
            1,
        )
        s_m2 = add_scenario(
            g_medikace,
            "Zápis lékařského dekurzu a elektronický podpis",
            "Zápis denního dekurzu a podepsání certifikátem v testovacím prostředí.",
            "1. V detailu pacienta otevřít záložku Dekurz.\n2. Vložit textový záznam s diakritikou.\n3. Podepsat a zamknout záznam.",
            "Dekurz je uložen se správným časovým razítkem a jménem lékaře.",
            2,
        )
        s_m3 = add_scenario(
            g_medikace,
            "Hromadné potvrzení ranní medikace sestrou",
            "Ověření hromadného zápisu podaných léků na stanici.",
            "1. Přepnout do pohledu Sestra – Podání.\n2. Označit 3 testovací pacienty.\n3. Potvrdit ranní dávku.",
            "Všechny označené řádky změní stav na Podáno s aktuálním časem.",
            3,
        )

        s_l1 = add_scenario(
            g_lab,
            "Odeslání statimové biochemické žádanky",
            "Vytvoření a elektronické odeslání statimové žádanky do laboratorního systému.",
            "1. Zvolit pacienta a modul Žádanky.\n2. Vybrat panel Biochemie – Statim.\n3. Odeslat a ověřit tisk štítku.",
            "Žádanka získá pořadové číslo a odešle se bez chyby rozhraní.",
            1,
        )
        s_l2 = add_scenario(
            g_lab,
            "Zobrazení kritické patologické hodnoty",
            "Ověření barevného zvýraznění kritického výsledku a záznamu o převzetí.",
            "1. Načíst testovací import výsledků s kritickým draslíkem.\n2. Otevřít přehled výsledků na stanici.\n3. Potvrdit převzetí lékařem.",
            "Kritická hodnota je výrazně zvýrazněna a převzetí se uloží do auditu.",
            2,
        )
        s_l3 = add_scenario(
            g_lab,
            "Napojení na externí mikrobiologii (testovací rozhraní)",
            "Zkontrolovat dostupnost testovacího endpointu externí laboratoře.",
            "1. V modulu Žádanky zvolit Externí mikrobiologie.\n2. Odeslat testovací vzorek.\n3. Ověřit stav fronty.",
            "Žádanka je přijata testovacím konektorem a vrátí potvrzení.",
            3,
        )

        s_v1 = add_scenario(
            g_vyuct,
            "Generování dávky pro ZP 111",
            "Vytvoření měsíční K-dávky a kontrola součtů bodů i částek.",
            "1. Otevřít modul Vyúčtování.\n2. Vygenerovat dávku pro pojišťovnu 111.\n3. Spustit předběžnou kontrolu.",
            "Dávka neobsahuje syntaktickou chybu a souhlasí počet dokladů.",
            1,
        )
        s_v2 = add_scenario(
            g_vyuct,
            "Rekalkulace DRG skupiny po změně diagnózy",
            "Ověření přepočtu DRG báze při úpravě vedlejší diagnózy.",
            "1. Upravit vedlejší diagnózu u testovacího případu.\n2. Spustit přepočet DRG.\n3. Porovnat váhu případu.",
            "DRG skupina i relativní váha se korektně aktualizují.",
            2,
        )

        # Create Main version 678 — created 58 hours ago so pending items clearly highlight "Po termínu"
        v678_created = now - timedelta(hours=58)
        v678_due = v678_created + timedelta(hours=48)
        cur = conn.execute(
            """
            INSERT INTO versions (
                version_number, kind, parent_version_id, note, status,
                created_by, created_at, due_at
            ) VALUES ('678', 'main', NULL, ?, 'open', ?, ?, ?)
            """,
            (
                "Hlavní podzimní vydání NIS Chameleon — aktualizace modulu medikace, QR kódů a DRG grouperu.",
                admin_id,
                _iso(v678_created),
                _iso(v678_due),
            ),
        )
        v678_id = int(cur.lastrowid)

        all_sids = [s_p1, s_p2, s_p3, s_m1, s_m2, s_m3, s_l1, s_l2, s_l3, s_v1, s_v2]
        vs678: dict[int, int] = {}
        for sid in all_sids:
            # Double-check enabled on s_m1 (resolved conflict demo), s_m2 (blind 1/2 demo), s_p2 (open conflict demo)
            dc = 1 if sid in (s_m1, s_m2, s_p2) else 0
            c2 = conn.execute(
                """
                INSERT INTO version_scenarios (version_id, scenario_id, double_check_enabled, added_at)
                VALUES (?, ?, ?, ?)
                """,
                (v678_id, sid, dc, _iso(v678_created)),
            )
            vs678[sid] = int(c2.lastrowid)

        def add_exec(
            vs_id: int,
            slot: int,
            uid: int,
            role: str,
            result: str,
            note: str,
            hd: str | None,
            blocker: int,
            hours_ago: int,
        ) -> int:
            ts = _iso(now - timedelta(hours=hours_ago))
            ce = conn.execute(
                """
                INSERT INTO test_executions (
                    version_scenario_id, slot, executed_by_user_id, executed_role,
                    result, note, hd_link, is_blocker, executed_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (vs_id, slot, uid, role, result, note, hd, blocker, ts, ts),
            )
            return int(ce.lastrowid)

        # Příjem:
        # s_p1: Passed
        add_exec(vs678[s_p1], 1, novakova_id, "lead", "passed", "Založení i přiřazení lůžka proběhlo korektně.", None, 0, 40)
        # s_p2: Double-check OPEN CONFLICT (lead vs deputy)
        add_exec(vs678[s_p2], 1, novakova_id, "lead", "passed", "Na testovacím oddělení Interna A → Chirurgie B dieta zůstala.", None, 0, 34)
        add_exec(vs678[s_p2], 2, dvorak_id, "deputy", "failed", "Po překladu na JIP se ztratila poznámka k bezlepkové dietě.", "https://hd.nemocnice.cz/ticket/4821", 0, 28)
        # s_p3: Failed non-blocker
        add_exec(vs678[s_p3], 1, dvorak_id, "deputy", "failed", "Okraj QR kódu zasahuje 2 mm do patičky při delší epikríze.", "https://hd.nemocnice.cz/ticket/4815", 0, 32)

        # Medikace:
        # s_m1: Double-check CONFLICT -> RESOLVED as Failed BLOCKER (so incremental 679 prefills it!)
        add_exec(vs678[s_m1], 1, novakova_id, "lead", "failed", "Při preskripci generika nebylo zobrazeno varování na alergii.", "https://hd.nemocnice.cz/ticket/4802", 1, 44)
        add_exec(vs678[s_m1], 2, prochazka_id, "deputy", "passed", "U originálního přípravku varování vyskočilo.", None, 0, 41)
        conn.execute(
            """
            UPDATE version_scenarios
            SET resolved_result = 'failed',
                resolved_hd_link = 'https://hd.nemocnice.cz/ticket/4802',
                resolved_is_blocker = 1,
                resolved_note = 'Ověřeno společně — u generik se kontrola alergie skutečně nespouští. Blokuje nasazení!',
                resolved_by_user_id = ?,
                resolved_at = ?
            WHERE id = ?
            """,
            (novakova_id, _iso(now - timedelta(hours=39)), vs678[s_m1]),
        )
        conn.execute(
            """
            INSERT INTO execution_history (
                version_scenario_id, execution_id, change_type, changed_by_user_id, changed_at,
                old_result, new_result, new_hd_link, new_is_blocker, new_note, reason
            ) VALUES (?, NULL, 'conflict_resolution', ?, ?, 'conflict', 'failed', 'https://hd.nemocnice.cz/ticket/4802', 1, ?, ?)
            """,
            (
                vs678[s_m1],
                novakova_id,
                _iso(now - timedelta(hours=39)),
                "Ověřeno společně — u generik se kontrola alergie skutečně nespouští.",
                "Rozhodnutí hlavního testera po kontrole generické preskripce.",
            ),
        )
        # s_m2: Double-check BLIND 1/2 (dvorak ran slot 2; novakova has NOT yet run slot 1 -> MUST stay hidden!)
        add_exec(vs678[s_m2], 2, dvorak_id, "deputy", "passed", "Tajná poznámka 1/2 — nesmí být vidět před dokončením hlavního testera!", None, 0, 20)
        # s_m3: Pending overdue! (no executions)

        # Laboratoř:
        # s_l1: Passed
        add_exec(vs678[s_l1], 1, svobodova_id, "lead", "passed", "Statimová žádanka dorazila do LIS za 3 sekundy.", None, 0, 38)
        # s_l2: Failed BLOCKER
        add_exec(vs678[s_l2], 1, svobodova_id, "lead", "failed", "Potvrzení převzetí kritického K+ vyvolá chybu ORA-01400.", "https://hd.nemocnice.cz/ticket/4819", 1, 30)
        # s_l3: Not testable
        add_exec(vs678[s_l3], 1, prochazka_id, "deputy", "not_testable", "Testovací brána externí mikrobiologie je do pátku v údržbě.", None, 0, 26)

        # Vyúčtování:
        # s_v1: Passed
        add_exec(vs678[s_v1], 1, svobodova_id, "lead", "passed", "Dávka ZP 111 vygenerována bez chybových kódů.", None, 0, 24)
        # s_v2: Pending overdue! (no executions)

        # Incremental version 679 targeting the 2 blockers (s_m1 & s_l2), created 10 hours ago (still in time)
        v679_created = now - timedelta(hours=10)
        v679_due = v679_created + timedelta(hours=48)
        cur_inc = conn.execute(
            """
            INSERT INTO versions (
                version_number, kind, parent_version_id, note, status,
                created_by, created_at, due_at
            ) VALUES ('679', 'incremental', ?, ?, 'open', ?, ?, ?)
            """,
            (
                v678_id,
                "Opravný balíček dodavatele řešící blokry alergie u generik (HD-4802) a převzetí kritického K+ (HD-4819).",
                admin_id,
                _iso(v679_created),
                _iso(v679_due),
            ),
        )
        v679_id = int(cur_inc.lastrowid)
        c_m1_inc = conn.execute(
            "INSERT INTO version_scenarios (version_id, scenario_id, double_check_enabled, added_at) VALUES (?, ?, 0, ?)",
            (v679_id, s_m1, _iso(v679_created)),
        )
        conn.execute(
            "INSERT INTO version_scenarios (version_id, scenario_id, double_check_enabled, added_at) VALUES (?, ?, 0, ?)",
            (v679_id, s_l2, _iso(v679_created)),
        )
        # One of the two blocker retests already passed in 679!
        add_exec(
            int(c_m1_inc.lastrowid),
            1,
            novakova_id,
            "lead",
            "passed",
            "Oprava ověřena — varování na alergii nyní vyskakuje i u všech generických náhrad.",
            "https://hd.nemocnice.cz/ticket/4802",
            0,
            2,
        )


if __name__ == "__main__":
    seed_demo_data()
    print("Ukázková data Release Manager byla úspěšně vložena.")
