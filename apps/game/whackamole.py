import random
import threading
import time

from flask import request
from flask_socketio import join_room

import lobby
from extensions import socketio

HOST_ROOM = "whackamole_hosts"
HOLE_COUNT = 10
SCORE_UNITS_PER_POINT = 10_000
MOLE_SCORE_UNITS_PER_MS = 10
HAMMER_HIDDEN_SCORE_UNITS_PER_MS = 1
<<<<<<< HEAD
HAMMER_HIT_SCORE_UNITS = 5 * SCORE_UNITS_PER_POINT
ROLE_ANNOUNCEMENT_SECONDS = 2.5
=======
HAMMER_HIT_SCORE_UNITS = 3 * SCORE_UNITS_PER_POINT
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde

_lock = threading.RLock()
_phase = "waiting"
_game_id = 0
_current_round = 0
_round_duration_seconds = 30
_minimum_mole_exposure_ms = 300
_game_completed = False
_competition_mode = "league"
_competition_game_count = 5
_competition_game_number = 1
_tournament_round_number = 1
_tournament_total_rounds = 0
_round_deadline = None
_ends_at = None
_assignments = {}
_rooms = []
_unpaired = []
_room_states = {}
_stunned_until = {}
_scores = {}
_match_scores = {}
_match_hits = {}
_match_mole_exposure_ms = {}
_total_hits = {}
_total_mole_exposure_ms = {}
_all_participants = []
_league_schedule = []
_league_history = []
_tournament_survivors = []
_tournament_byes = []
_tournament_history = []
_competition_winner = None


def _state_locked():
    return {
        "phase": _phase,
        "round_number": _current_round,
        "total_rounds": 2,
        "round_duration_seconds": _round_duration_seconds,
        "minimum_mole_exposure_ms": _minimum_mole_exposure_ms,
        "round_remaining_ms": _round_remaining_ms_locked(),
        "game_completed": _game_completed,
        "competition_mode": _competition_mode,
        "competition_game_count": _competition_game_count,
        "competition_game_number": _competition_game_number,
        "tournament_round_number": _tournament_round_number,
        "tournament_total_rounds": _tournament_total_rounds,
        "winner": _winner_name_locked(),
        "ends_at": _ends_at,
        "league_standings": _league_standings_locked(),
        "league_history": _league_history_payload_locked(),
        "tournament_bracket": _tournament_bracket_locked(),
        "rooms": [
            {
                "id": room["id"],
                "members": [
                    {
                        **dict(member),
                        "score": _score_value(member["client_id"]),
                        "match_score": round(
                            _match_scores.get(member["client_id"], 0)
                            / SCORE_UNITS_PER_POINT,
                            2,
                        ),
                    }
                    for member in room["members"]
                ],
                "state": _room_state_locked(room["id"]),
                "winner": _room_winner_locked(room),
            }
            for room in _rooms
        ],
        "unpaired": list(_unpaired),
    }


def _participant_state_locked(client_id, name=None):
    assignment = _assignments.get(client_id, {})
    partner = assignment.get("partner")
    room_id = assignment.get("room")
    room = next((room for room in _rooms if room["id"] == room_id), None)
    return {
        "ok": True,
        "phase": _phase,
        "name": assignment.get("name", name or ""),
        "round_number": _current_round,
        "total_rounds": 2,
        "round_duration_seconds": _round_duration_seconds,
        "minimum_mole_exposure_ms": _minimum_mole_exposure_ms,
        "round_remaining_ms": _round_remaining_ms_locked(),
        "game_completed": _game_completed,
        "competition_mode": _competition_mode,
        "competition_game_count": _competition_game_count,
        "competition_game_number": _competition_game_number,
        "tournament_round_number": _tournament_round_number,
        "tournament_total_rounds": _tournament_total_rounds,
        "winner": _winner_name_locked(),
        "ends_at": _ends_at,
        "room": assignment.get("room"),
        "role": assignment.get("role"),
        "partner": {"name": partner["name"]} if partner else None,
        "score": _score_value(client_id),
        "partner_score": (
            _score_value(partner["client_id"]) if partner else 0
        ),
        "room_winner": _room_winner_locked(room) if room else None,
        "room_state": _room_state_locked(room_id) if room_id in _room_states else None,
        "stun_remaining_ms": _stun_remaining_ms_locked(client_id),
        "bye": assignment.get("bye", False),
        "eliminated": assignment.get("eliminated", False),
        "waiting_for_partner": (
            _phase == "playing"
            and room_id is None
            and not assignment.get("bye", False)
            and not assignment.get("eliminated", False)
        ),
    }


def _is_host():
    from routes import _is_admin_ip_allowed

    return _is_admin_ip_allowed()


def _room_state_locked(room_id):
    state = dict(_room_states[room_id])
    state.pop("score_updated_at_ms", None)
    state["hammer_stun_remaining_ms"] = 0
    if state["last_swing"] == "miss":
        hammer = next(
            (
                member
                for room in _rooms
                if room["id"] == room_id
                for member in room["members"]
                if member["role"] == "hammer"
            ),
            None,
        )
        if hammer is not None:
            state["hammer_stun_remaining_ms"] = _stun_remaining_ms_locked(
                hammer["client_id"]
            )
    if state["mole_stunned"]:
        mole = next(
            member
            for room in _rooms
            if room["id"] == room_id
            for member in room["members"]
            if member["role"] == "mole"
        )
        state["mole_stun_remaining_ms"] = _stun_remaining_ms_locked(
            mole["client_id"]
        )
    else:
        state["mole_stun_remaining_ms"] = 0
    return state


def _score_value(client_id):
    return round(_scores.get(client_id, 0) / SCORE_UNITS_PER_POINT, 2)


def _league_standings_locked():
    stats = {
        participant["client_id"]: {
            "played": 0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "byes": 0,
        }
        for participant in _all_participants
    }
    for game in _league_history:
        for match in game["matches"]:
            for player in match["players"]:
                player_stats = stats[player["client_id"]]
                player_stats["played"] += 1
                if match["winner_id"] is None:
                    player_stats["draws"] += 1
                elif match["winner_id"] == player["client_id"]:
                    player_stats["wins"] += 1
                else:
                    player_stats["losses"] += 1
        for client_id in game["byes"]:
            stats[client_id]["byes"] += 1

    participants = sorted(
        _all_participants,
        key=lambda participant: (
            -_scores.get(participant["client_id"], 0),
            -_total_hits.get(participant["client_id"], 0),
            -_total_mole_exposure_ms.get(participant["client_id"], 0),
        ),
    )
    standings = []
    previous_rank_key = None
    rank = 0
    for index, participant in enumerate(participants, start=1):
        client_id = participant["client_id"]
        rank_key = (
            _scores.get(client_id, 0),
            _total_hits.get(client_id, 0),
            _total_mole_exposure_ms.get(client_id, 0),
        )
        if rank_key != previous_rank_key:
            rank = index
            previous_rank_key = rank_key
        standings.append({
            "rank": rank,
            "name": participant["name"],
            "score": _score_value(client_id),
            **stats[client_id],
        })
    return standings


def _league_history_payload_locked():
    participants_by_id = {
        participant["client_id"]: participant["name"]
        for participant in _all_participants
    }
    return [
        {
            "game_number": game["game_number"],
            "matches": [
                {
                    "players": [
                        {
                            "name": participants_by_id[player["client_id"]],
                            "score": round(
                                player["score_units"] / SCORE_UNITS_PER_POINT,
                                2,
                            ),
                        }
                        for player in match["players"]
                    ],
                    "winner": (
                        participants_by_id[match["winner_id"]]
                        if match["winner_id"] is not None
                        else "무승부"
                    ),
                }
                for match in game["matches"]
            ],
            "byes": [
                participants_by_id[client_id]
                for client_id in game["byes"]
            ],
        }
        for game in _league_history
    ]


def _record_league_game_locked():
    if any(
        game["game_number"] == _competition_game_number
        for game in _league_history
    ):
        return
    matches = []
    for room in _rooms:
        players = [
            {
                "client_id": member["client_id"],
                "score_units": _match_scores.get(member["client_id"], 0),
            }
            for member in room["members"]
        ]
        first_score = players[0]["score_units"]
        second_score = players[1]["score_units"]
        winner_id = None
        if first_score != second_score:
            winner_id = (
                players[0]["client_id"]
                if first_score > second_score
                else players[1]["client_id"]
            )
        matches.append({"players": players, "winner_id": winner_id})
    _league_history.append({
        "game_number": _competition_game_number,
        "matches": matches,
        "byes": [
            member["client_id"]
            for member in _unpaired
            if member["status"] == "부전승"
        ],
    })


def _tournament_round_payload_locked(round_record, status):
    participants_by_id = {
        participant["client_id"]: participant["name"]
        for participant in _all_participants
    }
    return {
        "round_number": round_record["round_number"],
        "status": status,
        "byes": [
            participants_by_id[client_id]
            for client_id in round_record["byes"]
        ],
        "matches": [
            {
                "players": [
                    {
                        "name": participants_by_id[player["client_id"]],
                        "score": round(
                            player["score_units"] / SCORE_UNITS_PER_POINT,
                            2,
                        ),
                    }
                    for player in match["players"]
                ],
                "winner": (
                    participants_by_id[match["winner_id"]]
                    if match["winner_id"] is not None
                    else None
                ),
                "eliminated": [
                    participants_by_id[player["client_id"]]
                    for player in match["players"]
                    if (
                        match["winner_id"] is not None
                        and player["client_id"] != match["winner_id"]
                    )
                ],
            }
            for match in round_record["matches"]
        ],
    }


def _record_tournament_round_locked():
    if any(
        item["round_number"] == _tournament_round_number
        for item in _tournament_history
    ):
        return
    _tournament_history.append({
        "round_number": _tournament_round_number,
        "byes": list(_tournament_byes),
        "matches": [
            {
                "players": [
                    {
                        "client_id": member["client_id"],
                        "score_units": _match_scores.get(member["client_id"], 0),
                    }
                    for member in room["members"]
                ],
                "winner_id": room.get("winner_id"),
            }
            for room in _rooms
        ],
    })


def _tournament_bracket_locked():
    bracket = [
        _tournament_round_payload_locked(round_record, "완료")
        for round_record in _tournament_history
    ]
    if (
        _rooms
        and not _game_completed
        and not any(
            item["round_number"] == _tournament_round_number
            for item in _tournament_history
        )
    ):
        current_round = {
            "round_number": _tournament_round_number,
            "byes": list(_tournament_byes),
            "matches": [
                {
                    "players": [
                        {
                            "client_id": member["client_id"],
                            "score_units": _match_scores.get(
                                member["client_id"],
                                0,
                            ),
                        }
                        for member in room["members"]
                    ],
                    "winner_id": room.get("winner_id"),
                }
                for room in _rooms
            ],
        }
        bracket.append(
            _tournament_round_payload_locked(
                current_round,
                (
                    "진행 중"
                    if _phase == "playing"
                    else "역할 안내 중"
                    if _phase == "starting"
                    else "중단"
                ),
            )
        )
    return bracket


def _round_remaining_ms_locked():
    if _phase != "playing" or _round_deadline is None:
        return 0
    return max(0, int((_round_deadline - time.monotonic()) * 1000))


def _room_winner_locked(room):
    if not _game_completed:
        return None
    if _competition_mode == "tournament" and room.get("winner_id") is not None:
        winner_id = room["winner_id"]
        return next(
            (member["name"] for member in room["members"]
             if member["client_id"] == winner_id),
            None,
        )
    if _competition_mode == "league" and _competition_game_count > 1:
        return None
    first, second = room["members"]
    first_score = _scores.get(first["client_id"], 0)
    second_score = _scores.get(second["client_id"], 0)
    if first_score == second_score:
        return "무승부"
    return first["name"] if first_score > second_score else second["name"]


def _score_payload_locked(client_id):
    assignment = _assignments.get(client_id, {})
    partner = assignment.get("partner")
    room_id = assignment.get("room")
    room = next(
        (room for room in _rooms if room["id"] == room_id),
        None,
    )
    return {
        "score": _score_value(client_id),
        "partner_score": (
            _score_value(partner["client_id"]) if partner else 0
        ),
        "room_winner": _room_winner_locked(room) if room else None,
        "round_remaining_ms": _round_remaining_ms_locked(),
        "competition_mode": _competition_mode,
        "competition_game_count": _competition_game_count,
        "competition_game_number": _competition_game_number,
        "tournament_round_number": _tournament_round_number,
        "tournament_total_rounds": _tournament_total_rounds,
        "bye": assignment.get("bye", False),
        "eliminated": assignment.get("eliminated", False),
        "winner": _winner_name_locked(),
        "game_completed": _game_completed,
    }


def _update_room_score_locked(room_id, now_ms=None):
    room_state = _room_states[room_id]
    if now_ms is None:
        now_ms = time.monotonic_ns() // 1_000_000
    previous_ms = room_state.get("score_updated_at_ms", now_ms)
    elapsed_ms = max(0, now_ms - previous_ms)

    if _phase == "playing" and elapsed_ms:
        room = next(
            (room for room in _rooms if room["id"] == room_id),
            None,
        )
    else:
        room = None

    if room is not None and elapsed_ms:
        mole = next(member for member in room["members"] if member["role"] == "mole")
        hammer = next(
            member for member in room["members"] if member["role"] == "hammer"
        )
        if room_state["mole_visible"]:
            exposure_units = elapsed_ms * MOLE_SCORE_UNITS_PER_MS
            _match_mole_exposure_ms[mole["client_id"]] = (
                _match_mole_exposure_ms.get(mole["client_id"], 0) + elapsed_ms
            )
            _total_mole_exposure_ms[mole["client_id"]] = (
                _total_mole_exposure_ms.get(mole["client_id"], 0) + elapsed_ms
            )
            if not room_state["mole_stunned"]:
                _scores[mole["client_id"]] = (
                    _scores.get(mole["client_id"], 0)
                    + exposure_units
                )
                _match_scores[mole["client_id"]] = (
                    _match_scores.get(mole["client_id"], 0) + exposure_units
                )
        else:
            hidden_score_units = elapsed_ms * HAMMER_HIDDEN_SCORE_UNITS_PER_MS
            _scores[hammer["client_id"]] = (
                _scores.get(hammer["client_id"], 0) + hidden_score_units
            )
            _match_scores[hammer["client_id"]] = (
                _match_scores.get(hammer["client_id"], 0) + hidden_score_units
            )

    room_state["score_updated_at_ms"] = now_ms


def _update_all_room_scores_locked(now_ms=None):
    if now_ms is None:
        now_ms = time.monotonic_ns() // 1_000_000
    for room in _rooms:
        _update_room_score_locked(room["id"], now_ms)


def _new_room_state(score_started_at_ms):
    return {
        "mole_visible": False,
        "mole_hole_index": None,
        "mole_visible_since_ms": None,
        "mole_hide_pending": False,
        "mole_hide_token": 0,
        "mole_stunned": False,
        "mole_stunned_until_ms": None,
        "score_updated_at_ms": score_started_at_ms,
        "last_swing": None,
        "last_signal": None,
        "last_actor": None,
        "last_signal_time_ms": None,
        "last_hole_index": None,
    }


def _round_robin_rounds(participant_ids):
    if len(participant_ids) < 2:
        return []
    circle = list(participant_ids)
    if len(circle) % 2:
        circle = circle[::2] + [None] + list(reversed(circle[1::2]))
    else:
        circle = circle[::2] + list(reversed(circle[1::2]))

    rounds = []
    for _ in range(len(circle) - 1):
        pairs = []
        bye = None
        for index in range(len(circle) // 2):
            first = circle[index]
            second = circle[-index - 1]
            if first is None:
                bye = second
            elif second is None:
                bye = first
            else:
                pairs.append((first, second))
        rounds.append({"pairs": pairs, "bye": bye})
        circle = [circle[0], circle[-1], *circle[1:-1]]
    return rounds


def _build_league_schedule(participant_ids):
    order = list(participant_ids)
    max_rounds = len(order) if len(order) % 2 else max(1, len(order) - 1)
    schedule = []
    met_pairs = set()
    previous_bye = None

    for _ in range(max_rounds):
        if previous_bye in order:
            order = [previous_bye] + [
                client_id for client_id in order if client_id != previous_bye
            ]
        candidates = _round_robin_rounds(order)
        if not candidates:
            break
        fresh_candidates = []
        for candidate in candidates:
            fresh_pairs = [
                frozenset(pair)
                for pair in candidate["pairs"]
                if frozenset(pair) not in met_pairs
            ]
            fresh_candidates.append((candidate, fresh_pairs))
        fully_fresh = next(
            (
                candidate
                for candidate, fresh_pairs in fresh_candidates
                if len(fresh_pairs) == len(candidate["pairs"])
            ),
            None,
        )
        if fully_fresh is not None:
            chosen = fully_fresh
        else:
            chosen, fresh_pairs = max(
                fresh_candidates,
                key=lambda option: len(option[1]),
            )
            if not fresh_pairs:
                break
        schedule.append(chosen)
        met_pairs.update(frozenset(pair) for pair in chosen["pairs"])
        previous_bye = chosen["bye"]

    return schedule


def _make_tournament_pairings(survivors):
    if len(survivors) < 2:
        return [], list(survivors)
    bracket_size = 1 << (len(survivors) - 1).bit_length()
    bye_count = bracket_size - len(survivors)
    byes = list(survivors[:bye_count])
    players = survivors[bye_count:]
    pairs = [
        (players[index], players[index + 1])
        for index in range(0, len(players), 2)
    ]
    return pairs, byes


def _configure_matches_locked(pairs, byes, eliminated):
    global _assignments, _rooms, _unpaired, _room_states
    global _match_scores, _match_hits, _match_mole_exposure_ms

    for assignment in _assignments.values():
        if assignment.get("room") and assignment.get("sid"):
            socketio.server.leave_room(
                assignment["sid"],
                assignment["room"],
                namespace="/",
            )

    participants_by_id = {
        participant["client_id"]: participant
        for participant in _all_participants
    }
    _assignments = {}
    _rooms = []
    _unpaired = []
    _room_states = {}
    _match_scores = {client_id: 0 for client_id in participants_by_id}
    _match_hits = {client_id: 0 for client_id in participants_by_id}
    _match_mole_exposure_ms = {client_id: 0 for client_id in participants_by_id}
    score_started_at_ms = time.monotonic_ns() // 1_000_000

    for index, pair in enumerate(pairs):
        first, second = (participants_by_id[client_id] for client_id in pair)
        room_id = (
            f"whackamole_{_game_id}_{index + 1}"
            if _competition_game_number == 1
            else (
                f"whackamole_{_game_id}_{_competition_game_number}_"
                f"{index + 1}"
            )
        )
        mole_index = random.randrange(2)
        members = [
            {
                "client_id": participant["client_id"],
                "name": participant["name"],
                "role": "mole" if pair_index == mole_index else "hammer",
            }
            for pair_index, participant in enumerate((first, second))
        ]
        _rooms.append({"id": room_id, "members": members})
        for pair_index, member in enumerate(members):
            participant = (first, second)[pair_index]
            _assignments[member["client_id"]] = {
                "room": room_id,
                "name": member["name"],
                "partner": members[1 - pair_index],
                "role": member["role"],
                "sid": participant["sid"],
                "bye": False,
                "eliminated": False,
            }
        _room_states[room_id] = _new_room_state(score_started_at_ms)

    bye_ids = set(byes)
    eliminated_ids = set(eliminated)
    for participant in _all_participants:
        client_id = participant["client_id"]
        if client_id in _assignments:
            continue
        is_bye = client_id in bye_ids
        is_eliminated = client_id in eliminated_ids
        _assignments[client_id] = {
            "room": None,
            "name": participant["name"],
            "partner": None,
            "role": None,
            "sid": participant["sid"],
            "bye": is_bye,
            "eliminated": is_eliminated,
        }
        if is_bye or is_eliminated:
            _unpaired.append({
                "client_id": client_id,
                "name": participant["name"],
                "status": "부전승" if is_bye else "탈락",
            })


def _winner_name_locked():
    if _competition_winner is None:
        return None
    participant = next(
        (
            item for item in _all_participants
            if item["client_id"] == _competition_winner
        ),
        None,
    )
    return participant["name"] if participant else None


def _finish_competition_locked():
    global _phase, _game_completed, _competition_winner
    global _round_deadline, _ends_at

    if _competition_mode == "tournament":
        _competition_winner = (
            _tournament_survivors[0] if _tournament_survivors else None
        )
    else:
        candidates = [item["client_id"] for item in _all_participants]
        best_score = max(
            (_scores.get(client_id, 0) for client_id in candidates),
            default=0,
        )
        candidates = [
            client_id for client_id in candidates
            if _scores.get(client_id, 0) == best_score
        ]
        best_hits = max(
            (_total_hits.get(client_id, 0) for client_id in candidates),
            default=0,
        )
        candidates = [
            client_id for client_id in candidates
            if _total_hits.get(client_id, 0) == best_hits
        ]
        best_exposure = max(
            (_total_mole_exposure_ms.get(client_id, 0) for client_id in candidates),
            default=0,
        )
        candidates = [
            client_id for client_id in candidates
            if _total_mole_exposure_ms.get(client_id, 0) == best_exposure
        ]
        _competition_winner = random.choice(candidates) if candidates else None

    _phase = "ended"
    _game_completed = True
    _round_deadline = None
    _ends_at = None
    _stunned_until.clear()
    for room_state in _room_states.values():
        room_state["mole_visible"] = False
        room_state["mole_hole_index"] = None
        room_state["mole_stunned"] = False
        room_state["mole_stunned_until_ms"] = None
        room_state["mole_hide_pending"] = False


def _resolve_tournament_match_locked(room):
    first, second = (member["client_id"] for member in room["members"])
    first_score = _match_scores.get(first, 0)
    second_score = _match_scores.get(second, 0)
    if first_score != second_score:
        winner = first if first_score > second_score else second
        room["winner_id"] = winner
        return winner
    first_hits = _match_hits.get(first, 0)
    second_hits = _match_hits.get(second, 0)
    if first_hits != second_hits:
        winner = first if first_hits > second_hits else second
        room["winner_id"] = winner
        return winner
    first_exposure = _match_mole_exposure_ms.get(first, 0)
    second_exposure = _match_mole_exposure_ms.get(second, 0)
    if first_exposure != second_exposure:
        winner = first if first_exposure > second_exposure else second
        room["winner_id"] = winner
        return winner
    winner = random.choice((first, second))
    room["winner_id"] = winner
    return winner


def _participant_states_locked():
    return {
        participant["client_id"]: _participant_state_locked(
            participant["client_id"],
            participant["name"],
        )
        for participant in _all_participants
    }


def _dispatch_competition_state(
    event_name,
    state,
    participant_states,
    assignments,
    background=False,
):
    online_sids = {
        client_id: sid
        for client_id, _, sid in lobby.online_user_sessions()
    }
    with _lock:
        for participant in _all_participants:
            sid = online_sids.get(participant["client_id"])
            if sid is None:
                continue
            participant["sid"] = sid
            assignment = _assignments.get(participant["client_id"])
            if assignment is not None:
                assignment["sid"] = sid
            if participant["client_id"] in assignments:
                assignments[participant["client_id"]]["sid"] = sid

    for client_id, participant_state in participant_states.items():
        assignment = assignments.get(client_id)
        sid = online_sids.get(client_id)
        if assignment is None or sid is None:
            continue
        assignment["sid"] = sid
        if assignment.get("room"):
            if background:
                socketio.server.enter_room(
                    sid,
                    assignment["room"],
                    namespace="/",
                )
            else:
                join_room(assignment["room"], sid=sid)
        socketio.emit(event_name, participant_state, to=sid)
    socketio.emit("whackamole_state", state, to=HOST_ROOM)


@socketio.on("whackamole_sync")
def on_whackamole_sync():
    if _is_host():
        join_room(HOST_ROOM)
        with _lock:
            return {"ok": True, **_state_locked()}

    client_id, user = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}
    with _lock:
        if client_id in _assignments:
            _assignments[client_id]["sid"] = request.sid
        participant = next(
            (
                item for item in _all_participants
                if item["client_id"] == client_id
            ),
            None,
        )
        if participant is not None:
            participant["sid"] = request.sid
        state = _participant_state_locked(client_id, user["name"])
        if state["phase"] in ("playing", "starting") and state["room"] is not None:
            join_room(state["room"])
        return state


@socketio.on("whackamole_start")
def on_whackamole_start(data=None):
    global _phase, _game_id, _current_round, _round_duration_seconds
    global _minimum_mole_exposure_ms
    global _game_completed, _scores, _match_scores, _match_hits
    global _match_mole_exposure_ms, _total_hits, _total_mole_exposure_ms
    global _round_deadline, _ends_at, _stunned_until
    global _competition_mode, _competition_game_count, _competition_game_number
    global _tournament_round_number, _tournament_total_rounds
    global _all_participants, _league_schedule, _tournament_survivors
    global _league_history, _tournament_byes, _tournament_history
    global _competition_winner

    if not _is_host():
        return {"ok": False, "message": "호스트만 게임을 시작할 수 있습니다."}
    duration = data.get("round_duration_seconds") if isinstance(data, dict) else None
    minimum_mole_exposure = (
        data.get("minimum_mole_exposure_seconds", 0.3)
        if isinstance(data, dict)
        else 0.3
    )
    competition_mode = (
        data.get("competition_mode", "league")
        if isinstance(data, dict)
        else "league"
    )
    competition_game_count = (
        data.get("competition_game_count", 5)
        if isinstance(data, dict)
        else 5
    )
    if (
        isinstance(duration, bool)
        or not isinstance(duration, int)
        or duration < 10
        or duration > 60
        or duration % 10
    ):
        return {
            "ok": False,
            "message": "라운드 시간은 10초부터 60초까지 10초 단위로 설정해 주세요.",
        }
    if (
        isinstance(minimum_mole_exposure, bool)
        or minimum_mole_exposure not in tuple(
            step / 10 for step in range(1, 11)
        )
    ):
        return {
            "ok": False,
            "message": "두더지 최소 노출 시간은 0.1초부터 1초까지 0.1초 단위로 설정해 주세요.",
        }
    if competition_mode not in ("tournament", "league"):
        return {"ok": False, "message": "진행 방식을 선택해 주세요."}
    if (
        isinstance(competition_game_count, bool)
        or not isinstance(competition_game_count, int)
        or competition_game_count < 1
    ):
        return {"ok": False, "message": "게임 횟수는 1 이상의 정수로 설정해 주세요."}

    with _lock:
        if _phase in ("playing", "starting"):
            return {"ok": False, "message": "이미 게임이 진행 중입니다."}

    participants = [
        {"client_id": client_id, "name": name, "sid": sid}
        for client_id, name, sid in lobby.online_user_sessions()
        if not lobby.is_admin_sid(sid)
    ]
    if len(participants) < 2:
        return {"ok": False, "message": "게임을 시작하려면 참가자가 2명 이상이어야 합니다."}
    random.shuffle(participants)

    with _lock:
        if _phase in ("playing", "starting"):
            return {"ok": False, "message": "이미 게임이 진행 중입니다."}

        _game_id += 1
        _current_round = 1
        _round_duration_seconds = duration
        _minimum_mole_exposure_ms = int(minimum_mole_exposure * 1000)
        _game_completed = False
        _competition_mode = competition_mode
        _competition_game_count = competition_game_count
        _competition_game_number = 1
        _tournament_round_number = 1
        _tournament_total_rounds = (
            (len(participants) - 1).bit_length()
            if competition_mode == "tournament"
            else 0
        )
        _competition_winner = None
        _all_participants = list(participants)
        _league_schedule = _build_league_schedule(
            [participant["client_id"] for participant in participants]
        )
        _league_history = []
        _tournament_survivors = [
            participant["client_id"] for participant in participants
        ]
        _tournament_byes = []
        _tournament_history = []
        _stunned_until = {}
        _scores = {participant["client_id"]: 0 for participant in participants}
        _total_hits = {participant["client_id"]: 0 for participant in participants}
        _total_mole_exposure_ms = {
            participant["client_id"]: 0 for participant in participants
        }

        if competition_mode == "tournament":
            pairs, byes = _make_tournament_pairings(_tournament_survivors)
            _tournament_byes = list(byes)
            eliminated = []
        else:
            first_game = _league_schedule[0]
            pairs, byes = first_game["pairs"], [first_game["bye"]]
            eliminated = []
        _configure_matches_locked(pairs, byes, eliminated)

        _phase = "playing"
        _set_round_deadline_locked()
        state = _state_locked()
        participant_states = _participant_states_locked()
        assignments = {
            client_id: dict(assignment)
            for client_id, assignment in _assignments.items()
        }
        game_id = _game_id

    _dispatch_competition_state(
        "whackamole_started",
        state,
        participant_states,
        assignments,
    )
    socketio.start_background_task(_run_round_timer, game_id)
    socketio.start_background_task(_run_score_timer, game_id)
    return {"ok": True, **state}


def _set_round_deadline_locked():
    global _round_deadline, _ends_at

    _round_deadline = time.monotonic() + _round_duration_seconds
    _ends_at = time.time_ns() // 1_000_000 + _round_duration_seconds * 1000


def _reset_room_states_locked():
    score_started_at_ms = time.monotonic_ns() // 1_000_000
    for room in _rooms:
        _room_states[room["id"]] = _new_room_state(score_started_at_ms)


def _hide_mole_after_minimum_exposure(
    game_id,
    round_number,
    room_id,
    mole_client_id,
    hole_index,
    hide_token,
    hide_at_ms,
):
    while True:
        remaining_ms = hide_at_ms - time.monotonic_ns() // 1_000_000
        if remaining_ms <= 0:
            break
        socketio.sleep(remaining_ms / 1000)

    with _lock:
        if (
            _phase != "playing"
            or _game_id != game_id
            or _current_round != round_number
        ):
            return
        room_state = _room_states.get(room_id)
        if (
            room_state is None
            or not room_state["mole_visible"]
            or room_state["mole_stunned"]
            or not room_state["mole_hide_pending"]
            or room_state["mole_hide_token"] != hide_token
            or room_state["mole_hole_index"] != hole_index
        ):
            return

        _update_room_score_locked(room_id)
        room_state["mole_visible"] = False
        room_state["mole_hole_index"] = None
        room_state["mole_visible_since_ms"] = None
        room_state["mole_hide_pending"] = False
        room_state["mole_hide_token"] += 1
        room_state["last_signal"] = "mole_in"
        room_state["last_actor"] = _assignments[mole_client_id]["name"]
        room_state["last_signal_time_ms"] = time.time_ns() // 1_000_000
        room_state["last_hole_index"] = hole_index
        host_state = _state_locked()
        signal_time_ms = room_state["last_signal_time_ms"]

    socketio.emit(
        "mole_in",
        {"signal_time_ms": signal_time_ms, "hole_index": hole_index},
        to=room_id,
    )
    socketio.emit("whackamole_state", host_state, to=HOST_ROOM)


def _stun_remaining_ms_locked(client_id):
    stunned_until = _stunned_until.get(client_id)
    if stunned_until is None:
        return 0
    remaining_ms = stunned_until - time.monotonic_ns() // 1_000_000
    if remaining_ms <= 0:
        _stunned_until.pop(client_id, None)
        return 0
    return remaining_ms


def _swap_roles_locked():
    for assignment in _assignments.values():
        if assignment["role"] == "mole":
            assignment["role"] = "hammer"
        elif assignment["role"] == "hammer":
            assignment["role"] = "mole"

    for room in _rooms:
        for member in room["members"]:
            member["role"] = (
                "hammer" if member["role"] == "mole" else "mole"
            )


def _run_round_timer(game_id):
    global _phase, _current_round, _round_deadline, _ends_at
    global _competition_game_number, _tournament_round_number
    global _tournament_survivors, _tournament_byes

    while True:
        with _lock:
            if (
                _phase != "playing"
                or _game_id != game_id
                or _round_deadline is None
            ):
                return
            waiting_round = _current_round
            delay = max(0, _round_deadline - time.monotonic())
        socketio.sleep(delay)

        with _lock:
            if _phase != "playing" or _game_id != game_id:
                return
            if _current_round != waiting_round:
                continue

            _update_all_room_scores_locked()
            score_updates = []
            competition_finished = False
            next_event = "whackamole_round_started"
            if _current_round == 1:
                _current_round = 2
                _swap_roles_locked()
                _reset_room_states_locked()
                _stunned_until.clear()
                _phase = "starting"
                _round_deadline = None
                _ends_at = None
                state = _state_locked()
                participant_states = _participant_states_locked()
                assignments = {
                    client_id: dict(assignment)
                    for client_id, assignment in _assignments.items()
                }
                next_event = "whackamole_role_announcement"
                next_round = True
            else:
                if _competition_mode == "league":
                    _record_league_game_locked()
                if (
                    _competition_mode == "league"
                    and _competition_game_number < _competition_game_count
                ):
                    _competition_game_number += 1
                    match = _league_schedule[
                        (_competition_game_number - 1) % len(_league_schedule)
                    ]
                    pairs = match["pairs"]
                    byes = [match["bye"]]
                    eliminated = []
                elif _competition_mode == "tournament":
                    winners = [
                        _resolve_tournament_match_locked(room)
                        for room in _rooms
                    ]
                    _record_tournament_round_locked()
                    _tournament_survivors = _tournament_byes + winners
                    if len(_tournament_survivors) == 1:
                        _finish_competition_locked()
                        state = _state_locked()
                        participant_states = _participant_states_locked()
                        assignments = {
                            client_id: dict(assignment)
                            for client_id, assignment in _assignments.items()
                        }
                        score_updates = [
                            (
                                assignment["sid"],
                                _score_payload_locked(client_id),
                            )
                            for client_id, assignment in _assignments.items()
                            if assignment["sid"] is not None
                        ]
                        next_round = False
                        competition_finished = True
                    else:
                        _tournament_round_number += 1
                        _competition_game_number += 1
                        pairs, byes = _make_tournament_pairings(
                            _tournament_survivors
                        )
                        _tournament_byes = list(byes)
                        eliminated = [
                            participant["client_id"]
                            for participant in _all_participants
                            if participant["client_id"]
                            not in _tournament_survivors
                        ]
                else:
                    _finish_competition_locked()
                    state = _state_locked()
                    participant_states = _participant_states_locked()
                    assignments = {
                        client_id: dict(assignment)
                        for client_id, assignment in _assignments.items()
                    }
                    score_updates = [
                        (
                            assignment["sid"],
                            _score_payload_locked(client_id),
                        )
                        for client_id, assignment in _assignments.items()
                        if assignment["sid"] is not None
                    ]
                    next_round = False
                    competition_finished = True

                if _phase == "playing":
                    _current_round = 1
                    _configure_matches_locked(pairs, byes, eliminated)
                    _stunned_until.clear()
                    _phase = "starting"
                    _round_deadline = None
                    _ends_at = None
                    state = _state_locked()
                    participant_states = _participant_states_locked()
                    assignments = {
                        client_id: dict(assignment)
                        for client_id, assignment in _assignments.items()
                    }
                    next_event = "whackamole_role_announcement"
                    next_round = True

                if not competition_finished:
                    score_updates = []
                elif not score_updates:
                    score_updates = [
                        (
                            assignment["sid"],
                            _score_payload_locked(client_id),
                        )
                        for client_id, assignment in _assignments.items()
                        if assignment["sid"] is not None
                    ]

                if competition_finished:
                    next_round = False
                else:
                    next_event = "whackamole_role_announcement"
            winner_name = _winner_name_locked()

        if next_round:
            _dispatch_competition_state(
                next_event,
                state,
                participant_states,
                assignments,
                background=True,
            )
            if next_event == "whackamole_role_announcement":
                socketio.sleep(ROLE_ANNOUNCEMENT_SECONDS)
                with _lock:
                    if _phase != "starting" or _game_id != game_id:
                        return
                    _phase = "playing"
                    _set_round_deadline_locked()
                    state = _state_locked()
                    participant_states = _participant_states_locked()
                    assignments = {
                        client_id: dict(assignment)
                        for client_id, assignment in _assignments.items()
                    }
                _dispatch_competition_state(
                    "whackamole_round_started",
                    state,
                    participant_states,
                    assignments,
                    background=True,
                )
            continue

        socketio.emit(
            "whackamole_ended",
            {
                "round_number": 2,
                "winner": winner_name,
                "competition_game_number": _competition_game_number,
            },
        )
        socketio.emit("whackamole_state", state, to=HOST_ROOM)
        for sid, score_data in score_updates:
            socketio.emit("whackamole_score", score_data, to=sid)
        return


def _run_score_timer(game_id):
    while True:
        socketio.sleep(0.1)
        with _lock:
            if _phase not in ("playing", "starting") or _game_id != game_id:
                return
            if _phase == "starting":
                continue
            _update_all_room_scores_locked()
            state = _state_locked()
            score_updates = [
                (assignment["sid"], _score_payload_locked(client_id))
                for client_id, assignment in _assignments.items()
                if assignment["sid"] is not None
            ]

        socketio.emit("whackamole_state", state, to=HOST_ROOM)
        for sid, score_data in score_updates:
            socketio.emit("whackamole_score", score_data, to=sid)


def _hide_stunned_mole(
    game_id,
    round_number,
    room_id,
    mole_client_id,
    hole_index,
    stunned_until,
):
    while True:
        remaining_ms = stunned_until - time.monotonic_ns() // 1_000_000
        if remaining_ms <= 0:
            break
        socketio.sleep(remaining_ms / 1000)

    with _lock:
        if (
            _phase != "playing"
            or _game_id != game_id
            or _current_round != round_number
        ):
            return
        room_state = _room_states.get(room_id)
        if (
            room_state is None
            or not room_state["mole_stunned"]
            or room_state["mole_stunned_until_ms"] != stunned_until
            or room_state["mole_hole_index"] != hole_index
        ):
            return

        _update_room_score_locked(room_id)
        room_state["mole_visible"] = False
        room_state["mole_hole_index"] = None
        room_state["mole_visible_since_ms"] = None
        room_state["mole_hide_pending"] = False
        room_state["mole_hide_token"] += 1
        room_state["mole_stunned"] = False
        room_state["mole_stunned_until_ms"] = None
        room_state["last_signal"] = "mole_in"
        room_state["last_actor"] = _assignments[mole_client_id]["name"]
        room_state["last_signal_time_ms"] = time.time_ns() // 1_000_000
        room_state["last_hole_index"] = hole_index
        _stunned_until.pop(mole_client_id, None)
        host_state = _state_locked()
        signal_time_ms = room_state["last_signal_time_ms"]

    socketio.emit(
        "mole_in",
        {"signal_time_ms": signal_time_ms, "hole_index": hole_index},
        to=room_id,
    )
    socketio.emit("whackamole_state", host_state, to=HOST_ROOM)


def _read_hole_index(data):
    if not isinstance(data, dict):
        return None, {"ok": False, "message": "신호 데이터가 올바르지 않습니다."}
    hole_index = data.get("hole_index")
    if (
        isinstance(hole_index, bool)
        or not isinstance(hole_index, int)
        or hole_index < 0
        or hole_index >= HOLE_COUNT
    ):
        return None, {
            "ok": False,
            "message": f"hole_index는 0부터 {HOLE_COUNT - 1}까지의 정수여야 합니다.",
        }
    return hole_index, None


def _handle_client_signal(event, role, state_key, state_value, data):
    hole_index, error = _read_hole_index(data)
    if error is not None:
        return error

    client_id, user = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}

    with _lock:
        if _phase != "playing":
            return {"ok": False, "message": "현재 진행 중인 두더지 잡기 게임이 없습니다."}
        assignment = _assignments.get(client_id)
        if assignment is None or assignment["room"] is None:
            return {"ok": False, "message": "현재 짝이 배정되어 있지 않습니다."}
        if assignment["role"] != role:
            return {"ok": False, "message": "해당 역할에서 보낼 수 없는 신호입니다."}
        stun_remaining_ms = _stun_remaining_ms_locked(client_id)
        if stun_remaining_ms:
            return {
                "ok": False,
                "message": "기절 상태에서는 신호를 보낼 수 없습니다.",
                "stun_remaining_ms": stun_remaining_ms,
            }

        room_id = assignment["room"]
        room_state = _room_states[room_id]
        if event == "mole_out" and room_state["mole_visible"]:
            return {"ok": False, "message": "두더지가 이미 나와 있습니다."}
        if event == "mole_in":
            if not room_state["mole_visible"]:
                return {"ok": False, "message": "두더지가 나와 있지 않습니다."}
            if room_state["mole_hole_index"] != hole_index:
                return {
                    "ok": False,
                    "message": "현재 두더지가 있는 구멍과 일치하지 않습니다.",
                }
            if room_state["mole_hide_pending"]:
                return {
                    "ok": True,
                    "signal_time_ms": room_state["last_signal_time_ms"],
                    "hole_index": hole_index,
                    "delayed": True,
                    "remaining_ms": max(
                        0,
                        room_state["mole_visible_since_ms"]
                        + _minimum_mole_exposure_ms
                        - time.monotonic_ns() // 1_000_000,
                    ),
                    "state": dict(room_state),
                }

        _update_room_score_locked(room_id)
        signal_time_ms = time.time_ns() // 1_000_000
        room_state["last_signal"] = event
        room_state["last_actor"] = user["name"]
        room_state["last_signal_time_ms"] = signal_time_ms
        room_state["last_hole_index"] = hole_index
        if event == "mole_out":
            room_state[state_key] = state_value
            room_state["mole_hole_index"] = hole_index
            room_state["mole_visible_since_ms"] = (
                time.monotonic_ns() // 1_000_000
            )
            room_state["mole_hide_pending"] = False
            room_state["mole_hide_token"] += 1
            room_state["mole_stunned"] = False
            room_state["mole_stunned_until_ms"] = None
            delayed_hide = False
        else:
            now_ms = time.monotonic_ns() // 1_000_000
            hide_at_ms = (
                room_state["mole_visible_since_ms"]
                + _minimum_mole_exposure_ms
            )
            delayed_hide = now_ms < hide_at_ms
            if delayed_hide:
                room_state["mole_hide_pending"] = True
                room_state["mole_hide_token"] += 1
                hide_token = room_state["mole_hide_token"]
                remaining_ms = hide_at_ms - now_ms
                game_id = _game_id
                round_number = _current_round
            else:
                room_state[state_key] = state_value
                room_state["mole_hole_index"] = None
                room_state["mole_visible_since_ms"] = None
                room_state["mole_hide_pending"] = False
                room_state["mole_hide_token"] += 1
                room_state["mole_stunned"] = False
                room_state["mole_stunned_until_ms"] = None
        updated_state = dict(room_state)
        host_state = _state_locked()

    signal_data = {
        "signal_time_ms": signal_time_ms,
        "hole_index": hole_index,
    }
    if delayed_hide:
        socketio.start_background_task(
            _hide_mole_after_minimum_exposure,
            game_id,
            round_number,
            room_id,
            client_id,
            hole_index,
            hide_token,
            hide_at_ms,
        )
        socketio.emit("whackamole_state", host_state, to=HOST_ROOM)
        return {
            "ok": True,
            **signal_data,
            "delayed": True,
            "remaining_ms": remaining_ms,
            "state": updated_state,
        }
    socketio.emit(event, signal_data, to=room_id)
    socketio.emit("whackamole_state", host_state, to=HOST_ROOM)
    return {"ok": True, **signal_data, "state": updated_state}


def _handle_swing(data):
    hole_index, error = _read_hole_index(data)
    if error is not None:
        return error

    client_id, user = lobby.get_user_by_sid(request.sid)
    if client_id is None:
        return {"ok": False, "message": "먼저 접속해 주세요."}

    with _lock:
        if _phase != "playing":
            return {"ok": False, "message": "현재 진행 중인 두더지 잡기 게임이 없습니다."}
        assignment = _assignments.get(client_id)
        if assignment is None or assignment["room"] is None:
            return {"ok": False, "message": "현재 짝이 배정되어 있지 않습니다."}
        if assignment["role"] != "hammer":
            return {"ok": False, "message": "망치 역할에서만 휘두를 수 있습니다."}
        stun_remaining_ms = _stun_remaining_ms_locked(client_id)
        if stun_remaining_ms:
            return {
                "ok": False,
                "message": "기절 상태에서는 신호를 보낼 수 없습니다.",
                "stun_remaining_ms": stun_remaining_ms,
            }

        room_id = assignment["room"]
        room_state = _room_states[room_id]
        _update_room_score_locked(room_id)
        hit = (
            room_state["mole_visible"]
            and room_state["mole_hole_index"] == hole_index
            and not room_state["mole_stunned"]
        )
        signal_time_ms = time.time_ns() // 1_000_000
        stunned_client_id = (
            assignment["partner"]["client_id"] if hit else client_id
        )
        stun_until = time.monotonic_ns() // 1_000_000 + 1000
        _stunned_until[stunned_client_id] = stun_until
        if hit:
            _scores[client_id] = (
                _scores.get(client_id, 0) + HAMMER_HIT_SCORE_UNITS
            )
            _match_scores[client_id] = (
                _match_scores.get(client_id, 0) + HAMMER_HIT_SCORE_UNITS
            )
            _match_hits[client_id] = _match_hits.get(client_id, 0) + 1
            _total_hits[client_id] = _total_hits.get(client_id, 0) + 1
            room_state["mole_hide_pending"] = False
            room_state["mole_hide_token"] += 1
            room_state["mole_stunned"] = True
            room_state["mole_stunned_until_ms"] = stun_until
        room_state["last_swing"] = "hit" if hit else "miss"
        room_state["last_signal"] = "swing"
        room_state["last_actor"] = user["name"]
        room_state["last_signal_time_ms"] = signal_time_ms
        room_state["last_hole_index"] = hole_index
        updated_state = dict(room_state)
        host_state = _state_locked()
        stunned_sid = _assignments[stunned_client_id]["sid"]
        game_id = _game_id
        round_number = _current_round

    signal_data = {
        "signal_time_ms": signal_time_ms,
        "hole_index": hole_index,
        "hit": hit,
        "stun_duration_ms": 1000,
    }
    socketio.emit("swing_result", signal_data, to=room_id)
    if stunned_sid is not None:
        socketio.emit(
            "whackamole_stunned",
            {"duration_ms": 1000},
            to=stunned_sid,
        )
    socketio.emit("whackamole_state", host_state, to=HOST_ROOM)
    if hit:
        socketio.start_background_task(
            _hide_stunned_mole,
            game_id,
            round_number,
            room_id,
            stunned_client_id,
            hole_index,
            stun_until,
        )
    return {"ok": True, **signal_data, "state": updated_state}


@socketio.on("mole_out")
def on_mole_out(data=None):
    return _handle_client_signal(
        "mole_out", "mole", "mole_visible", True, data
    )


@socketio.on("mole_in")
def on_mole_in(data=None):
    return _handle_client_signal(
        "mole_in", "mole", "mole_visible", False, data
    )


@socketio.on("swing")
def on_swing(data=None):
    return _handle_swing(data)


@socketio.on("whackamole_stop")
def on_whackamole_stop():
    global _phase, _round_deadline, _ends_at

    if not _is_host():
        return {"ok": False, "message": "호스트만 게임을 종료할 수 있습니다."}

    with _lock:
        if _phase not in ("playing", "starting"):
            return {"ok": False, "message": "진행 중인 두더지 잡기 게임이 없습니다."}
        _update_all_room_scores_locked()
        _phase = "ended"
        _round_deadline = None
        _ends_at = None
        _stunned_until.clear()
        for room_state in _room_states.values():
            room_state["mole_visible"] = False
            room_state["mole_hole_index"] = None
            room_state["mole_visible_since_ms"] = None
            room_state["mole_hide_pending"] = False
            room_state["mole_hide_token"] += 1
            room_state["mole_stunned"] = False
            room_state["mole_stunned_until_ms"] = None
        state = _state_locked()
        score_updates = [
            (_score_payload_locked(client_id), assignment["sid"])
            for client_id, assignment in _assignments.items()
            if assignment["sid"] is not None
        ]

    socketio.emit("whackamole_ended")
    socketio.emit("whackamole_state", state, to=HOST_ROOM)
    for score_data, sid in score_updates:
        socketio.emit("whackamole_score", score_data, to=sid)
    return {"ok": True, **state}
