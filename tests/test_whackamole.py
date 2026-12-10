from contextlib import ExitStack
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from apps.game import whackamole


class WhackamoleEventsTests(unittest.TestCase):
    def _simulate_30_player_competition(self, mode):
        sessions = [
            (f"player-{index:02}", f"Player {index:02}", f"sid-{index:02}")
            for index in range(30)
        ]
        reset_state = {
            "_phase": "waiting",
            "_game_id": 0,
            "_current_round": 0,
            "_game_completed": False,
            "_competition_mode": "league",
            "_competition_game_count": 5,
            "_competition_game_number": 1,
            "_tournament_round_number": 1,
            "_tournament_total_rounds": 0,
            "_round_deadline": None,
            "_ends_at": None,
            "_assignments": {},
            "_rooms": [],
            "_unpaired": [],
            "_room_states": {},
            "_stunned_until": {},
            "_scores": {},
            "_match_scores": {},
            "_match_hits": {},
            "_match_mole_exposure_ms": {},
            "_total_hits": {},
            "_total_mole_exposure_ms": {},
            "_all_participants": [],
            "_league_schedule": [],
            "_league_history": [],
            "_tournament_survivors": [],
            "_tournament_byes": [],
            "_tournament_history": [],
            "_competition_winner": None,
        }

        with ExitStack() as stack:
            for name, value in reset_state.items():
                stack.enter_context(patch.object(whackamole, name, value))
            stack.enter_context(patch.object(
                whackamole,
                "_is_host",
                return_value=True,
            ))
            stack.enter_context(patch.object(
                whackamole.lobby,
                "online_user_sessions",
                return_value=sessions,
            ))
            stack.enter_context(patch.object(
                whackamole.lobby,
                "is_admin_sid",
                return_value=False,
            ))
            stack.enter_context(patch("apps.game.whackamole.random.shuffle"))
            stack.enter_context(patch(
                "apps.game.whackamole.random.randrange",
                return_value=0,
            ))
            stack.enter_context(patch("apps.game.whackamole.join_room"))
            stack.enter_context(patch.object(
                whackamole.socketio,
                "server",
                SimpleNamespace(enter_room=Mock(), leave_room=Mock()),
            ))
            stack.enter_context(patch("apps.game.whackamole.socketio.emit"))
            stack.enter_context(patch(
                "apps.game.whackamole.socketio.start_background_task"
            ))

            def award_match_scores(_delay):
                if whackamole._current_round != 2:
                    return
                for index, participant in enumerate(
                    whackamole._all_participants
                ):
                    client_id = participant["client_id"]
                    points = 1000 if client_id == "player-00" else 1
                    whackamole._scores[client_id] += (
                        points * whackamole.SCORE_UNITS_PER_POINT
                    )

                for room in whackamole._rooms:
                    ids = [
                        member["client_id"]
                        for member in room["members"]
                    ]
                    winner_id = (
                        "player-00"
                        if "player-00" in ids
                        else ids[0]
                    )
                    loser_id = next(
                        client_id
                        for client_id in ids
                        if client_id != winner_id
                    )
                    whackamole._match_scores[winner_id] = (
                        100 * whackamole.SCORE_UNITS_PER_POINT
                    )
                    whackamole._match_scores[loser_id] = 0

            stack.enter_context(patch(
                "apps.game.whackamole.socketio.sleep",
                side_effect=award_match_scores,
            ))
            result = whackamole.on_whackamole_start({
                "competition_mode": mode,
                "competition_game_count": 5,
                "round_duration_seconds": 10,
            })
            self.assertTrue(result["ok"])
            whackamole._run_round_timer(1)
            return whackamole._state_locked()

    def test_30_player_league_produces_expected_winner_and_standings(self):
        state = self._simulate_30_player_competition("league")

        self.assertEqual(state["winner"], "Player 00")
        self.assertEqual(state["phase"], "ended")
        self.assertEqual(len(state["league_history"]), 5)
        self.assertEqual(len(state["league_standings"]), 30)
        self.assertEqual(state["league_standings"][0]["name"], "Player 00")
        self.assertEqual(state["league_standings"][0]["wins"], 5)
        opponents = set()
        for game in state["league_history"]:
            for match in game["matches"]:
                names = [player["name"] for player in match["players"]]
                if "Player 00" in names:
                    opponents.update(set(names) - {"Player 00"})
        self.assertEqual(len(opponents), 5)

    def test_30_player_tournament_produces_expected_champion(self):
        state = self._simulate_30_player_competition("tournament")

        self.assertEqual(state["winner"], "Player 00")
        self.assertEqual(state["phase"], "ended")
        self.assertEqual(
            [len(round_state["matches"]) for round_state in state["tournament_bracket"]],
            [14, 8, 4, 2, 1],
        )
        self.assertEqual(
            [len(round_state["byes"]) for round_state in state["tournament_bracket"]],
            [2, 0, 0, 0, 0],
        )

    def test_league_schedule_pairs_every_opponent_once(self):
        schedule = whackamole._build_league_schedule(
            ["one", "two", "three", "four"]
        )
        pairs = [
            tuple(sorted(pair))
            for match in schedule
            for pair in match["pairs"]
        ]

        self.assertEqual(len(schedule), 3)
        self.assertEqual(len(pairs), 6)
        self.assertEqual(len(set(pairs)), 6)

    def test_tournament_pairings_assign_byes_to_reach_power_of_two(self):
        pairs, byes = whackamole._make_tournament_pairings(
            ["one", "two", "three", "four", "five"]
        )

        self.assertEqual(len(pairs), 1)
        self.assertEqual(len(byes), 3)
        paired_players = [player for pair in pairs for player in pair]
        self.assertEqual(
            set(byes + paired_players),
            {"one", "two", "three", "four", "five"},
        )

    def test_scoring_tracks_visible_unstunned_mole_and_hidden_hammer_time(self):
        room = {
            "id": "room-1",
            "members": [
                {"client_id": "mole", "role": "mole"},
                {"client_id": "hammer", "role": "hammer"},
            ],
        }
        room_state = {
            "mole_visible": True,
            "mole_hole_index": 3,
            "mole_visible_since_ms": 1000,
            "mole_hide_pending": False,
            "mole_hide_token": 1,
            "mole_stunned": False,
            "mole_stunned_until_ms": None,
            "last_swing": None,
            "last_signal": "mole_out",
            "last_actor": "Mole",
            "last_signal_time_ms": 0,
            "last_hole_index": 3,
            "score_updated_at_ms": 1000,
        }
        scores = {"mole": 0, "hammer": 0}
        with (
            patch.object(whackamole, "_phase", "playing"),
            patch.object(whackamole, "_rooms", [room]),
            patch.object(whackamole, "_room_states", {"room-1": room_state}),
            patch.object(whackamole, "_scores", scores),
        ):
            whackamole._update_room_score_locked("room-1", now_ms=2000)
            room_state["mole_stunned"] = True
            whackamole._update_room_score_locked("room-1", now_ms=3000)
            room_state["mole_visible"] = False
            room_state["mole_stunned"] = False
            whackamole._update_room_score_locked("room-1", now_ms=4000)

        self.assertEqual(scores["mole"], 10_000)
        self.assertEqual(scores["hammer"], 1_000)

    def test_four_participants_are_divided_into_two_rooms(self):
        sessions = [
            ("one", "One", "sid-one"),
            ("two", "Two", "sid-two"),
            ("three", "Three", "sid-three"),
            ("four", "Four", "sid-four"),
        ]
        with (
            patch.object(whackamole, "_is_host", return_value=True),
            patch.object(whackamole, "_phase", "waiting"),
            patch.object(whackamole, "_game_id", 0),
            patch.object(whackamole, "_current_round", 0),
            patch.object(whackamole, "_assignments", {}),
            patch.object(whackamole, "_rooms", []),
            patch.object(whackamole, "_unpaired", []),
            patch.object(whackamole, "_room_states", {}),
            patch.object(whackamole, "_stunned_until", {}),
            patch.object(
                whackamole.lobby,
                "online_user_sessions",
                return_value=sessions,
            ),
            patch.object(whackamole.lobby, "is_admin_sid", return_value=False),
            patch("apps.game.whackamole.random.shuffle"),
            patch(
                "apps.game.whackamole.random.randrange",
                side_effect=[0, 1],
            ),
            patch("apps.game.whackamole.join_room") as join_room,
            patch("apps.game.whackamole.socketio.emit") as emit,
            patch("apps.game.whackamole.socketio.start_background_task"),
        ):
            result = whackamole.on_whackamole_start(
                {"round_duration_seconds": 10}
            )

        self.assertTrue(result["ok"])
        self.assertEqual(len(result["rooms"]), 2)
        self.assertEqual(
            {member["client_id"] for room in result["rooms"] for member in room["members"]},
            {"one", "two", "three", "four"},
        )
        self.assertTrue(
            all(
                len(room["members"]) == 2
                and {member["role"] for member in room["members"]}
                == {"mole", "hammer"}
                for room in result["rooms"]
            )
        )
        self.assertEqual(join_room.call_count, 4)
        self.assertEqual(
            sum(call.args[0] == "whackamole_started" for call in emit.call_args_list),
            4,
        )
        self.assertEqual(result["minimum_mole_exposure_ms"], 300)

    def test_start_rejects_minimum_mole_exposure_outside_tenths(self):
        with patch.object(whackamole, "_is_host", return_value=True):
            for value in (0.05, 0.25, 1.1):
                with self.subTest(value=value):
                    result = whackamole.on_whackamole_start({
                        "round_duration_seconds": 10,
                        "minimum_mole_exposure_seconds": value,
                    })

                    self.assertFalse(result["ok"])
                    self.assertIn("0.1초부터 1초", result["message"])

    def test_host_pairs_online_users_and_assigns_odd_user_a_bye(self):
        sessions = [
            ("one", "One", "sid-one"),
            ("two", "Two", "sid-two"),
            ("three", "Three", "sid-three"),
            ("host", "Host", "sid-host"),
        ]
        with (
            patch.object(whackamole, "_is_host", return_value=True),
            patch.object(whackamole, "_phase", "waiting"),
            patch.object(whackamole, "_game_id", 0),
            patch.object(whackamole, "_current_round", 0),
            patch.object(whackamole, "_assignments", {}),
            patch.object(whackamole, "_rooms", []),
            patch.object(whackamole, "_unpaired", []),
            patch.object(whackamole, "_room_states", {}),
            patch.object(whackamole, "_stunned_until", {}),
            patch.object(
                whackamole.lobby, "online_user_sessions", return_value=sessions
            ),
            patch.object(
                whackamole.lobby,
                "is_admin_sid",
                side_effect=lambda sid: sid == "sid-host",
            ),
            patch("apps.game.whackamole.random.shuffle"),
            patch("apps.game.whackamole.random.randrange", return_value=0),
            patch("apps.game.whackamole.join_room") as join_room,
            patch("apps.game.whackamole.socketio.emit") as emit,
            patch("apps.game.whackamole.socketio.start_background_task"),
        ):
            started = whackamole.on_whackamole_start(
                {"round_duration_seconds": 30}
            )

        self.assertTrue(started["ok"])
        self.assertEqual(
            started["rooms"],
            [{
                "id": "whackamole_1_1",
                "members": [
                    {
                        "client_id": "one",
                        "name": "One",
                        "role": "mole",
                        "score": 0.0,
                        "match_score": 0.0,
                    },
                    {
                        "client_id": "two",
                        "name": "Two",
                        "role": "hammer",
                        "score": 0.0,
                        "match_score": 0.0,
                    },
                ],
                "winner": None,
                "state": {
                    "mole_visible": False,
                    "mole_hole_index": None,
                    "mole_visible_since_ms": None,
                    "mole_hide_pending": False,
                    "mole_hide_token": 0,
                    "mole_stunned": False,
                    "mole_stunned_until_ms": None,
                    "last_swing": None,
                    "last_signal": None,
                    "last_actor": None,
                    "last_signal_time_ms": None,
                    "last_hole_index": None,
                    "hammer_stun_remaining_ms": 0,
                    "mole_stun_remaining_ms": 0,
                },
            }],
        )
        self.assertEqual(started["minimum_mole_exposure_ms"], 300)
        self.assertEqual(started["unpaired"], [{
            "client_id": "three",
            "name": "Three",
            "status": "부전승",
        }])
        self.assertEqual(join_room.call_count, 2)
        start_events = [
            call for call in emit.call_args_list
            if call.args[0] == "whackamole_started"
        ]
        self.assertEqual(len(start_events), 3)
        self.assertNotIn(
            "sid-host",
            [call.kwargs.get("to") for call in start_events],
        )

    def test_round_timer_swaps_roles_and_ends_after_round_two(self):
        members = [
            {"client_id": "mole", "name": "Mole", "role": "mole"},
            {"client_id": "hammer", "name": "Hammer", "role": "hammer"},
        ]
        assignments = {
            "mole": {
                "room": "room-1",
                "partner": members[1],
                "role": "mole",
                "sid": "sid-mole",
            },
            "hammer": {
                "room": "room-1",
                "partner": members[0],
                "role": "hammer",
                "sid": "sid-hammer",
            },
        }
        with (
            patch.object(whackamole, "_phase", "playing"),
            patch.object(whackamole, "_game_id", 9),
            patch.object(whackamole, "_current_round", 1),
            patch.object(whackamole, "_competition_mode", "league"),
            patch.object(whackamole, "_competition_game_count", 1),
            patch.object(whackamole, "_competition_game_number", 1),
            patch.object(whackamole, "_league_history", []),
            patch.object(
                whackamole,
                "_all_participants",
                [
                    {"client_id": "mole", "name": "Mole", "sid": "sid-mole"},
                    {"client_id": "hammer", "name": "Hammer", "sid": "sid-hammer"},
                ],
            ),
            patch.object(whackamole, "_round_duration_seconds", 10),
            patch.object(whackamole, "_round_deadline", 0),
            patch.object(whackamole, "_ends_at", 1_000),
            patch.object(whackamole, "_assignments", assignments),
            patch.object(
                whackamole,
                "_rooms",
                [{"id": "room-1", "members": members}],
            ),
            patch.object(whackamole, "_unpaired", []),
            patch.object(whackamole, "_stunned_until", {}),
            patch.object(
                whackamole,
                "_room_states",
                {"room-1": {"mole_visible": False}},
            ),
            patch.object(
                whackamole.lobby,
                "online_user_sessions",
                return_value=[
                    ("mole", "Mole", "sid-mole"),
                    ("hammer", "Hammer", "sid-hammer"),
                ],
            ),
            patch("apps.game.whackamole.socketio.sleep") as sleep,
            patch.object(
                whackamole.socketio,
                "server",
                SimpleNamespace(enter_room=Mock(), leave_room=Mock()),
            ),
            patch("apps.game.whackamole.socketio.emit") as emit,
        ):
            whackamole._run_round_timer(9)

            self.assertEqual(whackamole._phase, "ended")
            self.assertEqual(whackamole._current_round, 2)
            self.assertEqual(assignments["mole"]["role"], "hammer")
            self.assertEqual(assignments["hammer"]["role"], "mole")
            self.assertEqual(members[0]["role"], "hammer")
            self.assertEqual(members[1]["role"], "mole")
            round_events = [
                call for call in emit.call_args_list
                if call.args[0] == "whackamole_round_started"
            ]
            role_events = [
                call for call in emit.call_args_list
                if call.args[0] == "whackamole_role_announcement"
            ]
            self.assertEqual(len(role_events), 2)
            self.assertEqual(
                {
                    call.kwargs["to"]: call.args[1]["role"]
                    for call in role_events
                },
                {"sid-mole": "hammer", "sid-hammer": "mole"},
            )
            self.assertTrue(
                all(call.args[1]["phase"] == "starting" for call in role_events)
            )
            self.assertTrue(
                all(call.args[1]["phase"] == "playing" for call in round_events)
            )
            self.assertLess(
                emit.call_args_list.index(role_events[0]),
                emit.call_args_list.index(round_events[0]),
            )
            sleep.assert_any_call(whackamole.ROLE_ANNOUNCEMENT_SECONDS)
            self.assertEqual(
                {
                    call.kwargs["to"]: call.args[1]["role"]
                    for call in round_events
                },
                {"sid-mole": "hammer", "sid-hammer": "mole"},
            )

    def test_mole_signal_updates_state_and_reaches_only_partner(self):
        assignments = {
            "mole": {"room": "room-1", "role": "mole", "partner": {"name": "Hammer"}},
            "hammer": {"room": "room-1", "role": "hammer", "partner": {"name": "Mole"}},
        }
        room_states = {
            "room-1": {
                "mole_visible": False,
                "mole_hole_index": None,
                "mole_visible_since_ms": None,
                "mole_hide_pending": False,
                "mole_hide_token": 0,
                "mole_stunned": False,
                "mole_stunned_until_ms": None,
                "last_swing": None,
                "last_signal": None,
                "last_actor": None,
                "last_signal_time_ms": None,
                "last_hole_index": None,
            },
        }
        with (
            patch.object(whackamole, "_phase", "playing"),
            patch.object(whackamole, "_assignments", assignments),
            patch.object(whackamole, "_rooms", []),
            patch.object(whackamole, "_unpaired", []),
            patch.object(whackamole, "_room_states", room_states),
            patch.object(whackamole, "request", SimpleNamespace(sid="mole-sid")),
            patch(
                "apps.game.whackamole.time.time_ns",
                return_value=123_456_789_000,
            ),
            patch(
                "apps.game.whackamole.lobby.get_user_by_sid",
                return_value=("mole", {"name": "Mole"}),
            ),
            patch("apps.game.whackamole.socketio.emit") as emit,
        ):
            result = whackamole.on_mole_out({"hole_index": 3})

        self.assertEqual(result["state"]["mole_visible"], True)
        self.assertEqual(result["signal_time_ms"], 123_456)
        emit.assert_any_call(
            "mole_out",
            {"signal_time_ms": 123_456, "hole_index": 3},
            to="room-1",
        )
        self.assertEqual(emit.call_args_list[-1].args[0], "whackamole_state")

    def test_mole_in_waits_until_minimum_exposure_time(self):
        assignments = {
            "mole": {
                "room": "room-1",
                "role": "mole",
                "name": "Mole",
                "partner": {"name": "Hammer"},
            },
        }
        room_state = {
            "mole_visible": True,
            "mole_hole_index": 3,
            "mole_visible_since_ms": 5_000,
            "mole_hide_pending": False,
            "mole_hide_token": 1,
            "mole_stunned": False,
            "mole_stunned_until_ms": None,
            "last_swing": None,
            "last_signal": "mole_out",
            "last_actor": "Mole",
            "last_signal_time_ms": 123_000,
            "last_hole_index": 3,
        }
        with (
            patch.object(whackamole, "_phase", "playing"),
            patch.object(whackamole, "_game_id", 1),
            patch.object(whackamole, "_current_round", 1),
            patch.object(whackamole, "_minimum_mole_exposure_ms", 1000),
            patch.object(whackamole, "_assignments", assignments),
            patch.object(whackamole, "_rooms", []),
            patch.object(whackamole, "_unpaired", []),
            patch.object(whackamole, "_room_states", {"room-1": room_state}),
            patch.object(whackamole, "_stunned_until", {}),
            patch.object(whackamole, "request", SimpleNamespace(sid="mole-sid")),
            patch(
                "apps.game.whackamole.lobby.get_user_by_sid",
                return_value=("mole", {"name": "Mole"}),
            ),
            patch("apps.game.whackamole.time.monotonic_ns", return_value=5_500_000_000),
            patch("apps.game.whackamole.time.time_ns", return_value=123_456_000_000),
            patch("apps.game.whackamole.socketio.start_background_task") as task,
            patch("apps.game.whackamole.socketio.emit") as emit,
        ):
            result = whackamole.on_mole_in({"hole_index": 3})

        self.assertTrue(result["ok"])
        self.assertTrue(result["delayed"])
        self.assertEqual(result["remaining_ms"], 500)
        self.assertTrue(room_state["mole_visible"])
        self.assertTrue(room_state["mole_hide_pending"])
        task.assert_called_once_with(
            whackamole._hide_mole_after_minimum_exposure,
            1,
            1,
            "room-1",
            "mole",
            3,
            2,
            6_000,
        )
        self.assertFalse(any(call.args[0] == "mole_in" for call in emit.call_args_list))

    def test_swing_signal_is_resolved_by_visible_mole_hole(self):
        assignments = {
            "mole": {
                "room": "room-1",
                "role": "mole",
                "partner": {"client_id": "hammer", "name": "Hammer"},
                "sid": "mole-sid",
            },
            "hammer": {
                "room": "room-1",
                "role": "hammer",
                "partner": {"client_id": "mole", "name": "Mole"},
                "sid": "hammer-sid",
            },
        }
        stunned_until = {}
        scores = {}
        room_states = {
            "room-1": {
                "mole_visible": True,
                "mole_hole_index": 3,
                "mole_visible_since_ms": 4_000,
                "mole_hide_pending": False,
                "mole_hide_token": 1,
                "mole_stunned": False,
                "mole_stunned_until_ms": None,
                "last_swing": None,
                "last_signal": None,
                "last_actor": None,
                "last_signal_time_ms": None,
                "last_hole_index": None,
            },
        }
        with (
            patch.object(whackamole, "_phase", "playing"),
            patch.object(whackamole, "_assignments", assignments),
            patch.object(whackamole, "_rooms", []),
            patch.object(whackamole, "_unpaired", []),
            patch.object(whackamole, "_room_states", room_states),
            patch.object(whackamole, "_stunned_until", stunned_until),
            patch.object(whackamole, "_scores", scores),
            patch.object(whackamole, "request", SimpleNamespace(sid="hammer-sid")),
            patch(
                "apps.game.whackamole.lobby.get_user_by_sid",
                side_effect=lambda sid: (
                    ("hammer", {"name": "Hammer"})
                    if sid == "hammer-sid"
                    else ("mole", {"name": "Mole"})
                ),
            ),
            patch("apps.game.whackamole.time.time_ns", return_value=123_456_789_000),
            patch(
                "apps.game.whackamole.time.monotonic_ns",
                return_value=5_000_000_000,
            ),
            patch("apps.game.whackamole.socketio.emit") as emit,
            patch("apps.game.whackamole.socketio.start_background_task"),
        ):
            result = whackamole.on_swing({"hole_index": 3})
            whackamole.request.sid = "mole-sid"
            blocked = whackamole.on_mole_out({"hole_index": 3})

        self.assertTrue(result["hit"])
        self.assertEqual(result["state"]["last_swing"], "hit")
        self.assertTrue(result["state"]["mole_visible"])
        self.assertTrue(result["state"]["mole_stunned"])
        self.assertEqual(scores["hammer"], 30_000)
        self.assertEqual(stunned_until["mole"], 6_000)
        self.assertFalse(blocked["ok"])
        self.assertEqual(blocked["stun_remaining_ms"], 1_000)
        emit.assert_any_call(
            "swing_result",
            {
                "signal_time_ms": 123_456,
                "hole_index": 3,
                "hit": True,
                "stun_duration_ms": 1000,
            },
            to="room-1",
        )
        emit.assert_any_call(
            "whackamole_stunned",
            {"duration_ms": 1000},
            to="mole-sid",
        )

    def test_swing_miss_stuns_hammer_and_keeps_mole_visible(self):
        assignments = {
            "mole": {
                "room": "room-1",
                "role": "mole",
                "partner": {"client_id": "hammer", "name": "Hammer"},
                "sid": "mole-sid",
            },
            "hammer": {
                "room": "room-1",
                "role": "hammer",
                "partner": {"client_id": "mole", "name": "Mole"},
                "sid": "hammer-sid",
            },
        }
        stunned_until = {}
        room_states = {
            "room-1": {
                "mole_visible": True,
                "mole_hole_index": 3,
                "mole_visible_since_ms": 4_000,
                "mole_hide_pending": False,
                "mole_hide_token": 1,
                "mole_stunned": False,
                "mole_stunned_until_ms": None,
                "last_swing": None,
                "last_signal": None,
                "last_actor": None,
                "last_signal_time_ms": None,
                "last_hole_index": None,
            },
        }
        with (
            patch.object(whackamole, "_phase", "playing"),
            patch.object(whackamole, "_assignments", assignments),
            patch.object(whackamole, "_rooms", []),
            patch.object(whackamole, "_unpaired", []),
            patch.object(whackamole, "_room_states", room_states),
            patch.object(whackamole, "_stunned_until", stunned_until),
            patch.object(whackamole, "request", SimpleNamespace(sid="hammer-sid")),
            patch(
                "apps.game.whackamole.lobby.get_user_by_sid",
                return_value=("hammer", {"name": "Hammer"}),
            ),
            patch("apps.game.whackamole.time.monotonic_ns", return_value=8_000_000_000),
            patch("apps.game.whackamole.socketio.emit") as emit,
        ):
            result = whackamole.on_swing({"hole_index": 2})

        self.assertFalse(result["hit"])
        self.assertEqual(stunned_until["hammer"], 9_000)
        self.assertTrue(result["state"]["mole_visible"])
        emit.assert_any_call(
            "whackamole_stunned",
            {"duration_ms": 1000},
            to="hammer-sid",
        )

    def test_room_state_includes_remaining_hammer_stun(self):
        room = {
            "id": "room-1",
            "members": [
                {"client_id": "mole", "role": "mole"},
                {"client_id": "hammer", "role": "hammer"},
            ],
        }
        room_state = {
            "mole_visible": True,
            "mole_hole_index": 3,
            "mole_visible_since_ms": 4_000,
            "mole_hide_pending": False,
            "mole_hide_token": 1,
            "mole_stunned": False,
            "mole_stunned_until_ms": None,
            "last_swing": "miss",
            "last_signal": "swing",
            "last_actor": "Hammer",
            "last_signal_time_ms": 123_000,
            "last_hole_index": 2,
        }
        with (
            patch.object(whackamole, "_rooms", [room]),
            patch.object(whackamole, "_room_states", {"room-1": room_state}),
            patch.object(whackamole, "_stunned_until", {"hammer": 6_000}),
            patch(
                "apps.game.whackamole.time.monotonic_ns",
                return_value=5_000_000_000,
            ),
        ):
            state = whackamole._room_state_locked("room-1")

        self.assertEqual(state["hammer_stun_remaining_ms"], 1000)

    def test_stunned_mole_hides_after_one_second(self):
        room_state = {
            "mole_visible": True,
            "mole_hole_index": 3,
            "mole_visible_since_ms": 5_000,
            "mole_hide_pending": False,
            "mole_hide_token": 1,
            "mole_stunned": True,
            "mole_stunned_until_ms": 6_000,
            "last_swing": "hit",
            "last_signal": "swing",
            "last_actor": "Hammer",
            "last_signal_time_ms": 123_000,
            "last_hole_index": 3,
        }
        stunned_until = {"mole": 6_000}
        with (
            patch.object(whackamole, "_phase", "playing"),
            patch.object(whackamole, "_game_id", 1),
            patch.object(whackamole, "_current_round", 1),
            patch.object(whackamole, "_room_states", {"room-1": room_state}),
            patch.object(whackamole, "_rooms", []),
            patch.object(
                whackamole,
                "_assignments",
                {"mole": {"name": "Mole"}},
            ),
            patch.object(whackamole, "_stunned_until", stunned_until),
            patch(
                "apps.game.whackamole.time.monotonic_ns",
                side_effect=[
                    5_000_000_000,
                    6_000_000_000,
                    6_000_000_000,
                ],
            ),
            patch(
                "apps.game.whackamole.time.time_ns",
                return_value=123_456_000_000,
            ),
            patch("apps.game.whackamole.socketio.sleep") as sleep,
            patch("apps.game.whackamole.socketio.emit") as emit,
            patch("apps.game.whackamole._state_locked", return_value={}),
        ):
            whackamole._hide_stunned_mole(
                1,
                1,
                "room-1",
                "mole",
                3,
                6_000,
            )

        sleep.assert_called_once_with(1)
        self.assertFalse(room_state["mole_visible"])
        self.assertIsNone(room_state["mole_hole_index"])
        self.assertFalse(room_state["mole_stunned"])
        self.assertNotIn("mole", stunned_until)
        emit.assert_any_call(
            "mole_in",
            {"signal_time_ms": 123_456, "hole_index": 3},
            to="room-1",
        )

    def test_non_host_cannot_start_game(self):
        with (
            patch.object(whackamole, "_is_host", return_value=False),
            patch.object(whackamole, "_phase", "waiting"),
            patch("apps.game.whackamole.socketio.emit") as emit,
        ):
            result = whackamole.on_whackamole_start()

        self.assertFalse(result["ok"])
        self.assertEqual(whackamole._phase, "waiting")
        emit.assert_not_called()

    def test_user_sync_requires_a_lobby_session(self):
        with (
            patch.object(whackamole, "_is_host", return_value=False),
            patch.object(whackamole, "request", SimpleNamespace(sid="guest")),
            patch("apps.game.whackamole.lobby.get_user_by_sid", return_value=(None, None)),
        ):
            result = whackamole.on_whackamole_sync()

        self.assertEqual(
            result,
            {"ok": False, "message": "먼저 접속해 주세요."},
        )


if __name__ == "__main__":
    unittest.main()
