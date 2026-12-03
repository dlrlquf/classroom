import unittest
from types import SimpleNamespace
from unittest.mock import patch

from apps.classroom import resource_finder


class ResourceFinderTests(unittest.TestCase):
    def setUp(self):
        self.choices = {}
        self.state = patch.multiple(
            resource_finder,
            _started=False,
            _choices=self.choices,
        )
        self.state.start()
        self.addCleanup(self.state.stop)

    def test_available_resources_match_requested_list(self):
        self.assertEqual(
            [resource["name"] for resource in resource_finder.CHOICES],
            [
                "콩",
                "모래",
                "물",
                "양",
                "석탄",
                "철",
                "옥수수",
                "나무",
                "바닷물",
                "돌",
                "흙",
                "구리",
                "목화",
                "물고기",
                "석유",
                "금",
            ],
        )

    def test_participant_cannot_choose_before_host_starts(self):
        with (
            patch.object(
                resource_finder,
                "request",
                SimpleNamespace(sid="participant-sid"),
            ),
            patch(
                "apps.classroom.resource_finder.lobby.get_user_by_sid",
                return_value=("participant-id", {"name": "참가자"}),
            ),
        ):
            result = resource_finder.on_resource_choose({"choice": "bean"})

        self.assertFalse(result["ok"])
        self.assertEqual(self.choices, {})

    def test_participant_sync_does_not_expose_other_participant_names(self):
        self.choices["other-participant-id"] = {
            "choice": "bean",
            "name": "다른 참가자",
        }
        with (
            patch.object(
                resource_finder,
                "request",
                SimpleNamespace(sid="participant-sid"),
            ),
            patch(
                "apps.classroom.resource_finder.lobby.get_user_by_sid",
                return_value=("participant-id", {"name": "참가자"}),
            ),
        ):
            result = resource_finder.on_resource_user_sync()

        self.assertEqual(
            result,
            {"ok": True, "started": False, "choice": None},
        )

    def test_participant_choice_updates_host_count_and_names_only(self):
        with (
            patch.object(
                resource_finder,
                "request",
                SimpleNamespace(sid="participant-sid"),
            ),
            patch(
                "apps.classroom.resource_finder.lobby.get_user_by_sid",
                return_value=("participant-id", {"name": "참가자"}),
            ),
            patch("apps.classroom.resource_finder.socketio.emit") as emit,
        ):
            resource_finder._started = True
            first = resource_finder.on_resource_choose({"choice": "bean"})
            second = resource_finder.on_resource_choose({"choice": "stone"})

        self.assertTrue(first["ok"])
        self.assertTrue(second["ok"])
        state = resource_finder._host_state_locked()
        counts = {item["id"]: item["count"] for item in state["resources"]}
        self.assertEqual(counts["bean"], 0)
        self.assertEqual(counts["stone"], 1)
        self.assertEqual(set(state), {"started", "resources"})
        names = {item["id"]: item["names"] for item in state["resources"]}
        self.assertEqual(names["bean"], [])
        self.assertEqual(names["stone"], ["참가자"])
        state_events = [
            call
            for call in emit.call_args_list
            if call.args[0] == "resource_state"
        ]
        self.assertTrue(
            state_events
            and all(
                call.kwargs.get("room") == resource_finder.HOST_ROOM
                for call in state_events
            )
        )

    def test_start_clears_previous_choices_and_enables_participants(self):
        self.choices["participant-id"] = {
            "choice": "bean",
            "name": "참가자",
        }
        with (
            patch("apps.classroom.resource_finder._is_host", return_value=True),
            patch("apps.classroom.resource_finder.join_room"),
            patch("apps.classroom.resource_finder.socketio.emit") as emit,
        ):
            result = resource_finder.on_resource_start()

        self.assertTrue(result["ok"])
        self.assertTrue(result["started"])
        self.assertEqual(self.choices, {})
        self.assertTrue(
            any(
                call.args[:2] == (
                    "resource_available",
                    {"started": True},
                )
                for call in emit.call_args_list
            )
        )

    def test_reset_clears_choices_and_returns_to_waiting(self):
        self.choices["participant-id"] = {
            "choice": "bean",
            "name": "참가자",
        }
        with (
            patch("apps.classroom.resource_finder._is_host", return_value=True),
            patch("apps.classroom.resource_finder.join_room"),
            patch("apps.classroom.resource_finder.socketio.emit") as emit,
        ):
            resource_finder._started = True
            result = resource_finder.on_resource_reset()

        self.assertTrue(result["ok"])
        self.assertFalse(result["started"])
        self.assertEqual(self.choices, {})
        self.assertTrue(
            all(
                resource["count"] == 0 and resource["names"] == []
                for resource in result["resources"]
            )
        )
        self.assertTrue(
            any(
                call.args[:2] == (
                    "resource_available",
                    {"started": False},
                )
                for call in emit.call_args_list
            )
        )


if __name__ == "__main__":
    unittest.main()
