"""Verify PiCar lesson navigation, source links and interactive exercises."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

SITE = Path(__file__).resolve().parent.parent / "build/codelab"
REPOSITORY = "https://github.com/JeffinWithYa/qnx-picar-port"
SOURCE = REPOSITORY + "/blob/main/"
WALKTHROUGHS = (
    ("Battery ADC", "native/transport.c", "DCMD_I2C_SEND"),
    ("Grayscale and cliff", "native/control.cpp", "Car::grayscale()"),
    ("Ultrasonic ranging", "native/qnx_io.cpp", "MsgSend("),
    ("Rear motors", "native/control.cpp", "previous_[0]"),
    ("Feedback and timing", "native/lab.cpp", "MsgReceivePulse("),
    ("Speaker and microphone", "native/usb_mic.c", "usbd_io("),
    ("Camera and QNX pulses", "native/snapshot.c", "camera_enable_viewfinder_event("),
    ("Write a QNX camera driver", "native/ov5647_camera.cpp", "DCMD_I2C_SENDRECV"),
    ("Voice and vision on PiCar", "lab/vision_agent.py", '"tool_call_id": call_id'),
    ("Multi-robot collaboration over ROS 2", "ros2/qnx_robot_mission/src/mission_peer.cpp", "durability_volatile()"),
    ("OTA updates with Mender", "qnx_picar/motors.py", "read_speed_percent()"),
    ("Obstacle stop after an agent crash", "native/lab.cpp", "SIGEV_PULSE_INIT"),
)


def desktop(browser, url):
    context = browser.new_context(viewport={"width": 1440, "height": 960},
                                  permissions=["clipboard-read", "clipboard-write"])
    try:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        expect(page.locator("[data-lesson]")).to_have_count(17)
        expect(page.locator("h1")).to_have_text("Build and control PiCar-X with C++ on QNX")
        expect(page.get_by_role("link", name="GitHub repository", exact=True)).to_have_attribute(
            "href", REPOSITORY)
        page.get_by_role("link", name="Start codelab").click()
        expect(page.get_by_role("heading", name="Flash QNX on the Raspberry Pi")).to_be_visible()
        expect(page.locator("#progress-label")).to_have_text("1 of 17 complete")
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Connect and deploy a first C++ executable")).to_be_visible()
        copy = page.get_by_role("button", name="Copy ssh config block")
        copy.click()
        expect(copy).to_have_text("Copied")
        assert page.evaluate("navigator.clipboard.readText()").startswith("Host picar-qnx")
        setup = page.locator("[data-lesson]:visible .platform-code").filter(has_text="qnxsdp-env.bat")
        windows = setup.get_by_role("tab", name="Windows")
        linux = setup.get_by_role("tab", name="Linux")
        expect(windows).to_have_attribute("aria-selected", "true")
        expect(setup.get_by_role("tabpanel", name="Windows")).to_contain_text("qnxsdp-env.bat")
        expect(setup.locator('[data-platform-panel="Linux"]')).to_be_hidden()
        windows.press("ArrowRight")
        expect(linux).to_be_focused()
        expect(linux).to_have_attribute("aria-selected", "true")
        panel = setup.get_by_role("tabpanel", name="Linux")
        expect(panel).to_contain_text("source ~/qnx800/qnxsdp-env.sh")
        copy = setup.get_by_role("button", name="Copy Linux commands")
        copy.click()
        expect(copy).to_have_text("Copied")
        clipboard = page.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n")
        assert clipboard == panel.locator("code").text_content()
        expect(page.get_by_role("tab", name="Linux", selected=True)).to_have_count(2)
        page.reload()
        expect(page.locator("#progress-label")).to_have_text("2 of 17 complete")
        expect(windows).to_have_attribute("aria-selected", "true")
        for lesson, script in (
            ("Build and deploy", "scripts/bundle.py"),
            ("Camera and QNX pulses", "scripts/configure_ov5647.py"),
            ("Voice and vision on PiCar", "lab/vision_agent.py"),
            ("Multi-robot collaboration over ROS 2", "lab/pidog_survey.py"),
            ("OTA updates with Mender", "scripts/build_speed_artifact.py"),
        ):
            page.get_by_role("link", name=lesson, exact=True).click()
            sources = page.locator("[data-lesson]:visible .command-sources")
            expect(sources.locator(f'a[href="{SOURCE + script}"]')).to_be_visible()
        page.get_by_role("link", name="Steering and camera servos").click()
        slider = page.get_by_role("slider", name="Target angle")
        expect(page.locator("#packet-value")).to_have_text("22 01 33")
        slider.press("End")
        expect(page.locator("#angle-value")).to_have_text("30°")
        expect(page.locator("#packet-value")).to_have_text("22 01 77")
        slider.press("Home")
        expect(page.locator("#packet-value")).to_have_text("22 00 ee")
        for lesson, source, signature in WALKTHROUGHS:
            page.get_by_role("link", name=lesson, exact=True).click()
            excerpt = page.locator(f'[data-lesson]:visible code[data-source="{source}"]').filter(
                has_text=signature)
            expect(excerpt).to_be_visible()
            expect(excerpt.locator("xpath=../../div").get_by_role("link", name=source)).to_have_attribute(
                "href", SOURCE + source)
        page.get_by_role("link", name="Write a QNX camera driver", exact=True).click()
        page.reload()
        exercise = page.locator("#driver-lab")
        for case in exercise.locator("details").all():
            if case.get_attribute("open") is None:
                case.locator("summary").click()
            case.locator('input[data-feedback^="Try again."]').first.check()
            expect(case.get_by_role("status")).to_contain_text("Try again.")
            case.locator('input[data-feedback^="Correct."]').check()
            expect(case.get_by_role("status")).to_contain_text("Correct.")
        with page.expect_download() as download:
            page.get_by_role("link", name="probe exercise files", exact=True).click()
        with ZipFile(download.value.path()) as archive:
            assert archive.testzip() is None
            assert {"codelab/driver-probe/probe.cpp", "codelab/driver-probe/qnx_probe.cpp",
                    "codelab/driver-probe/check_probe.cpp", "native/ov5647_sensor.h",
                    "native/ov5647_sensor.c"} <= set(archive.namelist())
        assert not errors, errors
    finally:
        context.close()


def mobile(browser, url):
    page = browser.new_page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
    try:
        page.goto(url)
        toggle = page.get_by_role("button", name="Lessons")
        expect(toggle).to_be_visible()
        toggle.click()
        page.get_by_role("link", name="Camera and QNX pulses").click()
        expect(page.get_by_role("heading", name="Follow camera data through QNX pulses")).to_be_visible()
        expect(toggle).to_have_attribute("aria-expanded", "false")
        build = page.locator("[data-lesson]:visible .platform-code").first
        linux = build.get_by_role("tab", name="Linux")
        linux.evaluate("tab => tab.scrollIntoView({block: 'center'})")
        linux.tap()
        expect(build.get_by_role("tabpanel", name="Linux")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Write a QNX camera driver")).to_be_visible()
        page.locator("#driver-lab details").first.get_by_role("radio", name="EIO first, ENODEV second").check()
        expect(page.locator("#driver-lab details").first.get_by_role("status")).to_contain_text("Correct.")
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Give the PiCar a local LLM mission")).to_be_visible()
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Coordinate PiCar and PiDog over ROS 2")).to_be_visible()
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Update PiCar motor duty over the air with Mender")).to_be_visible()
        lesson = page.locator("[data-lesson]:visible")
        expect(lesson.locator(".learning-outcomes li")).to_have_count(4)
        diagram = lesson.get_by_role("img", name="Release signing on the workstation", exact=False)
        expect(diagram).to_be_visible()
        assert diagram.evaluate("image => image.complete && image.naturalWidth > 0")
        expect(lesson.get_by_role("cell", name="Wrong manifest signature or wrong key")).to_be_visible()
        build = lesson.locator(".platform-code").first
        expect(build.get_by_role("tabpanel", name="Linux")).to_contain_text("python3 scripts/build_speed_artifact.py")
        windows = build.get_by_role("tab", name="Windows")
        windows.evaluate("tab => tab.scrollIntoView({block: 'center'})")
        windows.tap()
        expect(build.get_by_role("tabpanel", name="Windows")).to_contain_text("wsl python3")
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Stop PiCar after the agent crashes")).to_be_visible()
        page.get_by_role("button", name="Finish codelab").click()
        expect(page.locator("#finish-notice")).to_have_text("Final lesson completed. 11 lessons remain.")
    finally:
        page.close()


def main():
    handler = partial(SimpleHTTPRequestHandler, directory=SITE)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as playwright:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/"
            with playwright.chromium.launch() as browser:
                desktop(browser, url)
                mobile(browser, url)
        finally:
            server.shutdown()
            thread.join()
    print("PiCar-X desktop and mobile codelab checks passed.")


if __name__ == "__main__":
    main()
