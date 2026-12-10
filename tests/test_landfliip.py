import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask
from apps.game import landfliip
from apps.game.teams import TeamManager
import routes


class LandfliipRulesTests(unittest.TestCase):
    def setUp(self):
        self.teams = TeamManager(mode="host", team_count=2)
        self.teams.set_participants({"a": "A", "b": "B"})
        self.teams.assign("a", 1)
        self.teams.assign("b", 2)
        self.state_patch = patch.multiple(
            landfliip,
            _teams=self.teams,
            _mode="random",
            _phase="running",
            _configured=True,
            _map_size="small",
            _tile_owners={},
            _first_selections=set(),
            _last_action_at={},
            _game_duration_minutes=landfliip.DEFAULT_DURATION_MINUTES,
            _game_ends_at=None,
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
            patch.object(landfliip, "request", SimpleNamespace(sid="sid-" + client_id)),
            patch.object(
                landfliip.lobby,
                "get_user_by_sid",
                return_value=(client_id, {"class_id": 1}),
            ),
            patch.object(landfliip.time, "monotonic", return_value=at),
            patch.object(landfliip.socketio, "emit"),
        ):
            return landfliip.on_landfliip_tile_claim({"q": q, "r": r})

    def test_each_participant_can_claim_any_first_tile_and_capture_opponents(self):
        self.assertTrue(self.claim("a", 9, 9, 10.0)["ok"])
        self.assertTrue(self.claim("b", 10, 9, 10.1)["ok"])

        result = self.claim("a", 10, 9, 11.1)

        self.assertTrue(result["ok"])
        self.assertEqual(landfliip._tile_owners[(10, 9)], 1)

    def test_later_tiles_must_touch_own_team(self):
        self.assertTrue(self.claim("a", 9, 9, 10.0)["ok"])

        result = self.claim("a", 7, 7, 11.1)

        self.assertFalse(result["ok"])
        self.assertNotIn((7, 7), landfliip._tile_owners)

    def test_tile_claim_rejects_coordinates_outside_hex_map(self):
        result = self.claim("a", 0, 0, 10.0)

        self.assertFalse(result["ok"])
        self.assertNotIn((0, 0), landfliip._tile_owners)

    def test_participant_state_reports_first_tile_selection(self):
        self.assertFalse(
            landfliip._participant_state_locked("a")["has_selected_first_tile"]
        )

        landfliip._first_selections.add("a")

        self.assertTrue(
            landfliip._participant_state_locked("a")["has_selected_first_tile"]
        )

    def test_participant_state_reports_remaining_game_time(self):
        with (
            patch.object(landfliip, "_game_ends_at", 100.0),
            patch.object(landfliip.time, "monotonic", return_value=98.5),
        ):
            state = landfliip._participant_state_locked("a")

        self.assertEqual(state["remaining_ms"], 1500)

    def test_start_uses_selected_duration_for_game_deadline(self):
        landfliip._phase = "setup"
        with (
            patch.object(landfliip, "_is_host", return_value=True),
            patch.object(landfliip.lobby, "get_selected_class_id", return_value=1),
            patch.object(
                landfliip.lobby,
                "online_user_sessions_for_class",
                return_value=[("a", "A", "sid-a"), ("b", "B", "sid-b")],
            ),
            patch.object(landfliip.time, "monotonic", return_value=100.0),
            patch.object(landfliip, "broadcast_team_state"),
            patch.object(landfliip.socketio, "emit"),
            patch.object(landfliip.socketio, "start_background_task") as start_task,
        ):
            result = landfliip.on_landfliip_start(
                {"map_size": "small", "duration_minutes": 3}
            )

        self.assertTrue(result["ok"])
        self.assertEqual(landfliip._game_duration_minutes, 3)
        self.assertEqual(landfliip._game_ends_at, 280.0)
        start_task.assert_called_once_with(landfliip._finish_game_after, 280.0)

    def test_game_finishes_when_duration_expires(self):
        with (
            patch.object(landfliip, "_game_ends_at", 100.0),
            patch.object(landfliip.time, "monotonic", return_value=100.0),
            patch.object(landfliip.socketio, "sleep"),
            patch.object(landfliip, "broadcast_team_state"),
            patch.object(landfliip.socketio, "emit") as emit,
        ):
            landfliip._finish_game_after(100.0)

        self.assertEqual(landfliip._phase, "finished")
        self.assertEqual(
            emit.call_args.args[1],
            {"phase": "finished", "map_size": "small", "remaining_ms": 0},
        )

    def test_each_participant_has_a_one_second_cooldown(self):
        self.assertTrue(self.claim("a", 9, 9, 10.0)["ok"])

        result = self.claim("a", 10, 9, 10.5)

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

        groups = landfliip._seating_team_groups(2, 4, seats, sessions)

        self.assertEqual(groups, [["a", "b", "c"]])

    def test_team_manager_allows_seating_team_counts_above_default_limit(self):
        manager = TeamManager(mode="host", team_count=2, max_team_count=32)
        manager.set_participants({"a": "A"})

        self.assertEqual(manager.configure("host", 9), (True, None))
        self.assertFalse(TeamManager().configure("host", 9)[0])

    def test_team_randomize_accepts_socket_payload(self):
        landfliip._phase = "setup"
        with (
            patch.object(landfliip, "_is_host", return_value=True),
            patch.object(landfliip.lobby, "get_selected_class_id", return_value=1),
            patch.object(
                landfliip.lobby,
                "online_user_sessions_for_class",
                return_value=[("a", "A", "sid-a"), ("b", "B", "sid-b")],
            ),
            patch.object(landfliip, "broadcast_team_state"),
        ):
            result = landfliip.on_landfliip_team_randomize(None)

        self.assertTrue(result["ok"])

    def test_participant_team_choice_is_broadcast_to_host(self):
        landfliip._mode = "participant"
        landfliip._phase = "setup"
        self.teams.configure("participant", 2)
        sessions = [("a", "A", "sid-a"), ("b", "B", "sid-b")]

        with (
            patch.object(landfliip, "request", SimpleNamespace(sid="sid-a")),
            patch.object(
                landfliip.lobby,
                "get_user_by_sid",
                return_value=("a", {"class_id": 1}),
            ),
            patch.object(landfliip.lobby, "get_selected_class_id", return_value=1),
            patch.object(
                landfliip.lobby,
                "online_user_sessions_for_class",
                return_value=sessions,
            ),
            patch.object(landfliip.socketio, "emit") as emit,
        ):
            result = landfliip.on_landfliip_team_choose({"team_id": 2})

        self.assertTrue(result["ok"])
        host_state = next(
            call.args[1]
            for call in emit.call_args_list
            if call.args[0] == "landfliip_host_state"
        )
        self.assertTrue(host_state["ok"])
        self.assertEqual(
            next(
                participant["team_id"]
                for participant in host_state["participants"]
                if participant["id"] == "a"
            ),
            2,
        )

    def test_team_manager_renames_members_without_changing_assignments(self):
        manager = TeamManager(mode="host", team_count=2)
        manager.set_participants({"a": "A"})
        manager.assign("a", 1)

        self.assertTrue(manager.rename_participant("a", "새 이름"))
        self.assertEqual(manager.host_state()["teams"][0]["members"][0]["name"], "새 이름")
        self.assertFalse(manager.rename_participant("missing", "없는 참가자"))


class LandfliipPageTests(unittest.TestCase):
    def test_host_user_and_fragment_pages_include_landfliip_assets(self):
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
            host_page = client.get("/app/landfliip")
            user_page = client.get("/user")
            user_fragment = client.get("/user/app/landfliip")

        self.assertIn(b"js/apps/game/landfliip_host.js", host_page.data)
        self.assertIn(b"js/apps/game/landfliip_map.js", user_page.data)
        self.assertIn(b"js/apps/game/landfliip_user.js", user_page.data)
        self.assertIn(b"landfliip-team-choice", user_fragment.data)


if __name__ == "__main__":
    unittest.main()
