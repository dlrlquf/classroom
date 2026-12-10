import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask
from apps.game import landflip
from apps.game.teams import TeamManager
import routes


class LandflipRulesTests(unittest.TestCase):
    def setUp(self):
        self.teams = TeamManager(mode="host", team_count=2)
        self.teams.set_participants({"a": "A", "b": "B"})
        self.teams.assign("a", 1)
        self.teams.assign("b", 2)
        self.state_patch = patch.multiple(
            landflip,
            _teams=self.teams,
            _mode="random",
            _phase="running",
            _configured=True,
            _map_size="small",
            _tile_owners={},
            _first_selections=set(),
            _last_action_at={},
            _roster={
                "a": {"name": "A", "team_id": 1, "team_name": "1팀"},
                "b": {"name": "B", "team_id": 2, "team_name": "2팀"},
            },
            _game_class_id=1,
        )
        self.state_patch.start()
        self.addCleanup(self.state_patch.stop)

    def claim(self, client_id, q, r, at):
        with (
            patch.object(landflip, "request", SimpleNamespace(sid="sid-" + client_id)),
            patch.object(
                landflip.lobby,
                "get_user_by_sid",
                return_value=(client_id, {"class_id": 1}),
            ),
            patch.object(landflip.time, "monotonic", return_value=at),
            patch.object(landflip.socketio, "emit"),
        ):
            return landflip.on_landflip_tile_claim({"q": q, "r": r})

    def test_each_participant_can_claim_any_first_tile_and_capture_opponents(self):
        self.assertTrue(self.claim("a", 0, 0, 10.0)["ok"])
        self.assertTrue(self.claim("b", 1, 0, 10.1)["ok"])

        result = self.claim("a", 1, 0, 11.1)

        self.assertTrue(result["ok"])
        self.assertEqual(landflip._tile_owners[(1, 0)], 1)

    def test_later_tiles_must_touch_own_team(self):
        self.assertTrue(self.claim("a", 0, 0, 10.0)["ok"])

        result = self.claim("a", 4, 4, 11.1)

        self.assertFalse(result["ok"])
        self.assertNotIn((4, 4), landflip._tile_owners)

    def test_each_participant_has_a_one_second_cooldown(self):
        self.assertTrue(self.claim("a", 0, 0, 10.0)["ok"])

        result = self.claim("a", 1, 0, 10.5)

        self.assertFalse(result["ok"])
        self.assertEqual(result["retry_after_ms"], 500)

    def test_seating_groups_only_include_blocks_with_three_or_four_online_users(self):
        seats = [
            {"seat_order": order, "student_name": name}
            for order, name in enumerate(("A", "B", "C", "D", "E", "F", "G", "H"))
        ]
        sessions = [
            ("a", "A", "sid-a"),
            ("b", "B", "sid-b"),
            ("c", "C", "sid-c"),
            ("e", "E", "sid-e"),
            ("f", "F", "sid-f"),
        ]

        groups = landflip._seating_team_groups(2, 4, seats, sessions)

        self.assertEqual(groups, [["a", "b", "c"]])

    def test_team_manager_allows_seating_team_counts_above_default_limit(self):
        manager = TeamManager(mode="host", team_count=2, max_team_count=32)
        manager.set_participants({"a": "A"})

        self.assertEqual(manager.configure("host", 9), (True, None))
        self.assertFalse(TeamManager().configure("host", 9)[0])

    def test_team_manager_renames_members_without_changing_assignments(self):
        manager = TeamManager(mode="host", team_count=2)
        manager.set_participants({"a": "A"})
        manager.assign("a", 1)

        self.assertTrue(manager.rename_participant("a", "새 이름"))
        self.assertEqual(manager.host_state()["teams"][0]["members"][0]["name"], "새 이름")
        self.assertFalse(manager.rename_participant("missing", "없는 참가자"))

    def test_participants_can_choose_a_team_with_more_than_four_members(self):
        sessions = [(str(i), f"User {i}", f"sid-{i}") for i in range(6)]
        teams = TeamManager(mode="participant", team_count=2)
        teams.set_participants({client_id: name for client_id, name, _ in sessions})
        for client_id, _, _ in sessions[:4]:
            teams.choose_team(client_id, 1)

        with (
            patch.object(landflip, "_teams", teams),
            patch.object(landflip, "_mode", "participant"),
            patch.object(landflip, "_phase", "setup"),
            patch.object(landflip, "_game_class_id", 1),
            patch.object(landflip, "request", SimpleNamespace(sid="sid-4")),
            patch.object(landflip.lobby, "get_user_by_sid", return_value=("4", {"class_id": 1})),
            patch.object(landflip.lobby, "online_user_sessions_for_class", return_value=sessions),
            patch.object(landflip, "broadcast_team_state"),
        ):
            result = landflip.on_landflip_team_choose({"team_id": 1})
            self.assertTrue(result["ok"])
            self.assertEqual(result["team"]["id"], 1)
            self.assertEqual(len(result["team"]["members"]), 5)
            self.assertFalse(landflip.on_landflip_team_choose({"team_id": 3})["ok"])


class LandflipTimerTests(unittest.TestCase):
    def test_start_applies_selected_duration_and_schedules_server_timer(self):
        teams = TeamManager(mode="host", team_count=2)
        teams.set_participants({"a": "A", "b": "B"})
        teams.assign("a", 1)
        teams.assign("b", 2)
        sessions = [
            ("a", "A", "sid-a"),
            ("b", "B", "sid-b"),
        ]
        with (
            patch.object(landflip, "_is_host", return_value=True),
            patch.object(landflip.lobby, "get_selected_class_id", return_value=1),
            patch.object(
                landflip.lobby,
                "online_user_sessions_for_class",
                return_value=sessions,
            ),
            patch.object(landflip, "_teams", teams),
            patch.object(landflip, "_phase", "setup"),
            patch.object(landflip, "_configured", True),
            patch.object(landflip, "_game_class_id", 1),
            patch.object(landflip, "_round_id", 0),
            patch.object(landflip, "_round_duration_seconds", 60),
            patch.object(landflip, "_ends_at", None),
            patch.object(landflip, "_tile_owners", {}),
            patch.object(landflip, "_first_selections", set()),
            patch.object(landflip, "_last_action_at", {}),
            patch.object(landflip, "_roster", {}),
            patch.object(landflip.time, "time", return_value=100),
            patch.object(landflip, "broadcast_team_state"),
            patch.object(landflip.socketio, "emit"),
            patch.object(landflip.socketio, "start_background_task") as start_task,
        ):
            result = landflip.on_landflip_start({
                "map_size": "small",
                "round_duration_seconds": 90,
            })

            self.assertTrue(result["ok"])
            self.assertEqual(landflip._round_duration_seconds, 90)
            self.assertEqual(landflip._ends_at, 190000)
            start_task.assert_called_once_with(
                landflip._run_round_timer,
                1,
                90,
            )

    def test_round_timer_finishes_active_game(self):
        with (
            patch.object(landflip, "_phase", "running"),
            patch.object(landflip, "_round_id", 7),
            patch.object(landflip, "_map_size", "small"),
            patch.object(landflip, "_round_duration_seconds", 45),
            patch.object(landflip, "_ends_at", 45000),
            patch.object(landflip.socketio, "sleep") as sleep,
            patch.object(landflip.socketio, "emit") as emit,
        ):
            landflip._run_round_timer(7, 45)

            self.assertEqual(landflip._phase, "finished")
            sleep.assert_called_once_with(45)
            emit.assert_called_once_with(
                "landflip_game_state",
                {
                    "phase": "finished",
                    "map_size": "small",
                    "round_duration_seconds": 45,
                    "ends_at": 45000,
                },
                to=landflip.GAME_ROOM,
            )

    def test_stale_round_timer_does_not_finish_new_game(self):
        with (
            patch.object(landflip, "_phase", "running"),
            patch.object(landflip, "_round_id", 8),
            patch.object(landflip.socketio, "sleep"),
            patch.object(landflip.socketio, "emit") as emit,
        ):
            landflip._run_round_timer(7, 45)

            self.assertEqual(landflip._phase, "running")
            emit.assert_not_called()

    def test_start_rejects_invalid_duration(self):
        with patch.object(landflip, "_is_host", return_value=True):
            result = landflip.on_landflip_start({
                "map_size": "small",
                "round_duration_seconds": True,
            })

        self.assertFalse(result["ok"])
        self.assertIn("게임 시간", result["message"])


class LandflipPageTests(unittest.TestCase):
    def test_host_user_and_fragment_pages_include_landflip_assets(self):
        project_root = Path(__file__).resolve().parents[1]
        app = Flask(
            __name__,
            template_folder=str(project_root / "templates"),
            static_folder=str(project_root / "static"),
        )
        app.register_blueprint(routes.bp)
        from apps.game import landgrab

        app.register_blueprint(landgrab.bp)
        with (
            patch("routes._is_admin_ip_allowed", return_value=True),
            patch("routes.is_class_started", return_value=True),
            patch("routes.set_active_app"),
            patch(
                "routes._make_join_info",
                return_value={"join_url": None, "qr_code": None},
            ),
            app.test_client() as client,
        ):
            host_page = client.get("/app/landflip")
            user_page = client.get("/user")
            user_fragment = client.get("/user/app/landflip")

        self.assertEqual(host_page.status_code, 200)
        self.assertEqual(user_page.status_code, 200)
        self.assertEqual(user_fragment.status_code, 200)
        self.assertIn(b"js/apps/game/landflip_map.js", host_page.data)
        self.assertIn(b"js/apps/game/landflip_host.js", host_page.data)
        self.assertIn(b"js/apps/game/landflip_map.js", user_page.data)
        self.assertIn(b"js/apps/game/landflip_user.js", user_page.data)
        self.assertIn(b"landflip-team-choice", user_fragment.data)
        self.assertIn(b"landflip-round-duration", host_page.data)
        self.assertIn(b"landflip-user-round-timer", user_fragment.data)


if __name__ == "__main__":
    unittest.main()
