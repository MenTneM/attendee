// Convert Nextcloud Talk OCS payloads into the UsersUpdate shape WebBotAdapter expects.
// Loaded in Chrome via Page.addScriptToEvaluateOnNewDocument and also required by Node tests.
(function (root) {
    const IN_CALL_STATUS = "in_meeting";
    const NOT_IN_CALL_STATUS = "not_in_meeting";

    function unwrapOcsData(payload) {
        if (!payload || typeof payload !== "object") {
            return payload;
        }
        if (payload.ocs && Object.prototype.hasOwnProperty.call(payload.ocs, "data")) {
            return payload.ocs.data;
        }
        return payload;
    }

    function participantDeviceId(participant) {
        const sessionId = participant.sessionId || participant.sessionid;
        if (sessionId) {
            return String(sessionId);
        }
        const actorType = participant.actorType || participant.userType || "unknown";
        const actorId = participant.actorId || participant.userId || participant.userid || "";
        return actorType + ":" + actorId;
    }

    function isInCall(participant) {
        if (Object.prototype.hasOwnProperty.call(participant, "inCall")) {
            const inCall = Number(participant.inCall || 0);
            return inCall > 0;
        }
        return true;
    }

    function convertParticipant(participant, ownSessionId) {
        const deviceId = participantDeviceId(participant);
        const displayName = participant.displayName || participant.displayname || "Guest";
        const inCall = isInCall(participant);
        const ownSession = ownSessionId ? String(ownSessionId) : null;
        return {
            deviceId: deviceId,
            displayName: displayName,
            fullName: displayName,
            status: inCall ? 1 : 0,
            humanized_status: inCall ? IN_CALL_STATUS : NOT_IN_CALL_STATUS,
            isCurrentUser: Boolean(ownSession) && deviceId === ownSession,
            isHost: participant.participantType === 1 || participant.participantType === 2,
            actorType: participant.actorType,
            actorId: participant.actorId,
            sessionId: deviceId,
        };
    }

    function inCallParticipants(participants, ownSessionId) {
        return (participants || [])
            .map((participant) => convertParticipant(participant, ownSessionId))
            .filter((participant) => participant.humanized_status === IN_CALL_STATUS);
    }

    function usersUpdateFromSnapshots(previousById, currentParticipants) {
        previousById = previousById || {};
        const currentById = {};
        for (const participant of currentParticipants) {
            currentById[participant.deviceId] = participant;
        }
        const previousIds = Object.keys(previousById);
        const currentIds = Object.keys(currentById);
        const newUsers = currentIds.filter((id) => !previousById[id]).map((id) => currentById[id]);
        const removedUsers = previousIds.filter((id) => !currentById[id]).map((id) => previousById[id]);
        const updatedUsers = currentIds.filter((id) => previousById[id] && JSON.stringify(previousById[id]) !== JSON.stringify(currentById[id])).map((id) => currentById[id]);
        return {
            type: "UsersUpdate",
            newUsers: newUsers,
            removedUsers: removedUsers,
            updatedUsers: updatedUsers,
        };
    }

    function participantsFromCallOcs(payload, ownSessionId) {
        let data = unwrapOcsData(payload);
        if (data && !Array.isArray(data) && typeof data === "object") {
            data = data.participants || data.users || [];
        }
        if (!Array.isArray(data)) {
            return [];
        }
        return inCallParticipants(data, ownSessionId);
    }

    function participantsFromSignalingUsers(users, ownSessionId) {
        if (!Array.isArray(users)) {
            return [];
        }
        return inCallParticipants(users, ownSessionId);
    }

    function ownSessionIdFromRoomOcs(payload) {
        const data = unwrapOcsData(payload);
        if (!data || typeof data !== "object") {
            return null;
        }
        const sessionId = data.sessionId || data.sessionid;
        return sessionId ? String(sessionId) : null;
    }

    // Talk serves OCS from /ocs/v1.php or /ocs/v2.php, sometimes under /index.php, any API version.
    const CALL_OCS_URL_RE = /\/ocs\/v[12]\.php\/apps\/spreed\/api\/v\d+\/call\/[a-z0-9]{4,30}/i;
    const SIGNALING_OCS_URL_RE = /\/ocs\/v[12]\.php\/apps\/spreed\/api\/v\d+\/signaling\/[a-z0-9]{4,30}/i;
    const ROOM_ACTIVE_OCS_URL_RE = /\/ocs\/v[12]\.php\/apps\/spreed\/api\/v\d+\/room\/[a-z0-9]{4,30}\/participants\/active/i;

    function stringifyUrl(url) {
        if (typeof url === "string") {
            return url;
        }
        if (!url || typeof url !== "object") {
            return "";
        }
        return url.url || url.href || "";
    }

    function requestUrlFromFetchArgs(args) {
        if (!args || args.length === 0) {
            return "";
        }
        return stringifyUrl(args[0]);
    }

    function isCallOcsUrl(url) {
        return CALL_OCS_URL_RE.test(stringifyUrl(url));
    }

    function isSignalingOcsUrl(url) {
        return SIGNALING_OCS_URL_RE.test(stringifyUrl(url));
    }

    function isRoomActiveOcsUrl(url) {
        return ROOM_ACTIVE_OCS_URL_RE.test(stringifyUrl(url));
    }

    function isTrackedOcsUrl(url) {
        return isCallOcsUrl(url) || isSignalingOcsUrl(url) || isRoomActiveOcsUrl(url);
    }

    function parsePossiblyJsonBody(text) {
        if (typeof text !== "string") {
            return null;
        }
        const trimmed = text.trim();
        if (!trimmed.startsWith("{") && !trimmed.startsWith("[")) {
            return null;
        }
        try {
            return JSON.parse(trimmed);
        } catch (error) {
            return null;
        }
    }

    function jsonFromXhr(xhr) {
        if (!xhr) {
            return null;
        }
        if (xhr.response && typeof xhr.response === "object") {
            return xhr.response;
        }
        return parsePossiblyJsonBody(xhr.responseText);
    }

    function signalingEventsFromPayload(payload) {
        const data = unwrapOcsData(payload);
        if (Array.isArray(data)) {
            return data;
        }
        if (data && typeof data === "object" && data.type) {
            return [data];
        }
        return [];
    }

    function ocsStatusCode(payload) {
        const code = payload && payload.ocs && payload.ocs.meta && payload.ocs.meta.statuscode;
        return typeof code === "number" ? code : null;
    }

    function isCallEndedOcsPayload(payload) {
        const code = ocsStatusCode(payload);
        if (code === 404 || code === 403 || code === 412) {
            return true;
        }
        const data = unwrapOcsData(payload);
        if (data && typeof data === "object" && !Array.isArray(data) && data.hasCall === false) {
            return true;
        }
        return false;
    }

    function shouldMarkCallEnded(hasJoinedCall, currentParticipants, payload, url) {
        if (!hasJoinedCall) {
            return false;
        }
        if (isCallEndedOcsPayload(payload)) {
            return true;
        }
        if (isCallOcsUrl(url) && (!currentParticipants || currentParticipants.length === 0)) {
            return true;
        }
        if (isRoomActiveOcsUrl(url)) {
            const data = unwrapOcsData(payload);
            if (data && typeof data === "object" && data.hasCall === false) {
                return true;
            }
        }
        if (isSignalingOcsUrl(url) && (!currentParticipants || currentParticipants.length === 0)) {
            return true;
        }
        return false;
    }

    const NextcloudTalkOcs = {
        IN_CALL_STATUS: IN_CALL_STATUS,
        NOT_IN_CALL_STATUS: NOT_IN_CALL_STATUS,
        unwrapOcsData: unwrapOcsData,
        participantDeviceId: participantDeviceId,
        isInCall: isInCall,
        convertParticipant: convertParticipant,
        inCallParticipants: inCallParticipants,
        usersUpdateFromSnapshots: usersUpdateFromSnapshots,
        participantsFromCallOcs: participantsFromCallOcs,
        participantsFromSignalingUsers: participantsFromSignalingUsers,
        ownSessionIdFromRoomOcs: ownSessionIdFromRoomOcs,
        stringifyUrl: stringifyUrl,
        requestUrlFromFetchArgs: requestUrlFromFetchArgs,
        isCallOcsUrl: isCallOcsUrl,
        isSignalingOcsUrl: isSignalingOcsUrl,
        isRoomActiveOcsUrl: isRoomActiveOcsUrl,
        isTrackedOcsUrl: isTrackedOcsUrl,
        parsePossiblyJsonBody: parsePossiblyJsonBody,
        jsonFromXhr: jsonFromXhr,
        signalingEventsFromPayload: signalingEventsFromPayload,
        ocsStatusCode: ocsStatusCode,
        isCallEndedOcsPayload: isCallEndedOcsPayload,
        shouldMarkCallEnded: shouldMarkCallEnded,
    };

    if (typeof module !== "undefined" && module.exports) {
        module.exports = NextcloudTalkOcs;
    }
    root.NextcloudTalkOcs = NextcloudTalkOcs;
})(typeof window !== "undefined" ? window : globalThis);
