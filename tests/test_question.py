import os
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from flask import Flask

import lobby
from apps.classroom import question
import routes
from database import close_db, get_db, init_app


class QuestionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = Flask(__name__)
        self.app.config["DATABASE"] = os.path.join(
            self.temp_dir.name, "question.sqlite3"
        )
        self.app.teardown_appcontext(close_db)
        with self.app.app_context():
            db = get_db()
            db.executescript(
                """
                CREATE TABLE seating_classes (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL
                );
                CREATE TABLE settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE question_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    class_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    is_active INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    class_id INTEGER NOT NULL,
                    session_id INTEGER,
                    client_id TEXT NOT NULL,
                    participant_name TEXT NOT NULL,
                    question TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO seating_classes (id, name) VALUES (1, '1반');
                INSERT INTO question_sessions (id, class_id, name, is_active)
                    VALUES (1, 1, '1교시', 1);
                """
            )
            db.commit()
        self.addCleanup(self.temp_dir.cleanup)

    def test_user_can_join_before_class_starts(self):
        users = {}
        with (
            self.app.test_request_context(),
            patch.multiple(
                lobby,
                _class_started=False,
                _selected_class_id=1,
                _users=users,
            ),
            patch.object(lobby, "request", SimpleNamespace(sid="user-sid")),
            patch("lobby.events.join_game", return_value=None),
            patch("lobby._broadcast_participants"),
            patch("apps.classroom.truefalse.broadcast_state"),
            patch("apps.game.crafting.broadcast_state"),
        ):
            result = lobby.on_user_join(
                {
                    "code": lobby.get_code(),
                    "name": "홍길동",
                    "client_id": "1234567890123456",
                }
            )

        self.assertTrue(result["ok"])
        self.assertIsNone(users["1234567890123456"]["class_id"])

    def test_host_can_request_name_change_from_online_participant(self):
        client_id = "1234567890123456"
        users = {
            client_id: {
                "name": "홍길동",
                "sid": "user-sid",
                "online": True,
            }
        }
        requests = set()
        with (
            patch.object(lobby, "_users", users),
            patch.object(lobby, "_name_change_requests", requests),
            patch("routes._is_admin_ip_allowed", return_value=True),
            patch("lobby.socketio.emit") as emit,
        ):
            result = lobby.on_participant_name_change_request(
                {"client_id": client_id}
            )

        self.assertEqual(result, {"ok": True})
        self.assertIn(client_id, requests)
        emit.assert_called_once_with(
            "name_change_requested",
            {"current_name": "홍길동"},
            to="user-sid",
        )

    def test_requested_participant_can_change_name(self):
        client_id = "1234567890123456"
        user = {
            "name": "홍길동",
            "sid": "user-sid",
            "online": True,
            "class_id": 1,
        }
        users = {client_id: user}
        requests = {client_id}
        with (
            self.app.test_request_context(),
            patch.object(lobby, "_users", users),
            patch.object(lobby, "_name_change_requests", requests),
            patch.object(lobby, "request", SimpleNamespace(sid="user-sid")),
            patch("lobby.events.rename_player") as rename_player,
            patch("lobby._broadcast_participants") as broadcast_participants,
            patch("apps.classroom.truefalse.broadcast_state") as truefalse_broadcast,
            patch("apps.game.crafting.rename_participant") as crafting_rename,
            patch("apps.classroom.resource_finder.rename_participant") as resource_rename,
            patch("landgrab.rename_player") as landgrab_rename,
        ):
            result = lobby.on_participant_change_name({"name": "새이름"})

        self.assertEqual(
            result,
            {"ok": True, "name": "새이름", "previous_name": "홍길동"},
        )
        self.assertEqual(user["name"], "새이름")
        self.assertNotIn(client_id, requests)
        rename_player.assert_called_once_with("user-sid", "새이름")
        broadcast_participants.assert_called_once_with()
        truefalse_broadcast.assert_called_once_with()
        crafting_rename.assert_called_once_with(client_id, "새이름")
        resource_rename.assert_called_once_with(client_id, "새이름")
        landgrab_rename.assert_called_once_with(client_id, "새이름")

    def test_name_change_requires_host_request_and_unique_name(self):
        client_id = "1234567890123456"
        user = {
            "name": "홍길동",
            "sid": "user-sid",
            "online": True,
            "class_id": 1,
        }
        users = {
            client_id: user,
            "6543210987654321": {
                "name": "다른참가자",
                "sid": "other-sid",
                "online": True,
                "class_id": 1,
            },
        }
        requests = set()
        with (
            self.app.test_request_context(),
            patch.object(lobby, "_users", users),
            patch.object(lobby, "_name_change_requests", requests),
            patch.object(lobby, "request", SimpleNamespace(sid="user-sid")),
        ):
            not_requested = lobby.on_participant_change_name({"name": "새이름"})
            requests.add(client_id)
            duplicate = lobby.on_participant_change_name(
                {"name": "다른참가자"}
            )

        self.assertFalse(not_requested["ok"])
        self.assertFalse(duplicate["ok"])
        self.assertEqual(user["name"], "홍길동")
        self.assertIn(client_id, requests)

    def test_host_can_kick_participant_and_revoke_admin_access(self):
        client_id = "1234567890123456"
        user = {
            "name": "홍길동",
            "sid": "user-sid",
            "online": True,
            "admin_token": "admin-token",
        }
        users = {client_id: user}
        requests = {client_id}
        with (
            patch.object(lobby, "_users", users),
            patch.object(lobby, "_name_change_requests", requests),
            patch.object(lobby, "_admin_client_id", client_id),
            patch("routes._is_admin_ip_allowed", return_value=True),
            patch("lobby.socketio.emit") as emit,
            patch.object(
                lobby.socketio,
                "server",
                SimpleNamespace(disconnect=Mock()),
            ) as socketio_server,
            patch("lobby._broadcast_participants") as broadcast_participants,
            patch("apps.classroom.truefalse.broadcast_state") as truefalse_broadcast,
            patch("apps.game.crafting.broadcast_state") as crafting_broadcast,
        ):
            result = lobby.on_participant_kick({"client_id": client_id})
            admin_client_id = lobby._admin_client_id

        self.assertEqual(result, {"ok": True})
        self.assertFalse(user["online"])
        self.assertNotIn("admin_token", user)
        self.assertNotIn(client_id, requests)
        self.assertIsNone(admin_client_id)
        emit.assert_called_once_with("participant_kicked", to="user-sid")
        socketio_server.disconnect.assert_called_once_with("user-sid")
        broadcast_participants.assert_called_once_with()
        truefalse_broadcast.assert_called_once_with()
        crafting_broadcast.assert_called_once_with()

    def test_class_start_grants_admin_to_selected_online_participant(self):
        client_id = "1234567890123456"
        users = {
            client_id: {
                "name": "홍길동",
                "sid": "user-sid",
                "online": True,
                "class_id": None,
            }
        }
        with (
            self.app.app_context(),
            self.app.test_request_context(),
            patch.multiple(
                lobby,
                _class_started=False,
                _selected_class_id=None,
                _admin_client_id=None,
                _host_view_path=None,
                _users=users,
                _active_app=None,
            ),
            patch("routes._is_admin_ip_allowed", return_value=True),
            patch.object(lobby, "request", SimpleNamespace(sid="host-sid")),
            patch("lobby.events.join_game", return_value=None),
            patch("lobby.socketio.emit") as emit,
        ):
            result = lobby.on_lobby_start_class(
                {"class_id": 1, "admin_client_id": client_id}
            )
            token = users[client_id]["admin_token"]
            self.assertTrue(lobby.is_admin_session(client_id, token))
            self.assertFalse(lobby.is_admin_session(client_id, "invalid"))
            self.assertEqual(lobby.get_host_view_path(), "/admin-home")

        self.assertTrue(result["ok"])
        self.assertIn(
            ("admin_granted", {"token": token}),
            [call.args[:2] for call in emit.call_args_list],
        )

    def test_admin_participant_setting_grants_admin_immediately(self):
        client_id = "1234567890123456"
        users = {
            "old-admin": {
                "name": "이전 관리자",
                "sid": "old-sid",
                "online": True,
                "admin_token": "old-token",
            },
            client_id: {
                "name": "홍길동",
                "sid": "user-sid",
                "online": True,
            },
        }
        with (
            patch.multiple(
                lobby,
                _class_started=True,
                _admin_client_id="old-admin",
                _users=users,
            ),
            patch("routes._is_admin_ip_allowed", return_value=True),
            patch.object(lobby, "request", SimpleNamespace(sid="host-sid")),
            patch("lobby.socketio.emit") as emit,
        ):
            result = lobby.on_lobby_set_admin_participant(
                {"admin_client_id": client_id}
            )

        self.assertEqual(
            result,
            {
                "ok": True,
                "admin_client_id": client_id,
                "class_started": True,
            },
        )
        self.assertNotIn("admin_token", users["old-admin"])
        self.assertIn("admin_token", users[client_id])
        emit.assert_called_once_with(
            "admin_granted",
            {"token": users[client_id]["admin_token"]},
            to="user-sid",
        )

    def test_admin_participant_setting_before_start_is_saved(self):
        client_id = "1234567890123456"
        users = {
            client_id: {
                "name": "홍길동",
                "sid": "user-sid",
                "online": True,
            }
        }
        with (
            patch.multiple(
                lobby,
                _class_started=False,
                _admin_client_id=None,
                _users=users,
            ),
            patch("routes._is_admin_ip_allowed", return_value=True),
            patch.object(lobby, "request", SimpleNamespace(sid="host-sid")),
            patch("lobby.socketio.emit") as emit,
        ):
            result = lobby.on_lobby_set_admin_participant(
                {"admin_client_id": client_id}
            )
            self.assertEqual(lobby._admin_client_id, client_id)

        self.assertTrue(result["ok"])
        emit.assert_not_called()

    def test_class_stop_event_ends_session_and_clears_active_app(self):
        with (
            patch("routes._is_admin_ip_allowed", return_value=True),
            patch.object(lobby, "is_class_started", return_value=True),
            patch.object(lobby, "stop_class") as stop,
            patch.object(lobby, "set_active_app") as set_active_app,
            patch.object(lobby, "request", SimpleNamespace(sid="host-sid")),
        ):
            result = lobby.on_lobby_stop_class({})

        self.assertEqual(result, {"ok": True, "class_started": False})
        stop.assert_called_once_with(skip_sid="host-sid")
        set_active_app.assert_called_once_with(None)

    def test_stop_class_skips_requesting_host_until_acknowledged(self):
        state = patch.multiple(
            lobby,
            _class_started=True,
            _host_view_path="/admin-home",
            _users={},
        )
        state.start()
        self.addCleanup(state.stop)
        with (
            patch("lobby.socketio.emit") as emit,
            patch("lobby._broadcast_participants"),
        ):
            lobby.stop_class(skip_sid="host-sid")

        emit.assert_any_call(
            "host_view_changed",
            {"path": "/"},
            room="hosts",
            skip_sid="host-sid",
        )

    def test_opening_home_does_not_end_the_class(self):
        with (
            self.app.test_request_context("/"),
            patch("routes.render_template", return_value="home"),
            patch("lobby.get_class_list", return_value=[]),
            patch("lobby.get_selected_class", return_value=None),
            patch("lobby.stop_class") as stop,
            patch("routes.set_active_app") as set_active_app,
        ):
            result = routes.home()

        self.assertEqual(result, "home")
        stop.assert_not_called()
        set_active_app.assert_not_called()

    def test_question_is_saved_to_active_session(self):
        with (
            self.app.test_request_context(),
            patch.object(question, "request", SimpleNamespace(sid="user-sid")),
            patch(
                "apps.classroom.question.lobby.get_user_by_sid",
                return_value=(
                    "device-id",
                    {"name": "홍길동", "sid": "user-sid", "class_id": 1},
                ),
            ),
            patch("apps.classroom.question.lobby.get_selected_class_id", return_value=1),
            patch("apps.classroom.question.socketio.emit") as emit,
        ):
            result = question.on_ask_question(
                {"question": "  이 단원은 다시 설명해 주실 수 있나요?  "}
            )
            row = get_db().execute(
                "SELECT class_id, session_id, client_id, participant_name, question "
                "FROM questions"
            ).fetchone()

        self.assertTrue(result["ok"])
        self.assertEqual(result["session"]["name"], "1교시")
        self.assertEqual(
            dict(row),
            {
                "class_id": 1,
                "session_id": 1,
                "client_id": "device-id",
                "participant_name": "홍길동",
                "question": "이 단원은 다시 설명해 주실 수 있나요?",
            },
        )
        emitted = emit.call_args.args[1]
        self.assertEqual(emitted["session_id"], 1)
        self.assertEqual(emitted["question"]["name"], "홍길동")
        self.assertTrue(emitted["question"]["saved"])
        self.assertNotIn("client_id", emitted["question"])

    def test_question_is_rejected_when_no_session_is_active(self):
        with self.app.app_context():
            get_db().execute(
                "UPDATE question_sessions SET is_active = 0 WHERE class_id = 1"
            )
            get_db().commit()

        with (
            self.app.test_request_context(),
            patch.object(question, "request", SimpleNamespace(sid="user-sid")),
            patch(
                "apps.classroom.question.lobby.get_user_by_sid",
                return_value=(
                    "device-id",
                    {"name": "홍길동", "sid": "user-sid", "class_id": 1},
                ),
            ),
            patch("apps.classroom.question.lobby.get_selected_class_id", return_value=1),
        ):
            result = question.on_ask_question({"question": "질문"})

        self.assertFalse(result["ok"])
        self.assertIn("세션을 열지 않았습니다", result["message"])

    def test_host_can_create_and_select_question_sessions(self):
        with self.app.app_context():
            get_db().execute(
                "INSERT INTO question_sessions (class_id, name) VALUES (1, '2교시')"
            )
            get_db().commit()

        with (
            self.app.test_request_context(),
            patch.object(question, "_is_host", return_value=True),
            patch(
                "apps.classroom.question.lobby.get_selected_class",
                return_value={"id": 1, "name": "1반"},
            ),
            patch("apps.classroom.question.socketio.emit"),
        ):
            created = question.on_create_question_session({"name": "  정리 시간  "})
            selected = question.on_select_question_session({"session_id": 2})

        self.assertEqual(created["active_session"]["name"], "정리 시간")
        self.assertEqual(selected["active_session"]["name"], "2교시")
        with self.app.app_context():
            active = get_db().execute(
                "SELECT name FROM question_sessions "
                "WHERE class_id = 1 AND is_active = 1"
            ).fetchone()
        self.assertEqual(active["name"], "2교시")

    def test_session_selection_rejects_sessions_from_another_class(self):
        with self.app.app_context():
            db = get_db()
            db.execute("INSERT INTO seating_classes (id, name) VALUES (2, '2반')")
            db.execute(
                "INSERT INTO question_sessions (id, class_id, name) "
                "VALUES (2, 2, '다른 반')"
            )
            db.commit()

        with (
            self.app.test_request_context(),
            patch.object(question, "_is_host", return_value=True),
            patch(
                "apps.classroom.question.lobby.get_selected_class",
                return_value={"id": 1, "name": "1반"},
            ),
        ):
            result = question.on_select_question_session({"session_id": 2})

        self.assertFalse(result["ok"])
        self.assertIn("찾을 수 없습니다", result["message"])

    def test_existing_questions_are_migrated_into_legacy_session(self):
        legacy_path = os.path.join(self.temp_dir.name, "legacy.sqlite3")
        legacy_db = sqlite3.connect(legacy_path)
        legacy_db.executescript(
            """
            CREATE TABLE seating_classes (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            );
            INSERT INTO seating_classes (id, name) VALUES (1, '1반');
            CREATE TABLE questions (
                id INTEGER PRIMARY KEY,
                class_id INTEGER NOT NULL,
                client_id TEXT NOT NULL,
                participant_name TEXT NOT NULL,
                question TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO questions
                (id, class_id, client_id, participant_name, question)
                VALUES (1, 1, 'device-id', '홍길동', '이전 질문');
            """
        )
        legacy_db.close()
        legacy_app = Flask(__name__)
        legacy_app.instance_path = self.temp_dir.name
        legacy_app.config["DATABASE"] = legacy_path
        init_app(legacy_app)

        with legacy_app.app_context():
            row = get_db().execute(
                "SELECT questions.question, question_sessions.name, "
                "questions.session_id "
                "FROM questions JOIN question_sessions "
                "ON question_sessions.id = questions.session_id"
            ).fetchone()

        self.assertEqual(row["question"], "이전 질문")
        self.assertEqual(row["name"], "기존 질문")
        self.assertEqual(row["session_id"], 1)

    def test_questions_are_grouped_by_participant(self):
        questions = [
            {"name": "홍길동", "question": "첫 질문", "saved": True},
            {"name": "김영희", "question": "다른 질문", "saved": True},
            {"name": "홍길동", "question": "두 번째 질문", "saved": True},
        ]

        grouped = question._participants_for_questions(questions)

        self.assertEqual(
            [participant["name"] for participant in grouped],
            ["홍길동", "김영희"],
        )
        self.assertEqual(
            [item["question"] for item in grouped[0]["questions"]],
            ["첫 질문", "두 번째 질문"],
        )


if __name__ == "__main__":
    unittest.main()
