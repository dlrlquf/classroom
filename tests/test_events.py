import unittest
from types import SimpleNamespace
from unittest.mock import patch

import events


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
        )
        self.state.start()
        self.addCleanup(self.state.stop)

    def test_correct_answer_updates_score_and_broadcasts_state(self):
        with (
            patch.object(events, "request", SimpleNamespace(sid="player")),
            patch("events.time.monotonic", return_value=12),
            patch("events._should_finish_round_locked", return_value=False),
            patch("events.socketio.emit") as emit,
        ):
            result = events.on_answer_submit({"answer": "apple"})

        self.assertEqual(result, {"ok": True, "correct": True})
        emit.assert_called_once()
        self.assertEqual(emit.call_args.args[0], "game_state")
        state = emit.call_args.args[1]
        player = next(player for player in state["players"] if player["nickname"] == "Player")
        self.assertTrue(player["solved"])

    def test_wrong_answer_is_rejected_without_broadcast(self):
        events._round["word"] = "사과"
        with (
            patch.object(events, "request", SimpleNamespace(sid="player")),
            patch("events.socketio.emit") as emit,
        ):
            result = events.on_answer_submit({"answer": "정답은 사과입니다"})

        self.assertEqual(result, {"ok": True, "correct": False})
        emit.assert_not_called()
        self.assertNotIn("player", events._round["solved"])

    def test_exact_korean_answer_is_accepted(self):
        events._round["word"] = "사과"
        with (
            patch.object(events, "request", SimpleNamespace(sid="player")),
            patch("events.time.monotonic", return_value=12),
            patch("events._should_finish_round_locked", return_value=False),
            patch("events.socketio.emit") as emit,
        ):
            result = events.on_answer_submit({"answer": "사과"})

        self.assertEqual(result, {"ok": True, "correct": True})
        self.assertIn("player", events._round["solved"])

    def test_drawer_cannot_submit_an_answer(self):
        with (
            patch.object(events, "request", SimpleNamespace(sid="drawer")),
            patch("events.socketio.emit") as emit,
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
                _host_sids=set(),
            ),
            patch("events._game_state_locked", return_value={}),
            patch("events.socketio.emit") as emit,
            patch("events.socketio.start_background_task"),
        ):
            events._broadcast_round(round_data)

        round_event = next(
            call for call in emit.call_args_list if call.args[0] == "round_started"
        )
        self.assertEqual(round_event.args[1]["answer"], "apple")
        self.assertNotIn(
            "drawer_word",
            [call.args[0] for call in emit.call_args_list],
        )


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
            patch("events.socketio.emit") as emit,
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
            patch("events.socketio.emit") as emit,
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
            patch("events.resend_game_view") as resend,
            patch("events.socketio.emit") as emit,
        ):
            events.on_game_sync()

        resend.assert_called_once_with("player")
        emit.assert_called_once()
        self.assertEqual(emit.call_args.args[0], "game_state")
        self.assertEqual(emit.call_args.kwargs["to"], "player")
        self.assertTrue(emit.call_args.args[1]["self_solved"])


if __name__ == "__main__":
    unittest.main()
