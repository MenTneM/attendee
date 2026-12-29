import inspect
import os
import re
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.common.by import By

from bots.automatic_leave_configuration import AutomaticLeaveConfiguration
from bots.bot_adapter import BotAdapter
from bots.models import ParticipantEventTypes, RecordingViews
from bots.nextcloud_talk_bot_adapter import NextcloudTalkBotAdapter
from bots.nextcloud_talk_bot_adapter.nextcloud_talk_ui_methods import CHROME_LINUX_USER_AGENT, LEAVE_CALL_BUTTON_GONE_SECONDS
from bots.per_participant_realtime_video_configuration import PerParticipantRealtimeVideoConfiguration
from bots.web_bot_adapter import web_bot_adapter
from bots.web_bot_adapter.navigation_config import get_platform_selector
from bots.web_bot_adapter.ui_methods import UiCouldNotLocateElementException
from bots.web_bot_adapter.web_bot_adapter import WebBotAdapter

MEETING_URL = "https://cloud.mentnem.com/call/abc123xy"


def create_adapter(**automatic_leave_settings):
    callbacks = {name: MagicMock() for name in ("send_message_callback", "add_video_frame_callback", "wants_any_video_frames_callback", "add_audio_chunk_callback", "add_mixed_audio_chunk_callback", "add_per_participant_video_frame_callback", "add_encoded_mp4_chunk_callback", "upsert_caption_callback", "upsert_chat_message_callback", "add_participant_event_callback", "start_recording_screen_callback", "stop_recording_screen_callback", "bot_media_device_state_changed_by_other_participant_callback")}
    adapter = NextcloudTalkBotAdapter(
        display_name="Notas MenTneM",
        meeting_url=MEETING_URL,
        automatic_leave_configuration=AutomaticLeaveConfiguration(**automatic_leave_settings),
        per_participant_realtime_video_configuration=PerParticipantRealtimeVideoConfiguration(),
        recording_view=RecordingViews.SPEAKER_VIEW,
        should_create_debug_recording=False,
        video_frame_size=(1280, 720),
        record_chat_messages_when_paused=False,
        disable_incoming_video=False,
        record_participant_speech_start_stop_events=False,
        room_sync_source_participant_configuration=None,
        media_capture_health_signal_callback=None,
        **callbacks,
    )
    adapter.driver = MagicMock()
    return adapter


class FakeElement:
    def __init__(self, *, disabled=False, label=""):
        self.disabled = disabled
        self.label = label
        self.clicked = False
        self.keys = []

    def click(self):
        self.clicked = True

    def send_keys(self, *args):
        self.keys.append(args)

    def get_attribute(self, name):
        if name == "disabled":
            return "true" if self.disabled else None
        if name == "aria-disabled":
            return "true" if self.disabled else "false"
        if name == "aria-label":
            return self.label
        return None


class NextcloudTalkJoinFlowTest(SimpleTestCase):
    def test_join_flow_fills_guest_name_mutes_and_joins(self):
        adapter = create_adapter()
        name_input = FakeElement()
        mute_button = FakeElement(label="Mute audio")
        disable_video_button = FakeElement(label="Disable video")
        join_button = FakeElement()
        leave_button = FakeElement(label="Leave call")
        adapter.locate_element = MagicMock(side_effect=[name_input, mute_button, disable_video_button, join_button, leave_button])
        adapter.find_element_by_selector_tuple = MagicMock(return_value=None)
        adapter.ready_to_show_bot_image = MagicMock()

        adapter.attempt_to_join_meeting()

        adapter.driver.get.assert_called_once_with(MEETING_URL)
        adapter.driver.execute_cdp_cmd.assert_called_once()
        self.assertTrue(any("Notas MenTneM" in str(keys) for keys in name_input.keys))
        self.assertTrue(mute_button.clicked)
        self.assertTrue(disable_video_button.clicked)
        self.assertTrue(join_button.clicked)
        adapter.ready_to_show_bot_image.assert_called_once()

    def test_does_not_click_the_preview_mirror_video_button(self):
        selector = get_platform_selector("nextcloud_talk.json", "disable_video_button")
        self.assertEqual(selector[0], By.XPATH)
        self.assertIn("Disable video", selector[1])
        self.assertNotIn("Display video as others will see it", selector[1])

    def test_skips_mute_when_already_muted(self):
        adapter = create_adapter()
        name_input = FakeElement()
        unmute_button = FakeElement(label="Unmute audio")
        enable_video_button = FakeElement(label="Enable video")
        join_button = FakeElement()
        leave_button = FakeElement()
        adapter.locate_element = MagicMock(side_effect=[name_input, join_button, leave_button])

        def fake_find(selector):
            selector_text = str(selector)
            if "Unmute audio" in selector_text or "Activar audio" in selector_text:
                return unmute_button
            if "Enable video" in selector_text or "Activar vídeo" in selector_text or "Activar video" in selector_text:
                return enable_video_button
            return join_button

        adapter.find_element_by_selector_tuple = MagicMock(side_effect=fake_find)
        adapter.ready_to_show_bot_image = MagicMock()

        adapter.attempt_to_join_meeting()

        locate_steps = [call.kwargs.get("step") or call.args[0] for call in adapter.locate_element.call_args_list]
        self.assertNotIn("mute_audio_button", locate_steps)
        self.assertNotIn("disable_video_button", locate_steps)

    def test_join_fails_if_the_leave_button_never_appears(self):
        adapter = create_adapter()
        adapter.fill_out_guest_name = MagicMock()
        adapter.turn_off_media_inputs = MagicMock()
        adapter.click_join_call_button = MagicMock()
        adapter.locate_element = MagicMock(side_effect=UiCouldNotLocateElementException("missing", "leave_call_button"))

        with self.assertRaises(UiCouldNotLocateElementException):
            adapter.attempt_to_join_meeting()

    def test_leave_clicks_the_leave_call_button(self):
        adapter = create_adapter()
        leave_button = FakeElement()
        adapter.find_element_by_selector_tuple = MagicMock(return_value=leave_button)
        adapter.click_leave_button()
        adapter.driver.execute_script.assert_called_once()

    def test_leave_when_the_call_already_ended_completes_without_raising(self):
        adapter = create_adapter()
        adapter.driver.find_element.side_effect = NoSuchElementException()
        with patch("bots.nextcloud_talk_bot_adapter.nextcloud_talk_ui_methods.WebDriverWait") as wait:
            wait.return_value.until.side_effect = TimeoutException("Leave call is gone")
            adapter.click_leave_button()
        adapter.driver.execute_script.assert_not_called()


class NextcloudTalkChromeOptionsTest(SimpleTestCase):
    def test_uses_a_standard_linux_chrome_user_agent(self):
        adapter = create_adapter()
        options = MagicMock()
        adapter.add_subclass_specific_chrome_options(options)
        options.add_argument.assert_called_once_with(f"--user-agent={CHROME_LINUX_USER_AGENT}")
        self.assertIn("X11; Linux x86_64", CHROME_LINUX_USER_AGENT)

    @override_settings(ENFORCE_DOMAIN_ALLOWLIST_IN_CHROME=True, SITE_DOMAIN="attendee.example.com", INTERNAL_SITE_DOMAIN=None)
    @patch.dict(os.environ, {"NEXTCLOUD_TALK_ALLOWED_HOSTS": "cloud.mentnem.com"})
    def test_domain_allowlist_includes_configured_hosts_and_stun_turn(self):
        adapter = create_adapter()
        allowlist = adapter.subclass_specific_domain_allowlist()
        self.assertIn("cloud.mentnem.com", allowlist)
        self.assertIn("your-storageshare.de", allowlist)
        self.assertIn("127.0.0.1", allowlist)
        policies = adapter.subclass_specific_chrome_policies()
        self.assertEqual(policies["URLBlocklist"], ["*"])
        self.assertEqual(policies["URLAllowlist"], allowlist)

    def test_v118_browser_hooks_default_to_empty_prefs_and_env(self):
        adapter = create_adapter()
        self.assertIsInstance(adapter, WebBotAdapter)
        self.assertEqual(adapter.subclass_specific_chrome_prefs(), {})
        self.assertEqual(adapter.subclass_specific_chromedriver_env(), {})
        self.assertTrue(adapter.subclass_specific_use_disable_gpu_chrome_option())

    def test_init_driver_applies_talk_user_agent_default_prefs_and_timezone_env(self):
        adapter = create_adapter()
        adapter.driver = None
        captured = {}

        def fake_chrome(options=None, service=None):
            captured["options"] = options
            captured["service"] = service
            driver = MagicMock()
            driver.service.port = 4444
            return driver

        with (
            patch.dict(os.environ, {"CHROME_TIMEZONE": "Europe/Madrid"}),
            patch.object(adapter, "write_chrome_policies_file"),
            patch.object(adapter, "start_domain_allow_list_listener"),
            patch("bots.web_bot_adapter.web_bot_adapter.webdriver.Chrome", side_effect=fake_chrome) as chrome,
        ):
            adapter.init_driver()

        chrome.assert_called_once()
        options = captured["options"]
        self.assertIn(f"--user-agent={CHROME_LINUX_USER_AGENT}", options.arguments)
        self.assertIn("--disable-gpu", options.arguments)
        prefs = options.experimental_options["prefs"]
        self.assertEqual(prefs["credentials_enable_service"], False)
        self.assertEqual(prefs["profile.password_manager_enabled"], False)
        self.assertEqual(captured["service"].env["TZ"], "Europe/Madrid")

    def test_init_starts_virtual_display_when_display_is_unset(self):
        adapter = create_adapter()
        display = MagicMock()
        display.new_display_var = ":99"
        saved_display = os.environ.pop("DISPLAY", None)
        try:
            with (
                patch("bots.web_bot_adapter.web_bot_adapter.Display", return_value=display) as display_cls,
                patch("bots.web_bot_adapter.web_bot_adapter.threading.Thread"),
                patch.object(adapter, "wait_for_websocket_server_to_start"),
            ):
                adapter.init()
        finally:
            if saved_display is not None:
                os.environ["DISPLAY"] = saved_display

        display_cls.assert_called_once_with(visible=0, size=(1930, 1090), use_xauth=True)
        display.start.assert_called_once()
        self.assertIs(adapter.display, display)
        self.assertEqual(adapter.display_var_for_debug_recording, ":99")

    def test_init_does_not_start_virtual_display_when_display_is_set(self):
        adapter = create_adapter()
        with (
            patch.dict(os.environ, {"DISPLAY": ":1"}),
            patch("bots.web_bot_adapter.web_bot_adapter.Display") as display_cls,
            patch("bots.web_bot_adapter.web_bot_adapter.threading.Thread"),
            patch.object(adapter, "wait_for_websocket_server_to_start"),
        ):
            adapter.init()
        display_cls.assert_not_called()
        self.assertEqual(adapter.display_var_for_debug_recording, ":1")


class NextcloudTalkUsersUpdateTest(SimpleTestCase):
    def test_in_call_users_update_drives_only_one_participant_timeout(self):
        adapter = create_adapter()
        adapter.joined_at = 1

        adapter.handle_participant_update({"deviceId": "sess-bot", "active": True, "fullName": "Notas MenTneM", "isCurrentUser": True, "isHost": False})
        adapter.handle_participant_update({"deviceId": "sess-miguel", "active": True, "fullName": "Miguel", "isCurrentUser": False, "isHost": False})
        adapter.update_only_one_participant_in_meeting_at()
        self.assertIsNone(adapter.only_one_participant_in_meeting_at)

        adapter.handle_participant_update({"deviceId": "sess-miguel", "active": False, "fullName": "Miguel", "isCurrentUser": False, "isHost": False})
        adapter.update_only_one_participant_in_meeting_at()
        self.assertIsNotNone(adapter.only_one_participant_in_meeting_at)
        leave_events = [call.kwargs for call in adapter.add_participant_event_callback.call_args_list if call.kwargs.get("event_type") == ParticipantEventTypes.LEAVE or (call.args and call.args[0].get("event_type") == ParticipantEventTypes.LEAVE)]
        self.assertTrue(leave_events or any(c.args[0]["event_type"] == ParticipantEventTypes.LEAVE for c in adapter.add_participant_event_callback.call_args_list))


class NextcloudTalkCallEndedUiTest(SimpleTestCase):
    def test_leave_button_disappearing_emits_meeting_ended(self):
        adapter = create_adapter()
        adapter.confirmed_in_call = True
        adapter.find_element_by_selector_tuple = MagicMock(return_value=None)
        now = 1_000.0
        adapter.leave_call_button_missing_since = now - LEAVE_CALL_BUTTON_GONE_SECONDS - 0.5
        with patch("bots.nextcloud_talk_bot_adapter.nextcloud_talk_ui_methods.time.time", return_value=now):
            adapter.maybe_emit_meeting_ended_if_leave_button_gone()
        adapter.send_message_callback.assert_called()
        message = adapter.send_message_callback.call_args[0][0]
        self.assertEqual(message["message"], BotAdapter.Messages.MEETING_ENDED)
        self.assertTrue(adapter.left_meeting)

    def test_a_brief_leave_button_gap_does_not_end_the_meeting(self):
        adapter = create_adapter()
        adapter.confirmed_in_call = True
        adapter.find_element_by_selector_tuple = MagicMock(return_value=None)
        now = 1_000.0
        adapter.leave_call_button_missing_since = now - 1
        with patch("bots.nextcloud_talk_bot_adapter.nextcloud_talk_ui_methods.time.time", return_value=now):
            adapter.maybe_emit_meeting_ended_if_leave_button_gone()
        adapter.send_message_callback.assert_not_called()
        self.assertFalse(adapter.left_meeting)

    def test_auto_leave_check_uses_the_leave_button_fallback(self):
        adapter = create_adapter()
        adapter.maybe_emit_meeting_ended_if_leave_button_gone = MagicMock()
        with patch("bots.web_bot_adapter.web_bot_adapter.WebBotAdapter.check_auto_leave_conditions"):
            adapter.check_auto_leave_conditions()
        adapter.maybe_emit_meeting_ended_if_leave_button_gone.assert_called_once()


class NextcloudTalkAutomaticLeaveTest(SimpleTestCase):
    def setUp(self):
        self.adapter = create_adapter(silence_timeout_seconds=600, silence_activate_after_seconds=1200, only_participant_in_meeting_timeout_seconds=60)
        self.adapter.joined_at = 1000
        self.adapter.maybe_emit_meeting_ended_if_leave_button_gone = MagicMock()
        self.adapter.check_domain_allow_list_violation = MagicMock()

    def leave_reasons(self):
        return [call.args[0].get("leave_reason") for call in self.adapter.send_message_callback.call_args_list if call.args]

    def test_leaves_after_continuous_silence_once_detection_is_active(self):
        self.adapter.silence_detection_activated = True
        self.adapter.last_audio_message_processed_time = 1000
        with patch("bots.web_bot_adapter.web_bot_adapter.time.time", return_value=1000 + 601):
            self.adapter.check_auto_leave_conditions()
        self.assertIn(BotAdapter.LEAVE_REASON.AUTO_LEAVE_SILENCE, self.leave_reasons())

    def test_does_not_leave_when_recent_audio_activity_resets_the_silence_timer(self):
        self.adapter.silence_detection_activated = True
        self.adapter.last_audio_message_processed_time = 1590
        with patch("bots.web_bot_adapter.web_bot_adapter.time.time", return_value=1600):
            self.adapter.check_auto_leave_conditions()
        self.assertNotIn(BotAdapter.LEAVE_REASON.AUTO_LEAVE_SILENCE, self.leave_reasons())

    def test_still_leaves_when_the_bot_is_the_only_participant(self):
        self.adapter.only_one_participant_in_meeting_at = 1000
        with patch("bots.web_bot_adapter.web_bot_adapter.time.time", return_value=1000 + 61):
            self.adapter.check_auto_leave_conditions()
        self.assertIn(BotAdapter.LEAVE_REASON.AUTO_LEAVE_ONLY_PARTICIPANT_IN_MEETING, self.leave_reasons())


class NextcloudTalkPayloadContractTest(SimpleTestCase):
    def test_the_websocket_client_has_every_method_the_base_adapter_calls(self):
        base_adapter_source = inspect.getsource(web_bot_adapter)
        called_methods = set(re.findall(r"window\.ws\??\.(\w+)\(", base_adapter_source))
        payload_path = os.path.join(os.path.dirname(inspect.getfile(NextcloudTalkBotAdapter)), "nextcloud_talk_chromedriver_payload.js")
        with open(payload_path) as payload:
            payload_source = payload.read()
        self.assertTrue(called_methods)
        for method in called_methods:
            with self.subTest(method=method):
                self.assertRegex(payload_source, rf"(?m)^    (async )?{method}\(", msg=f"payload does not define WebSocketClient.{method}")

    def test_payload_intercepts_webrtc_and_in_call_ocs(self):
        payload_path = os.path.join(os.path.dirname(inspect.getfile(NextcloudTalkBotAdapter)), "nextcloud_talk_chromedriver_payload.js")
        with open(payload_path) as payload:
            payload_source = payload.read()
        self.assertIn("RTCPeerConnection", payload_source)
        self.assertIn("track", payload_source)
        self.assertIn("UsersUpdate", payload_source)
        self.assertIn("isCallOcsUrl", payload_source)
        self.assertIn("isSignalingOcsUrl", payload_source)
        self.assertIn("jsonFromXhr", payload_source)
        self.assertIn("text/plain", payload_source)
        self.assertIn("OCS-APIRequest", payload_source)
        self.assertIn("LEAVE_CALL_BUTTON_GONE_MS", payload_source)
        self.assertIn("meeting_ended", payload_source)
        self.assertNotIn("meeting_closed_captions", payload_source)

    def test_payload_emits_silence_status_from_mixed_audio_even_without_send_mixed_audio(self):
        payload_path = os.path.join(os.path.dirname(inspect.getfile(NextcloudTalkBotAdapter)), "nextcloud_talk_chromedriver_payload.js")
        with open(payload_path) as payload:
            payload_source = payload.read()

        self.assertIn('type: "SilenceStatus"', payload_source)
        self.assertIn("isSilent: false", payload_source)
        self.assertIn("checkAudioActivity", payload_source)
        self.assertIn("getByteTimeDomainData", payload_source)
        self.assertIn("silenceCheckInterval", payload_source)
        self.assertIn("createAnalyser", payload_source)

        start_method = re.search(r"async start\(\) \{.*?\n    \}", payload_source, re.DOTALL)
        self.assertIsNotNone(start_method)
        start_body = start_method.group(0)
        self.assertIn("getMeetingAudioStream()", start_body)
        self.assertIn("silenceCheckInterval", start_body)
        self.assertNotIn("sendMixedAudio", start_body)

        create_stream = re.search(r"createStream\(\) \{.*?\n    \}", payload_source, re.DOTALL)
        self.assertIsNotNone(create_stream)
        create_body = create_stream.group(0)
        self.assertIn("mixedSource.connect(this.analyser)", create_body)
        self.assertIn("processMixedAudioTrack", create_body)
        self.assertIn("sendMixedAudio", create_body)
