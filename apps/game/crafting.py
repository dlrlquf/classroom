import random
import threading

from flask import request
from flask_socketio import join_room

import lobby
from extensions import socketio
from resource_catalog import RESOURCE_CHOICES
from apps.game.teams import TeamManager


HOST_ROOM = "crafting_hosts"
PRODUCT_NAMES = (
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
)
PRODUCTS = tuple(
    {
        "id": resource["id"],
        "name": product_name,
        "resource_id": resource["id"],
        "resource_name": resource["name"],
        "icon": resource["icon"],
    }
    for resource, product_name in zip(RESOURCE_CHOICES, PRODUCT_NAMES)
)
RESOURCE_BY_ID = {resource["id"]: resource for resource in RESOURCE_CHOICES}
PRODUCT_BY_ID = {product["id"]: product for product in PRODUCTS}
PRODUCT_IDS = frozenset(PRODUCT_BY_ID)
ENERGY_RESOURCE_IDS = frozenset(
    {"bean", "water", "coal", "corn", "tree", "seawater", "oil"}
)

_lock = threading.RLock()
_teams = TeamManager(mode="random", team_count=2)
_phase = "setup"
_selections = {}
_game_roster = {}
_team_games = {}


def _is_host():
    from routes import _is_admin_ip_allowed

    return _is_admin_ip_allowed()


def _refresh_participants_locked(sessions):
    if _phase == "setup":
        _teams.set_participants(
            {client_id: name for client_id, name, _ in sessions}
        )


def _current_player_locked(team_game, online_ids):
    order = team_game["order"]
    if team_game["finished"] or not order:
        return None

    for _ in range(len(order)):
        client_id = order[team_game["turn_index"]]
        player = team_game["players"][client_id]
        if client_id in online_ids:
            return client_id
        if player["pending_resource"] is not None:
            player["held"].append(player["pending_resource"])
            player["pending_resource"] = None
        team_game["turn_index"] = (
            team_game["turn_index"] + 1
        ) % len(order)
    return None


def _advance_turn_locked(team_game):
    team_game["turn_index"] = (
        team_game["turn_index"] + 1
    ) % len(team_game["order"])


def _can_craft(player, resource_id):
    return (
        resource_id in player["selected_goods"]
        and not any(
            product["id"] == resource_id
            for product in player["crafted"]
        )
    )


def _make_product(player, resource_id):
    product = PRODUCT_BY_ID[resource_id]
    player["crafted"].append({
        "id": product["id"],
        "name": product["name"],
        "resource_id": resource_id,
    })


def _finish_games_locked():
    global _phase
    for team_game in _team_games.values():
        if not team_game["deck"] and not any(
            player["pending_resource"] is not None
            for player in team_game["players"].values()
        ):
            team_game["finished"] = True
    if _team_games and all(
        team_game["finished"] for team_game in _team_games.values()
    ):
        _phase = "finished"


def _resource_list(resource_ids):
    return [dict(RESOURCE_BY_ID[resource_id]) for resource_id in resource_ids]


def _player_state(player):
    return {
        "selected_goods": [
            dict(PRODUCT_BY_ID[product_id])
            for product_id in player["selected_goods"]
        ],
        "drawn": _resource_list(player["drawn"]),
        "held": _resource_list(player["held"]),
        "crafted": [dict(product) for product in player["crafted"]],
        "crafted_count": len(player["crafted"]),
        "energy_used": player["energy_used"],
        "pending_resource": (
            dict(RESOURCE_BY_ID[player["pending_resource"]])
            if player["pending_resource"] is not None
            else None
        ),
    }


def _team_game_state_locked(team_game, online_ids):
    current_player_id = _current_player_locked(team_game, online_ids)
    members = []
    for client_id in team_game["order"]:
        player = team_game["players"][client_id]
        members.append({
            "id": client_id,
            "name": player["name"],
            "online": client_id in online_ids,
            **_player_state(player),
        })
    current_player = (
        team_game["players"][current_player_id]
        if current_player_id is not None
        else None
    )
    return {
        "id": team_game["id"],
        "name": team_game["name"],
        "deck_remaining": len(team_game["deck"]),
        "finished": team_game["finished"],
        "current_player_id": current_player_id,
        "current_player_name": (
            current_player["name"] if current_player is not None else None
        ),
        "members": members,
    }


def _host_state_locked(online_ids):
    for team_game in _team_games.values():
        _current_player_locked(team_game, online_ids)
    _finish_games_locked()
    state = _teams.host_state()
    if _phase == "setup":
        participants = [
            {
                **participant,
                "online": participant["id"] in online_ids,
                "ready": False,
                "selected_goods": [],
                "crafted_count": 0,
            }
            for participant in state["participants"]
        ]
    else:
        participants = []
        for client_id, roster_entry in _game_roster.items():
            player = _find_player_locked(client_id)
            participants.append({
                "id": client_id,
                "name": roster_entry["name"],
                "team_id": roster_entry["team_id"],
                "online": client_id in online_ids,
                "ready": client_id in _selections,
                "selected_goods": [
                    dict(PRODUCT_BY_ID[product_id])
                    for product_id in _selections.get(client_id, [])
                ],
                "crafted_count": (
                    len(player["crafted"]) if player is not None else 0
                ),
            })
    state.update({
        "phase": _phase,
        "products": list(PRODUCTS),
        "resources": list(RESOURCE_CHOICES),
        "participants": participants,
        "team_games": [
            _team_game_state_locked(team_game, online_ids)
            for team_game in _team_games.values()
        ],
    })
    return state


def _find_player_locked(client_id):
    roster_entry = _game_roster.get(client_id)
    if roster_entry is None:
        return None
    team_game = _team_games.get(roster_entry["team_id"])
    if team_game is None:
        return None
    return team_game["players"].get(client_id)


def _participant_state_locked(client_id, online_ids):
    team_state = _teams.participant_state(client_id)
    state = {
        "host": False,
        "phase": _phase,
        "products": list(PRODUCTS),
        "resources": list(RESOURCE_CHOICES),
        "team": team_state["team"],
        "teams": team_state["teams"],
        "in_current_game": _phase == "setup",
        "selected_goods": list(_selections.get(client_id, [])),
        "selection_saved": client_id in _selections,
        "team_preparation": None,
        "team_game": None,
        "player": None,
        "pending_action": None,
        "message": None,
    }
    if _phase == "setup":
        return state

    roster_entry = _game_roster.get(client_id)
    if roster_entry is None:
        state.update({
            "in_current_game": False,
            "team": None,
            "message": "현재 게임 준비가 시작되어 다음 게임에 참여할 수 있습니다.",
        })
        return state

    team_id = roster_entry["team_id"]
    team_game = _team_games.get(team_id)
    member_ids = [
        member_id
        for member_id, member in _game_roster.items()
        if member["team_id"] == team_id
    ]
    team = {
        "id": team_id,
        "name": roster_entry["team_name"],
        "members": [
            {"id": member_id, "name": _game_roster[member_id]["name"]}
            for member_id in member_ids
        ],
    }
    state.update({
        "in_current_game": True,
        "team": team,
        "selected_goods": list(_selections.get(client_id, [])),
        "team_preparation": {
            "ready_count": sum(
                member_id in _selections for member_id in member_ids
            ),
            "member_count": len(member_ids),
        },
    })
    if _phase == "preparing" or team_game is None:
        return state

    current_player_id = _current_player_locked(team_game, online_ids)
    player = team_game["players"][client_id]
    pending_resource = player["pending_resource"]
    pending_action = None
    if pending_resource is not None:
        can_craft = _can_craft(player, pending_resource)
        pending_action = {
            "resource": dict(RESOURCE_BY_ID[pending_resource]),
            "can_craft": can_craft,
            "product": (
                dict(PRODUCT_BY_ID[pending_resource]) if can_craft else None
            ),
            "can_energy": not player["energy_used"],
            "can_keep": not can_craft,
        }
    game_state = _team_game_state_locked(team_game, online_ids)
    state.update({
        "team_game": game_state,
        "player": _player_state(player),
        "is_my_turn": current_player_id == client_id,
        "pending_action": pending_action,
    })
    return state


def broadcast_state():
    sessions = lobby.online_user_sessions()
    online_ids = {client_id for client_id, _, _ in sessions}
    with _lock:
        _refresh_participants_locked(sessions)
        host_state = _host_state_locked(online_ids)
        participant_states = [
            (
                sid,
                _participant_state_locked(client_id, online_ids),
            )
            for client_id, _, sid in sessions
        ]
    socketio.emit("crafting_team_state", host_state, to=HOST_ROOM)
    for sid, state in participant_states:
        socketio.emit("crafting_team_state", state, to=sid)


def rename_participant(client_id, name):
    with _lock:
        roster_member = _game_roster.get(client_id)
        if roster_member is not None:
            roster_member["name"] = name
        for team_game in _team_games.values():
            player = team_game["players"].get(client_id)
            if player is not None:
                player["name"] = name
    broadcast_state()


@socketio.on("crafting_team_sync")
def on_crafting_team_sync():
    sessions = lobby.online_user_sessions()
    online_ids = {client_id for client_id, _, _ in sessions}
    if _is_host():
        join_room(HOST_ROOM)
        with _lock:
            _refresh_participants_locked(sessions)
            return {"ok": True, **_host_state_locked(online_ids)}

    client_id, _ = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    with _lock:
        _refresh_participants_locked(sessions)
        return {
            "ok": True,
            **_participant_state_locked(client_id, online_ids),
        }


@socketio.on("crafting_team_configure")
def on_crafting_team_configure(data=None):
    if not _is_host():
        return {"ok": False, "message": "호스트만 팀을 설정할 수 있습니다."}
    if not isinstance(data, dict):
        return {"ok": False, "message": "팀 설정이 올바르지 않습니다."}
    with _lock:
        if _phase != "setup":
            return {
                "ok": False,
                "message": "준비가 시작된 뒤에는 팀을 변경할 수 없습니다.",
            }
        ok, message = _teams.configure(
            data.get("mode"),
            data.get("team_count"),
            data.get("team_names"),
        )
    if not ok:
        return {"ok": False, "message": message}
    broadcast_state()
    return {"ok": True}


@socketio.on("crafting_team_assign")
def on_crafting_team_assign(data=None):
    if not _is_host():
        return {"ok": False, "message": "호스트만 팀 배정을 변경할 수 있습니다."}
    if not isinstance(data, dict):
        return {"ok": False, "message": "팀 배정 정보가 올바르지 않습니다."}
    with _lock:
        if _phase != "setup":
            return {
                "ok": False,
                "message": "준비가 시작된 뒤에는 팀을 변경할 수 없습니다.",
            }
        ok, message = _teams.assign(
            data.get("client_id"),
            data.get("team_id"),
        )
    if not ok:
        return {"ok": False, "message": message}
    broadcast_state()
    return {"ok": True}


@socketio.on("crafting_team_choose")
def on_crafting_team_choose(data=None):
    client_id, _ = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    if not isinstance(data, dict):
        return {"ok": False, "message": "팀 선택 정보가 올바르지 않습니다."}
    with _lock:
        if _phase != "setup":
            return {
                "ok": False,
                "message": "준비가 시작된 뒤에는 팀을 변경할 수 없습니다.",
            }
        ok, message = _teams.choose_team(client_id, data.get("team_id"))
    if not ok:
        return {"ok": False, "message": message}
    broadcast_state()
    return {"ok": True}


@socketio.on("crafting_team_randomize")
def on_crafting_team_randomize():
    if not _is_host():
        return {"ok": False, "message": "호스트만 팀을 섞을 수 있습니다."}
    sessions = lobby.online_user_sessions()
    with _lock:
        if _phase != "setup":
            return {
                "ok": False,
                "message": "준비가 시작된 뒤에는 팀을 변경할 수 없습니다.",
            }
        _refresh_participants_locked(sessions)
        _teams.randomize()
    broadcast_state()
    return {"ok": True}


@socketio.on("crafting_prepare")
def on_crafting_prepare():
    global _phase
    if not _is_host():
        return {"ok": False, "message": "호스트만 준비를 시작할 수 있습니다."}
    sessions = lobby.online_user_sessions()
    with _lock:
        if _phase != "setup":
            return {"ok": False, "message": "이미 준비 또는 게임이 진행 중입니다."}
        _refresh_participants_locked(sessions)
        state = _teams.host_state()
        if not state["participants"]:
            return {"ok": False, "message": "참가자가 한 명도 없습니다."}
        if state["unassigned"]:
            return {"ok": False, "message": "모든 참가자를 팀에 배정해 주세요."}

        _game_roster.clear()
        for team in state["teams"]:
            for member in team["members"]:
                _game_roster[member["id"]] = {
                    "name": member["name"],
                    "team_id": team["id"],
                    "team_name": team["name"],
                }
        if not _game_roster:
            return {"ok": False, "message": "게임에 참여할 팀이 없습니다."}
        _selections.clear()
        _team_games.clear()
        _phase = "preparing"
    broadcast_state()
    return {"ok": True}


@socketio.on("crafting_select_goods")
def on_crafting_select_goods(data=None):
    client_id, _ = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    goods = data.get("goods") if isinstance(data, dict) else None
    if (
        not isinstance(goods, list)
        or len(goods) != 8
        or any(not isinstance(product_id, str) or product_id not in PRODUCT_IDS
               for product_id in goods)
        or len(set(goods)) != 8
    ):
        return {
            "ok": False,
            "message": "서로 다른 물건 8개를 선택해 주세요.",
        }
    with _lock:
        if _phase != "preparing":
            return {"ok": False, "message": "현재는 물건을 선택할 수 없습니다."}
        if client_id not in _game_roster:
            return {
                "ok": False,
                "message": "이번 게임 준비에 포함되지 않았습니다.",
            }
        _selections[client_id] = list(goods)
    broadcast_state()
    return {"ok": True, "goods": list(goods)}


@socketio.on("crafting_start")
def on_crafting_start():
    global _phase
    if not _is_host():
        return {"ok": False, "message": "호스트만 게임을 시작할 수 있습니다."}
    with _lock:
        if _phase != "preparing":
            return {"ok": False, "message": "먼저 준비 단계를 시작해 주세요."}
        if any(client_id not in _selections for client_id in _game_roster):
            return {
                "ok": False,
                "message": "모든 참가자가 물건 8개를 선택해야 합니다.",
            }

        teams = _teams.host_state()["teams"]
        team_names = {team["id"]: team["name"] for team in teams}
        member_ids_by_team = {}
        for client_id, member in _game_roster.items():
            member_ids_by_team.setdefault(member["team_id"], []).append(client_id)

        _team_games.clear()
        for team_id, member_ids in member_ids_by_team.items():
            deck = [
                resource["id"]
                for _ in member_ids
                for resource in RESOURCE_CHOICES
            ]
            random.shuffle(deck)
            players = {
                client_id: {
                    "name": _game_roster[client_id]["name"],
                    "selected_goods": list(_selections[client_id]),
                    "drawn": [],
                    "held": [],
                    "crafted": [],
                    "energy_used": False,
                    "pending_resource": None,
                }
                for client_id in member_ids
            }
            _team_games[team_id] = {
                "id": team_id,
                "name": team_names[team_id],
                "order": member_ids,
                "turn_index": 0,
                "deck": deck,
                "players": players,
                "finished": False,
            }
        if not _team_games:
            return {"ok": False, "message": "게임을 시작할 팀이 없습니다."}
        _phase = "playing"
    broadcast_state()
    return {"ok": True}


@socketio.on("crafting_draw")
def on_crafting_draw():
    client_id, _ = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    sessions = lobby.online_user_sessions()
    online_ids = {participant_id for participant_id, _, _ in sessions}
    with _lock:
        if _phase != "playing":
            return {"ok": False, "message": "현재는 자원을 뽑을 수 없습니다."}
        roster_member = _game_roster.get(client_id)
        if roster_member is None:
            return {"ok": False, "message": "이번 게임 참가자가 아닙니다."}
        team_game = _team_games[roster_member["team_id"]]
        current_player_id = _current_player_locked(team_game, online_ids)
        if current_player_id != client_id:
            return {"ok": False, "message": "지금은 다른 참가자 차례입니다."}
        player = team_game["players"][client_id]
        if player["pending_resource"] is not None:
            return {
                "ok": False,
                "message": "먼저 뽑은 자원의 사용 방법을 선택해 주세요.",
            }
        if not team_game["deck"]:
            _finish_games_locked()
            return {"ok": False, "message": "팀의 자원이 모두 소진되었습니다."}

        resource_id = team_game["deck"].pop()
        player["drawn"].append(resource_id)
        if (
            resource_id in ENERGY_RESOURCE_IDS
            and not player["energy_used"]
        ):
            player["pending_resource"] = resource_id
        else:
            if _can_craft(player, resource_id):
                _make_product(player, resource_id)
            else:
                player["held"].append(resource_id)
            _advance_turn_locked(team_game)
        _finish_games_locked()
    broadcast_state()
    return {"ok": True}


@socketio.on("crafting_resolve_special")
def on_crafting_resolve_special(data=None):
    client_id, _ = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    action = data.get("action") if isinstance(data, dict) else None
    if not isinstance(action, str) or action not in {"energy", "craft", "keep"}:
        return {"ok": False, "message": "자원 사용 방법을 선택해 주세요."}
    sessions = lobby.online_user_sessions()
    online_ids = {participant_id for participant_id, _, _ in sessions}
    with _lock:
        if _phase != "playing":
            return {"ok": False, "message": "현재는 선택할 수 없습니다."}
        roster_member = _game_roster.get(client_id)
        if roster_member is None:
            return {"ok": False, "message": "이번 게임 참가자가 아닙니다."}
        team_game = _team_games[roster_member["team_id"]]
        current_player_id = _current_player_locked(team_game, online_ids)
        if current_player_id != client_id:
            return {"ok": False, "message": "지금은 다른 참가자 차례입니다."}
        player = team_game["players"][client_id]
        resource_id = player["pending_resource"]
        if resource_id is None:
            return {"ok": False, "message": "선택할 자원이 없습니다."}
        can_craft = _can_craft(player, resource_id)
        if action == "energy":
            if player["energy_used"]:
                return {"ok": False, "message": "에너지는 게임당 한 번만 만들 수 있습니다."}
            player["energy_used"] = True
            player["crafted"].append({
                "id": "energy",
                "name": "에너지",
                "resource_id": resource_id,
            })
        elif action == "craft":
            if not can_craft:
                return {"ok": False, "message": "짝이 맞는 선택 물건이 없습니다."}
            _make_product(player, resource_id)
        else:
            if can_craft:
                return {
                    "ok": False,
                    "message": "짝이 맞는 물건을 만들거나 에너지로 사용해 주세요.",
                }
            player["held"].append(resource_id)
        player["pending_resource"] = None
        _advance_turn_locked(team_game)
        _finish_games_locked()
    broadcast_state()
    return {"ok": True}


@socketio.on("crafting_reset")
def on_crafting_reset():
    if not _is_host():
        return {"ok": False, "message": "호스트만 게임을 초기화할 수 있습니다."}
    global _phase
    with _lock:
        _phase = "setup"
        _selections.clear()
        _game_roster.clear()
        _team_games.clear()
    broadcast_state()
    return {"ok": True}
