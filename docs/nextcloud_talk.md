# Nextcloud Talk bots

Attendee can join public Nextcloud Talk rooms as a guest, record the call (MP4 of the screen plus system audio), and leave when the call ends or the bot is the only remaining participant.

This is an MVP (Phase 1). Lobby/password rooms, recording consent, sending media into the call, Nextcloud account login, and High-performance backend (Janus) are out of scope.

## Allowed hosts

Talk is self-hosted, so a meeting URL is only accepted when its host is listed in `NEXTCLOUD_TALK_ALLOWED_HOSTS`. If the variable is empty, or the host is not in the list, the API returns the same invalid meeting URL error used for other platforms.

Example for a Hetzner Storage Share instance:

```
NEXTCLOUD_TALK_ALLOWED_HOSTS=cloud.mentnem.com
```

Accepted URL shape: `https://<host>/call/<token>` where `<token>` matches `[a-z0-9]{4,30}`. Query strings, fragments, userinfo, and non-default ports are dropped or rejected.

## Transcription

Talk has no platform closed captions. By default a Talk bot is created with transcription disabled (`transcription_settings.enabled: false`) so it can launch **without Deepgram (or other) credentials**. Use this when recordings are transcribed outside Attendee (for example an x86 worker with OpenCheap).

To transcribe inside Attendee, pass an explicit provider, e.g. `"transcription_settings": {"deepgram": {"language": "es"}}`, and configure that provider's credentials as usual.

## CPU request

The bot uses the same Chrome + `ScreenAndAudioRecorder` path as Google Meet / Teams / Webex (48 kHz float, no GStreamer). Override the Kubernetes CPU request with:

```
NEXTCLOUD_TALK_AUDIO_AND_VIDEO_BOT_CPU_REQUEST=4
```

## Chrome domain allowlist

`bots/web_bot_adapter/navigation_configs/nextcloud_talk.json` allowlists loopback (the local websocket) and `your-storageshare.de` (STUN/TURN on Hetzner Storage Share). Hosts from `NEXTCLOUD_TALK_ALLOWED_HOSTS` are added at runtime. Enable `ENFORCE_DOMAIN_ALLOWLIST_IN_CHROME` if you want Chrome to block other navigations.

## First real-call checklist (x86)

1. Set `NEXTCLOUD_TALK_ALLOWED_HOSTS` to the Talk host.
2. Create a public room with no password and no lobby.
3. Start a call in the browser, then create a bot with that `https://<host>/call/<token>` URL and a `bot_name`.
4. Confirm the guest joins muted, camera off, and an MP4 is stored after leave.
5. Confirm the bot leaves when you hang up or when it is the only remaining participant (after `only_one_participant_in_meeting_timeout`).
