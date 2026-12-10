import unittest
from types import SimpleNamespace
from unittest.mock import patch

from apps.game import events


class AnswerSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.state = patch.multiple(
            events,
            _phase="playing",
            _players={
                "drawer": {"nickname": "Drawer"},
                "player": {"nickname": "Player"},
            },
            _round={
                "drawer_sid": "drawer",
                "word": "apple",
                "started_monotonic": 10,
                "ends_at": 70,
                "number": 1,
                "solved": set(),
            },
            _scores={"drawer": 0, "player": 0},
            _answer_times={"drawer": [], "player": []},
            _participants={"drawer": "Drawer", "player": "Player"},
            _host_sids=set(),
        )
        self.state.start()
        self.addCleanup(self.state.stop)

    def test_correct_answer_updates_score_and_broadcasts_state(self):
        with (
            patch.object(events, "request", SimpleNamespace(sid="player")),
            patch("apps.game.events.time.monotonic", return_value=12),
            patch("apps.game.events._should_finish_round_locked", return_value=False),
            patch("apps.game.events.socketio.emit") as emit,
        ):
            result = events.on_answer_submit({"answer": "apple"})

        self.assertEqual(result, {"ok": True, "correct": True})
        emit.assert_called_once()
        self.assertEqual(emit.call_args.args[0], "game_state")
        state = emit.call_args.args[1]
        self.assertNotIn("solved_count", state["round"])
        self.assertNotIn("players", state)

    def test_player_scores_are_sent_only_in_host_game_state(self):
        state = patch.multiple(
            events,
            _phase="playing",
            _players={"player": {"nickname": "Player"}},
            _participants={"player": "Player"},
            _scores={"player": 2},
            _round={
                "number": 1,
                "drawer_sid": "player",
                "ends_at": 70,
                "solved": set(),
            },
            _round_duration=60,
            _host_sids={"host"},
        )
        state.start()
        self.addCleanup(state.stop)

        with patch("apps.game.events.socketio.emit") as emit:
            events._emit_game_state()

        public_state = next(
            call.args[1]
            for call in emit.call_args_list
            if call.args[0] == "game_state"
        )
        host_state = next(
            call.args[1]
            for call in emit.call_args_list
            if call.args[0] == "host_game_state"
        )
        self.assertNotIn("players", public_state)
        self.assertNotIn("solved_count", public_state["round"])
        self.assertEqual(host_state["players"][0]["score"], 2)
        self.assertEqual(host_state["round"]["solved_count"], 0)
        self.assertEqual(
            next(
                call.kwargs["to"]
                for call in emit.call_args_list
                if call.args[0] == "host_game_state"
            ),
            "host",
        )

    def test_final_statistics_are_sent_only_to_hosts(self):
        state = patch.multiple(
            events,
            _phase="playing",
            _players={"drawer": {"nickname": "Drawer"}},
            _participants={"drawer": "Drawer"},
            _scores={"drawer": 0},
            _answer_times={"drawer": []},
            _round={
                "id": 1,
                "number": 1,
                "drawer_sid": "drawer",
                "started_monotonic": 10,
                "word": "apple",
                "solved": set(),
            },
            _round_results=[],
            _round_index=0,
            _round_duration=60,
            _order=["drawer"],
            _host_sids={"host"},
        )
        state.start()
        self.addCleanup(state.stop)

        with (
            patch("apps.game.events.time.monotonic", return_value=12),
            patch("apps.game.events.socketio.emit") as emit,
        ):
            events._finish_round()

        public_result = next(
            call.args[1]
            for call in emit.call_args_list
            if call.args[0] == "game_finished"
        )
        host_result = next(
            call.args[1]
            for call in emit.call_args_list
            if call.args[0] == "host_game_finished"
        )
        self.assertNotIn("statistics", public_result)
        self.assertIn("statistics", host_result)
        self.assertEqual(
            next(
                call.kwargs["to"]
                for call in emit.call_args_list
                if call.args[0] == "host_game_finished"
            ),
            "host",
        )

    def test_wrong_answer_is_rejected_without_broadcast(self):
        events._round["word"] = "사과"
        with (
            patch.object(events, "request", SimpleNamespace(sid="player")),
            patch("apps.game.events.socketio.emit") as emit,
        ):
            result = events.on_answer_submit({"answer": "정답은 사과입니다"})

        self.assertEqual(result, {"ok": True, "correct": False})
        emit.assert_not_called()
        self.assertNotIn("player", events._round["solved"])

    def test_exact_korean_answer_is_accepted(self):
        events._round["word"] = "사과"
        with (
            patch.object(events, "request", SimpleNamespace(sid="player")),
            patch("apps.game.events.time.monotonic", return_value=12),
            patch("apps.game.events._should_finish_round_locked", return_value=False),
            patch("apps.game.events.socketio.emit") as emit,
        ):
            result = events.on_answer_submit({"answer": "사과"})

        self.assertEqual(result, {"ok": True, "correct": True})
        self.assertIn("player", events._round["solved"])

    def test_drawer_cannot_submit_an_answer(self):
        with (
            patch.object(events, "request", SimpleNamespace(sid="drawer")),
            patch("apps.game.events.socketio.emit") as emit,
        ):
            result = events.on_answer_submit({"answer": "apple"})

        self.assertEqual(
            result,
            {"ok": False, "message": "현재 정답을 제출할 수 없습니다."},
        )
        self.assertNotIn("drawer", events._round["solved"])
        emit.assert_not_called()


class RoundAnswerDeliveryTests(unittest.TestCase):
    def test_round_started_carries_answer_without_drawer_word_event(self):
        round_data = {
            "id": 1,
            "number": 1,
            "total": 2,
            "drawer_sid": "drawer",
            "drawer_name": "Drawer",
            "theme": "기본",
            "ends_at": 70,
            "duration": 60,
            "word": "apple",
        }
        with (
            patch.multiple(
                events,
                _round={"id": 1},
                _host_sids={"host"},
            ),
            patch("apps.game.events._game_state_locked", return_value={}),
            patch("apps.game.events.socketio.emit") as emit,
            patch("apps.game.events.socketio.start_background_task"),
        ):
            events._broadcast_round(round_data)

        round_event = next(
            call for call in emit.call_args_list if call.args[0] == "round_started"
        )
        self.assertEqual(round_event.args[1]["answer"], "apple")
        self.assertNotIn("drawer_name", round_event.args[1])
        self.assertNotIn(
            "drawer_word",
            [call.args[0] for call in emit.call_args_list],
        )
        host_round_event = next(
            call
            for call in emit.call_args_list
            if call.args[0] == "host_round_started"
        )
        self.assertEqual(host_round_event.args[1]["drawer_name"], "Drawer")
        self.assertEqual(host_round_event.kwargs["to"], "host")

    def test_next_drawer_is_notified_at_round_end(self):
        state = patch.multiple(
            events,
            _phase="playing",
            _players={
                "drawer": {"nickname": "Drawer"},
                "next": {"nickname": "Next"},
            },
            _participants={"drawer": "Drawer", "next": "Next"},
            _scores={"drawer": 0, "next": 0},
            _answer_times={"drawer": [], "next": []},
            _round={
                "id": 1,
                "number": 1,
                "drawer_sid": "drawer",
                "started_monotonic": 10,
                "word": "apple",
                "solved": set(),
            },
            _round_results=[],
            _round_index=0,
            _round_number=1,
            _round_duration=60,
            _order=["drawer", "next"],
            _word_list=["apple", "pear"],
            _used_words={"apple"},
            _theme_name="기본",
            _strokes=[],
            _host_sids=set(),
        )
        state.start()
        self.addCleanup(state.stop)

        with (
            patch("apps.game.events.time.monotonic", return_value=12),
            patch("apps.game.events.time.time", return_value=12),
            patch("apps.game.events.random.choice", return_value="pear"),
            patch("apps.game.events.socketio.emit") as emit,
            patch("apps.game.events.socketio.start_background_task"),
        ):
            result = events._finish_round()

        self.assertTrue(result)
        emit.assert_any_call("your_turn_to_draw", {}, to="next")
        round_finished = next(
            call for call in emit.call_args_list if call.args[0] == "round_finished"
        )
        self.assertNotIn("drawer_name", round_finished.args[1])
        self.assertNotIn("solved", round_finished.args[1])


class DrawingRoutingTests(unittest.TestCase):
    def setUp(self):
        self.state = patch.multiple(
            events,
            _phase="playing",
            _host_sids={"host"},
            _round={"drawer_sid": "drawer"},
            _strokes=[],
        )
        self.state.start()
        self.addCleanup(self.state.stop)

    def test_drawing_strokes_are_sent_only_to_host(self):
        strokes = [
            {
                "color": "#202124",
                "width": 6,
                "begin": True,
                "points": [[10, 20]],
            }
        ]
        with (
            patch.object(events, "request", SimpleNamespace(sid="drawer")),
            patch("apps.game.events.socketio.emit") as emit,
        ):
            result = events.on_drawing_strokes({"strokes": strokes})

        self.assertEqual(result, {"ok": True})
        emit.assert_called_once_with(
            "drawing_strokes",
            {"id": "drawer", "strokes": strokes},
            to="host",
        )

    def test_drawing_sync_is_host_only(self):
        events._strokes = [{"color": "#202124", "width": 6, "begin": True, "points": [[10, 20]]}]
        with patch.object(events, "request", SimpleNamespace(sid="player")):
            denied = events.on_drawing_sync()
        with patch.object(events, "request", SimpleNamespace(sid="host")):
            allowed = events.on_drawing_sync()

        self.assertFalse(denied["ok"])
        self.assertEqual(allowed, {"ok": True, "strokes": events._strokes})

    def test_drawing_undo_state_is_sent_only_to_host(self):
        events._strokes = [{"color": "#202124", "width": 6, "begin": True, "points": [[10, 20]]}]
        with (
            patch.object(events, "request", SimpleNamespace(sid="drawer")),
            patch("apps.game.events.socketio.emit") as emit,
        ):
            result = events.on_drawing_undo()

        self.assertEqual(result, {"ok": True})
        emit.assert_called_once_with("drawing_state", {"strokes": []}, to="host")


class GameSyncTests(unittest.TestCase):
    def test_game_sync_includes_only_requesting_players_solved_state(self):
        state = patch.multiple(
            events,
            _phase="playing",
            _theme_name="기본",
            _round_duration=60,
            _players={
                "drawer": {"nickname": "Drawer"},
                "player": {"nickname": "Player"},
            },
            _participants={"drawer": "Drawer", "player": "Player"},
            _scores={"drawer": 0, "player": 1},
            _round={
                "number": 1,
                "drawer_sid": "drawer",
                "ends_at": 70,
                "solved": {"player"},
            },
        )
        state.start()
        self.addCleanup(state.stop)

        with (
            patch.object(events, "request", SimpleNamespace(sid="player")),
            patch("apps.game.events.resend_game_view") as resend,
            patch("apps.game.events.socketio.emit") as emit,
        ):
            events.on_game_sync()

        resend.assert_called_once_with("player")
        emit.assert_called_once()
        self.assertEqual(emit.call_args.args[0], "game_state")
        self.assertEqual(emit.call_args.kwargs["to"], "player")
        self.assertNotIn("players", emit.call_args.args[1])
        self.assertTrue(emit.call_args.args[1]["self_solved"])


class ManualGameEndTests(unittest.TestCase):
    def test_host_can_end_game_and_only_top_five_are_sent(self):
        state = patch.multiple(
            events,
            _host_sids={"host"},
            _phase="playing",
            _round={"id": 4},
            _strokes=[{"points": [[1, 1]]}],
            _players={},
            _participants={},
            _scores={},
            _answer_times={},
        )
        state.start()
        self.addCleanup(state.stop)
        players = [
            {"nickname": "Player " + str(number), "correct_count": 6 - number}
            for number in range(7)
        ]

        with (
            patch.object(events, "request", SimpleNamespace(sid="host")),
            patch(
                "apps.game.events._statistics_locked",
                return_value={"players": players, "rounds": [{"number": 1}]},
            ),
            patch("apps.game.events.socketio.emit") as emit,
        ):
            result = events.on_game_end()

        self.assertEqual(result, {"ok": True})
        self.assertEqual(events._phase, "finished")
        self.assertIsNone(events._round)
        self.assertEqual(events._strokes, [])
        public_result = next(
            call.args[1]
            for call in emit.call_args_list
            if call.args[0] == "game_finished"
        )
        host_result = next(
            call.args[1]
            for call in emit.call_args_list
            if call.args[0] == "host_game_finished"
        )
        self.assertTrue(public_result["ended_early"])
        self.assertTrue(host_result["top_five_only"])
        self.assertEqual(len(host_result["statistics"]["players"]), 5)
        self.assertEqual(host_result["statistics"]["rounds"], [])


if __name__ == "__main__":
    unittest.main()
