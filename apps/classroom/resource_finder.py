import threading

from flask import request
from flask_socketio import join_room

import lobby
from extensions import socketio
from resource_catalog import RESOURCE_CHOICES

HOST_ROOM = "resource_finder_hosts"
CHOICES = RESOURCE_CHOICES
CHOICE_IDS = frozenset(choice["id"] for choice in CHOICES)

_lock = threading.RLock()
_started = False
_choices = {}


def _is_host():
    from routes import _is_admin_ip_allowed

    return _is_admin_ip_allowed()


def _host_state_locked():
    counts = {choice_id: 0 for choice_id in CHOICE_IDS}
    selected_names = {choice_id: [] for choice_id in CHOICE_IDS}
    for selection in _choices.values():
        choice_id = selection["choice"]
        if choice_id in counts:
            counts[choice_id] += 1
            selected_names[choice_id].append(selection["name"])
    return {
        "started": _started,
        "resources": [
            {
                **choice,
                "count": counts[choice["id"]],
                "names": sorted(selected_names[choice["id"]], key=str.casefold),
            }
            for choice in CHOICES
        ],
    }


def _emit_host_state(state):
    socketio.emit("resource_state", state, room=HOST_ROOM)


def rename_participant(client_id, name):
    with _lock:
        selection = _choices.get(client_id)
        if selection is None:
            return
        selection["name"] = name
        state = _host_state_locked()
    _emit_host_state(state)


@socketio.on("resource_host_sync")
def on_resource_host_sync():
    if not _is_host():
        return {"ok": False, "message": "호스트만 사용할 수 있습니다."}
    join_room(HOST_ROOM)
    with _lock:
        return {"ok": True, **_host_state_locked()}


@socketio.on("resource_user_sync")
def on_resource_user_sync():
    client_id, _ = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    with _lock:
        return {
            "ok": True,
            "started": _started,
            "choice": (
                _choices[client_id]["choice"]
                if client_id in _choices
                else None
            ),
        }


@socketio.on("resource_start")
def on_resource_start():
    if not _is_host():
        return {"ok": False, "message": "호스트만 진행을 시작할 수 있습니다."}
    join_room(HOST_ROOM)
    global _started
    with _lock:
        if _started:
            return {"ok": False, "message": "이미 진행 중입니다."}
        _choices.clear()
        _started = True
        state = _host_state_locked()
    socketio.emit("resource_available", {"started": True})
    _emit_host_state(state)
    return {"ok": True, **state}


@socketio.on("resource_choose")
def on_resource_choose(data=None):
    client_id, user = lobby.get_user_by_sid(request.sid)
    if client_id is None or user is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    choice_id = data.get("choice") if isinstance(data, dict) else None
    if not isinstance(choice_id, str) or choice_id not in CHOICE_IDS:
        return {"ok": False, "message": "자원을 하나 선택해 주세요."}
    with _lock:
        if not _started:
            return {"ok": False, "message": "호스트가 진행을 시작하지 않았습니다."}
        _choices[client_id] = {
            "choice": choice_id,
            "name": user["name"],
        }
        state = _host_state_locked()
    _emit_host_state(state)
    return {"ok": True, "choice": choice_id}


@socketio.on("resource_reset")
def on_resource_reset():
    if not _is_host():
        return {"ok": False, "message": "호스트만 초기화할 수 있습니다."}
    join_room(HOST_ROOM)
    global _started
    with _lock:
        _choices.clear()
        _started = False
        state = _host_state_locked()
    socketio.emit("resource_available", {"started": False})
    _emit_host_state(state)
    return {"ok": True, **state}
