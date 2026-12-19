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

    function isCallOcsUrl(url) {
        return typeof url === "string" && /\/ocs\/v2\.php\/apps\/spreed\/api\/v4\/call\/[a-z0-9]{4,30}/i.test(url);
    }

    function isSignalingOcsUrl(url) {
        return typeof url === "string" && /\/ocs\/v2\.php\/apps\/spreed\/api\/v3\/signaling\/[a-z0-9]{4,30}/i.test(url);
    }

    function isRoomActiveOcsUrl(url) {
        return typeof url === "string" && /\/ocs\/v2\.php\/apps\/spreed\/api\/v4\/room\/[a-z0-9]{4,30}\/participants\/active/i.test(url);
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
        isCallOcsUrl: isCallOcsUrl,
        isSignalingOcsUrl: isSignalingOcsUrl,
        isRoomActiveOcsUrl: isRoomActiveOcsUrl,
    };

    if (typeof module !== "undefined" && module.exports) {
        module.exports = NextcloudTalkOcs;
    }
    root.NextcloudTalkOcs = NextcloudTalkOcs;
})(typeof window !== "undefined" ? window : globalThis);
