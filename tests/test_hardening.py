"""Testy provozních a bezpečnostních pravidel: první spuštění, hesla, přihlášení, hlavičky,
odkaz na helpdesk, přílohy, slepá kontrola, souběžné zápisy, uzavírání verzí a převody databáze."""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Iterator

import uvicorn

from test_rm import ApiClient, _make_png_bytes, _pick_free_port

ADMIN_FIRST_PASSWORD = "FirstStartPassword2026!"
ADMIN_PASSWORD = "OwnAdminPassword2026!"
LEAD_PASSWORD = "LeadTester2026!"
DEPUTY_PASSWORD = "DeputyTester2026!"
HD_URL = "https://hd.nemocnice.cz/ticket/4321"


class HeaderClient(ApiClient):
    """ApiClient, který ke každému požadavku přidá zadané hlavičky (např. adresu klienta za proxy)."""

    def __init__(self, base_url: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(base_url)
        self.opener.addheaders = list((headers or {}).items())


@contextlib.contextmanager
def _open_db(path: Path) -> Iterator[sqlite3.Connection]:
    """Krátké spojení pro kontrolu nebo úpravu dat v testu; po použití potvrdí změny a zavře se."""
    conn = sqlite3.connect(path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _set_env(data_dir: Path, **extra: str) -> None:
    os.environ["RM_DATA_DIR"] = str(data_dir)
    os.environ["RM_DB_PATH"] = str(data_dir / "rm.db")
    os.environ["RM_UPLOAD_DIR"] = str(data_dir / "uploads")
    os.environ["RM_ADMIN_USERNAME"] = "admin"
    os.environ["RM_ADMIN_PASSWORD"] = ADMIN_FIRST_PASSWORD
    os.environ["RM_ADMIN_NAME"] = "Admin Test"
    os.environ["RM_SEED_DEMO"] = "false"
    os.environ.pop("RM_API_DOCS", None)
    os.environ.update(extra)


class FirstStartTests(unittest.TestCase):
    """Chování bez běžícího serveru: založení databáze, převody, ukázková data."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="rm_first_")
        self.data_dir = Path(self.tmp.name)
        _set_env(self.data_dir)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_empty_database_needs_admin_password(self) -> None:
        from app.database import init_db

        for value in ("", "kratke"):
            os.environ["RM_ADMIN_PASSWORD"] = value
            with self.assertRaises(RuntimeError):
                init_db(self.data_dir / "rm.db")
        with _open_db(self.data_dir / "rm.db") as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)

    def test_no_default_password_in_configuration(self) -> None:
        from app.config import get_admin_password

        os.environ.pop("RM_ADMIN_PASSWORD", None)
        self.assertEqual(get_admin_password(), "")

    def test_first_admin_gets_temporary_password(self) -> None:
        from app.database import init_db

        init_db(self.data_dir / "rm.db")
        with _open_db(self.data_dir / "rm.db") as conn:
            rows = conn.execute("SELECT username, is_admin, must_change_password FROM users").fetchall()
        self.assertEqual(rows, [("admin", 1, 1)])

    def test_migrations_upgrade_an_older_database_and_keep_data(self) -> None:
        from app.database import MIGRATIONS, SCHEMA_SQL, get_schema_version, init_db

        db_path = self.data_dir / "rm.db"
        # Databáze ve stavu před zavedením převodů: jen základní schéma, verze 0, jeden účet.
        with _open_db(db_path) as conn:
            conn.executescript(SCHEMA_SQL)
            conn.execute(
                "INSERT INTO users (username, full_name, password_hash, is_admin, created_at, updated_at) "
                "VALUES ('puvodni', 'Původní Správce', 'x', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
            )
            self.assertEqual(get_schema_version(conn), 0)

        os.environ["RM_ADMIN_PASSWORD"] = ""  # existující databáze heslo nepotřebuje
        init_db(db_path)
        init_db(db_path)  # opakovaný start nic nezmění

        latest = max(version for version, _ in MIGRATIONS)
        with _open_db(db_path) as conn:
            self.assertEqual(get_schema_version(conn), latest)
            self.assertEqual(conn.execute("SELECT username FROM users").fetchall(), [("puvodni",)])
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("login_attempts", tables)

    def test_migration_numbers_are_unique_and_increasing(self) -> None:
        from app.database import MIGRATIONS

        numbers = [version for version, _ in MIGRATIONS]
        self.assertEqual(numbers, sorted(set(numbers)))
        self.assertEqual(numbers[0], 1)

    def test_demo_data_add_no_administrator_with_known_password(self) -> None:
        from app.security import verify_password
        from app.seed import seed_demo_data

        os.environ["RM_ADMIN_USERNAME"] = "spravce"
        seed_demo_data()
        with _open_db(self.data_dir / "rm.db") as conn:
            admins = conn.execute("SELECT username, password_hash FROM users WHERE is_admin = 1").fetchall()
            names = {r[0] for r in conn.execute("SELECT username FROM users")}
        self.assertEqual([a[0] for a in admins], ["spravce"])
        self.assertNotIn("admin", names)
        self.assertFalse(verify_password("ChameleonAdmin2026!", admins[0][1]))
        self.assertTrue(verify_password(ADMIN_FIRST_PASSWORD, admins[0][1]))


class HardeningTests(unittest.TestCase):
    server: uvicorn.Server
    thread: threading.Thread

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="rm_hard_")
        cls.data_dir = Path(cls.tmpdir.name)
        cls.db_path = cls.data_dir / "rm.db"
        _set_env(cls.data_dir)

        from app.database import init_db
        from app.main import create_app

        init_db(cls.db_path)
        cls.port = _pick_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cfg = uvicorn.Config(create_app(), host="127.0.0.1", port=cls.port, log_level="error")
        cls.server = uvicorn.Server(cfg)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(cls.base_url + "/api/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.05)
        else:
            raise RuntimeError("Testovací server nenaběhl včas.")

        # Společná data: administrátor s vlastním heslem, hlavní tester, zástup, skupina, scénáře, verze 700.
        admin = ApiClient(cls.base_url)
        code, _, _ = admin.post("/api/auth/login", {"username": "admin", "password": ADMIN_FIRST_PASSWORD})
        assert code == 200
        code, _, _ = admin.post(
            "/api/auth/change-password",
            {"current_password": ADMIN_FIRST_PASSWORD, "new_password": ADMIN_PASSWORD},
        )
        assert code == 200
        cls.admin = admin

        def mk_user(username: str, name: str, password: str, **roles: Any) -> int:
            sc, body, _ = admin.post(
                "/api/users",
                {"username": username, "full_name": name, "password": password, "must_change_password": False, **roles},
            )
            assert sc == 201, body
            return int(body["user"]["id"])

        cls.lead_id = mk_user("lead1", "MUDr. Jana Hlavní", LEAD_PASSWORD, is_tester=True, can_edit_confirmed_results=True)
        cls.deputy_id = mk_user("deputy1", "Mgr. Tomáš Zástup", DEPUTY_PASSWORD, is_tester=True)

        sc, body, _ = admin.post(
            "/api/groups",
            {"name": "Ambulance", "lead_tester_id": cls.lead_id, "deputy_ids": [cls.deputy_id]},
        )
        assert sc == 201, body
        cls.group_id = int(body["group"]["id"])
        cls.scenario_ids = []
        for i in range(30):
            sc, body, _ = admin.post(
                f"/api/groups/{cls.group_id}/scenarios",
                {"title": f"Scénář {i:02d}", "steps": "1. krok", "expected_result": "OK", "sort_order": i},
            )
            assert sc == 201, body
            cls.scenario_ids.append(int(body["scenario"]["id"]))
        sc, body, _ = admin.post("/api/versions", {"version_number": "700", "kind": "main"})
        assert sc == 201, body
        cls.version_id = int(body["version"]["id"])

        cls.lead = cls._login_as("lead1", LEAD_PASSWORD)
        cls.deputy = cls._login_as("deputy1", DEPUTY_PASSWORD)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        cls.tmpdir.cleanup()

    @classmethod
    def _login_as(cls, username: str, password: str) -> ApiClient:
        client = ApiClient(cls.base_url)
        code, data, _ = client.post("/api/auth/login", {"username": username, "password": password})
        assert code == 200, data
        return client

    def _db(self) -> contextlib.AbstractContextManager[sqlite3.Connection]:
        return _open_db(self.db_path)

    def _vs(self, scenario_index: int, version_id: int | None = None) -> int:
        """Id scénáře ve verzi (version_scenarios) pro n-tý scénář společných dat."""
        with self._db() as conn:
            row = conn.execute(
                "SELECT id FROM version_scenarios WHERE version_id = ? AND scenario_id = ?",
                (version_id or self.version_id, self.scenario_ids[scenario_index]),
            ).fetchone()
        return int(row[0])

    def _execution_count(self, vs_id: int) -> int:
        with self._db() as conn:
            return int(
                conn.execute("SELECT COUNT(*) FROM test_executions WHERE version_scenario_id = ?", (vs_id,)).fetchone()[0]
            )

    # ── Hesla ───────────────────────────────────────────────

    def test_password_from_administrator_is_temporary_by_default(self) -> None:
        sc, body, _ = self.admin.post(
            "/api/users",
            {"username": "novy1", "full_name": "Nový Tester", "password": "DocasneHeslo2026!", "is_tester": True},
        )
        self.assertEqual(sc, 201, body)
        self.assertTrue(body["user"]["must_change_password"])

        client = ApiClient(self.base_url)
        code, data, _ = client.post("/api/auth/login", {"username": "novy1", "password": "DocasneHeslo2026!"})
        self.assertEqual(code, 200)
        self.assertTrue(data["user"]["must_change_password"])

        # Do změny hesla server nepovolí nic kromě vlastního účtu.
        for path in ("/api/queue", "/api/dashboard", "/api/groups", "/api/versions"):
            code, data, _ = client.get(path)
            self.assertEqual(code, 403, path)
        code, _, _ = client.post(f"/api/version-scenarios/{self._vs(29)}/execute", {"result": "passed"})
        self.assertEqual(code, 403)
        code, _, _ = client.get("/api/auth/me")
        self.assertEqual(code, 200)

        code, _, _ = client.post(
            "/api/auth/change-password",
            {"current_password": "DocasneHeslo2026!", "new_password": "VlastniHeslo2026!"},
        )
        self.assertEqual(code, 200)
        code, _, _ = client.get("/api/queue")
        self.assertEqual(code, 200)

        # Obnova hesla administrátorem dělá heslo znovu dočasným.
        with self._db() as conn:
            uid = conn.execute("SELECT id FROM users WHERE username = 'novy1'").fetchone()[0]
        code, _, _ = self.admin.post(f"/api/users/{uid}/reset-password", {"new_password": "ObnoveneHeslo2026!"})
        self.assertEqual(code, 200)
        code, _, _ = client.get("/api/queue")
        self.assertEqual(code, 401)  # staré přihlášení skončilo
        code, data, _ = client.post("/api/auth/login", {"username": "novy1", "password": "ObnoveneHeslo2026!"})
        self.assertEqual(code, 200)
        self.assertTrue(data["user"]["must_change_password"])

    # ── Přihlášení ──────────────────────────────────────────

    def test_repeated_wrong_passwords_pause_login_for_that_address_only(self) -> None:
        from app.config import LOGIN_MAX_FAILURES

        attacker = HeaderClient(self.base_url, {"X-Forwarded-For": "10.0.0.66"})
        owner = HeaderClient(self.base_url, {"X-Forwarded-For": "10.0.0.5"})

        for i in range(LOGIN_MAX_FAILURES):
            code, _, _ = attacker.post("/api/auth/login", {"username": "deputy1", "password": f"spatne-heslo-{i}"})
            self.assertEqual(code, 401)
        # Další pokus z téže adresy už server neověřuje, ani se správným heslem.
        code, data, headers = attacker.post("/api/auth/login", {"username": "deputy1", "password": DEPUTY_PASSWORD})
        self.assertEqual(code, 429)
        self.assertEqual(headers.get("Retry-After"), "300")
        self.assertIn("pět minut", data["detail"])

        # Majitel účtu se ze svého počítače přihlásí dál, cizí pokusy ho nezablokovaly.
        code, _, _ = owner.post("/api/auth/login", {"username": "deputy1", "password": DEPUTY_PASSWORD})
        self.assertEqual(code, 200)
        # Jiný účet ze stejné adresy omezený není.
        code, _, _ = attacker.post("/api/auth/login", {"username": "lead1", "password": LEAD_PASSWORD})
        self.assertEqual(code, 200)

        # Po uplynutí okna se pokusy zapomenou.
        with self._db() as conn:
            conn.execute("UPDATE login_attempts SET created_at = '2026-01-01T00:00:00Z'")
        code, _, _ = attacker.post("/api/auth/login", {"username": "deputy1", "password": DEPUTY_PASSWORD})
        self.assertEqual(code, 200)

    def test_successful_login_clears_earlier_failures(self) -> None:
        client = HeaderClient(self.base_url, {"X-Forwarded-For": "10.0.0.7"})
        for i in range(5):
            client.post("/api/auth/login", {"username": "lead1", "password": f"preklep-{i}"})
        code, _, _ = client.post("/api/auth/login", {"username": "lead1", "password": LEAD_PASSWORD})
        self.assertEqual(code, 200)
        with self._db() as conn:
            left = conn.execute(
                "SELECT COUNT(*) FROM login_attempts WHERE username = 'lead1' AND client_ip = '10.0.0.7'"
            ).fetchone()[0]
        self.assertEqual(left, 0)

    def test_unknown_user_gets_the_same_answer_as_wrong_password(self) -> None:
        client = HeaderClient(self.base_url, {"X-Forwarded-For": "10.0.0.8"})
        code_unknown, body_unknown, _ = client.post("/api/auth/login", {"username": "neexistuje", "password": "cokoli-123456"})
        code_wrong, body_wrong, _ = client.post("/api/auth/login", {"username": "lead1", "password": "cokoli-123456"})
        self.assertEqual((code_unknown, body_unknown), (code_wrong, body_wrong))
        self.assertEqual(code_unknown, 401)

    # ── Hlavičky, popis API, velikost požadavku ─────────────

    def test_security_headers_are_sent(self) -> None:
        anon = ApiClient(self.base_url)
        for path in ("/", "/static/js/app.js", "/api/health"):
            code, _, headers = anon.get(path)
            self.assertEqual(code, 200, path)
            csp = headers.get("Content-Security-Policy", "")
            self.assertIn("default-src 'self'", csp, path)
            self.assertIn("script-src 'self'", csp, path)
            self.assertIn("frame-ancestors 'none'", csp, path)
            self.assertNotIn("unsafe-inline", csp, path)
            self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff", path)
            self.assertEqual(headers.get("X-Frame-Options"), "DENY", path)
        code, _, headers = self.admin.get("/api/dashboard")
        self.assertEqual(code, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        # I chybové odpovědi nesou hlavičky.
        code, _, headers = anon.get("/api/dashboard")
        self.assertEqual(code, 401)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

    def test_frontend_has_no_inline_scripts_or_styles(self) -> None:
        """Content-Security-Policy zakazuje vložené skripty a styly; rozhraní je proto nesmí používat."""
        static = Path(__file__).resolve().parent.parent / "static"
        html = (static / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<style", html)
        self.assertNotIn("onclick=", html)
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)")
        for js in static.rglob("*.js"):
            text = js.read_text(encoding="utf-8")
            self.assertNotIn('style="', text, js.name)
            self.assertNotRegex(text, r"\son[a-z]+=\"", js.name)

    def test_api_description_is_off_by_default(self) -> None:
        anon = ApiClient(self.base_url)
        for path in ("/docs", "/redoc", "/openapi.json"):
            code, _, _ = anon.get(path)
            self.assertEqual(code, 404, path)

    def test_api_description_can_be_switched_on(self) -> None:
        from app.main import create_app

        os.environ["RM_API_DOCS"] = "true"
        try:
            app = create_app()
        finally:
            os.environ.pop("RM_API_DOCS", None)
        paths = {getattr(route, "path", "") for route in app.routes}
        self.assertIn("/openapi.json", paths)
        self.assertIn("/docs", paths)

    def test_oversized_request_is_refused_before_processing(self) -> None:
        from app.config import MAX_REQUEST_BYTES

        with self._db() as conn:
            before = conn.execute("SELECT COUNT(*) FROM test_attachments").fetchone()[0]
        code, _, _ = self.lead.post(f"/api/version-scenarios/{self._vs(20)}/execute", {"result": "passed"})
        self.assertEqual(code, 201)
        with self._db() as conn:
            ex_id = conn.execute(
                "SELECT id FROM test_executions WHERE version_scenario_id = ?", (self._vs(20),)
            ).fetchone()[0]
        req = urllib.request.Request(
            self.base_url + f"/api/executions/{ex_id}/attachments",
            data=b"x" * 1024,
            headers={"Content-Type": "application/octet-stream", "Content-Length": str(MAX_REQUEST_BYTES + 1)},
            method="POST",
        )
        try:
            with self.lead.opener.open(req, timeout=10) as resp:
                code = resp.status
        except urllib.error.HTTPError as e:
            code = e.code
            body = json.loads(e.read().decode("utf-8"))
            self.assertIn("10 MB", body["detail"])
        except (ConnectionError, urllib.error.URLError):
            code = 413  # server spojení zavřel dřív, než klient dopsal tělo
        self.assertEqual(code, 413)
        with self._db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM test_attachments").fetchone()[0], before)

    # ── Odkaz na helpdesk ───────────────────────────────────

    def test_failed_test_needs_a_link_to_helpdesk(self) -> None:
        vs_id = self._vs(0)
        for bad in (None, "", "   ", "HD-1234", "abc", "javascript:alert(1)", "ftp://hd/1", "https://", "https://hd .cz/1"):
            code, body, _ = self.lead.post(
                f"/api/version-scenarios/{vs_id}/execute", {"result": "failed", "hd_link": bad, "is_blocker": True}
            )
            self.assertEqual(code, 400, f"{bad!r}: {body}")
        self.assertEqual(self._execution_count(vs_id), 0)

        code, body, _ = self.lead.post(
            f"/api/version-scenarios/{vs_id}/execute", {"result": "failed", "hd_link": f"  {HD_URL}  ", "is_blocker": True}
        )
        self.assertEqual(code, 201, body)
        self.assertEqual(body["item"]["effective_hd_link"], HD_URL)

        # Stejné pravidlo platí pro pozdější opravu výsledku.
        ex_id = body["execution_id"]
        code, _, _ = self.lead.patch(f"/api/executions/{ex_id}", {"result": "failed", "hd_link": "HD-1234"})
        self.assertEqual(code, 400)
        code, _, _ = self.lead.patch(f"/api/executions/{ex_id}", {"result": "failed", "hd_link": "http://hd.local/t/9"})
        self.assertEqual(code, 200)

    # ── Přílohy ─────────────────────────────────────────────

    def test_damaged_image_is_refused_with_a_message(self) -> None:
        vs_id = self._vs(1)
        code, body, _ = self.lead.post(f"/api/version-scenarios/{vs_id}/execute", {"result": "passed"})
        self.assertEqual(code, 201)
        ex_id = body["execution_id"]

        good = _make_png_bytes()
        damaged = bytearray(good)
        damaged[-20] ^= 0xFF  # poškozený kontrolní součet datového bloku
        for name, data in (("poskozeny.png", bytes(damaged)), ("text.png", b"MZ tohle neni obrazek"), ("useknuty.png", good[:30])):
            code, body, _ = self.lead.upload(f"/api/executions/{ex_id}/attachments", name, "image/png", data)
            self.assertEqual(code, 400, f"{name}: {body}")
            self.assertIn("Obrázek", body["detail"])

        code, body, _ = self.lead.upload(f"/api/executions/{ex_id}/attachments", "dobry.png", "image/png", good)
        self.assertEqual(code, 201, body)
        code, _, headers = self.lead.get(body["attachment"]["url"])
        self.assertEqual(code, 200)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

    # ── Dvojí slepá kontrola ────────────────────────────────

    def test_double_check_cannot_be_switched_off_once_a_result_exists(self) -> None:
        vs_id = self._vs(2)
        untouched = self._vs(3)
        for target in (vs_id, untouched):
            code, _, _ = self.admin.put(f"/api/version-scenarios/{target}/settings", {"double_check_enabled": True})
            self.assertEqual(code, 200)

        # Bez výsledku jde dvojí kontrolu vypnout a znovu zapnout.
        code, _, _ = self.admin.put(f"/api/version-scenarios/{untouched}/settings", {"double_check_enabled": False})
        self.assertEqual(code, 200)
        code, _, _ = self.admin.put(f"/api/version-scenarios/{untouched}/settings", {"double_check_enabled": True})
        self.assertEqual(code, 200)

        code, _, _ = self.lead.post(
            f"/api/version-scenarios/{vs_id}/execute",
            {"result": "failed", "hd_link": HD_URL, "is_blocker": True, "note": "TAJNA-POZNAMKA"},
        )
        self.assertEqual(code, 201)

        # Po prvním výsledku vypnutí nejde: jinak by administrátor viděl skrytý výsledek.
        code, body, _ = self.admin.put(f"/api/version-scenarios/{vs_id}/settings", {"double_check_enabled": False})
        self.assertEqual(code, 400)
        self.assertIn("nejde vypnout", body["detail"])
        code, body, _ = self.admin.put(
            f"/api/versions/{self.version_id}/groups/{self.group_id}/settings", {"double_check_enabled": False}
        )
        self.assertEqual(code, 400)

        code, body, _ = self.admin.get(f"/api/version-scenarios/{vs_id}")
        self.assertEqual(code, 200)
        self.assertTrue(body["item"]["double_check_enabled"])
        self.assertTrue(body["item"]["is_blind_hidden"])
        self.assertEqual(body["item"]["executions"], [])
        self.assertNotIn("TAJNA-POZNAMKA", json.dumps(body))
        code, dash, _ = self.admin.get("/api/dashboard")
        self.assertNotIn("TAJNA-POZNAMKA", json.dumps(dash))

        # Delegování při zapnuté kontrole funguje dál.
        code, _, _ = self.admin.put(f"/api/version-scenarios/{vs_id}/settings", {"double_check_enabled": True})
        self.assertEqual(code, 200)

        # Ani po druhém výsledku nejde kontrolu vypnout: zahodilo by to druhé potvrzení.
        code, _, _ = self.deputy.post(f"/api/version-scenarios/{vs_id}/execute", {"result": "passed"})
        self.assertEqual(code, 201)
        code, _, _ = self.admin.put(f"/api/version-scenarios/{vs_id}/settings", {"double_check_enabled": False})
        self.assertEqual(code, 400)

    # ── Souběžné zápisy ─────────────────────────────────────

    @staticmethod
    def _submit_together(
        barrier: threading.Barrier, codes: list[int], slot: int, client: ApiClient, vs_id: int, result: str
    ) -> None:
        barrier.wait()
        codes[slot], _, _ = client.post(f"/api/version-scenarios/{vs_id}/execute", {"result": result})

    def test_two_testers_at_once_store_a_single_result(self) -> None:
        """Hlavní tester a zástup odešlou tentýž test ve stejný okamžik. Uloží se jeden výsledek."""
        outcomes: list[tuple[int, int]] = []
        targets = [self._vs(i) for i in range(5, 20)]
        for vs_id in targets:
            barrier = threading.Barrier(2)
            codes = [0, 0]

            threads = [
                threading.Thread(target=self._submit_together, args=(barrier, codes, 0, self.lead, vs_id, "passed")),
                threading.Thread(
                    target=self._submit_together, args=(barrier, codes, 1, self.deputy, vs_id, "not_testable")
                ),
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            outcomes.append((codes[0], codes[1]))

        for vs_id, pair in zip(targets, outcomes, strict=True):
            self.assertEqual(sorted(pair), [201, 409], f"scénář {vs_id}: {pair}")
            self.assertEqual(self._execution_count(vs_id), 1, f"scénář {vs_id}")

    def test_second_tester_gets_a_clear_message(self) -> None:
        vs_id = self._vs(21)
        code, _, _ = self.deputy.post(f"/api/version-scenarios/{vs_id}/execute", {"result": "passed"})
        self.assertEqual(code, 201)
        code, body, _ = self.lead.post(f"/api/version-scenarios/{vs_id}/execute", {"result": "passed"})
        self.assertEqual(code, 409)
        self.assertIn("mezitím dokončil někdo jiný", body["detail"])

    # ── Uzavírání verzí ─────────────────────────────────────

    def test_closing_a_main_version_closes_its_open_incremental_versions(self) -> None:
        for main_number, child_number, status in (("710", "711", "rejected"), ("720", "721", "withdrawn")):
            sc, body, _ = self.admin.post("/api/versions", {"version_number": main_number, "kind": "main"})
            self.assertEqual(sc, 201, body)
            main_id = int(body["version"]["id"])
            sc, body, _ = self.admin.post(
                "/api/versions",
                {
                    "version_number": child_number,
                    "kind": "incremental",
                    "parent_version_id": main_id,
                    "scenario_ids": [self.scenario_ids[25]],
                },
            )
            self.assertEqual(sc, 201, body)
            child_id = int(body["version"]["id"])

            sc, body, _ = self.admin.post(f"/api/versions/{main_id}/status", {"status": status})
            self.assertEqual(sc, 200, body)
            self.assertEqual(body["auto_locked_incrementals"], [child_number])
            with self._db() as conn:
                states = dict(conn.execute("SELECT id, status FROM versions WHERE id IN (?, ?)", (main_id, child_id)))
            self.assertEqual(states, {main_id: status, child_id: status})

            code, _, _ = self.lead.post(
                f"/api/version-scenarios/{self._vs(25, child_id)}/execute", {"result": "passed"}
            )
            self.assertEqual(code, 400)
            sc, _, _ = self.admin.post(
                "/api/versions",
                {
                    "version_number": str(int(child_number) + 1),
                    "kind": "incremental",
                    "parent_version_id": main_id,
                    "scenario_ids": [self.scenario_ids[25]],
                },
            )
            self.assertEqual(sc, 400)

    def test_closing_an_incremental_version_leaves_the_main_version_open(self) -> None:
        sc, body, _ = self.admin.post(
            "/api/versions",
            {
                "version_number": "730",
                "kind": "incremental",
                "parent_version_id": self.version_id,
                "scenario_ids": [self.scenario_ids[26]],
            },
        )
        self.assertEqual(sc, 201, body)
        sc, body, _ = self.admin.post(f"/api/versions/{body['version']['id']}/status", {"status": "withdrawn"})
        self.assertEqual(sc, 200)
        self.assertEqual(body["auto_locked_incrementals"], [])
        with self._db() as conn:
            self.assertEqual(
                conn.execute("SELECT status FROM versions WHERE id = ?", (self.version_id,)).fetchone()[0], "open"
            )


if __name__ == "__main__":
    unittest.main()
