import json
import os
import subprocess
import unittest

from bots.nextcloud_talk_bot_adapter.ocs_participants import (
    IN_CALL_STATUS,
    NOT_IN_CALL_STATUS,
    own_session_id_from_room_ocs,
    participants_from_call_ocs,
    participants_from_signaling_users,
    users_update_from_snapshots,
)

CALL_OCS = {
    "ocs": {
        "meta": {"status": "ok", "statuscode": 200},
        "data": [
            {"actorType": "users", "actorId": "miguel", "displayName": "Miguel", "sessionId": "sess-miguel", "lastPing": 1},
            {"actorType": "guests", "actorId": "bot", "displayName": "Notas", "sessionId": "sess-bot", "lastPing": 1},
        ],
    }
}

SIGNALING_IN_CALL = [
    {"inCall": 7, "sessionId": "sess-miguel", "displayName": "Miguel", "actorType": "users", "actorId": "miguel"},
    {"inCall": 7, "sessionId": "sess-bot", "displayName": "Notas", "actorType": "guests", "actorId": "bot"},
]

SIGNALING_MIGUEL_LEFT = [
    {"inCall": 0, "sessionId": "sess-miguel", "displayName": "Miguel", "actorType": "users", "actorId": "miguel"},
    {"inCall": 7, "sessionId": "sess-bot", "displayName": "Notas", "actorType": "guests", "actorId": "bot"},
]

ROOM_ACTIVE = {"ocs": {"data": {"hasCall": True, "lobbyState": 0, "callFlag": 7, "sessionId": "sess-bot"}}}


class NextcloudTalkOcsParticipantsTest(unittest.TestCase):
    def test_call_ocs_lists_only_people_in_the_call(self):
        participants = participants_from_call_ocs(CALL_OCS, own_session_id="sess-bot")
        by_id = {participant["deviceId"]: participant for participant in participants}
        self.assertEqual(set(by_id), {"sess-miguel", "sess-bot"})
        self.assertTrue(by_id["sess-bot"]["isCurrentUser"])
        self.assertFalse(by_id["sess-miguel"]["isCurrentUser"])
        self.assertEqual(by_id["sess-miguel"]["humanized_status"], IN_CALL_STATUS)
        self.assertEqual(by_id["sess-miguel"]["fullName"], "Miguel")

    def test_signaling_users_ignore_people_who_are_only_in_chat(self):
        in_call = participants_from_signaling_users(SIGNALING_IN_CALL, own_session_id="sess-bot")
        self.assertEqual({p["deviceId"] for p in in_call}, {"sess-miguel", "sess-bot"})

        after_leave = participants_from_signaling_users(SIGNALING_MIGUEL_LEFT, own_session_id="sess-bot")
        self.assertEqual({p["deviceId"] for p in after_leave}, {"sess-bot"})
        self.assertEqual(after_leave[0]["humanized_status"], IN_CALL_STATUS)

    def test_users_update_marks_departures_so_auto_leave_can_see_the_bot_is_alone(self):
        previous = {p["deviceId"]: p for p in participants_from_signaling_users(SIGNALING_IN_CALL, "sess-bot")}
        current = participants_from_signaling_users(SIGNALING_MIGUEL_LEFT, "sess-bot")
        update = users_update_from_snapshots(previous, current)
        self.assertEqual([user["deviceId"] for user in update["removedUsers"]], ["sess-miguel"])
        self.assertEqual(update["removedUsers"][0]["humanized_status"], IN_CALL_STATUS)
        self.assertEqual(update["newUsers"], [])

    def test_own_session_id_comes_from_the_room_active_endpoint(self):
        self.assertEqual(own_session_id_from_room_ocs(ROOM_ACTIVE), "sess-bot")

    def test_in_call_zero_is_not_treated_as_in_the_meeting(self):
        participants = participants_from_signaling_users(
            [{"inCall": 0, "sessionId": "sess-chat", "displayName": "In chat only"}],
            own_session_id=None,
        )
        self.assertEqual(participants, [])
        converted_status = NOT_IN_CALL_STATUS
        self.assertEqual(converted_status, "not_in_meeting")

    def test_javascript_port_matches_python_for_the_same_payloads(self):
        ocs_js = os.path.join(os.path.dirname(__file__), "..", "nextcloud_talk_bot_adapter", "nextcloud_talk_ocs.js")
        script = f"""
        const ocs = require({json.dumps(os.path.abspath(ocs_js))});
        const call = {json.dumps(CALL_OCS)};
        const signaling = {json.dumps(SIGNALING_MIGUEL_LEFT)};
        const fromCall = ocs.participantsFromCallOcs(call, "sess-bot");
        const fromSignaling = ocs.participantsFromSignalingUsers(signaling, "sess-bot");
        console.log(JSON.stringify({{ fromCall, fromSignaling, own: ocs.ownSessionIdFromRoomOcs({json.dumps(ROOM_ACTIVE)}) }}));
        """
        result = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True)
        payload = json.loads(result.stdout)
        self.assertEqual({p["deviceId"] for p in payload["fromCall"]}, {"sess-miguel", "sess-bot"})
        self.assertEqual({p["deviceId"] for p in payload["fromSignaling"]}, {"sess-bot"})
        self.assertEqual(payload["own"], "sess-bot")
        self.assertTrue(any(p["isCurrentUser"] for p in payload["fromCall"]))
