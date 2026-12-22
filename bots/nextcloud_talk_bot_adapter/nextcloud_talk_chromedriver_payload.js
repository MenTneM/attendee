// Nextcloud Talk chromedriver payload: mixed remote audio + in-call UsersUpdate from OCS.

class RTCInterceptor {
    constructor(callbacks) {
        const originalRTCPeerConnection = window.RTCPeerConnection;
        const onPeerConnectionCreate = callbacks.onPeerConnectionCreate || (() => {});
        window.RTCPeerConnection = function (...args) {
            const peerConnection = Reflect.construct(originalRTCPeerConnection, args);
            onPeerConnectionCreate(peerConnection);
            return peerConnection;
        };
        window.RTCPeerConnection.prototype.addTransceiver = originalRTCPeerConnection.prototype.addTransceiver;
        window.RTCPeerConnection.prototype.addTrack = originalRTCPeerConnection.prototype.addTrack;
    }
}

class MixedAudioStreamManager {
    constructor() {
        this.audioContext = null;
        this.destination = null;
        this.meetingAudioStream = null;
        this.mixedAudioTrack = null;
        this.seenTrackIds = new Set();
        this.audioTracksToBeAdded = [];
        // Silence detection must run even when mixed audio is not sent over the websocket
        // (Talk bots often record the call and transcribe later, with sendMixedAudio=false).
        this.silenceThreshold = 0.0;
        this.analyser = null;
        this.audioDataArray = null;
    }

    addAudioTrackFromTrackEvent(trackEvent) {
        if (!trackEvent?.track || trackEvent.track.kind !== "audio") {
            return;
        }
        this.addAudioTrack(trackEvent.track);
    }

    addAudioTrack(track) {
        if (!track || this.seenTrackIds.has(track.id)) {
            return;
        }
        if (this.audioContext && this.destination) {
            const mediaStream = new MediaStream([track]);
            const source = this.audioContext.createMediaStreamSource(mediaStream);
            source.connect(this.destination);
            this.seenTrackIds.add(track.id);
        } else {
            this.audioTracksToBeAdded.push(track);
        }
    }

    createStream() {
        if (this.meetingAudioStream) {
            return;
        }
        this.audioContext = new AudioContext({ sampleRate: 48000 });
        this.destination = this.audioContext.createMediaStreamDestination();
        this.audioTracksToBeAdded.forEach((track) => this.addAudioTrack(track));
        this.meetingAudioStream = this.destination.stream;
        // Pull the mixed destination so it actually plays, then analyse it for silence.
        const mixedSource = this.audioContext.createMediaStreamSource(this.destination.stream);
        this.analyser = this.audioContext.createAnalyser();
        this.analyser.fftSize = 256;
        this.audioDataArray = new Uint8Array(this.analyser.frequencyBinCount);
        mixedSource.connect(this.analyser);
        this.mixedAudioTrack = this.destination.stream.getAudioTracks()[0];
        if (window.initialData.sendMixedAudio && this.mixedAudioTrack) {
            this.processMixedAudioTrack();
        }
        window.ws?.sendJson({
            type: "MeetingAudioStreamCreated",
            message: "Meeting audio stream created",
        });
    }

    checkAudioActivity() {
        if (!this.analyser || !this.audioDataArray) {
            return;
        }
        this.analyser.getByteTimeDomainData(this.audioDataArray);
        let sumDeviation = 0;
        for (let i = 0; i < this.audioDataArray.length; i++) {
            sumDeviation += Math.abs(this.audioDataArray[i] - 128);
        }
        const averageDeviation = sumDeviation / this.audioDataArray.length;
        if (averageDeviation > this.silenceThreshold) {
            window.ws.sendJson({
                type: "SilenceStatus",
                isSilent: false,
            });
        }
    }

    getMeetingAudioStream() {
        this.createStream();
        return this.meetingAudioStream;
    }

    async processMixedAudioTrack() {
        try {
            const processor = new MediaStreamTrackProcessor({ track: this.mixedAudioTrack });
            const generator = new MediaStreamTrackGenerator({ kind: "audio" });
            const readable = processor.readable;
            const writable = generator.writable;
            const transformStream = new TransformStream({
                async transform(frame, controller) {
                    if (!frame) {
                        return;
                    }
                    try {
                        if (controller.desiredSize === null) {
                            frame.close();
                            return;
                        }
                        const numChannels = frame.numberOfChannels;
                        const numSamples = frame.numberOfFrames;
                        const audioData = new Float32Array(numSamples);
                        if (numChannels > 1) {
                            const channelData = new Float32Array(numSamples);
                            for (let channel = 0; channel < numChannels; channel++) {
                                frame.copyTo(channelData, { planeIndex: channel });
                                for (let i = 0; i < numSamples; i++) {
                                    audioData[i] += channelData[i];
                                }
                            }
                            for (let i = 0; i < numSamples; i++) {
                                audioData[i] /= numChannels;
                            }
                        } else {
                            frame.copyTo(audioData, { planeIndex: 0 });
                        }
                        const timestamp = performance.now();
                        window.ws.sendMixedAudio(timestamp, audioData);
                        controller.enqueue(frame);
                    } catch (error) {
                        console.error("Error processing mixed audio frame:", error);
                        frame.close();
                    }
                },
                flush() {},
            });
            const abortController = new AbortController();
            await readable.pipeThrough(transformStream).pipeTo(writable, { signal: abortController.signal }).catch((error) => {
                if (error.name !== "AbortError") {
                    console.error("Mixed audio pipeline error:", error);
                }
            });
        } catch (error) {
            console.error("Error setting up mixed audio processor:", error);
        }
    }
}

class StyleManager {
    constructor() {
        this.started = false;
        this.silenceCheckInterval = null;
    }

    checkAudioActivity() {
        window.mixedAudioStreamManager?.checkAudioActivity();
    }

    async start() {
        this.started = true;
        // Always mix remote WebRTC audio so silence detection works without live transcription
        // or websocket mixed-audio forwarding.
        window.mixedAudioStreamManager?.getMeetingAudioStream();
        if (this.silenceCheckInterval) {
            clearInterval(this.silenceCheckInterval);
        }
        this.silenceCheckInterval = setInterval(() => {
            this.checkAudioActivity();
        }, 1000);
    }

    async stop() {
        this.started = false;
        if (this.silenceCheckInterval) {
            clearInterval(this.silenceCheckInterval);
            this.silenceCheckInterval = null;
        }
    }
}

class NextcloudTalkUserManager {
    constructor(ws) {
        this.ws = ws;
        this.currentUsersMap = new Map();
        this.ownSessionId = null;
        this.hasJoinedCall = false;
        this.meetingEndedEmitted = false;
    }

    setOwnSessionId(sessionId) {
        if (sessionId) {
            this.ownSessionId = String(sessionId);
        }
    }

    markJoinedFromUi() {
        this.hasJoinedCall = true;
    }

    markCallEnded() {
        if (this.meetingEndedEmitted) {
            return;
        }
        this.meetingEndedEmitted = true;
        this.applyInCallParticipants([]);
        this.ws.sendJson({ type: "MeetingStatusChange", change: "meeting_ended" });
    }

    applyInCallParticipants(participants) {
        const update = window.NextcloudTalkOcs.usersUpdateFromSnapshots(Object.fromEntries(this.currentUsersMap), participants);
        this.currentUsersMap.clear();
        for (const participant of participants) {
            this.currentUsersMap.set(participant.deviceId, participant);
        }
        if (update.newUsers.length > 0 || update.removedUsers.length > 0 || update.updatedUsers.length > 0) {
            this.ws.sendJson(update);
        }
        if (participants.some((participant) => participant.isCurrentUser)) {
            this.hasJoinedCall = true;
        }
    }

    handleCallOcsPayload(payload, url) {
        const participants = window.NextcloudTalkOcs.participantsFromCallOcs(payload, this.ownSessionId);
        this.applyInCallParticipants(participants);
        if (window.NextcloudTalkOcs.shouldMarkCallEnded(this.hasJoinedCall, participants, payload, url)) {
            this.markCallEnded();
        }
    }

    handleSignalingPayload(payload, url) {
        const events = window.NextcloudTalkOcs.signalingEventsFromPayload(payload);
        for (const event of events) {
            if (event?.type === "usersInRoom") {
                const participants = window.NextcloudTalkOcs.participantsFromSignalingUsers(event.data, this.ownSessionId);
                this.applyInCallParticipants(participants);
                if (window.NextcloudTalkOcs.shouldMarkCallEnded(this.hasJoinedCall, participants, payload, url)) {
                    this.markCallEnded();
                }
            }
        }
    }

    handleRoomActivePayload(payload, url) {
        const sessionId = window.NextcloudTalkOcs.ownSessionIdFromRoomOcs(payload);
        this.setOwnSessionId(sessionId);
        if (window.NextcloudTalkOcs.shouldMarkCallEnded(this.hasJoinedCall, Array.from(this.currentUsersMap.values()), payload, url)) {
            this.markCallEnded();
        }
    }
}

class WebSocketClient {
    static MESSAGE_TYPES = {
        JSON: 1,
        VIDEO: 2,
        AUDIO: 3,
        ENCODED_MP4_CHUNK: 4,
        PER_PARTICIPANT_AUDIO: 5,
        PER_PARTICIPANT_VIDEO: 6,
    };

    constructor() {
        this.wsUrl = `ws://localhost:${window.initialData.websocketPort}`;
        this.ws = null;
        this.mediaSendingEnabled = false;
        this.pendingJsonMessages = [];
        this.ensureConnected();
    }

    ensureConnected() {
        if (this.ws !== null) {
            return;
        }
        this.ws = new WebSocket(this.wsUrl);
        this.ws.binaryType = "arraybuffer";
        this.ws.onopen = () => {
            const pending = this.pendingJsonMessages;
            this.pendingJsonMessages = [];
            pending.forEach((data) => this.sendJsonNow(data));
        };
        this.ws.onerror = (error) => console.error("WebSocket Error:", error);
    }

    async enableMediaSending() {
        this.mediaSendingEnabled = true;
        await window.styleManager.start();
    }

    async disableMediaSending() {
        await window.styleManager.stop();
        this.mediaSendingEnabled = false;
    }

    sendJson(data) {
        this.ensureConnected();
        if (this.ws.readyState === WebSocket.CONNECTING) {
            this.pendingJsonMessages.push(data);
            return;
        }
        if (this.ws.readyState !== WebSocket.OPEN) {
            return;
        }
        this.sendJsonNow(data);
    }

    sendJsonNow(data) {
        const jsonBytes = new TextEncoder().encode(JSON.stringify(data));
        const message = new Uint8Array(4 + jsonBytes.length);
        new DataView(message.buffer).setInt32(0, WebSocketClient.MESSAGE_TYPES.JSON, true);
        message.set(jsonBytes, 4);
        this.ws.send(message.buffer);
    }

    sendMixedAudio(timestamp, audioData) {
        this.ensureConnected();
        if (this.ws.readyState !== WebSocket.OPEN || !this.mediaSendingEnabled) {
            return;
        }
        const message = new Uint8Array(4 + audioData.buffer.byteLength);
        new DataView(message.buffer).setInt32(0, WebSocketClient.MESSAGE_TYPES.AUDIO, true);
        message.set(new Uint8Array(audioData.buffer), 4);
        this.ws.send(message.buffer);
    }

    sendPerParticipantAudio(participantId, audioData) {
        this.ensureConnected();
        if (this.ws.readyState !== WebSocket.OPEN || !this.mediaSendingEnabled) {
            return;
        }
        const participantIdBytes = new TextEncoder().encode(participantId);
        const message = new Uint8Array(4 + 1 + participantIdBytes.length + audioData.buffer.byteLength);
        const dataView = new DataView(message.buffer);
        dataView.setInt32(0, WebSocketClient.MESSAGE_TYPES.PER_PARTICIPANT_AUDIO, true);
        dataView.setUint8(4, participantIdBytes.length);
        message.set(participantIdBytes, 5);
        message.set(new Uint8Array(audioData.buffer), 5 + participantIdBytes.length);
        this.ws.send(message.buffer);
    }
}

async function handleAudioTrack(event) {
    if (!window.initialData.sendPerParticipantAudio || event.track.kind !== "audio") {
        return;
    }
    try {
        const processor = new MediaStreamTrackProcessor({ track: event.track });
        const generator = new MediaStreamTrackGenerator({ kind: "audio" });
        const participantId = event.track.id;
        const transformStream = new TransformStream({
            async transform(frame, controller) {
                if (!frame) {
                    return;
                }
                try {
                    const audioData = new Float32Array(frame.numberOfFrames);
                    frame.copyTo(audioData, { planeIndex: 0 });
                    window.ws.sendPerParticipantAudio(participantId, audioData);
                    controller.enqueue(frame);
                } catch (error) {
                    frame.close();
                }
            },
        });
        await processor.readable.pipeThrough(transformStream).pipeTo(generator.writable);
    } catch (error) {
        console.error("Error setting up per-participant audio:", error);
    }
}

const originalFetch = window.fetch.bind(window);

class FetchInterceptor {
    constructor(responseCallback) {
        this.responseCallback = responseCallback;
        window.fetch = (...args) => this.interceptFetch(...args);
    }

    async interceptFetch(...args) {
        const response = await originalFetch(...args);
        try {
            const requestUrl = window.NextcloudTalkOcs.requestUrlFromFetchArgs(args) || response.url;
            await this.responseCallback(response.clone(), requestUrl);
        } catch (error) {
            console.error("Error in intercepted fetch:", error);
        }
        return response;
    }
}

function installXhrInterceptor(onJson) {
    const originalOpen = XMLHttpRequest.prototype.open;
    const originalSend = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (method, url, ...rest) {
        this.__nextcloudTalkUrl = window.NextcloudTalkOcs.stringifyUrl(url);
        return originalOpen.call(this, method, url, ...rest);
    };
    XMLHttpRequest.prototype.send = function (...args) {
        this.addEventListener("load", () => {
            try {
                const url = this.__nextcloudTalkUrl || this.responseURL;
                if (!window.NextcloudTalkOcs.isTrackedOcsUrl(url)) {
                    return;
                }
                // Talk/axios often returns OCS JSON with Content-Type: text/plain.
                const payload = window.NextcloudTalkOcs.jsonFromXhr(this);
                if (payload) {
                    onJson(payload, url);
                }
            } catch (error) {
                console.error("Error in intercepted XHR:", error);
            }
        });
        return originalSend.apply(this, args);
    };
}

window.ws = new WebSocketClient();
window.mixedAudioStreamManager = new MixedAudioStreamManager();
window.styleManager = new StyleManager();
window.nextcloudTalkUserManager = new NextcloudTalkUserManager(window.ws);

new RTCInterceptor({
    onPeerConnectionCreate: (peerConnection) => {
        peerConnection.addEventListener("track", (event) => {
            if (event.track.kind === "audio") {
                window.mixedAudioStreamManager.addAudioTrackFromTrackEvent(event);
                handleAudioTrack(event);
            }
        });
    },
});

function handleOcsJson(payload, url) {
    const ocs = window.NextcloudTalkOcs;
    if (ocs.isRoomActiveOcsUrl(url)) {
        window.nextcloudTalkUserManager.handleRoomActivePayload(payload, url);
    }
    if (ocs.isCallOcsUrl(url)) {
        window.nextcloudTalkUserManager.handleCallOcsPayload(payload, url);
    }
    if (ocs.isSignalingOcsUrl(url)) {
        window.nextcloudTalkUserManager.handleSignalingPayload(payload, url);
    }
}

new FetchInterceptor(async (response, url) => {
    const requestUrl = url || response.url;
    if (!window.NextcloudTalkOcs.isTrackedOcsUrl(requestUrl)) {
        return;
    }
    try {
        const payload = window.NextcloudTalkOcs.parsePossiblyJsonBody(await response.text());
        if (payload) {
            handleOcsJson(payload, requestUrl);
        } else if (!response.ok && window.nextcloudTalkUserManager.hasJoinedCall) {
            window.nextcloudTalkUserManager.markCallEnded();
        }
    } catch (error) {
        console.error("Error parsing OCS fetch response:", error);
    }
});

installXhrInterceptor(handleOcsJson);

const LEAVE_CALL_BUTTON_SELECTOR = "button.leave-call.call-button, button[aria-label='Leave call'], button[aria-label='Salir de la llamada']";
const LEAVE_CALL_BUTTON_GONE_MS = 6000;
const CALL_OCS_POLL_MS = 3000;

function leaveCallButtonIsPresent() {
    return Boolean(document.querySelector(LEAVE_CALL_BUTTON_SELECTOR));
}

function startLeaveCallButtonWatcher() {
    let missingSince = null;
    setInterval(() => {
        if (window.nextcloudTalkUserManager.meetingEndedEmitted) {
            return;
        }
        if (leaveCallButtonIsPresent()) {
            window.nextcloudTalkUserManager.markJoinedFromUi();
            missingSince = null;
            return;
        }
        if (!window.nextcloudTalkUserManager.hasJoinedCall) {
            return;
        }
        const now = Date.now();
        if (missingSince === null) {
            missingSince = now;
            return;
        }
        if (now - missingSince >= LEAVE_CALL_BUTTON_GONE_MS) {
            window.nextcloudTalkUserManager.markCallEnded();
        }
    }, 1000);
}

async function pollCallParticipants() {
    const manager = window.nextcloudTalkUserManager;
    if (!manager.hasJoinedCall || manager.meetingEndedEmitted) {
        return;
    }
    const tokenMatch = String(location.pathname || "").match(/\/call\/([a-z0-9]{4,30})/i);
    if (!tokenMatch) {
        return;
    }
    const requesttoken = document.querySelector('head meta[name="requesttoken"]')?.content || window.OC?.requestToken || "";
    try {
        const response = await originalFetch(`/ocs/v2.php/apps/spreed/api/v4/call/${tokenMatch[1]}`, {
            method: "GET",
            credentials: "same-origin",
            headers: {
                Accept: "application/json",
                "OCS-APIRequest": "true",
                requesttoken: requesttoken,
            },
        });
        const payload = window.NextcloudTalkOcs.parsePossiblyJsonBody(await response.text());
        if (payload) {
            handleOcsJson(payload, response.url || `/ocs/v2.php/apps/spreed/api/v4/call/${tokenMatch[1]}`);
        } else if (!response.ok) {
            manager.markCallEnded();
        }
    } catch (error) {
        console.error("Error polling Talk call participants:", error);
    }
}

startLeaveCallButtonWatcher();
setInterval(pollCallParticipants, CALL_OCS_POLL_MS);
