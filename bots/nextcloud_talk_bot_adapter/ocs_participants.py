"""Convert Nextcloud Talk OCS payloads into the UsersUpdate shape WebBotAdapter expects.

Talk distinguishes people in the chat from people in the call. Auto-leave must use in-call
state (`inCall > 0` / GET /api/v4/call/<token>), not the room participant list.
"""

IN_CALL_STATUS = "in_meeting"
NOT_IN_CALL_STATUS = "not_in_meeting"


def unwrap_ocs_data(payload):
    """Return the `ocs.data` object, or the payload itself if it is already unwrapped."""
    if not isinstance(payload, dict):
        return payload
    ocs = payload.get("ocs")
    if isinstance(ocs, dict) and "data" in ocs:
        return ocs["data"]
    return payload


def participant_device_id(participant):
    session_id = participant.get("sessionId") or participant.get("sessionid")
    if session_id:
        return str(session_id)
    actor_type = participant.get("actorType") or participant.get("userType") or "unknown"
    actor_id = participant.get("actorId") or participant.get("userId") or participant.get("userid") or ""
    return f"{actor_type}:{actor_id}"


def is_in_call(participant):
    if "inCall" in participant:
        try:
            return int(participant.get("inCall") or 0) > 0
        except (TypeError, ValueError):
            return False
    # GET /call/<token> only lists people who are already in the call
    return True


def convert_participant(participant, own_session_id=None):
    device_id = participant_device_id(participant)
    display_name = participant.get("displayName") or participant.get("displayname") or "Guest"
    in_call = is_in_call(participant)
    own_session = str(own_session_id) if own_session_id else None
    return {
        "deviceId": device_id,
        "displayName": display_name,
        "fullName": display_name,
        "status": 1 if in_call else 0,
        "humanized_status": IN_CALL_STATUS if in_call else NOT_IN_CALL_STATUS,
        "isCurrentUser": bool(own_session) and device_id == own_session,
        "isHost": bool(participant.get("participantType") in (1, 2)),
        "actorType": participant.get("actorType"),
        "actorId": participant.get("actorId"),
        "sessionId": device_id,
    }


def in_call_participants(participants, own_session_id=None):
    converted = [convert_participant(participant, own_session_id) for participant in participants or []]
    return [participant for participant in converted if participant["humanized_status"] == IN_CALL_STATUS]


def users_update_from_snapshots(previous_by_id, current_participants):
    """Diff two in-call snapshots into {newUsers, removedUsers, updatedUsers}."""
    previous_by_id = previous_by_id or {}
    current_by_id = {participant["deviceId"]: participant for participant in current_participants}
    previous_ids = set(previous_by_id)
    current_ids = set(current_by_id)

    new_users = [current_by_id[device_id] for device_id in current_ids - previous_ids]
    removed_users = [previous_by_id[device_id] for device_id in previous_ids - current_ids]
    updated_users = []
    for device_id in current_ids & previous_ids:
        if previous_by_id[device_id] != current_by_id[device_id]:
            updated_users.append(current_by_id[device_id])

    return {
        "type": "UsersUpdate",
        "newUsers": new_users,
        "removedUsers": removed_users,
        "updatedUsers": updated_users,
    }


def participants_from_call_ocs(payload, own_session_id=None):
    data = unwrap_ocs_data(payload)
    if isinstance(data, dict):
        data = data.get("participants") or data.get("users") or []
    if not isinstance(data, list):
        return []
    return in_call_participants(data, own_session_id)


def participants_from_signaling_users(users, own_session_id=None):
    if not isinstance(users, list):
        return []
    return in_call_participants(users, own_session_id)


def own_session_id_from_room_ocs(payload):
    data = unwrap_ocs_data(payload)
    if not isinstance(data, dict):
        return None
    session_id = data.get("sessionId") or data.get("sessionid")
    return str(session_id) if session_id else None
