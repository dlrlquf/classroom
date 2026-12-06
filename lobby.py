import re
import secrets
import threading
from urllib.parse import urlsplit

from flask import request
from flask_socketio import join_room

from apps.game import events
from database import get_db
from extensions import socketio

# 방 -> 앱 목록. 새 앱은 여기에 추가한다. 아직 구현되지 않은 앱은 ready=False.
ROOMS = {
    "class": {
        "name": "수업방",
        "apps": [
            {
                "id": "truefalse",
                "name": "참 / 거짓",
                "description": "참가자가 참 또는 거짓을 고르고 호스트가 선택 결과를 봅니다.",
                "ready": True,
            },
            {
                "id": "responses",
                "name": "응답 수집",
                "description": "참 / 거짓, 1~5 선택, 짧은 답변을 배포하고 결과를 모읍니다.",
                "ready": True,
            },
            {
                "id": "resource_finder",
                "name": "자원 찾기",
                "description": "참가자가 자원 하나를 선택하고 자원별 인원수를 확인합니다.",
                "ready": True,
            },
            {
                "id": "seating",
                "name": "자리 배치",
                "description": "반별 명단을 관리하고 드래그 앤 드랍으로 자리를 배치합니다.",
                "ready": True,
            },
            {
                "id": "question",
                "name": "질문하기",
                "description": "참가자들이 수업 흐름에 따라 활동합니다.",
                "ready": True,
            },
            {
                "id": "electron_simul",
                "name": "전자의 움직임",
                "description": "전자의 움직임을 시뮬레이션합니다.",
                "ready": True,
                "host_only": True,
            },
            {
                "id": "oneofmany",
                "name": "하나를 고르기",
                "description": "참가자들이 여러 선택지 중 하나를 고릅니다.",
                "ready": False
            }
            ,
            {
                "id": "class_quiz",
                "name": "퀴즈",
                "description": "호스트가 문제를 내고 참가자가 답을 맞춥니다.",
                "ready": False
            },
            {
                "id": "wordart",
                "name": "워드 아트",
                "description": "참가자들이 단어를 가지고 그림을 만듭니다.",
                "ready": False
            }
        ],
    },
    "game": {
        "name": "게임방",
        "apps": [
            {
                "id": "drawing",
                "name": "그림 맞추기",
                "description": "한 명이 그림을 그리고 나머지가 정답을 맞힙니다.",
                "ready": True,
            },
            {
                "id": "mindgame",
                "name": "눈치게임",
                "description": "참가자가 차례로 버튼을 누르며, 너무 빠르게 이어 누르면 게임이 끝납니다.",
                "ready": True,
            },
            {
                "id": "whackamole",
                "name": "두더지 잡기",
                "description": "호스트가 게임을 시작하고 참가자 화면과 동기화하는 두더지 잡기 게임입니다.",
                "ready": True,
            },
            {
                "id": "landgrab",
                "name": "땅따먹기",
                "description": "자원을 모아 인접한 땅을 구매하고 영토를 넓힙니다.",
                "ready": True,
            },
            {
                "id": "landfliip",
                "name": "땅따먹기2",
                "description": "팀을 구성해 인접한 타일을 차지하며 영토를 넓힙니다.",
                "ready": True,
            },
            {
                "id": "crafting",
                "name": "자원으로 물건 만들기",
                "description": "자원을 모아 물건을 만드는 게임입니다.",
                "ready": True,
            },
            {
                "id": "liar",
                "name": "라이어 게임",
                "description": "참가자 중 한 명이 거짓말을 하고 나머지가 이를 맞춥니다.",
                "ready": False
            },
            {
                "id": "game_quiz",
                "name": "퀴즈",
                "description": "호스트가 문제를 내고 참가자가 답을 맞춥니다.",
                "ready": False
            },
            {
                "id": "trading",
                "name": "트레이딩 게임",
                "description": "참가자들이 거래를 통해 자원을 모읍니다.",
                "ready": False
            },
            {
                "id": "food_chain",
                "name": "먹이사슬",
                "description": "참가자들은 야생에서 승리를 위해 경쟁합니다.",
                "ready": False
            }
        ],
    },
    "share": {"name": "나눔방", "apps": []},
}
APPS = {}
for _room_id, _room in ROOMS.items():
    for _app in _room["apps"]:
        if _app["id"] in APPS:
            raise ValueError(f"앱 id가 중복되었습니다: {_app['id']}")
        APPS[_app["id"]] = {**_app, "room_id": _room_id}

CLIENT_ID_PATTERN = re.compile(r"[A-Za-z0-9-]{16,64}")

_lock = threading.RLock()
# 서버 전체에서 접속 코드 하나, 참가자 풀 하나를 쓴다. 모든 앱이 현재 참가자를 그대로 사용한다.
_code = f"{secrets.randbelow(10**6):06d}"
_users = {}
_active_app = None
_selected_class_id = None
_class_started = False
_admin_client_id = None
_name_change_requests = set()
_host_view_path = None


def get_code():
    return _code


def get_host_view_path():
    with _lock:
        return _host_view_path


def get_admin_client_id():
    with _lock:
        return _admin_client_id


def get_class_list():
    return [
        {"id": row["id"], "name": row["name"]}
        for row in get_db().execute(
            "SELECT id, name FROM seating_classes ORDER BY name COLLATE NOCASE"
        ).fetchall()
    ]


def get_selected_class_id():
    global _selected_class_id
    if _selected_class_id is not None:
        return _selected_class_id

    setting = get_db().execute(
        "SELECT value FROM settings WHERE key = 'selected_class_id'"
    ).fetchone()
    if setting is None:
        return None
    try:
        class_id = int(setting["value"])
    except (TypeError, ValueError):
        return None
    row = get_db().execute(
        "SELECT id FROM seating_classes WHERE id = ?", (class_id,)
    ).fetchone()
    if row is None:
        return None
    _selected_class_id = class_id
    return class_id


def get_selected_class():
    class_id = get_selected_class_id()
    if class_id is None:
        return None
    row = get_db().execute(
        "SELECT id, name FROM seating_classes WHERE id = ?", (class_id,)
    ).fetchone()
    if row is None:
        return None
    return {"id": row["id"], "name": row["name"]}


def is_class_started():
    with _lock:
        return _class_started


def clear_selected_class(class_id):
    global _selected_class_id
    with _lock:
        if _selected_class_id == class_id:
            _selected_class_id = None
            get_db().execute(
                "DELETE FROM settings WHERE key = 'selected_class_id'"
            )
            get_db().commit()


def stop_class(skip_sid=None):
    global _class_started, _host_view_path
    with _lock:
        host_view_changed = _host_view_path != "/"
        _host_view_path = "/"
        _class_started = False
        online_sids = [
            user["sid"] for user in _users.values() if user["online"]
        ]
        for user in _users.values():
            if user["online"]:
                user["online"] = False
        _name_change_requests.clear()
    socketio.emit("class_stopped")
    if host_view_changed:
        socketio.emit(
            "host_view_changed",
            {"path": "/"},
            room="hosts",
            skip_sid=skip_sid,
        )
    for sid in online_sids:
        socketio.server.disconnect(sid)
    _broadcast_participants()


def _set_selected_class_id(class_id):
    global _selected_class_id, _class_started
    row = get_db().execute(
        "SELECT id, name FROM seating_classes WHERE id = ?", (class_id,)
    ).fetchone()
    if row is None:
        return None
    db = get_db()
    db.execute(
        "INSERT INTO settings (key, value) VALUES ('selected_class_id', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (str(class_id),),
    )
    db.commit()
    with _lock:
        _selected_class_id = class_id
        _class_started = True
        for user in _users.values():
            user["class_id"] = class_id
    return {"id": row["id"], "name": row["name"]}


def _participants_locked():
    return [
        {"client_id": client_id, "name": user["name"]}
        for client_id, user in _users.items()
        if user["online"]
    ]


def _broadcast_participants():
    with _lock:
        participants = _participants_locked()
        public_participants = [
            {"name": participant["name"]} for participant in participants
        ]
    socketio.emit("participants", {"participants": public_participants})
    socketio.emit("host_participants", {"participants": participants}, room="hosts")


def set_active_app(app_id):
    """호스트가 앱을 열거나 닫을 때 호출한다. 접속 중인 참가자 화면도 함께 바뀐다."""
    global _active_app
    with _lock:
        if _active_app == app_id:
            return
        _active_app = app_id
    socketio.emit("app_changed", {"app": app_id})


def get_user_by_sid(sid):
    with _lock:
        for client_id, user in _users.items():
            if (
                user["sid"] == sid
                and user["online"]
                and user["class_id"] is not None
            ):
                return client_id, dict(user)
    return None, None


def is_admin_sid(sid):
    with _lock:
        return any(
            client_id == _admin_client_id
            and user["sid"] == sid
            and user["online"]
            for client_id, user in _users.items()
        )


def admin_client_for_token(token):
    if not isinstance(token, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]{43}", token
    ):
        return None
    with _lock:
        user = _users.get(_admin_client_id)
        if (
            user is not None
            and user.get("admin_token") is not None
            and secrets.compare_digest(user["admin_token"], token)
        ):
            return _admin_client_id
    return None


def is_admin_session(client_id, token):
    return (
        isinstance(client_id, str)
        and admin_client_for_token(token) == client_id
    )


def online_users():
    with _lock:
        return {
            client_id: user["name"]
            for client_id, user in _users.items()
            if user["online"]
        }


def online_user_sessions():
    with _lock:
        return [
            (client_id, user["name"], user["sid"])
            for client_id, user in _users.items()
            if user["online"]
        ]


def online_user_sessions_for_class(class_id):
    with _lock:
        return [
            (client_id, user["name"], user["sid"])
            for client_id, user in _users.items()
            if user["online"] and user.get("class_id") == class_id
        ]


def online_user_sids_for_class(class_id):
    with _lock:
        return [
            user["sid"]
            for user in _users.values()
            if user["online"] and user.get("class_id") == class_id
        ]


def _error(message):
    return {"ok": False, "message": message}


def _is_valid_host_view_path(path):
    if not isinstance(path, str) or "\\" in path:
        return False
    try:
        parsed = urlsplit(path)
    except ValueError:
        return False
    if (
        not path.startswith("/")
        or path.startswith("//")
        or parsed.scheme
        or parsed.netloc
        or parsed.fragment
    ):
        return False
    if parsed.path in ("/", "/admin-home"):
        return True
    room_match = re.fullmatch(r"/room/([A-Za-z0-9_-]+)", parsed.path)
    if room_match:
        return room_match.group(1) in ROOMS
    app_match = re.fullmatch(r"/app/([A-Za-z0-9_-]+)", parsed.path)
    return app_match is not None and app_match.group(1) in APPS


@socketio.on("host_view_sync")
def on_host_view_sync(data=None):
    global _host_view_path
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 화면을 동기화할 수 있습니다.")
    path = data.get("path") if isinstance(data, dict) else None
    if not _is_valid_host_view_path(path):
        return _error("호스트 화면 경로가 올바르지 않습니다.")
    join_room("hosts")
    with _lock:
        if _host_view_path is None:
            _host_view_path = path
        current_path = _host_view_path
    return {"ok": True, "path": current_path}


@socketio.on("host_view_navigate")
def on_host_view_navigate(data=None):
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 화면을 동기화할 수 있습니다.")
    path = data.get("path") if isinstance(data, dict) else None
    if not _is_valid_host_view_path(path):
        return _error("호스트 화면 경로가 올바르지 않습니다.")
    join_room("hosts")
    set_host_view_path(path, skip_sid=request.sid)
    return {"ok": True, "path": path}


def set_host_view_path(path, skip_sid=None):
    global _host_view_path
    with _lock:
        if _host_view_path == path:
            return False
        _host_view_path = path
    kwargs = {"room": "hosts"}
    if skip_sid is not None:
        kwargs["skip_sid"] = skip_sid
    socketio.emit(
        "host_view_changed",
        {"path": path},
        **kwargs,
    )
    return True


@socketio.on("host_view_refresh")
def on_host_view_refresh(data=None):
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 화면을 새로고침할 수 있습니다.")
    path = data.get("path") if isinstance(data, dict) else None
    if not _is_valid_host_view_path(path):
        return _error("호스트 화면 경로가 올바르지 않습니다.")
    with _lock:
        if path != _host_view_path:
            return _error("현재 호스트 화면이 변경되었습니다. 다시 시도해 주세요.")
    socketio.emit(
        "host_view_refresh",
        {"path": path},
        room="hosts",
        skip_sid=request.sid,
    )
    return {"ok": True}


def on_disconnect(sid):
    with _lock:
        changed = False
        for client_id, user in _users.items():
            if user["sid"] == sid and user["online"]:
                user["online"] = False
                _name_change_requests.discard(client_id)
                changed = True
    if changed:
        _broadcast_participants()
        from apps.classroom import truefalse
        from apps.game import crafting, landfliip

        truefalse.broadcast_state()
        crafting.broadcast_state()
        landfliip.broadcast_team_state()


@socketio.on("participants_sync")
def on_participants_sync():
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 사용할 수 있습니다.")
    join_room("hosts")
    with _lock:
        return {"ok": True, "participants": _participants_locked()}


@socketio.on("participant_name_change_request")
def on_participant_name_change_request(data=None):
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 이름 변경을 요청할 수 있습니다.")
    client_id = data.get("client_id") if isinstance(data, dict) else None
    if not isinstance(client_id, str):
        return _error("참가자 정보가 올바르지 않습니다.")
    with _lock:
        user = _users.get(client_id)
        if user is None or not user["online"]:
            return _error("참가자가 현재 접속해 있지 않습니다.")
        _name_change_requests.add(client_id)
        sid = user["sid"]
        current_name = user["name"]
    socketio.emit(
        "name_change_requested",
        {"current_name": current_name},
        to=sid,
    )
    return {"ok": True}


@socketio.on("participant_kick")
def on_participant_kick(data=None):
    global _admin_client_id
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 참가자를 내보낼 수 있습니다.")
    client_id = data.get("client_id") if isinstance(data, dict) else None
    if not isinstance(client_id, str):
        return _error("참가자 정보가 올바르지 않습니다.")
    with _lock:
        user = _users.get(client_id)
        if user is None or not user["online"]:
            return _error("참가자가 현재 접속해 있지 않습니다.")
        sid = user["sid"]
        user["online"] = False
        _name_change_requests.discard(client_id)
        if client_id == _admin_client_id:
            _admin_client_id = None
            user.pop("admin_token", None)

    socketio.emit("participant_kicked", to=sid)
    socketio.server.disconnect(sid)
    _broadcast_participants()
    from apps.classroom import truefalse
    from apps.game import crafting, landfliip

    truefalse.broadcast_state()
    crafting.broadcast_state()
    landfliip.broadcast_team_state()
    return {"ok": True}


@socketio.on("participant_change_name")
def on_participant_change_name(data=None):
    if not isinstance(data, dict) or not isinstance(data.get("name"), str):
        return _error("새 이름을 입력해 주세요.")
    name = data["name"].strip()
    if not events.is_valid_nickname(name):
        return _error("이름은 1~16자이며 한글, 영문, 숫자를 사용할 수 있습니다.")

    with _lock:
        identity = next(
            (
                (client_id, user)
                for client_id, user in _users.items()
                if user["sid"] == request.sid and user["online"]
            ),
            None,
        )
        if identity is None:
            return _error("현재 참가자로 접속되어 있지 않습니다.")
        client_id, user = identity
        if client_id not in _name_change_requests:
            return _error("호스트가 이름 변경을 요청하지 않았습니다.")
        if any(
            other_id != client_id
            and other["online"]
            and other["name"].casefold() == name.casefold()
            for other_id, other in _users.items()
        ):
            return _error("이미 사용 중인 이름입니다.")
        old_name = user["name"]
        user["name"] = name
        _name_change_requests.discard(client_id)

    events.rename_player(request.sid, name)
    _broadcast_participants()
    from apps.classroom import resource_finder, truefalse
    from apps.game import crafting, landfliip, landgrab

    truefalse.broadcast_state()
    crafting.rename_participant(client_id, name)
    landfliip.broadcast_team_state()
    resource_finder.rename_participant(client_id, name)
    landgrab.rename_player(client_id, name)
    return {"ok": True, "name": name, "previous_name": old_name}


@socketio.on("user_join")
def on_user_join(data=None):
    if not isinstance(data, dict):
        return _error("접속 정보가 올바르지 않습니다.")
    code = str(data.get("code", "")).strip()
    name = str(data.get("name", "")).strip()
    client_id = str(data.get("client_id", ""))
    if not CLIENT_ID_PATTERN.fullmatch(client_id):
        return _error("기기 식별값이 올바르지 않습니다.")
    if code != _code:
        return _error("접속 코드가 올바르지 않습니다.")
    if not events.is_valid_nickname(name):
        return _error("이름은 1~16자이며 한글, 영문, 숫자를 사용할 수 있습니다.")
    class_started = is_class_started()
    class_id = get_selected_class_id() if class_started else None
    if class_started and class_id is None:
        return _error("호스트가 수업 반을 아직 선택하지 않았습니다.")

    with _lock:
        if any(
            other_id != client_id
            and other["online"]
            and other["name"].casefold() == name.casefold()
            for other_id, other in _users.items()
        ):
            return _error("이미 사용 중인 이름입니다.")
        user = _users.get(client_id)
        old_sid = user["sid"] if user else None
        notice = None
        if class_started and old_sid is not None and events.has_player(old_sid):
            # 같은 기기의 재접속: 기존 게임 상태를 새 연결로 옮긴다.
            events.rekey_player(old_sid, request.sid)
            reconnected = True
        elif class_started:
            reconnected = False
            notice = events.join_game(request.sid, name)
        else:
            reconnected = False
        _users[client_id] = {
            "name": name,
            "sid": request.sid,
            "online": True,
            "class_id": class_id,
        }
        if user and "admin_token" in user:
            _users[client_id]["admin_token"] = user["admin_token"]
        admin_token = (
            _users[client_id].get("admin_token")
            if client_id == _admin_client_id
            else None
        )
        active_app = _active_app

    _broadcast_participants()
    if admin_token is not None:
        socketio.emit("admin_granted", {"token": admin_token}, to=request.sid)
    from apps.classroom import truefalse
    from apps.game import crafting, landfliip

    truefalse.broadcast_state()
    crafting.broadcast_state()
    landfliip.broadcast_team_state()
    return {
        "ok": True,
        "app": active_app,
        "name": name,
        "reconnected": reconnected,
        "notice": notice,
    }


@socketio.on("lobby_start_class")
def on_lobby_start_class(data=None):
    global _admin_client_id, _host_view_path
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 반을 선택할 수 있습니다.")
    class_id = data.get("class_id") if isinstance(data, dict) else None
    admin_client_id = data.get("admin_client_id") if isinstance(data, dict) else None
    if isinstance(class_id, bool) or not isinstance(class_id, int):
        return _error("반 정보를 올바르게 선택해 주세요.")
    if admin_client_id is not None:
        if not isinstance(admin_client_id, str):
            return _error("관리자 참가자 정보가 올바르지 않습니다.")
        with _lock:
            admin_user = _users.get(admin_client_id)
            if admin_user is None or not admin_user["online"]:
                return _error("관리자로 지정할 참가자가 현재 접속해 있지 않습니다.")

    selected_class = _set_selected_class_id(class_id)
    if selected_class is None:
        return _error("선택한 반을 찾을 수 없습니다.")
    admin_sid = None
    admin_token = None
    with _lock:
        _admin_client_id = admin_client_id
        _host_view_path = "/admin-home"
        for client_id, user in _users.items():
            user.pop("admin_token", None)
            if user["online"]:
                user["class_id"] = class_id
        if admin_client_id is not None:
            admin_user = _users[admin_client_id]
            admin_user["admin_token"] = secrets.token_urlsafe(32)
            admin_sid = admin_user["sid"]
        participant_sids = [
            user["sid"] for user in _users.values() if user["online"]
        ]
    for sid in participant_sids:
        _, user = get_user_by_sid(sid)
        if user is not None:
            events.join_game(sid, user["name"])
        socketio.emit(
            "class_started",
            {"app": _active_app},
            to=sid,
        )
    if admin_sid is not None:
        with _lock:
            admin_token = _users[admin_client_id]["admin_token"]
        socketio.emit("admin_granted", {"token": admin_token}, to=admin_sid)
    socketio.emit(
        "host_view_changed",
        {"path": "/admin-home"},
        room="hosts",
        skip_sid=request.sid,
    )
    return {"ok": True, "class": selected_class}


@socketio.on("lobby_set_admin_participant")
def on_lobby_set_admin_participant(data=None):
    global _admin_client_id
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 관리자 참가자를 설정할 수 있습니다.")
    if not isinstance(data, dict):
        return _error("관리자 참가자 정보가 올바르지 않습니다.")
    admin_client_id = data.get("admin_client_id")
    if admin_client_id is not None and not isinstance(admin_client_id, str):
        return _error("관리자 참가자 정보가 올바르지 않습니다.")

    admin_sid = None
    with _lock:
        if admin_client_id is not None:
            admin_user = _users.get(admin_client_id)
            if admin_user is None or not admin_user["online"]:
                return _error("관리자로 지정할 참가자가 현재 접속해 있지 않습니다.")
        for user in _users.values():
            user.pop("admin_token", None)
        _admin_client_id = admin_client_id
        if _class_started and admin_client_id is not None:
            admin_user = _users[admin_client_id]
            admin_user["admin_token"] = secrets.token_urlsafe(32)
            admin_token = admin_user["admin_token"]
            admin_sid = admin_user["sid"]
        class_started = _class_started

    if admin_sid is not None:
        socketio.emit(
            "admin_granted",
            {"token": admin_token},
            to=admin_sid,
        )
    return {
        "ok": True,
        "admin_client_id": admin_client_id,
        "class_started": class_started,
    }


@socketio.on("lobby_stop_class")
def on_lobby_stop_class(data=None):
    from routes import _is_admin_ip_allowed

    if not _is_admin_ip_allowed():
        return _error("호스트만 수업을 종료할 수 있습니다.")
    if not is_class_started():
        return {"ok": True, "class_started": False}
    stop_class(skip_sid=request.sid)
    from apps.game import landfliip

    landfliip.reset_for_class_end()
    set_active_app(None)
    return {"ok": True, "class_started": False}
