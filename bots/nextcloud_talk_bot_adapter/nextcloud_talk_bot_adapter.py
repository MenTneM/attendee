import logging

from django.conf import settings

from bots.meeting_url_utils import nextcloud_talk_allowed_hosts
from bots.web_bot_adapter import WebBotAdapter

from .nextcloud_talk_ui_methods import CHROME_LINUX_USER_AGENT, NextcloudTalkUIMethods

logger = logging.getLogger(__name__)


class NextcloudTalkBotAdapter(WebBotAdapter, NextcloudTalkUIMethods):
    def get_chromedriver_payload_file_names(self):
        return [
            "nextcloud_talk_bot_adapter/nextcloud_talk_ocs.js",
            "nextcloud_talk_bot_adapter/nextcloud_talk_chromedriver_payload.js",
        ]

    def get_websocket_port(self):
        return 8101

    def get_staged_bot_join_delay_seconds(self):
        return 10

    def get_first_buffer_timestamp_ms_offset(self):
        return 0

    def get_per_participant_audio_utterance_delay_ms(self):
        return 0

    def is_sent_video_still_playing(self):
        # Phase 1 does not send video into the call (no botOutputManager in the Talk payload).
        return False

    def send_video(self, video_url, loop=False, mute_video=False):
        logger.info(f"send_video is not supported for Nextcloud Talk in Phase 1 (video_url={video_url}, loop={loop}, mute_video={mute_video})")

    def send_raw_audio(self, bytes, sample_rate):
        logger.info("send_raw_audio is not supported for Nextcloud Talk in Phase 1")

    def send_raw_image(self, image_bytes):
        logger.info("send_raw_image is not supported for Nextcloud Talk in Phase 1")

    def is_bot_ready_for_webpage_streamer(self):
        return False

    def webpage_streamer_get_peer_connection_offer(self):
        return None

    def webpage_streamer_start_peer_connection(self, offer_response):
        logger.info("webpage_streamer_start_peer_connection is not supported for Nextcloud Talk in Phase 1")

    def webpage_streamer_play_bot_output_media_stream(self, output_destination):
        logger.info("webpage_streamer_play_bot_output_media_stream is not supported for Nextcloud Talk in Phase 1")

    def webpage_streamer_stop_bot_output_media_stream(self):
        logger.info("webpage_streamer_stop_bot_output_media_stream is not supported for Nextcloud Talk in Phase 1")

    def update_closed_captions_language(self, language):
        logger.info(f"update_closed_captions_language is not supported for Nextcloud Talk (language={language})")

    def admit_from_waiting_room(self):
        logger.info("admit_from_waiting_room is not supported for Nextcloud Talk in Phase 1")

    def change_gallery_view_page(self, next_page: bool):
        logger.info(f"change_gallery_view_page is not supported for Nextcloud Talk in Phase 1 (next_page={next_page})")

    def capture_per_participant_video_snapshot(self, request_id: str, per_participant_realtime_video_configuration):
        logger.info(f"capture_per_participant_video_snapshot is not supported for Nextcloud Talk in Phase 1 (request_id={request_id})")

    def disconnect(self):
        logger.info("disconnect is not supported for Nextcloud Talk; leaving the call instead")
        self.leave()

    def subclass_specific_initial_data_code(self):
        return ""

    def subclass_specific_after_bot_joined_meeting(self):
        self.after_bot_can_record_meeting()

    def check_auto_leave_conditions(self):
        super().check_auto_leave_conditions()
        self.maybe_emit_meeting_ended_if_leave_button_gone()

    def add_subclass_specific_chrome_options(self, options):
        # Talk shows an unsupported-browser banner for headless/automation UAs.
        options.add_argument(f"--user-agent={CHROME_LINUX_USER_AGENT}")

    def subclass_specific_navigation_config_filename(self):
        return "nextcloud_talk.json"

    def subclass_specific_domain_allowlist(self):
        allowlist = self.navigation_config_domain_allowlist()
        for host in nextcloud_talk_allowed_hosts():
            if host not in allowlist:
                allowlist.append(host)
        if settings.SITE_DOMAIN and settings.SITE_DOMAIN not in allowlist:
            allowlist.append(settings.SITE_DOMAIN)
        if settings.INTERNAL_SITE_DOMAIN and settings.INTERNAL_SITE_DOMAIN not in allowlist:
            allowlist.append(settings.INTERNAL_SITE_DOMAIN)
        return allowlist

    def subclass_specific_chrome_policies(self):
        if not settings.ENFORCE_DOMAIN_ALLOWLIST_IN_CHROME:
            return {}

        return {
            "URLBlocklist": ["*"],
            "URLAllowlist": self.subclass_specific_domain_allowlist(),
        }
