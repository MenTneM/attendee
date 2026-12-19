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

    def subclass_specific_initial_data_code(self):
        return ""

    def subclass_specific_after_bot_joined_meeting(self):
        self.after_bot_can_record_meeting()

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
