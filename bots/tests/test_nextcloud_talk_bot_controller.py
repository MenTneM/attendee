import inspect
import os
import re
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import TestCase

from accounts.models import Organization
from bots.bot_controller.bot_controller import BotController
from bots.bot_controller.gstreamer_pipeline import GstreamerPipeline
from bots.bots_api_utils import BotCreationSource, create_bot, validate_meeting_url_and_credentials
from bots.models import Bot, MeetingTypes, Project, TranscriptionProviders
from bots.serializers import CreateBotSerializer
from bots.tests.test_nextcloud_talk_bot_adapter import create_adapter

ADAPTER_ATTR_RE = re.compile(r"self\.adapter\.(\w+)")

NEXTCLOUD_URL = "https://cloud.mentnem.com/call/abc123xy"


class NextcloudTalkBotTestCase(TestCase):
    def setUp(self):
        organization = Organization.objects.create(name="Test Organization")
        self.project = Project.objects.create(name="Test Project", organization=organization)


class NextcloudTalkBotCreationTest(NextcloudTalkBotTestCase):
    def test_urls_are_rejected_when_the_host_is_not_allowlisted(self):
        serializer = CreateBotSerializer(data={"meeting_url": NEXTCLOUD_URL, "bot_name": "Test Bot"})
        self.assertFalse(serializer.is_valid())
        self.assertIn("meeting_url", serializer.errors)
        self.assertIsNone(validate_meeting_url_and_credentials(NEXTCLOUD_URL, self.project))

    @patch.dict(os.environ, {"NEXTCLOUD_TALK_ALLOWED_HOSTS": "cloud.mentnem.com"})
    def test_a_talk_bot_records_without_closed_captions_or_deepgram_by_default(self):
        serializer = CreateBotSerializer(data={"meeting_url": NEXTCLOUD_URL, "bot_name": "Test Bot"})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["transcription_settings"], {"enabled": False})
        self.assertEqual(serializer.validated_data["meeting_url"], NEXTCLOUD_URL)

        bot, error = create_bot(data={"meeting_url": NEXTCLOUD_URL, "bot_name": "Test Bot"}, source=BotCreationSource.API, project=self.project)
        self.assertIsNone(error)
        self.assertEqual(bot.meeting_type(), MeetingTypes.NEXTCLOUD_TALK)
        self.assertEqual(bot.recordings.first().transcription_provider, TranscriptionProviders.NO_TRANSCRIPTION)

    @patch.dict(os.environ, {"NEXTCLOUD_TALK_ALLOWED_HOSTS": "cloud.mentnem.com"})
    def test_an_explicit_provider_is_still_accepted(self):
        serializer = CreateBotSerializer(data={"meeting_url": NEXTCLOUD_URL, "bot_name": "Test Bot", "transcription_settings": {"deepgram": {"language": "es"}}})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["transcription_settings"]["deepgram"]["language"], "es")

    @patch.dict(os.environ, {"NEXTCLOUD_TALK_ALLOWED_HOSTS": "cloud.mentnem.com"})
    def test_a_talk_bot_asks_for_the_nextcloud_talk_cpu_setting(self):
        bot = Bot.objects.create(name="Test Bot", project=self.project, meeting_url=NEXTCLOUD_URL)
        with patch(
            "bots.models.os.getenv",
            side_effect=lambda key, default=None: {
                "NEXTCLOUD_TALK_ALLOWED_HOSTS": "cloud.mentnem.com",
                "NEXTCLOUD_TALK_AUDIO_AND_VIDEO_BOT_CPU_REQUEST": "6",
                "BOT_CPU_REQUEST": "4",
            }.get(key, default),
        ):
            self.assertEqual(bot.cpu_request(), "6")


class NextcloudTalkBotControllerTest(NextcloudTalkBotTestCase):
    def setUp(self):
        super().setUp()
        env_patcher = patch.dict(os.environ, {"NEXTCLOUD_TALK_ALLOWED_HOSTS": "cloud.mentnem.com"})
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        self.bot = Bot.objects.create(name="Test Bot", project=self.project, meeting_url=NEXTCLOUD_URL)
        self.controller = object.__new__(BotController)
        self.controller.bot_in_db = self.bot

    def test_audio_is_48khz_float_like_the_other_web_bots(self):
        self.assertEqual(self.controller.mixed_audio_sample_rate(), 48000)
        self.assertEqual(self.controller.get_per_participant_audio_sample_rate(), 48000)
        self.assertEqual(self.controller.get_audio_format(), GstreamerPipeline.AUDIO_FORMAT_FLOAT)

    def test_recording_is_done_by_the_screen_recorder_not_gstreamer(self):
        self.controller.pipeline_configuration = SimpleNamespace(record_audio=True, record_video=True, rtmp_stream_audio=False, rtmp_stream_video=False)
        self.assertIs(self.controller.should_create_gstreamer_pipeline(), False)
        self.assertIs(self.controller.should_create_screen_and_audio_recorder(), True)

    def test_the_nextcloud_talk_adapter_is_the_adapter_for_a_talk_meeting(self):
        self.controller.get_nextcloud_talk_bot_adapter = MagicMock()
        self.assertIs(self.controller.get_bot_adapter(), self.controller.get_nextcloud_talk_bot_adapter.return_value)

    def test_run_callbacks_exist_and_are_callable_on_the_talk_adapter(self):
        adapter = create_adapter()
        run_methods = set(ADAPTER_ATTR_RE.findall(inspect.getsource(BotController.run)))
        self.assertIn("is_sent_video_still_playing", run_methods)
        self.assertIn("send_video", run_methods)
        self.assertTrue(run_methods)
        for method_name in sorted(run_methods):
            with self.subTest(method=method_name):
                self.assertTrue(hasattr(adapter, method_name), f"NextcloudTalkBotAdapter is missing {method_name}, which BotController.run() uses")
                method = getattr(adapter, method_name)
                self.assertTrue(callable(method), f"NextcloudTalkBotAdapter.{method_name} is not callable")

        self.assertIs(adapter.is_sent_video_still_playing(), False)
        adapter.send_video("https://example.com/clip.mp4")
        adapter.send_raw_audio(b"", 48000)

    def test_every_adapter_method_bot_controller_uses_exists_on_the_talk_adapter(self):
        adapter = create_adapter()
        controller_methods = set(ADAPTER_ATTR_RE.findall(inspect.getsource(BotController)))
        self.assertTrue(controller_methods)
        for method_name in sorted(controller_methods):
            with self.subTest(method=method_name):
                self.assertTrue(hasattr(adapter, method_name), f"NextcloudTalkBotAdapter is missing {method_name}, which BotController uses")
                self.assertTrue(callable(getattr(adapter, method_name)))
