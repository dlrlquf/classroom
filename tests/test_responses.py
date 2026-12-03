import os
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask

from apps.classroom import responses
import routes
from database import close_db, get_db, init_app


class ResponseClassIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = Flask(
            __name__,
            instance_path=self.temp_dir.name,
        )
        self.app.config["DATABASE"] = os.path.join(
            self.temp_dir.name, "responses.sqlite3"
        )
        init_app(self.app)
        self.app.teardown_appcontext(close_db)
        with self.app.app_context():
            db = get_db()
            db.executemany(
                "INSERT INTO seating_classes (id, name) VALUES (?, ?)",
                [(1, "1반"), (2, "2반")],
            )
            db.commit()
        self.addCleanup(self.temp_dir.cleanup)

    def test_host_state_only_contains_the_requested_class(self):
        with self.app.app_context():
            db = get_db()
            db.executemany(
                "INSERT INTO response_runs "
                "(class_id, module_type, prompt, status) "
                "VALUES (?, 'short_text', ?, 'closed')",
                [(1, "1반 질문"), (2, "2반 질문")],
            )
            db.commit()

            state = responses._host_state(db, 1)

        self.assertIsNone(state["run"])
        self.assertEqual(
            [run["prompt"] for run in state["history"]],
            ["1반 질문"],
        )

    def test_starting_activity_closes_only_the_selected_class_run(self):
        with self.app.app_context():
            db = get_db()
            db.executemany(
                "INSERT INTO response_runs "
                "(class_id, module_type, prompt, status) "
                "VALUES (?, 'truefalse', ?, 'active')",
                [(1, "1반 기존"), (2, "2반 진행 중")],
            )
            db.commit()

            with (
                patch.object(responses, "_is_host", return_value=True),
                patch("apps.classroom.responses.lobby.is_class_started", return_value=True),
                patch("apps.classroom.responses.lobby.get_selected_class_id", return_value=1),
                patch(
                    "apps.classroom.responses.lobby.online_user_sids_for_class",
                    return_value=["class-1-user"],
                ),
                patch("apps.classroom.responses.join_room"),
                patch("apps.classroom.responses.socketio.emit") as emit,
            ):
                result = responses.on_response_start(
                    {"type": "scale", "prompt": "새 질문"}
                )

            statuses = dict(
                db.execute(
                    "SELECT class_id, status FROM response_runs "
                    "WHERE prompt IN ('1반 기존', '2반 진행 중')"
                ).fetchall()
            )
            new_run_class_id = db.execute(
                "SELECT class_id FROM response_runs WHERE prompt = '새 질문'"
            ).fetchone()["class_id"]

        self.assertTrue(result["ok"])
        self.assertEqual(statuses, {1: "closed", 2: "active"})
        self.assertEqual(result["run"]["prompt"], "새 질문")
        self.assertEqual(new_run_class_id, 1)
        self.assertTrue(
            any(
                call.args[0] == "response_started"
                and call.kwargs.get("to") == "class-1-user"
                for call in emit.call_args_list
            )
        )

    def test_participant_cannot_sync_or_submit_another_class_run(self):
        with self.app.app_context():
            db = get_db()
            cursor = db.execute(
                "INSERT INTO response_runs "
                "(class_id, module_type, prompt, status) "
                "VALUES (1, 'truefalse', '1반 질문', 'active')"
            )
            db.commit()
            run_id = cursor.lastrowid

            with (
                patch(
                    "apps.classroom.responses.lobby.get_user_by_sid",
                    return_value=(
                        "class-2-client",
                        {
                            "name": "참가자",
                            "class_id": 2,
                        },
                    ),
                ),
                patch.object(
                    responses,
                    "request",
                    SimpleNamespace(sid="class-2-sid"),
                ),
            ):
                sync = responses.on_response_sync()
                submit = responses.on_response_submit(
                    {"run_id": run_id, "answer": "참"}
                )

            answers = db.execute(
                "SELECT COUNT(*) FROM response_answers"
            ).fetchone()[0]

        self.assertEqual(sync, {"ok": True, "run": None, "answer": None})
        self.assertFalse(submit["ok"])
        self.assertEqual(answers, 0)


class HostBackNavigationTests(unittest.TestCase):
    def test_browser_back_updates_the_shared_host_view(self):
        with (
            patch("routes._is_admin_ip_allowed", return_value=True),
            patch(
                "routes.request",
                SimpleNamespace(
                    endpoint="main.room",
                    path="/room/class",
                    query_string=b"",
                ),
            ),
            patch("lobby.get_host_view_path", return_value="/app/responses"),
            patch("lobby.set_host_view_path") as set_host_view,
        ):
            result = routes.synchronize_host_view()

        self.assertIsNone(result)
        set_host_view.assert_called_once_with("/room/class")


class ResponseMigrationTests(unittest.TestCase):
    def test_existing_response_runs_are_assigned_to_the_saved_class(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = os.path.join(temp_dir, "legacy.sqlite3")
            db = sqlite3.connect(database_path)
            db.executescript(
                """
                CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                INSERT INTO settings VALUES ('selected_class_id', '2');
                CREATE TABLE seating_classes (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL
                );
                INSERT INTO seating_classes VALUES (1, '1반'), (2, '2반');
                CREATE TABLE response_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    module_type TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    ended_at TEXT
                );
                CREATE UNIQUE INDEX one_active_response_run
                    ON response_runs(status) WHERE status = 'active';
                CREATE TABLE response_answers (
                    run_id INTEGER NOT NULL,
                    client_id TEXT NOT NULL,
                    participant_name TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (run_id, client_id)
                );
                INSERT INTO response_runs (module_type, prompt, status)
                    VALUES ('truefalse', '기존 응답', 'closed');
                """
            )
            db.commit()
            db.close()

            app = Flask(__name__, instance_path=temp_dir)
            app.config["DATABASE"] = database_path
            init_app(app)
            app.teardown_appcontext(close_db)
            with app.app_context():
                migrated = get_db().execute(
                    "SELECT class_id FROM response_runs WHERE prompt = '기존 응답'"
                ).fetchone()
                index = get_db().execute(
                    "SELECT sql FROM sqlite_master "
                    "WHERE type = 'index' AND name = 'one_active_response_run'"
                ).fetchone()["sql"]

        self.assertEqual(migrated["class_id"], 2)
        self.assertIn("response_runs(class_id)", index)


if __name__ == "__main__":
    unittest.main()
