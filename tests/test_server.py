import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import server  # noqa: E402


def _write_jsonl(folder: Path, entries):
    logs_dir = folder / ".system_generated" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    with open(logs_dir / "transcript.jsonl", "w", encoding="utf-8") as f:
        for entry in entries:
            if isinstance(entry, str):
                f.write(entry + "\n")
            else:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")


class TestProjectDetection(unittest.TestCase):
    def setUp(self):
        server.PROJECT_CACHE.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        server.PROJECT_CACHE.clear()
        self.tmp.cleanup()

    def test_detect_project_active_workspaces_and_cwd_windows_paths(self):
        conv_ws = self.root / "sess-ws-001"
        _write_jsonl(
            conv_ws,
            [
                {
                    "type": "SYSTEM_MESSAGE",
                    "content": (
                        "Active Workspaces:\n"
                        "- e:\\Reste\\PROJET_PERSO\\01_APPLICATIONS_DESKTOP\\AutoBackup\n"
                        "Other info"
                    ),
                }
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_ws), "AutoBackup")

        conv_cwd = self.root / "sess-cwd-002"
        _write_jsonl(
            conv_cwd,
            [
                {
                    "type": "GENERIC",
                    "content": "Command Working Directory: e:\\Reste\\PROJET_PERSO\\01_APPLICATIONS_DESKTOP\\Dual-Audio\nCommand: run",
                }
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_cwd), "Dual-Audio")

    def test_detect_project_rejects_drive_letters_backticks_newlines_and_prose(self):
        conv_noise = self.root / "sess-noise-003"
        # Raw malformed JSON line + prose + backticks + bare drive letter + escaped \n
        _write_jsonl(
            conv_noise,
            [
                '{"type": "PLANNER_RESPONSE", "content": "Active Workspaces:\\n- e:\\nR:\\nCheck `e:\\\\Reste\\\\PROJET_PERSO`). and report the exact path."}',
                {
                    "type": "SYSTEM_MESSAGE",
                    "content": "See `e:\\Reste\\PROJET_PERSO\\01_APPLICATIONS_DESKTOP\\Antigravity_Offline_Studio`.) for details\nDrive e: only",
                },
            ],
        )
        detected = server.detect_project_for_folder(conv_noise)
        self.assertEqual(detected, "Antigravity_Offline_Studio")
        self.assertNotIn("e:", detected)
        self.assertNotIn("`", detected)
        self.assertNotIn(")", detected)
        self.assertNotEqual(detected, "n")

    def test_detect_project_bare_drive_falls_back_to_general(self):
        conv_bare = self.root / "sess-bare-004"
        _write_jsonl(
            conv_bare,
            [
                {
                    "type": "SYSTEM_MESSAGE",
                    "content": "Active Workspaces:\n- e:\nCommand Working Directory: c:\\",
                }
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_bare), "Général / Sans projet")

    def test_detect_project_preserves_n_prefixed_dirs_in_decoded_and_raw_json(self):
        conv_newapp = self.root / "sess-newapp-005"
        _write_jsonl(
            conv_newapp,
            [
                {
                    "type": "SYSTEM_MESSAGE",
                    "content": "Active Workspaces:\n- e:\\Reste\\PROJET_PERSO\\new_app\n",
                }
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_newapp), "new_app")

        conv_raw = self.root / "sess-newapp-raw-006"
        _write_jsonl(
            conv_raw,
            [
                '{"type": "SYSTEM_MESSAGE", "content": "Active Workspaces:\\n- e:\\\\Reste\\\\PROJET_PERSO\\\\node_modules_app'
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_raw), "node_modules_app")

    def test_detect_project_multiline_active_workspaces(self):
        conv_multi = self.root / "sess-multi-ws-007"
        _write_jsonl(
            conv_multi,
            [
                {
                    "type": "SYSTEM_MESSAGE",
                    "content": (
                        "Active Workspaces:\n"
                        "- e:\\Reste\\PROJET_PERSO\n"
                        "- e:\\Other\\SpecificTool\n"
                        "- e:\\Third\\SpecificTool\n"
                        "Command Working Directory: e:\\Reste\\PROJET_PERSO"
                    ),
                }
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_multi), "SpecificTool")

    def test_detect_project_preserves_valid_brackets_and_apostrophes(self):
        cases = [
            ("sess-brackets", "e:\\Projects\\MyApp [v2]", "MyApp [v2]"),
            ("sess-trailing-apos", "e:\\Projects\\Foo'", "Foo'"),
            ("sess-inner-apos", "e:\\Projects\\O'Connor_App", "O'Connor_App"),
            ("sess-wrapped-apos", "'e:\\Projects\\WrappedApp'", "WrappedApp"),
        ]
        for folder_name, ws_path, expected in cases:
            with self.subTest(ws_path=ws_path):
                conv = self.root / folder_name
                _write_jsonl(
                    conv,
                    [{"type": "SYSTEM_MESSAGE", "content": f"Active Workspaces:\n- {ws_path}\n"}],
                )
                self.assertEqual(server.detect_project_for_folder(conv), expected)

    def test_detect_project_trims_shell_command_tails(self):
        conv_cmd = self.root / "sess-shell-tail-008"
        _write_jsonl(
            conv_cmd,
            [
                {
                    "type": "GENERIC",
                    "content": (
                        "Command Working Directory: e:\\Reste\\PROJET_PERSO\\07_PORTFOLIO_ET_DOCS\\je-tu-il.github.io && node --test tests\n"
                        "Running e:\\Reste\\PROJET_PERSO\\07_PORTFOLIO_ET_DOCS\\je-tu-il.github.io && echo ok"
                    ),
                }
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_cmd), "je-tu-il.github.io")

    def test_detect_project_ignores_double_escaped_newline_and_container_prose_tails(self):
        conv_escaped = self.root / "sess-escaped-009"
        _write_jsonl(
            conv_escaped,
            [
                {
                    "type": "PLANNER_RESPONSE",
                    "content": "cmd: e:\\\\Reste\\\\PROJET_PERSO\\nIntegrity mode: development",
                }
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_escaped), "PROJET_PERSO")

        conv_prose = self.root / "sess-prose-010"
        _write_jsonl(
            conv_prose,
            [
                {
                    "type": "PLANNER_RESPONSE",
                    "content": "Inspect e:\\Reste\\PROJET_PERSO read-only and e:\\Reste\\PROJET_PERSO for details",
                }
            ],
        )
        self.assertEqual(server.detect_project_for_folder(conv_prose), "PROJET_PERSO")


class TestServerApi(unittest.TestCase):
    def setUp(self):
        server.PROJECT_CACHE.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.brain_dir = self.root / "brain"
        self.trash_dir = self.brain_dir / ".trash"
        self.brain_dir.mkdir(parents=True, exist_ok=True)
        self.meta_file = self.root / "conversations_meta.json"

        # 1. USER_INPUT session with project
        self.s_user = self.brain_dir / "11111111-aaaa-bbbb-cccc-000000000001"
        _write_jsonl(
            self.s_user,
            [
                {
                    "type": "USER_INPUT",
                    "content": "<USER_REQUEST>Corriger l'affichage de la sidebar dans Antigravity</USER_REQUEST>",
                    "created_at": "2026-11-25T10:00:00Z",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "content": "Working on e:\\Reste\\PROJET_PERSO\\01_APPLICATIONS_DESKTOP\\Antigravity_Offline_Studio\\static\\style.css",
                },
            ],
        )

        # 2. SYSTEM_MESSAGE-only session (subagent style)
        self.s_sys = self.brain_dir / "22222222-aaaa-bbbb-cccc-000000000002"
        _write_jsonl(
            self.s_sys,
            [
                {
                    "type": "SYSTEM_MESSAGE",
                    "content": (
                        "The following is a <SYSTEM_MESSAGE> not actually sent by the user. "
                        "It is provided by the system as important information to pay attention to.\n\n"
                        "<SYSTEM_MESSAGE>\n"
                        "[Message] timestamp=2026-11-25T17:31:12Z sender=abc priority=HIGH "
                        "content=Audit AutoBackup canvas resize behavior\n"
                        "</SYSTEM_MESSAGE>"
                    ),
                }
            ],
        )

        # 3. PLANNER_RESPONSE-only session
        self.s_plan = self.brain_dir / "33333333-aaaa-bbbb-cccc-000000000003"
        _write_jsonl(
            self.s_plan,
            [
                {
                    "type": "PLANNER_RESPONSE",
                    "content": "Analyse des regressions de Dual-Audio terminee.",
                    "created_at": "2026-11-25T11:00:00Z",
                }
            ],
        )

        # 4. Artifact-only session (no transcript)
        self.s_art = self.brain_dir / "44444444-aaaa-bbbb-cccc-000000000004"
        self.s_art.mkdir(parents=True, exist_ok=True)
        (self.s_art / "task.md").write_text("# Checklist Maintenance Production\n- Verifier tests\n", encoding="utf-8")

        # 5. Transcript with empty text and no artifacts -> Session <id[:8]> fallback
        self.s_empty_text = self.brain_dir / "55555555-aaaa-bbbb-cccc-000000000005"
        _write_jsonl(self.s_empty_text, [{"type": "PLANNER_RESPONSE", "content": ""}])

        # 6. Empty utility folder (tempmediaStorage) -> must be excluded
        self.s_temp = self.brain_dir / "tempmediaStorage"
        self.s_temp.mkdir(parents=True, exist_ok=True)

        self.patches = [
            mock.patch.object(server, "BRAIN_DIR", self.brain_dir),
            mock.patch.object(server, "TRASH_DIR", self.trash_dir),
            mock.patch.object(server, "META_FILE", self.meta_file),
        ]
        for p in self.patches:
            p.start()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.AntigravityViewerHandler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        for p in reversed(self.patches):
            p.stop()
        server.PROJECT_CACHE.clear()
        self.tmp.cleanup()

    def _get_json(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_list_conversations_titles_fallbacks_and_exclusions(self):
        status, data = self._get_json("/api/conversations")
        self.assertEqual(status, 200)
        items_by_id = {item["id"]: item for item in data["items"]}

        # tempmediaStorage excluded
        self.assertNotIn("tempmediaStorage", items_by_id)

        # USER_INPUT session keeps prompt title distinct from project
        u_item = items_by_id[self.s_user.name]
        self.assertEqual(u_item["project"], "Antigravity_Offline_Studio")
        self.assertIn("Corriger l'affichage", u_item["title"])
        self.assertNotEqual(u_item["title"], u_item["project"])

        # SYSTEM_MESSAGE-only session gets clean non-blank, non-UUID title & snippet
        sys_item = items_by_id[self.s_sys.name]
        self.assertTrue(sys_item["title"].strip())
        self.assertNotEqual(sys_item["title"], self.s_sys.name)
        self.assertIn("Audit AutoBackup canvas resize behavior", sys_item["title"])
        self.assertIn("Audit AutoBackup canvas resize behavior", sys_item["prompt_preview"])

        # PLANNER_RESPONSE-only session
        plan_item = items_by_id[self.s_plan.name]
        self.assertIn("Analyse des regressions", plan_item["title"])
        self.assertIn("Analyse des regressions", plan_item["prompt_preview"])

        # task.md artifact-only session
        art_item = items_by_id[self.s_art.name]
        self.assertTrue(art_item["has_artifacts"])
        self.assertIn("Checklist Maintenance Production", art_item["title"])
        self.assertIn("Checklist Maintenance Production", art_item["prompt_preview"])

        # Empty content transcript falls back to Session <8chars>, never blank
        empty_item = items_by_id[self.s_empty_text.name]
        self.assertEqual(empty_item["title"], "Session 55555555")

    def test_get_conversation_non_user_input_returns_non_blank_title(self):
        status, data = self._get_json(f"/api/conversation/{self.s_sys.name}")
        self.assertEqual(status, 200)
        self.assertTrue(data["title"].strip())
        self.assertIn("Audit AutoBackup canvas resize behavior", data["title"])

        status_u, data_u = self._get_json(f"/api/conversation/{self.s_user.name}")
        self.assertEqual(status_u, 200)
        self.assertIn("Corriger l'affichage", data_u["title"])
        self.assertNotEqual(data_u["title"], data_u["project"])


class TestStaticUiRegressionGuards(unittest.TestCase):
    def test_css_flex_shrink_and_min_height(self):
        css = (APP_DIR / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn(".sidebar-list-container", css)
        self.assertRegex(css, r"\.sidebar-list-container\s*\{[^}]*min-height:\s*0;", )
        self.assertRegex(css, r"\.project-group\s*\{[^}]*flex-shrink:\s*0;")
        self.assertRegex(css, r"\.conv-item\s*\{[^}]*flex-shrink:\s*0;")

    def test_js_delegated_listeners_and_no_inline_onclick_vulnerabilities(self):
        js = (APP_DIR / "static" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn('onclick="toggleProjectGroup', js)
        self.assertNotIn("promptRename('${conv.id}'", js)
        self.assertIn('data-group="${escapeHtml(pName)}"', js)
        self.assertIn('conversationsList.addEventListener("click"', js)
        self.assertIn("item.auto_title", js)
        self.assertIn("item.custom_title", js)


if __name__ == "__main__":
    unittest.main()
