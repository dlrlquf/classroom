import threading
import time

from flask import request
from flask_socketio import join_room

from apps.game.teams import TeamManager
from database import get_db
from extensions import socketio
import lobby


HOST_ROOM = "landflip_hosts"
GAME_ROOM = "landflip"
USER_ROOM_PREFIX = "landflip_user_"
MAX_TEAMS = 32
ACTION_COOLDOWN = 1.0
DURATION_OPTIONS = (1, 2, 3, 4, 5)
DEFAULT_DURATION_MINUTES = 5
MAP_SIZES = {
    "small": 9,
    "medium": 13,
    "large": 17,
}
NEIGHBORS = ((1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1))
TEAM_COLORS = (
    "#e11d48",
    "#2563eb",
    "#16a34a",
    "#ea580c",
    "#9333ea",
    "#0891b2",
    "#ca8a04",
    "#db2777",
)

_lock = threading.RLock()
_teams = TeamManager(mode="host", team_count=2, max_team_count=MAX_TEAMS)
_mode = "random"
_phase = "setup"
_configured = False
_map_size = "medium"
<<<<<<< HEAD:apps/game/landflip.py
_round_duration_seconds = 60
_ends_at = None
_round_id = 0
=======
_game_duration_minutes = DEFAULT_DURATION_MINUTES
_game_ends_at = None
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
_tile_owners = {}
_first_selections = set()
_last_action_at = {}
_roster = {}
_game_class_id = None


def _is_host():
    from routes import _is_admin_ip_allowed

    return _is_admin_ip_allowed()


def _team_color(team_id):
    if team_id <= len(TEAM_COLORS):
        return TEAM_COLORS[team_id - 1]
    hue = (team_id * 137.508) % 360
    return f"hsl({hue:.0f} 65% 45%)"


def _team_state_locked():
    state = _teams.host_state()
    teams = [
        {
            "id": team["id"],
            "name": team["name"],
            "color": _team_color(team["id"]),
            "members": team["members"],
            "member_count": len(team["members"]),
        }
        for team in state["teams"]
    ]
    return {
        "mode": _mode,
        "phase": _phase,
        "configured": _configured,
        "team_count": state["team_count"],
        "teams": teams,
        "unassigned": state["unassigned"],
        "participants": state["participants"],
        "map_size": _map_size,
<<<<<<< HEAD:apps/game/landflip.py
        "round_duration_seconds": _round_duration_seconds,
        "ends_at": _ends_at,
=======
        "duration_minutes": _game_duration_minutes,
        "max_team_size": TEAM_CHOICE_LIMIT if _mode == "participant" else None,
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
    }


def _public_team_state_locked():
    state = _team_state_locked()
    return {
        "mode": state["mode"],
        "phase": state["phase"],
        "configured": state["configured"],
        "team_count": state["team_count"],
        "map_size": state["map_size"],
        "round_duration_seconds": state["round_duration_seconds"],
        "ends_at": state["ends_at"],
        "teams": [
            {
                "id": team["id"],
                "name": team["name"],
                "color": team["color"],
                "member_count": team["member_count"],
                "members": [{"name": member["name"]} for member in team["members"]],
            }
            for team in state["teams"]
        ],
        "unassigned_count": len(state["unassigned"]),
    }


def _claimed_tiles_locked():
    return [
        [q, r, team_id]
        for (q, r), team_id in sorted(
            _tile_owners.items(), key=lambda item: (item[0][1], item[0][0])
        )
    ]


def _remaining_time_ms_locked():
    if _phase != "running" or _game_ends_at is None:
        return None
    return max(0, int((_game_ends_at - time.monotonic()) * 1000))


def _participant_state_locked(client_id):
    state = _teams.participant_state(client_id)
    state["teams"] = [
        {**team, "color": _team_color(team["id"])}
        for team in state["teams"]
    ]
    if state["team"] is not None:
        state["team"]["color"] = _team_color(state["team"]["id"])
    return {
        "mode": _mode,
        "phase": _phase,
        "configured": _configured,
        "team_count": state["team_count"],
        "team": state["team"],
        "has_selected_first_tile": client_id in _first_selections,
        "teams": state["teams"],
        "map_size": _map_size,
<<<<<<< HEAD:apps/game/landflip.py
        "round_duration_seconds": _round_duration_seconds,
        "ends_at": _ends_at,
=======
        "remaining_ms": _remaining_time_ms_locked(),
        "max_team_size": TEAM_CHOICE_LIMIT if _mode == "participant" else None,
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
        "claimed_tiles": _claimed_tiles_locked(),
    }


def _host_state_locked():
    return {
        **_team_state_locked(),
        "claimed_tiles": _claimed_tiles_locked(),
    }


def _reset_for_class_locked(class_id):
    global _teams, _mode, _phase, _configured, _map_size
    global _round_duration_seconds, _ends_at, _round_id
    global _tile_owners, _first_selections, _last_action_at, _roster
    global _game_duration_minutes, _game_ends_at, _game_class_id

    if _game_class_id == class_id:
        return
    _teams = TeamManager(mode="host", team_count=2, max_team_count=MAX_TEAMS)
    _mode = "random"
    _phase = "setup"
    _configured = False
    _map_size = "medium"
<<<<<<< HEAD:apps/game/landflip.py
    _round_duration_seconds = 60
    _ends_at = None
    _round_id += 1
=======
    _game_duration_minutes = DEFAULT_DURATION_MINUTES
    _game_ends_at = None
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
    _tile_owners = {}
    _first_selections = set()
    _last_action_at = {}
    _roster = {}
    _game_class_id = class_id


def _seating_team_groups(columns, rows, seats, sessions):
    participant_ids_by_name = {}
    for client_id, name, _ in sessions:
        participant_ids_by_name.setdefault(name.casefold(), []).append(client_id)

    seats_by_order = {
        seat["seat_order"]: seat["student_name"]
        for seat in seats
    }
    groups = []
    for row_start in range(0, rows, 2):
        for column_start in range(0, columns, 2):
            members = []
            for row in range(row_start, min(row_start + 2, rows)):
                for column in range(column_start, min(column_start + 2, columns)):
                    name = seats_by_order.get(row * columns + column)
                    if not name:
                        continue
                    available = participant_ids_by_name.get(name.casefold())
                    if available:
                        members.append(available.pop(0))
            if len(members) in (3, 4):
                groups.append(members)
    return groups


def _load_seating_groups(class_id, sessions):
    db = get_db()
    class_row = db.execute(
        "SELECT columns_count, rows_count FROM seating_classes WHERE id = ?",
        (class_id,),
    ).fetchone()
    if class_row is None:
        return None, "선택한 반의 자리 배치를 찾을 수 없습니다."
    seats = db.execute(
        "SELECT seat_order, student_name FROM seating_seats "
        "WHERE class_id = ? ORDER BY seat_order",
        (class_id,),
    ).fetchall()
    return _seating_team_groups(
        class_row["columns_count"],
        class_row["rows_count"],
        seats,
        sessions,
    ), None


def _session_participants(sessions):
    return {client_id: name for client_id, name, _ in sessions}


def broadcast_team_state():
    class_id = lobby.get_selected_class_id()
    if class_id is None:
        return
    sessions = lobby.online_user_sessions_for_class(class_id)
    with _lock:
        if class_id != _game_class_id:
            return
        if _phase == "setup":
            _teams.set_participants(_session_participants(sessions))
        else:
            for client_id, name, _ in sessions:
                _teams.rename_participant(client_id, name)
        public_state = _public_team_state_locked()
        host_state = _host_state_locked()
        participant_states = [
            (client_id, _participant_state_locked(client_id))
            for client_id, _, _ in sessions
            if client_id in _teams.participants
        ]
<<<<<<< HEAD:apps/game/landflip.py
    socketio.emit("landflip_team_state", public_state, to=GAME_ROOM)
    socketio.emit("landflip_host_state", host_state, to=HOST_ROOM)
=======
    socketio.emit("landfliip_team_state", public_state, to=GAME_ROOM)
    socketio.emit("landfliip_host_state", {"ok": True, **host_state}, to=HOST_ROOM)
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
    for client_id, state in participant_states:
        socketio.emit(
            "landflip_user_state",
            state,
            to=USER_ROOM_PREFIX + client_id,
        )


<<<<<<< HEAD:apps/game/landflip.py
@socketio.on("landflip_sync")
def on_landflip_sync():
=======
def _finish_game_after(deadline):
    global _phase, _game_ends_at

    socketio.sleep(max(0, deadline - time.monotonic()))
    with _lock:
        if _phase != "running" or _game_ends_at != deadline:
            return
        _phase = "finished"
        _game_ends_at = None
        game_state = {
            "phase": _phase,
            "map_size": _map_size,
            "remaining_ms": 0,
        }
    broadcast_team_state()
    socketio.emit("landfliip_game_state", game_state, to=GAME_ROOM)


@socketio.on("landfliip_sync")
def on_landfliip_sync():
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
    if _is_host():
        class_id = lobby.get_selected_class_id()
        if class_id is None:
            return {"ok": False, "message": "먼저 반을 선택해 주세요."}
        join_room(HOST_ROOM)
        join_room(GAME_ROOM)
        sessions = lobby.online_user_sessions_for_class(class_id)
        with _lock:
            _reset_for_class_locked(class_id)
            if _phase == "setup":
                _teams.set_participants(_session_participants(sessions))
            return {"ok": True, **_host_state_locked()}

    client_id, user = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    class_id = user["class_id"]
    join_room(GAME_ROOM)
    join_room(USER_ROOM_PREFIX + client_id)
    sessions = lobby.online_user_sessions_for_class(class_id)
    with _lock:
        _reset_for_class_locked(class_id)
        if _phase == "setup":
            _teams.set_participants(_session_participants(sessions))
        elif client_id not in _roster:
            return {
                "ok": False,
                "message": "게임이 시작된 뒤에는 새로 참가할 수 없습니다.",
            }
        return {"ok": True, **_participant_state_locked(client_id)}


@socketio.on("landflip_team_configure")
def on_landflip_team_configure(data=None):
    global _mode, _configured, _game_class_id

    if not _is_host():
        return {"ok": False, "message": "호스트만 팀을 설정할 수 있습니다."}
    if not isinstance(data, dict):
        return {"ok": False, "message": "팀 설정이 올바르지 않습니다."}
    mode = data.get("mode")
    team_count = data.get("team_count")
    if mode not in ("seating", "random", "participant"):
        return {"ok": False, "message": "팀 구성 방식을 선택해 주세요."}
    class_id = lobby.get_selected_class_id()
    if class_id is None:
        return {"ok": False, "message": "먼저 반을 선택해 주세요."}
    sessions = lobby.online_user_sessions_for_class(class_id)
    seating_groups = None
    if mode == "seating":
        seating_groups, message = _load_seating_groups(class_id, sessions)
        if message:
            return {"ok": False, "message": message}
        if len(seating_groups) > MAX_TEAMS:
            return {
                "ok": False,
                "message": f"자리 배치로는 최대 {MAX_TEAMS}개 팀까지 만들 수 있습니다.",
            }
        team_count = max(2, len(seating_groups))
    elif (
        isinstance(team_count, bool)
        or not isinstance(team_count, int)
        or not 2 <= team_count <= 8
    ):
        return {"ok": False, "message": "팀 수는 2개에서 8개 사이여야 합니다."}

    participants = _session_participants(sessions)
    with _lock:
        _reset_for_class_locked(class_id)
        if _phase != "setup":
            return {
                "ok": False,
                "message": "게임이 진행 중일 때는 팀을 변경할 수 없습니다.",
            }
        _teams.set_participants(participants)
        manager_mode = "host" if mode == "seating" else mode
        ok, message = _teams.configure(manager_mode, team_count)
        if not ok:
            return {"ok": False, "message": message}
        _teams.set_participants(participants)
        if seating_groups is not None:
            for team_id, members in enumerate(seating_groups, 1):
                for client_id in members:
                    _teams.assign(client_id, team_id)
        _mode = mode
        _configured = True
        _game_class_id = class_id
    broadcast_team_state()
    return {"ok": True}


<<<<<<< HEAD:apps/game/landflip.py
@socketio.on("landflip_team_randomize")
def on_landflip_team_randomize():
=======
@socketio.on("landfliip_team_randomize")
def on_landfliip_team_randomize(data=None):
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
    if not _is_host():
        return {"ok": False, "message": "호스트만 참가자를 다시 배정할 수 있습니다."}
    class_id = lobby.get_selected_class_id()
    if class_id is None:
        return {"ok": False, "message": "먼저 반을 선택해 주세요."}
    sessions = lobby.online_user_sessions_for_class(class_id)
    with _lock:
        _reset_for_class_locked(class_id)
        if _phase != "setup" or _mode != "random":
            return {"ok": False, "message": "무작위 배정 모드에서만 사용할 수 있습니다."}
        _teams.set_participants(_session_participants(sessions))
        _teams.randomize()
    broadcast_team_state()
    return {"ok": True}


@socketio.on("landflip_team_assign")
def on_landflip_team_assign(data=None):
    if not _is_host():
        return {"ok": False, "message": "호스트만 자리 기반 팀 배정을 변경할 수 있습니다."}
    if not isinstance(data, dict):
        return {"ok": False, "message": "팀 배정 정보가 올바르지 않습니다."}
    client_id = data.get("client_id")
    if not isinstance(client_id, str):
        return {"ok": False, "message": "참가자 정보가 올바르지 않습니다."}
    class_id = lobby.get_selected_class_id()
    if class_id is None:
        return {"ok": False, "message": "먼저 반을 선택해 주세요."}
    with _lock:
        _reset_for_class_locked(class_id)
        if _phase != "setup" or _mode != "seating":
            return {"ok": False, "message": "자리 기반 분배에서만 사용할 수 있습니다."}
        ok, message = _teams.assign(client_id, data.get("team_id"))
        if not ok:
            return {"ok": False, "message": message}
    broadcast_team_state()
    return {"ok": True}


@socketio.on("landflip_team_choose")
def on_landflip_team_choose(data=None):
    client_id, user = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    if not isinstance(data, dict):
        return {"ok": False, "message": "팀 선택 정보가 올바르지 않습니다."}
    sessions = lobby.online_user_sessions_for_class(user["class_id"])
    with _lock:
        if _phase != "setup" or _mode != "participant":
            return {"ok": False, "message": "참가자가 팀을 선택할 수 없는 상태입니다."}
        if user["class_id"] != _game_class_id:
            return {"ok": False, "message": "현재 반의 게임에 참가할 수 없습니다."}
        _teams.set_participants(_session_participants(sessions))
        ok, message = _teams.choose_team(client_id, data.get("team_id"))
        if not ok:
            return {"ok": False, "message": message}
        user_state = _participant_state_locked(client_id)
    broadcast_team_state()
    return {"ok": True, **user_state}


@socketio.on("landflip_start")
def on_landflip_start(data=None):
    global _phase, _map_size, _tile_owners, _first_selections
<<<<<<< HEAD:apps/game/landflip.py
    global _last_action_at, _roster, _round_duration_seconds, _ends_at
    global _round_id
=======
    global _last_action_at, _roster, _game_duration_minutes, _game_ends_at
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py

    if not _is_host():
        return {"ok": False, "message": "호스트만 게임을 시작할 수 있습니다."}
    if not isinstance(data, dict) or data.get("map_size") not in MAP_SIZES:
        return {"ok": False, "message": "지도 크기를 선택해 주세요."}
<<<<<<< HEAD:apps/game/landflip.py
    duration = data.get("round_duration_seconds")
    if (
        isinstance(duration, bool)
        or not isinstance(duration, int)
        or not 15 <= duration <= 300
    ):
        return {
            "ok": False,
            "message": "게임 시간은 15초에서 300초 사이로 설정해 주세요.",
        }
=======
    duration_minutes = data.get("duration_minutes")
    if (
        isinstance(duration_minutes, bool)
        or not isinstance(duration_minutes, int)
        or duration_minutes not in DURATION_OPTIONS
    ):
        return {"ok": False, "message": "게임 진행 시간을 선택해 주세요."}
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
    class_id = lobby.get_selected_class_id()
    if class_id is None:
        return {"ok": False, "message": "먼저 반을 선택해 주세요."}
    sessions = lobby.online_user_sessions_for_class(class_id)
    with _lock:
        _reset_for_class_locked(class_id)
        if _phase != "setup" or not _configured:
            return {"ok": False, "message": "먼저 팀을 설정해 주세요."}
        _teams.set_participants(_session_participants(sessions))
        state = _teams.host_state()
        if not state["participants"]:
            return {"ok": False, "message": "참가자가 한 명도 없습니다."}
        if state["unassigned"]:
            return {"ok": False, "message": "모든 참가자를 팀에 배정해 주세요."}
        active_teams = [team for team in state["teams"] if team["members"]]
        if len(active_teams) < 2:
            return {"ok": False, "message": "게임을 시작하려면 두 팀 이상이 필요합니다."}
        _roster = {
            member["id"]: {
                "name": member["name"],
                "team_id": team["id"],
                "team_name": team["name"],
            }
            for team in state["teams"]
            for member in team["members"]
        }
        _map_size = data["map_size"]
        _game_duration_minutes = duration_minutes
        _game_ends_at = time.monotonic() + duration_minutes * 60
        game_ends_at = _game_ends_at
        _tile_owners = {}
        _first_selections = set()
        _last_action_at = {}
        _phase = "running"
<<<<<<< HEAD:apps/game/landflip.py
        _round_duration_seconds = duration
        _ends_at = int(time.time() * 1000) + duration * 1000
        _round_id += 1
        round_id = _round_id
        game_state = {
            "phase": _phase,
            "map_size": _map_size,
            "round_duration_seconds": _round_duration_seconds,
            "ends_at": _ends_at,
        }
=======
        game_state = {
            "phase": _phase,
            "map_size": _map_size,
            "remaining_ms": _remaining_time_ms_locked(),
        }
    socketio.start_background_task(_finish_game_after, game_ends_at)
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
    broadcast_team_state()
    socketio.emit("landflip_game_state", game_state, to=GAME_ROOM)
    socketio.start_background_task(_run_round_timer, round_id, duration)
    return {"ok": True}


@socketio.on("landflip_tile_claim")
def on_landflip_tile_claim(data=None):
    if not isinstance(data, dict):
        return {"ok": False, "message": "타일 정보가 올바르지 않습니다."}
    q, r = data.get("q"), data.get("r")
    if (
        isinstance(q, bool)
        or not isinstance(q, int)
        or isinstance(r, bool)
        or not isinstance(r, int)
    ):
        return {"ok": False, "message": "타일 위치가 올바르지 않습니다."}
    client_id, user = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    now = time.monotonic()
    with _lock:
        if _phase != "running":
            return {"ok": False, "message": "현재 게임이 진행 중이 아닙니다."}
        if user["class_id"] != _game_class_id:
            return {"ok": False, "message": "현재 반의 게임에 참가할 수 없습니다."}
        player = _roster.get(client_id)
        if player is None:
            return {"ok": False, "message": "게임 시작 후에는 참가할 수 없습니다."}
        radius = MAP_SIZES[_map_size]
        axial_q = q - radius
        axial_r = r - radius
        if max(abs(axial_q), abs(axial_r), abs(axial_q + axial_r)) > radius:
            return {"ok": False, "message": "지도 밖의 타일입니다."}
        last_action = _last_action_at.get(client_id)
        if last_action is not None and now - last_action < ACTION_COOLDOWN:
            return {
                "ok": False,
                "message": "타일 선택은 1초 간격으로 할 수 있습니다.",
                "retry_after_ms": max(
                    1,
                    int((ACTION_COOLDOWN - (now - last_action)) * 1000),
                ),
            }
        _last_action_at[client_id] = now
        team_id = player["team_id"]
        if _tile_owners.get((q, r)) == team_id:
            return {"ok": False, "message": "이미 우리 팀이 차지한 타일입니다."}
        if client_id in _first_selections and not any(
            _tile_owners.get((q + dq, r + dr)) == team_id
            for dq, dr in NEIGHBORS
        ):
            return {
                "ok": False,
                "message": "우리 팀 타일과 인접한 곳만 선택할 수 있습니다.",
            }
        _tile_owners[(q, r)] = team_id
        _first_selections.add(client_id)
    change = {"q": q, "r": r, "team_id": team_id}
    socketio.emit("landflip_tile_changed", change, to=GAME_ROOM)
    return {"ok": True, **change, "retry_after_ms": int(ACTION_COOLDOWN * 1000)}


<<<<<<< HEAD:apps/game/landflip.py
def _finish_round(round_id):
    global _phase
=======
@socketio.on("landfliip_end")
def on_landfliip_end(data=None):
    global _phase, _game_ends_at
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py

    with _lock:
        if _phase != "running" or round_id != _round_id:
            return False
        _phase = "finished"
        game_state = {
            "phase": _phase,
            "map_size": _map_size,
            "round_duration_seconds": _round_duration_seconds,
            "ends_at": _ends_at,
        }
    socketio.emit("landflip_game_state", game_state, to=GAME_ROOM)
    return True


def _run_round_timer(round_id, duration):
    socketio.sleep(duration)
    _finish_round(round_id)


@socketio.on("landflip_end")
def on_landflip_end():
    if not _is_host():
        return {"ok": False, "message": "호스트만 게임을 종료할 수 있습니다."}
    with _lock:
<<<<<<< HEAD:apps/game/landflip.py
        round_id = _round_id
    if not _finish_round(round_id):
        return {"ok": False, "message": "진행 중인 게임이 없습니다."}
    return {"ok": True}


@socketio.on("landflip_reset")
def on_landflip_reset():
    global _phase, _tile_owners, _first_selections, _last_action_at, _roster
    global _ends_at, _round_id
=======
        if _phase != "running":
            return {"ok": False, "message": "진행 중인 게임이 없습니다."}
        _phase = "finished"
        _game_ends_at = None
        game_state = {"phase": _phase, "map_size": _map_size, "remaining_ms": 0}
    socketio.emit("landfliip_game_state", game_state, to=GAME_ROOM)
    return {"ok": True}


@socketio.on("landfliip_reset")
def on_landfliip_reset(data=None):
    global _phase, _tile_owners, _first_selections, _last_action_at, _roster
    global _game_ends_at
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py

    if not _is_host():
        return {"ok": False, "message": "호스트만 게임을 초기화할 수 있습니다."}
    with _lock:
        _phase = "setup"
        _game_ends_at = None
        _tile_owners = {}
        _first_selections = set()
        _last_action_at = {}
        _roster = {}
<<<<<<< HEAD:apps/game/landflip.py
        _ends_at = None
        _round_id += 1
        game_state = {
            "phase": _phase,
            "map_size": _map_size,
            "round_duration_seconds": _round_duration_seconds,
            "ends_at": _ends_at,
        }
=======
        game_state = {"phase": _phase, "map_size": _map_size, "remaining_ms": None}
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
    broadcast_team_state()
    socketio.emit("landflip_game_state", game_state, to=GAME_ROOM)
    return {"ok": True}


def reset_for_class_end():
    global _teams, _mode, _phase, _configured, _map_size
    global _round_duration_seconds, _ends_at, _round_id
    global _tile_owners, _first_selections, _last_action_at, _roster
    global _game_duration_minutes, _game_ends_at, _game_class_id

    with _lock:
        _teams = TeamManager(mode="host", team_count=2, max_team_count=MAX_TEAMS)
        _mode = "random"
        _phase = "setup"
        _configured = False
        _map_size = "medium"
<<<<<<< HEAD:apps/game/landflip.py
        _round_duration_seconds = 60
        _ends_at = None
        _round_id += 1
=======
        _game_duration_minutes = DEFAULT_DURATION_MINUTES
        _game_ends_at = None
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:apps/game/landfliip.py
        _tile_owners = {}
        _first_selections = set()
        _last_action_at = {}
        _roster = {}
        _game_class_id = None
