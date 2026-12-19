import logging
import time

from selenium.common.exceptions import ElementNotInteractableException, NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from bots.web_bot_adapter.ui_methods import UiCouldNotClickElementException, UiCouldNotLocateElementException

logger = logging.getLogger(__name__)

CHROME_LINUX_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.6778.108 Safari/537.36"
# After the bot has seen Leave call, a sustained absence means the moderator ended the call for everyone.
LEAVE_CALL_BUTTON_GONE_SECONDS = 6
# If /leave arrives after Talk already tore down the call UI, do not wait on long retries.
LEAVE_CALL_BUTTON_WAIT_ON_LEAVE_SECONDS = 4


class NextcloudTalkUIMethods:
    def locate_element(self, step, condition, wait_time_seconds=60):
        try:
            return WebDriverWait(self.driver, wait_time_seconds).until(condition)
        except Exception as e:
            logger.warning(f"Exception raised in locate_element for {step}. Exception type = {type(e)}")
            raise UiCouldNotLocateElementException(f"Exception raised in locate_element for {step}", step, e)

    def find_element_by_selector_tuple(self, selector_tuple):
        try:
            return self.driver.find_element(*selector_tuple)
        except NoSuchElementException:
            return None
        except Exception as e:
            logger.warning(f"Unknown error occurred in find_element_by_selector_tuple. Exception type = {type(e)}")
            return None

    def click_element_forcefully(self, element, step):
        try:
            self.driver.execute_script("arguments[0].click();", element)
        except Exception as e:
            logger.warning(f"Error occurred when forcefully clicking element for step {step}")
            raise UiCouldNotClickElementException("Error occurred when forcefully clicking element", step, e)

    def click_element(self, element, step):
        try:
            element.click()
        except Exception as e:
            if isinstance(e, ElementNotInteractableException):
                self.click_element_forcefully(element, step)
                return
            logger.warning(f"Error occurred when clicking element for step {step}. Exception class name was {e.__class__.__name__}")
            raise UiCouldNotClickElementException("Error occurred when clicking element", step, e)

    def element_is_disabled(self, element):
        aria_disabled = (element.get_attribute("aria-disabled") or "").lower()
        disabled = element.get_attribute("disabled")
        return aria_disabled == "true" or disabled is not None

    def fill_out_guest_name(self):
        logger.info("Waiting for the guest name input...")
        name_input = self.locate_element(
            step="guest_name_input",
            condition=EC.element_to_be_clickable(self.navigation_config_selector("guest_name_input")),
            wait_time_seconds=60,
        )
        try:
            name_input.click()
            name_input.send_keys(Keys.CONTROL, "a")
            name_input.send_keys(Keys.DELETE)
            name_input.send_keys(self.display_name)
        except (ElementNotInteractableException, StaleElementReferenceException) as e:
            raise UiCouldNotLocateElementException("Guest name input was not interactable", "guest_name_input", e)
        logger.info("Filled guest display name")

    def turn_off_media_inputs(self):
        unmute_button = self.find_element_by_selector_tuple(self.navigation_config_selector("unmute_audio_button"))
        if unmute_button:
            logger.info("Microphone is already muted")
        else:
            mute_button = self.locate_element(
                step="mute_audio_button",
                condition=EC.presence_of_element_located(self.navigation_config_selector("mute_audio_button")),
                wait_time_seconds=15,
            )
            logger.info("Clicking Mute audio")
            self.click_element(mute_button, "mute_audio_button")

        enable_video_button = self.find_element_by_selector_tuple(self.navigation_config_selector("enable_video_button"))
        if enable_video_button:
            logger.info("Camera is already disabled")
            return

        disable_video_button = self.locate_element(
            step="disable_video_button",
            condition=EC.presence_of_element_located(self.navigation_config_selector("disable_video_button")),
            wait_time_seconds=15,
        )
        logger.info("Clicking Disable video")
        self.click_element(disable_video_button, "disable_video_button")

    def click_join_call_button(self):
        logger.info("Waiting for the Join call button...")
        join_button = self.locate_element(
            step="join_call_button",
            condition=EC.presence_of_element_located(self.navigation_config_selector("join_call_button")),
            wait_time_seconds=30,
        )
        deadline = time.time() + 30
        while time.time() < deadline:
            if not self.element_is_disabled(join_button):
                break
            time.sleep(0.2)
            join_button = self.find_element_by_selector_tuple(self.navigation_config_selector("join_call_button")) or join_button
        else:
            raise UiCouldNotLocateElementException("Join call button stayed disabled", "join_call_button")

        logger.info("Clicking Join call")
        self.click_element(join_button, "join_call_button")

    def wait_until_in_call(self):
        logger.info("Waiting to be admitted into the Nextcloud Talk call...")
        self.locate_element(
            step="leave_call_button",
            condition=EC.presence_of_element_located(self.navigation_config_selector("leave_call_button")),
            wait_time_seconds=60,
        )
        self.confirmed_in_call = True
        self.leave_call_button_missing_since = None
        logger.info("Leave call button is present; bot is in the call")

    def maybe_emit_meeting_ended_if_leave_button_gone(self):
        if not getattr(self, "confirmed_in_call", False):
            return
        if self.left_meeting or self.cleaned_up or getattr(self, "meeting_ended_from_ui", False):
            return

        leave_button = self.find_element_by_selector_tuple(self.navigation_config_selector("leave_call_button"))
        if leave_button:
            self.leave_call_button_missing_since = None
            return

        now = time.time()
        if self.leave_call_button_missing_since is None:
            self.leave_call_button_missing_since = now
            return
        if now - self.leave_call_button_missing_since < LEAVE_CALL_BUTTON_GONE_SECONDS:
            return

        logger.info("Leave call button has been missing; treating the Talk call as ended by the moderator")
        self.meeting_ended_from_ui = True
        self.handle_meeting_ended(None)

    def attempt_to_join_meeting(self):
        logger.info(f"Opening Nextcloud Talk URL {self.meeting_url}")
        self.driver.get(self.meeting_url)

        self.driver.execute_cdp_cmd(
            "Browser.grantPermissions",
            {
                "origin": self.meeting_url,
                "permissions": ["geolocation", "audioCapture", "displayCapture", "videoCapture"],
            },
        )

        self.fill_out_guest_name()
        self.turn_off_media_inputs()
        self.click_join_call_button()
        self.wait_until_in_call()
        self.ready_to_show_bot_image()

    def click_leave_button(self):
        logger.info("Waiting for the Leave call button")
        leave_button = self.find_element_by_selector_tuple(self.navigation_config_selector("leave_call_button"))
        if not leave_button:
            try:
                leave_button = WebDriverWait(self.driver, LEAVE_CALL_BUTTON_WAIT_ON_LEAVE_SECONDS).until(EC.presence_of_element_located(self.navigation_config_selector("leave_call_button")))
            except Exception:
                logger.info("Leave call button is already gone; treating leave as complete")
                return
        try:
            self.click_element_forcefully(leave_button, "click_leave_button")
        except Exception as e:
            logger.info(f"Could not click Leave call (the call may already have ended): {e}")
