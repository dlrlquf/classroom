import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

from apps.game import crafting
from resource_catalog import RESOURCE_CHOICES
from apps.game.teams import TeamManager


class CraftingGameTests(unittest.TestCase):
    def setUp(self):
        self.emit_patch = patch("apps.game.crafting.socketio.emit")
        self.emit_patch.start()
        self.addCleanup(self.emit_patch.stop)
        self.set_participants(
            {"a": "A", "b": "B", "c": "C"},
            {1: ["a", "b"], 2: ["c"]},
        )
        self.state_patch = patch.multiple(
            crafting,
            _phase="setup",
            _selections={},
            _game_roster={},
            _team_games={},
            _teams=self.teams,
        )
        self.state_patch.start()
        self.addCleanup(self.state_patch.stop)

    def set_participants(self, participants, team_members):
        self.participants = participants
        self.sessions = [
            (client_id, name, "sid-" + client_id)
            for client_id, name in participants.items()
        ]
        self.teams = TeamManager(mode="host", team_count=max(team_members))
        self.teams.set_participants(participants)
        for team_id, member_ids in team_members.items():
            for client_id in member_ids:
                self.teams.assign(client_id, team_id)

    def set_single_participant(self):
        self.set_participants({"a": "A"}, {1: ["a"]})
        crafting._teams = self.teams
        crafting._phase = "setup"
        crafting._selections.clear()
        crafting._game_roster.clear()
        crafting._team_games.clear()

    def host_call(self, callback):
        with (
            patch("apps.game.crafting._is_host", return_value=True),
            patch(
                "apps.game.crafting.lobby.online_user_sessions",
                return_value=self.sessions,
            ),
        ):
            return callback()

    def participant_call(self, client_id, callback, data=None):
        session = next(
            row for row in self.sessions if row[0] == client_id
        )
        with (
            patch.object(
                crafting,
                "request",
                SimpleNamespace(sid=session[2]),
            ),
            patch(
                "apps.game.crafting.lobby.get_user_by_sid",
                return_value=(client_id, {"name": session[1]}),
            ),
            patch(
                "apps.game.crafting.lobby.online_user_sessions",
                return_value=self.sessions,
            ),
        ):
            return callback(data) if data is not None else callback()

    def start_preparation(self):
        return self.host_call(crafting.on_crafting_prepare)

    def select_goods_for_all(self):
        goods = [product["id"] for product in crafting.PRODUCTS[:8]]
        for client_id in self.participants:
            result = self.participant_call(
                client_id,
                crafting.on_crafting_select_goods,
                {"goods": goods},
            )
            self.assertTrue(result["ok"])
        return goods

    def start_game(self):
        self.assertTrue(self.start_preparation()["ok"])
        self.select_goods_for_all()
        with patch("apps.game.crafting.random.shuffle"):
            result = self.host_call(crafting.on_crafting_start)
        self.assertTrue(result["ok"])

    def test_product_list_pairs_with_resources_in_given_order(self):
        self.assertEqual(
            [product["name"] for product in crafting.PRODUCTS],
            [
                "두부",
                "유리그릇",
                "마시는물",
                "털실",
                "연탄",
                "나사못",
                "팝콘",
                "숯",
                "소금",
                "맷돌",
                "화분",
                "전선",
                "면옷",
                "생선구이",
                "플라스틱그릇",
                "금반지",
            ],
        )
        self.assertEqual(
            [product["resource_id"] for product in crafting.PRODUCTS],
            [resource["id"] for resource in RESOURCE_CHOICES],
        )

    def test_preparation_rejects_unassigned_participants(self):
        self.teams = TeamManager(mode="host", team_count=2)
        self.teams.set_participants({"a": "A"})
        crafting._teams = self.teams

        result = self.start_preparation()

        self.assertFalse(result["ok"])
        self.assertEqual(crafting._phase, "setup")

    def test_selection_requires_eight_distinct_valid_goods(self):
        self.assertTrue(self.start_preparation()["ok"])
        goods = [product["id"] for product in crafting.PRODUCTS[:8]]
        duplicate = goods[:-1] + [goods[0]]
        invalid = goods[:-1] + [{}]

        self.assertFalse(
            self.participant_call(
                "a",
                crafting.on_crafting_select_goods,
                {"goods": duplicate},
            )["ok"]
        )
        self.assertFalse(
            self.participant_call(
                "a",
                crafting.on_crafting_select_goods,
                {"goods": invalid},
            )["ok"]
        )
        self.assertNotIn("a", crafting._selections)

    def test_each_team_gets_one_copy_of_each_resource_per_member(self):
        self.start_game()

        for team_id, member_count in ((1, 2), (2, 1)):
            deck = crafting._team_games[team_id]["deck"]
            self.assertEqual(len(deck), 16 * member_count)
            self.assertEqual(
                Counter(deck),
                Counter({
                    resource["id"]: member_count
                    for resource in RESOURCE_CHOICES
                }),
            )

    def test_matching_draw_crafts_once_and_finishes_only_its_team(self):
        self.start_game()
        crafting._team_games[1]["deck"] = ["sand"]

        result = self.participant_call("a", crafting.on_crafting_draw)

        self.assertTrue(result["ok"])
        player = crafting._team_games[1]["players"]["a"]
        self.assertEqual(
            [product["name"] for product in player["crafted"]],
            ["유리그릇"],
        )
        self.assertEqual(player["held"], [])
        self.assertTrue(crafting._team_games[1]["finished"])
        self.assertEqual(crafting._phase, "playing")
        self.assertFalse(crafting._team_games[2]["finished"])

    def test_unmatched_resource_is_held_and_turn_advances(self):
        self.start_game()
        goods = [
            product["id"]
            for product in crafting.PRODUCTS
            if product["id"] != "iron"
        ][:8]
        crafting._team_games[1]["players"]["a"]["selected_goods"] = goods
        crafting._team_games[1]["deck"] = ["iron"]

        result = self.participant_call("a", crafting.on_crafting_draw)

        self.assertTrue(result["ok"])
        player = crafting._team_games[1]["players"]["a"]
        self.assertEqual(player["held"], ["iron"])
        self.assertEqual(player["crafted"], [])
        self.assertEqual(crafting._team_games[1]["turn_index"], 1)

    def test_game_finishes_when_every_team_deck_is_empty(self):
        self.start_game()
        for team_game in crafting._team_games.values():
            team_game["deck"].clear()

        with patch(
            "apps.game.crafting.lobby.online_user_sessions",
            return_value=self.sessions,
        ):
            crafting.broadcast_state()

        self.assertEqual(crafting._phase, "finished")
        self.assertTrue(
            all(team_game["finished"] for team_game in crafting._team_games.values())
        )

    def test_energy_is_made_once_and_other_matching_special_can_craft(self):
        self.set_single_participant()
        self.start_game()
        crafting._team_games[1]["deck"] = ["bean", "water"]

        self.assertTrue(
            self.participant_call("a", crafting.on_crafting_draw)["ok"]
        )
        player = crafting._team_games[1]["players"]["a"]
        self.assertEqual(player["pending_resource"], "water")
        self.assertTrue(
            self.participant_call(
                "a",
                crafting.on_crafting_resolve_special,
                {"action": "energy"},
            )["ok"]
        )
        self.assertTrue(player["energy_used"])
        self.assertTrue(
            self.participant_call("a", crafting.on_crafting_draw)["ok"]
        )
        self.assertEqual(
            [product["name"] for product in player["crafted"]],
            ["에너지", "두부"],
        )
        self.assertEqual(crafting._phase, "finished")


if __name__ == "__main__":
    unittest.main()
