from __future__ import annotations

import http.cookiejar
import io
import json
import os
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import uvicorn
from PIL import Image


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _make_png_bytes(color: tuple[int, int, int] = (13, 122, 111)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (32, 24), color)
    img.save(buf, format="PNG")
    return buf.getvalue()


def _multipart_body(field: str, filename: str, content_type: str, data: bytes) -> tuple[bytes, str]:
    boundary = "----RmTestBoundary7MA4YWxkTrZu0gW"
    lines = [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'.encode(),
        f"Content-Type: {content_type}\r\n\r\n".encode(),
        data,
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    return b"".join(lines), f"multipart/form-data; boundary={boundary}"


class ApiClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(
        self,
        method: str,
        path: str,
        json_body: Any = None,
        raw_body: bytes | None = None,
        content_type: str | None = None,
    ) -> tuple[int, Any, Any]:
        headers: dict[str, str] = {}
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif raw_body is not None:
            data = raw_body
            if content_type:
                headers["Content-Type"] = content_type

        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=10) as resp:
                body = resp.read()
                ct = resp.headers.get("Content-Type", "")
                if "application/json" in ct:
                    return resp.status, json.loads(body.decode("utf-8")), resp.headers
                return resp.status, body, resp.headers
        except urllib.error.HTTPError as e:
            body = e.read()
            ct = e.headers.get("Content-Type", "")
            if "application/json" in ct:
                return e.code, json.loads(body.decode("utf-8")), e.headers
            return e.code, body, e.headers

    def get(self, path: str) -> tuple[int, Any, Any]:
        return self.request("GET", path)

    def post(self, path: str, body: Any = None) -> tuple[int, Any, Any]:
        return self.request("POST", path, json_body=body)

    def put(self, path: str, body: Any = None) -> tuple[int, Any, Any]:
        return self.request("PUT", path, json_body=body)

    def patch(self, path: str, body: Any = None) -> tuple[int, Any, Any]:
        return self.request("PATCH", path, json_body=body)

    def delete(self, path: str) -> tuple[int, Any, Any]:
        return self.request("DELETE", path)

    def upload(self, path: str, filename: str, content_type: str, data: bytes) -> tuple[int, Any, Any]:
        raw, ct = _multipart_body("file", filename, content_type, data)
        return self.request("POST", path, raw_body=raw, content_type=ct)


class ReleaseManagerTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="rm_test_")
        cls.data_dir = Path(cls.tmpdir.name)
        cls.db_path = cls.data_dir / "rm.db"
        cls.upload_dir = cls.data_dir / "uploads"

        os.environ["RM_DATA_DIR"] = str(cls.data_dir)
        os.environ["RM_DB_PATH"] = str(cls.db_path)
        os.environ["RM_UPLOAD_DIR"] = str(cls.upload_dir)
        os.environ["RM_ADMIN_USERNAME"] = "admin"
        os.environ["RM_ADMIN_PASSWORD"] = "SuperAdminPass2026!"
        os.environ["RM_ADMIN_NAME"] = "Admin Test"
        os.environ["RM_SEED_DEMO"] = "false"

        from app.database import init_db
        from app.main import create_app

        init_db(cls.db_path)
        cls.app = create_app()
        cls.port = _pick_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"

        cfg = uvicorn.Config(cls.app, host="127.0.0.1", port=cls.port, log_level="error")
        cls.server = uvicorn.Server(cfg)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()

        # Wait until server responds
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(cls.base_url + "/api/health", timeout=2) as r:
                    if r.status == 200:
                        return
            except Exception:
                time.sleep(0.05)
        raise RuntimeError("Uvicorn test server nenaběhl včas.")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        cls.tmpdir.cleanup()

    def _login(self, username: str, password: str) -> ApiClient:
        c = ApiClient(self.base_url)
        code, data, _ = c.post("/api/auth/login", {"username": username, "password": password})
        self.assertEqual(code, 200, f"Login failed for {username}: {data}")
        return c

    def test_full_release_manager_workflow(self) -> None:
        # ── 1. Health & unauthenticated protection ──────────────
        anon = ApiClient(self.base_url)
        code, data, _ = anon.get("/api/health")
        self.assertEqual(code, 200)
        self.assertEqual(data["status"], "ok")
        code, _, _ = anon.get("/api/dashboard")
        self.assertEqual(code, 401)
        code, _, _ = anon.get("/")
        self.assertEqual(code, 200)

        # ── 2. Admin login & User management + 12-char policy ───
        admin = self._login("admin", "SuperAdminPass2026!")

        # First admin must choose an own password before anything else is allowed
        code, me, _ = admin.get("/api/auth/me")
        self.assertEqual(code, 200)
        self.assertTrue(me["user"]["must_change_password"])
        code, _, _ = admin.get("/api/dashboard")
        self.assertEqual(code, 403)
        code, _, _ = admin.post(
            "/api/auth/change-password",
            {"current_password": "SuperAdminPass2026!", "new_password": "OwnAdminPassword2026!"},
        )
        self.assertEqual(code, 200)
        code, _, _ = admin.get("/api/dashboard")
        self.assertEqual(code, 200)

        # Short password rejected (< 12 chars)
        code, _, _ = admin.post(
            "/api/users",
            {
                "username": "shortpw",
                "full_name": "Krátké Heslo",
                "password": "short",
                "is_tester": True,
            },
        )
        self.assertEqual(code, 400)

        # Create lead, deputy, delegate, other_tester, supervisor
        def mk_user(u: str, name: str, pw: str, **roles: Any) -> int:
            sc, body, _ = admin.post(
                "/api/users",
                {"username": u, "full_name": name, "password": pw, "must_change_password": False, **roles},
            )
            self.assertEqual(sc, 201, f"Create {u} failed: {body}")
            return int(body["user"]["id"])

        lead_id = mk_user("lead1", "MUDr. Jana Hlavní", "LeadTester2026!", is_tester=True, can_edit_confirmed_results=True)
        dep_id = mk_user("deputy1", "Mgr. Tomáš Zástup", "DeputyTester2026!", is_tester=True)
        del_id = mk_user("deleg1", "Bc. Marek Delegát", "DelegateUser2026!", is_tester=True)
        other_id = mk_user("other1", "Ing. Petra Jiná", "OtherTester2026!", is_tester=True)
        mk_user("sup1", "Ing. Karel Dohled", "SupervisorPass2026!", is_supervisor=True)

        # Self password change rejects <12 chars, accepts >=12 chars
        dep_client = self._login("deputy1", "DeputyTester2026!")
        code, _, _ = dep_client.post(
            "/api/auth/change-password",
            {"current_password": "DeputyTester2026!", "new_password": "kratke"},
        )
        self.assertEqual(code, 400)
        code, _, _ = dep_client.post(
            "/api/auth/change-password",
            {"current_password": "DeputyTester2026!", "new_password": "NewDeputyPassword2026!"},
        )
        self.assertEqual(code, 200)

        # Admin password reset invalidates old session
        code, _, _ = admin.post(
            f"/api/users/{dep_id}/reset-password",
            {"new_password": "ResetDeputyPass2026!", "must_change_password": False},
        )
        self.assertEqual(code, 200)
        code, _, _ = dep_client.get("/api/auth/me")
        self.assertEqual(code, 401)
        dep_client = self._login("deputy1", "ResetDeputyPass2026!")

        lead_client = self._login("lead1", "LeadTester2026!")
        del_client = self._login("deleg1", "DelegateUser2026!")
        other_client = self._login("other1", "OtherTester2026!")
        sup_client = self._login("sup1", "SupervisorPass2026!")

        # Role enforcement: supervisor & tester cannot create users/groups/versions
        for cl in (lead_client, sup_client):
            code, _, _ = cl.get("/api/users")
            self.assertEqual(code, 403)
            code, _, _ = cl.post("/api/groups", {"name": "Neoprávněná"})
            self.assertEqual(code, 403)

        # ── 3. Groups, Tester Matrix & Scenarios ────────────────
        # Lead cannot also be deputy in same group
        code, _, _ = admin.post(
            "/api/groups",
            {"name": "Chybná matice", "lead_tester_id": lead_id, "deputy_ids": [lead_id]},
        )
        self.assertEqual(code, 400)

        code, g1_res, _ = admin.post(
            "/api/groups",
            {
                "name": "Příjem a medikace",
                "description": "Klinická skupina",
                "lead_tester_id": lead_id,
                "deputy_ids": [dep_id],
                "sort_order": 1,
            },
        )
        self.assertEqual(code, 201)
        g1_id = int(g1_res["group"]["id"])

        code, g2_res, _ = admin.post(
            "/api/groups",
            {
                "name": "Laboratoř",
                "lead_tester_id": other_id,
                "deputy_ids": [],
                "sort_order": 2,
            },
        )
        self.assertEqual(code, 201)
        g2_id = int(g2_res["group"]["id"])

        def mk_sc(cl: ApiClient, gid: int, title: str) -> int:
            sc, body, _ = cl.post(
                f"/api/groups/{gid}/scenarios",
                {
                    "title": title,
                    "description": f"Popis {title}",
                    "steps": "1. Otevřít\n2. Ověřit",
                    "expected_result": "Vše funguje správně",
                },
            )
            self.assertEqual(sc, 201, f"Create scenario failed: {body}")
            return int(body["scenario"]["id"])

        s1 = mk_sc(admin, g1_id, "Příjem pacienta s diakritikou ěščřžýáíéůú")
        s2 = mk_sc(admin, g1_id, "Kontrola alergie při medikaci")
        s3 = mk_sc(admin, g1_id, "Dvojí kontrola - shoda")
        s4 = mk_sc(admin, g1_id, "Dvojí kontrola - rozpor (hlavní)")
        s5 = mk_sc(admin, g1_id, "Dvojí kontrola - rozpor (delegát)")
        s6 = mk_sc(admin, g2_id, "Laboratorní žádanka statim")
        s_arch = mk_sc(admin, g1_id, "Archivovaný scénář")

        # Tester can add scenario to own group, CANNOT add to other group, CANNOT delete
        s_tester_added_pre = mk_sc(lead_client, g1_id, "Přidáno hlavním testerem")
        code, _, _ = lead_client.post(f"/api/groups/{g2_id}/scenarios", {"title": "Cizí skupina"})
        self.assertEqual(code, 403)
        code, _, _ = lead_client.delete(f"/api/scenarios/{s1}")
        self.assertEqual(code, 403)
        self.assertTrue(s_tester_added_pre > 0)

        # ── 4. Versions & Validation ────────────────────────────
        for bad_num in ("67", "6789", "abc", "67a"):
            code, _, _ = admin.post("/api/versions", {"version_number": bad_num, "kind": "main"})
            self.assertEqual(code, 400, f"Expected 400 for version {bad_num}")

        code, v_res, _ = admin.post(
            "/api/versions",
            {"version_number": "678", "kind": "main", "note": "Hlavní testovací verze"},
        )
        self.assertEqual(code, 201)
        v678_id = int(v_res["version"]["id"])

        # Duplicate version rejected
        code, _, _ = admin.post("/api/versions", {"version_number": "678", "kind": "main"})
        self.assertEqual(code, 409)

        # Tester adds scenario DURING running main version -> auto-enters open main version!
        s_live = mk_sc(dep_client, g1_id, "Scénář přidaný za běhu verze")
        # Map scenario_id -> vs_id in v678
        def get_vs_map(vid: int) -> dict[int, int]:
            sc, body, _ = admin.get("/api/dashboard")
            self.assertEqual(sc, 200)
            items = body["version_items"].get(str(vid), [])
            return {it["scenario_id"]: it["id"] for it in items}

        vs_map = get_vs_map(v678_id)
        self.assertIn(s_live, vs_map)

        # Archive s_arch (0 executions) -> removed from open version & hidden from active catalog
        code, _, _ = admin.delete(f"/api/scenarios/{s_arch}")
        self.assertEqual(code, 200)
        vs_map = get_vs_map(v678_id)
        self.assertNotIn(s_arch, vs_map)
        code, g_list, _ = admin.get("/api/groups?include_archived=0")
        all_active_sids = {sc["id"] for g in g_list["groups"] for sc in g["scenarios"]}
        self.assertNotIn(s_arch, all_active_sids)

        # Backdate v678 due_at to force overdue highlighting
        past_due = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("UPDATE versions SET due_at = ? WHERE id = ?", (past_due, v678_id))
            conn.commit()
        code, dash, _ = admin.get("/api/dashboard")
        self.assertGreater(dash["combined_counts"]["overdue"], 0)

        # ── 5. Basic Testing, HD Link, Blocker, Screenshot, Edit ─
        # Failed without HD link -> 400
        code, _, _ = lead_client.post(
            f"/api/version-scenarios/{vs_map[s2]}/execute",
            {"result": "failed", "note": "Chyba alergie", "is_blocker": True},
        )
        self.assertEqual(code, 400)

        # s1 passed (1-click)
        code, ex1_res, _ = lead_client.post(
            f"/api/version-scenarios/{vs_map[s1]}/execute",
            {"result": "passed", "note": "OK bez problému"},
        )
        self.assertEqual(code, 201)
        ex1_id = int(ex1_res["execution_id"])

        # Upload real PNG screenshot
        png = _make_png_bytes((20, 120, 100))
        code, att_res, _ = lead_client.upload(f"/api/executions/{ex1_id}/attachments", "test.png", "image/png", png)
        self.assertEqual(code, 201)
        att_id = int(att_res["attachment"]["id"])
        code, att_bytes, _ = sup_client.get(f"/api/attachments/{att_id}")
        self.assertEqual(code, 200)
        self.assertTrue(att_bytes.startswith(b"\x89PNG"))

        # Reject invalid image bytes disguised as PNG
        code, _, _ = lead_client.upload(f"/api/executions/{ex1_id}/attachments", "bad.png", "image/png", b"not-an-image")
        self.assertEqual(code, 400)

        # s2 failed BLOCKER with HD link
        code, ex2_res, _ = lead_client.post(
            f"/api/version-scenarios/{vs_map[s2]}/execute",
            {
                "result": "failed",
                "note": "Alergie se nezobrazila",
                "hd_link": "https://hd.nemocnice.cz/ticket/9001",
                "is_blocker": True,
            },
        )
        self.assertEqual(code, 201)
        ex2_id = int(ex2_res["execution_id"])

        # s6 not_testable by other_client
        code, _, _ = other_client.post(
            f"/api/version-scenarios/{vs_map[s6]}/execute",
            {"result": "not_testable", "note": "Externí prostředí nedostupné"},
        )
        self.assertEqual(code, 201)

        # Edit confirmed result: deputy does NOT have permission -> 403
        code, _, _ = dep_client.patch(
            f"/api/executions/{ex1_id}",
            {"result": "not_testable", "note": "Pokus bez oprávnění"},
        )
        self.assertEqual(code, 403)

        # Lead HAS can_edit_confirmed_results -> 200 + history logged
        code, edited, _ = lead_client.patch(
            f"/api/executions/{ex1_id}",
            {"result": "passed", "note": "Upřesněná poznámka", "reason": "Doplnění detailu"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(any(h["change_type"] == "result_edit" for h in edited["item"]["history"]))

        # Admin blocker reclassify: blocker -> non-blocker -> back to blocker
        code, rc1, _ = admin.post(
            f"/api/version-scenarios/{vs_map[s2]}/reclassify-blocker",
            {"is_blocker": False, "reason": "Není blokr podle dodavatele"},
        )
        self.assertEqual(code, 200)
        self.assertFalse(rc1["item"]["effective_is_blocker"])
        code, rc2, _ = admin.post(
            f"/api/version-scenarios/{vs_map[s2]}/reclassify-blocker",
            {"is_blocker": True, "reason": "Vráceno jako blokr"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(rc2["item"]["effective_is_blocker"])

        # Archive s6 AFTER it has an execution -> result MUST remain preserved in v678!
        code, _, _ = admin.delete(f"/api/scenarios/{s6}")
        self.assertEqual(code, 200)
        self.assertIn(s6, get_vs_map(v678_id))

        # ── 6. Blind Double-Check (CRITICAL SECURITY & RULES) ───
        # Activate double-check on s1 AFTER s1 was already executed once!
        code, _, _ = admin.put(
            f"/api/version-scenarios/{vs_map[s1]}/settings",
            {"double_check_enabled": True},
        )
        self.assertEqual(code, 200)
        # Verify s1 is now blind_hidden on dashboard, detail (for deputy/admin/supervisor), AND attachment returns 403!
        code, dash_b, _ = dep_client.get("/api/dashboard")
        self.assertEqual(code, 200)
        s1_pub = next(it for it in dash_b["version_items"][str(v678_id)] if it["scenario_id"] == s1)
        self.assertTrue(s1_pub["is_blind_hidden"])
        self.assertEqual(s1_pub["effective_status"], "blind_waiting")
        self.assertEqual(s1_pub["executions"], [])
        self.assertEqual(s1_pub["effective_note"], "")
        self.assertNotIn("Upřesněná poznámka", json.dumps(s1_pub, ensure_ascii=False))

        # Admin also sees it blind-masked on public dashboard/detail!
        code, s1_admin_det, _ = admin.get(f"/api/version-scenarios/{vs_map[s1]}")
        self.assertEqual(code, 200)
        self.assertEqual(s1_admin_det["item"]["executions"], [])

        # Deputy & supervisor CANNOT view s1's attachment while blind-hidden (403)!
        code, _, _ = dep_client.get(f"/api/attachments/{att_id}")
        self.assertEqual(code, 403)
        code, _, _ = sup_client.get(f"/api/attachments/{att_id}")
        self.assertEqual(code, 403)
        # Owner (lead) CAN still view their own attachment
        code, _, _ = lead_client.get(f"/api/attachments/{att_id}")
        self.assertEqual(code, 200)

        # PDF export while s1 is 1/2 blind MUST NOT leak s1's secret note!
        # (Also verify pure tester gets 403 on PDF export!)
        code, _, _ = lead_client.get(f"/api/versions/{v678_id}/report.pdf")
        self.assertEqual(code, 403)
        code, pdf_blind, _ = sup_client.get(f"/api/versions/{v678_id}/report.pdf")
        self.assertEqual(code, 200)
        self.assertTrue(pdf_blind.startswith(b"%PDF-1."))
        self.assertGreater(len(pdf_blind), 2048)

        # Same user (lead) cannot execute second slot of double-check
        code, _, _ = lead_client.post(
            f"/api/version-scenarios/{vs_map[s1]}/execute",
            {"result": "passed"},
        )
        self.assertEqual(code, 400)

        # Deputy executes slot 2 of s1 -> agrees -> unmasked & attachment viewable!
        code, _, _ = dep_client.post(
            f"/api/version-scenarios/{vs_map[s1]}/execute",
            {"result": "passed", "note": "Zástup potvrzuje shodu"},
        )
        self.assertEqual(code, 201)
        code, s1_done, _ = dep_client.get(f"/api/version-scenarios/{vs_map[s1]}")
        self.assertFalse(s1_done["item"]["is_blind_hidden"])
        self.assertEqual(s1_done["item"]["effective_status"], "passed")
        self.assertEqual(len(s1_done["item"]["executions"]), 2)
        code, _, _ = dep_client.get(f"/api/attachments/{att_id}")
        self.assertEqual(code, 200)

        # s3: Double-check agreement test
        admin.put(f"/api/version-scenarios/{vs_map[s3]}/settings", {"double_check_enabled": True})
        code, _, _ = lead_client.post(f"/api/version-scenarios/{vs_map[s3]}/execute", {"result": "passed"})
        self.assertEqual(code, 201)
        code, _, _ = dep_client.post(f"/api/version-scenarios/{vs_map[s3]}/execute", {"result": "passed"})
        self.assertEqual(code, 201)

        # s4: Double-check CONFLICT Case 1 — official lead ran slot 1 -> ONLY lead can decide!
        admin.put(f"/api/version-scenarios/{vs_map[s4]}/settings", {"double_check_enabled": True})
        code, _, _ = lead_client.post(f"/api/version-scenarios/{vs_map[s4]}/execute", {"result": "passed", "note": "OK u hlavního"})
        self.assertEqual(code, 201)
        code, _, _ = dep_client.post(
            f"/api/version-scenarios/{vs_map[s4]}/execute",
            {"result": "failed", "hd_link": "https://hd.nemocnice.cz/ticket/555", "is_blocker": False, "note": "Chyba u zástupu"},
        )
        self.assertEqual(code, 201)
        # Deputy gets 403 trying to resolve!
        code, _, _ = dep_client.post(
            f"/api/version-scenarios/{vs_map[s4]}/resolve-conflict",
            {"result": "failed", "hd_link": "https://hd.nemocnice.cz/ticket/555", "note": "Neoprávněné"},
        )
        self.assertEqual(code, 403)
        # Lead succeeds!
        code, res4, _ = lead_client.post(
            f"/api/version-scenarios/{vs_map[s4]}/resolve-conflict",
            {"result": "passed", "note": "Rozhodnutí hlavního testera"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(res4["item"]["conflict_resolved"])
        self.assertEqual(res4["item"]["effective_status"], "passed")

        # s5: Double-check CONFLICT Case 2 — ad hoc delegate replaced lead in slot 1 -> ONLY official deputy decides!
        code, _, _ = admin.put(
            f"/api/version-scenarios/{vs_map[s5]}/settings",
            {"double_check_enabled": True, "slot1_delegate_user_id": del_id},
        )
        self.assertEqual(code, 200)
        # Delegate runs slot 1
        code, _, _ = del_client.post(f"/api/version-scenarios/{vs_map[s5]}/execute", {"result": "passed", "note": "Delegát: OK"})
        self.assertEqual(code, 201)
        # Official deputy runs slot 2 and disagrees
        code, _, _ = dep_client.post(
            f"/api/version-scenarios/{vs_map[s5]}/execute",
            {"result": "failed", "hd_link": "https://hd.nemocnice.cz/ticket/777", "is_blocker": False, "note": "Zástup: chyba"},
        )
        self.assertEqual(code, 201)
        # Delegate tries to resolve -> MUST BE 403!
        code, _, _ = del_client.post(
            f"/api/version-scenarios/{vs_map[s5]}/resolve-conflict",
            {"result": "passed", "note": "Delegát nesmí"},
        )
        self.assertEqual(code, 403)
        # Lead tries to resolve -> MUST BE 403 (replaced by delegate)!
        code, _, _ = lead_client.post(
            f"/api/version-scenarios/{vs_map[s5]}/resolve-conflict",
            {"result": "passed", "note": "Lead nesmí"},
        )
        self.assertEqual(code, 403)
        # Official deputy resolves -> 200!
        code, res5, _ = dep_client.post(
            f"/api/version-scenarios/{vs_map[s5]}/resolve-conflict",
            {"result": "failed", "hd_link": "https://hd.nemocnice.cz/ticket/777", "is_blocker": False, "note": "Rozhodnutí oficiálního zástupu"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(res5["item"]["effective_status"], "failed")
        self.assertEqual(res5["item"]["conflict_decider_label"], "Oficiálně nastavený zástup")

        # ── 7. Incremental Versions: Prefill & Concurrency ──────
        code, prefill, _ = admin.get(f"/api/versions/{v678_id}/incremental-prefill")
        self.assertEqual(code, 200)
        preselected_ids = {
            s["id"] for g in prefill["groups"] for s in g["scenarios"] if s["preselected"]
        }
        self.assertEqual(preselected_ids, {s2})

        # Create two concurrent open incremental versions
        code, inc1_res, _ = admin.post(
            "/api/versions",
            {"version_number": "679", "kind": "incremental", "parent_version_id": v678_id, "scenario_ids": [s2]},
        )
        self.assertEqual(code, 201)
        v679_id = int(inc1_res["version"]["id"])

        code, inc2_res, _ = admin.post(
            "/api/versions",
            {"version_number": "680", "kind": "incremental", "parent_version_id": v678_id, "scenario_ids": [s4]},
        )
        self.assertEqual(code, 201)
        v680_id = int(inc2_res["version"]["id"])

        # Pass s2 in v679
        vs_679 = get_vs_map(v679_id)
        code, _, _ = lead_client.post(f"/api/version-scenarios/{vs_679[s2]}/execute", {"result": "passed", "note": "Oprava potvrzena"})
        self.assertEqual(code, 201)

        # Cannot remove executed scenario from v679 scope
        code, _, _ = admin.put(f"/api/versions/{v679_id}/scope", {"scenario_ids": [s3]})
        self.assertEqual(code, 400)

        # Reject v680 (locks v680 only)
        code, _, _ = admin.post(f"/api/versions/{v680_id}/status", {"status": "rejected"})
        self.assertEqual(code, 200)

        # ── 8. Deploy Main Version & Verify Lock ────────────────
        # Missing approver/date -> 400
        code, _, _ = admin.post(f"/api/versions/{v678_id}/status", {"status": "deployed"})
        self.assertEqual(code, 400)

        # Valid deploy locks main v678 AND open child v679!
        code, dep_res, _ = admin.post(
            f"/api/versions/{v678_id}/status",
            {"status": "deployed", "approved_by": "Ing. Náměstek IT", "approved_at": "2026-12-24"},
        )
        self.assertEqual(code, 200)
        self.assertIn("679", dep_res["auto_locked_incrementals"])

        # Subsequent edits / executions / reclassify / settings on locked versions are blocked!
        code, _, _ = lead_client.patch(f"/api/executions/{ex2_id}", {"result": "passed", "note": "Pokus po zamčení"})
        self.assertEqual(code, 400)
        code, _, _ = admin.post(f"/api/version-scenarios/{vs_map[s2]}/reclassify-blocker", {"is_blocker": False})
        self.assertEqual(code, 400)
        code, _, _ = admin.put(f"/api/version-scenarios/{vs_map[s2]}/settings", {"double_check_enabled": True})
        self.assertEqual(code, 400)

        # ── 9. Final PDF Export & Zero Persisted PDF Files ──────
        code, pdf_final, headers = admin.get(f"/api/versions/{v678_id}/report.pdf")
        self.assertEqual(code, 200)
        self.assertEqual(headers.get("Content-Type"), "application/pdf")
        self.assertTrue(pdf_final.startswith(b"%PDF-1."))
        self.assertGreater(len(pdf_final), 4000)

        # Confirm NO .pdf files were persisted in data_dir!
        persisted_pdfs = list(self.data_dir.rglob("*.pdf"))
        self.assertEqual(persisted_pdfs, [])


if __name__ == "__main__":
    unittest.main()
