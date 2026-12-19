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
        this.audioContext.createMediaStreamSource(this.destination.stream);
        this.mixedAudioTrack = this.destination.stream.getAudioTracks()[0];
        if (window.initialData.sendMixedAudio && this.mixedAudioTrack) {
            this.processMixedAudioTrack();
        }
        window.ws?.sendJson({
            type: "MeetingAudioStreamCreated",
            message: "Meeting audio stream created",
        });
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
    }

    async start() {
        this.started = true;
        if (window.initialData.sendMixedAudio) {
            window.mixedAudioStreamManager?.getMeetingAudioStream();
        }
    }

    async stop() {
        this.started = false;
    }
}

class NextcloudTalkUserManager {
    constructor(ws) {
        this.ws = ws;
        this.currentUsersMap = new Map();
        this.ownSessionId = null;
        this.hasJoinedCall = false;
    }

    setOwnSessionId(sessionId) {
        if (sessionId) {
            this.ownSessionId = String(sessionId);
        }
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

    handleCallOcsPayload(payload) {
        this.applyInCallParticipants(window.NextcloudTalkOcs.participantsFromCallOcs(payload, this.ownSessionId));
    }

    handleSignalingPayload(payload) {
        const data = window.NextcloudTalkOcs.unwrapOcsData(payload);
        const events = Array.isArray(data) ? data : [];
        for (const event of events) {
            if (event?.type === "usersInRoom") {
                this.applyInCallParticipants(window.NextcloudTalkOcs.participantsFromSignalingUsers(event.data, this.ownSessionId));
            }
        }
    }

    handleRoomActivePayload(payload) {
        const sessionId = window.NextcloudTalkOcs.ownSessionIdFromRoomOcs(payload);
        this.setOwnSessionId(sessionId);
        const data = window.NextcloudTalkOcs.unwrapOcsData(payload);
        if (data && typeof data === "object" && data.hasCall === false && this.hasJoinedCall) {
            this.applyInCallParticipants([]);
            this.ws.sendJson({ type: "MeetingStatusChange", change: "meeting_ended" });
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

class FetchInterceptor {
    constructor(responseCallback) {
        this.originalFetch = window.fetch;
        this.responseCallback = responseCallback;
        window.fetch = (...args) => this.interceptFetch(...args);
    }

    async interceptFetch(...args) {
        const response = await this.originalFetch.apply(window, args);
        try {
            await this.responseCallback(response.clone(), typeof args[0] === "string" ? args[0] : args[0]?.url);
        } catch (error) {
            console.error("Error in intercepted fetch:", error);
        }
        return response;
    }
}

function installXhrInterceptor(onJson, onUrl) {
    const originalOpen = XMLHttpRequest.prototype.open;
    const originalSend = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (method, url, ...rest) {
        this.__nextcloudTalkUrl = url;
        return originalOpen.call(this, method, url, ...rest);
    };
    XMLHttpRequest.prototype.send = function (...args) {
        this.addEventListener("load", () => {
            try {
                onUrl(this.__nextcloudTalkUrl);
                const contentType = this.getResponseHeader("content-type") || "";
                if (contentType.includes("json") && this.responseText) {
                    onJson(JSON.parse(this.responseText), this.__nextcloudTalkUrl);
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
        window.nextcloudTalkUserManager.handleRoomActivePayload(payload);
    }
    if (ocs.isCallOcsUrl(url)) {
        window.nextcloudTalkUserManager.handleCallOcsPayload(payload);
    }
    if (ocs.isSignalingOcsUrl(url)) {
        window.nextcloudTalkUserManager.handleSignalingPayload(payload);
    }
}

new FetchInterceptor(async (response, url) => {
    const requestUrl = url || response.url;
    const ocs = window.NextcloudTalkOcs;
    if (!ocs.isCallOcsUrl(requestUrl) && !ocs.isSignalingOcsUrl(requestUrl) && !ocs.isRoomActiveOcsUrl(requestUrl)) {
        return;
    }
    try {
        handleOcsJson(await response.json(), requestUrl);
    } catch (error) {
        console.error("Error parsing OCS fetch response:", error);
    }
});

installXhrInterceptor(handleOcsJson, () => {});
