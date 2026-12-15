"""Verify PiCar lesson navigation, source links and interactive exercises."""

import json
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
    ("Run a local LLM on PiCar", "lab/agent_mission.py", "allowed = MODEL_CHOICES"),
    ("Voice and vision with an LLM", "lab/vision_agent.py", '"tool_call_id": call_id'),
    ("Multi-robot collaboration over ROS 2", "ros2/qnx_robot_mission/src/patrol_sim.cpp", "travel_cm = range_cm - gap_cm"),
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
        expect(page.locator("[data-lesson]")).to_have_count(19)
        ids = page.locator("[id]").evaluate_all("nodes => nodes.map(node => node.id)")
        assert len(set(ids)) == len(ids), "Duplicate page anchors"
        overview = page.locator("#overview")
        companion = overview.get_by_role("link", name="PiDog codelab", exact=True)
        expect(companion).to_be_visible()
        expect(companion).to_have_attribute("href", "https://jeffinwithya.github.io/qnx-pidog-port/")
        expect(overview.get_by_role("link", name="ROS 2 orchard patrol")).to_have_attribute(
            "href", "#14-coordinate-picar-and-pidog-over-ros-2")
        expect(overview.locator(".lesson-step, .step-index")).to_have_count(0)
        expect(overview).not_to_contain_text("Step 1")
        expect(overview.get_by_role("heading", name="Prerequisites")).to_be_visible()
        expect(overview.locator("#overview-step-3 + ul")).to_contain_text("Raspberry Pi Imager")
        for lesson in page.locator("[data-lesson]:not(#overview)").all():
            steps = lesson.locator(".lesson-step").evaluate_all(
                "steps => steps.map(step => [step.id, step.querySelector('.step-number').textContent])")
            links = lesson.locator(".step-index a").evaluate_all(
                "links => links.map(link => link.getAttribute('href'))")
            assert len(steps) >= 2, lesson.get_attribute("id")
            assert links == ["#" + anchor for anchor, _ in steps], lesson.get_attribute("id")
            for number, (anchor, label) in enumerate(steps, 1):
                assert label == f"Step {number}", anchor
        expect(page.locator("h1")).to_have_text("Build and control PiCar-X with C++ on QNX")
        expect(page.get_by_role("link", name="GitHub repository", exact=True)).to_have_attribute(
            "href", REPOSITORY)
        page.get_by_role("link", name="Start codelab").click()
        expect(page.get_by_role("heading", name="Flash QNX, preload Wi-Fi and set up SSH")).to_be_visible()
        expect(page.locator("#progress-label")).to_have_text("1 of 19 complete")
        # Check the hosted player without contacting YouTube in CI.
        videos = json.loads(Path(__file__).with_name("videos.json").read_text(encoding="utf-8"))
        for key, clip in videos.items():
            card = page.locator(f'.walkthrough[aria-describedby="video-{key}-note"]')
            expect(card).to_have_attribute("data-youtube", clip["youtube"])
        page.route("https://www.youtube-nocookie.com/**", lambda route: route.fulfill(body=""))
        players = page.locator(".film-screen video, .film-screen iframe")
        expect(players).to_have_count(0)
        for card in page.locator("[data-lesson]:visible .walkthrough").all():
            movie = card.get_attribute("data-movie")
            youtube = card.get_attribute("data-youtube")
            card.click()
            expect(page.locator(".film-viewer")).to_be_visible()
            expect(page.get_by_role("link", name="Watch on YouTube")).to_have_attribute(
                "href", f"https://youtu.be/{youtube}")
            if movie:
                assert (SITE / movie).is_file()
                expect(page.locator(".film-screen video")).to_have_attribute("src", movie)
            else:
                expect(page.locator(".film-screen iframe")).to_have_attribute(
                    "src", f"https://www.youtube-nocookie.com/embed/{youtube}?autoplay=1&playsinline=1")
            page.keyboard.press("Escape")
            expect(players).to_have_count(0)
            expect(card).to_be_focused()
        expect(page.locator(".imager-guide img")).to_have_count(6)
        shots = page.locator("[data-lesson]:visible .setup-shot img")
        expect(shots).to_have_count(9)
        assert shots.evaluate_all("images => images.every(img => img.alt && img.naturalWidth > 0)")
        page.locator(".imager-guide button").first.click()
        viewer = page.get_by_role("dialog", name="Enlarged screenshot")
        expect(viewer.locator("img")).to_have_attribute("alt", shots.first.get_attribute("alt"))
        page.keyboard.press("Escape")
        expect(viewer).not_to_be_visible()
        page.get_by_role("link", name="Preload Wi-Fi on the microSD card", exact=True).click()
        expect(page.locator("#preload-wi-fi-on-the-microsd-card")).to_be_in_viewport()
        page.get_by_role("button", name="Copy wpa_supplicant.conf block").click()
        wifi = page.evaluate("navigator.clipboard.readText()")
        assert 'ssid="YOUR_NETWORK_SSID"' in wifi and 'psk="YOUR_PASSWORD"' in wifi
        assert "key_mgmt=WPA-PSK" in wifi
        setup_lesson = page.locator("[data-lesson]:visible")
        commands = [c.strip() for c in setup_lesson.locator("pre code").all_text_contents()]
        login = next(i for i, cmd in enumerate(commands) if cmd.startswith("ssh "))
        assert commands[login] == "ssh -o MACs=hmac-sha2-256 qnxuser@qnxpi.local"
        assert login < commands.index("passwd") < commands.index("ifconfig bcm0") < commands.index("exit")
        config = next(i for i, cmd in enumerate(commands) if cmd.startswith("Host picar-qnx"))
        first_use = next(i for i, cmd in enumerate(commands) if cmd.startswith("ssh picar-qnx "))
        assert commands.index("exit") < config < first_use
        setup_lesson.get_by_role("link", name="Sign in as qnxuser", exact=True).click()
        expect(page.locator("#first-ssh-login")).to_be_in_viewport()
        expect(setup_lesson.get_by_role("tabpanel", name="Windows").filter(has_text="Read-Host")).to_contain_text(
            "qnxuser@$boardIP")
        copy = setup_lesson.get_by_role("button", name="Copy ssh config block")
        copy.click()
        expect(copy).to_have_text("Copied")
        assert page.evaluate("navigator.clipboard.readText()").startswith("Host picar-qnx")
        expect(setup_lesson).to_contain_text("ssh -o BatchMode=yes picar-qnx")
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Build and deploy your first C++ executable")).to_be_visible()
        expect(page.locator("[data-lesson]:visible .language-sshconfig")).to_have_count(0)
        expect(page.locator("[data-lesson]:visible .lesson-step")).to_have_count(3)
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
        expect(page.get_by_role("tab", name="Linux", selected=True)).to_have_count(1)
        page.reload()
        expect(page.locator("#progress-label")).to_have_text("2 of 19 complete")
        expect(windows).to_have_attribute("aria-selected", "true")
        for lesson, script in (
            ("Deploy and simulate", "scripts/bundle.py"),
            ("Camera and QNX pulses", "scripts/configure_ov5647.py"),
            ("Run a local LLM on PiCar", "lab/agent_mission.py"),
            ("Voice and vision with an LLM", "lab/vision_agent.py"),
            ("Multi-robot collaboration over ROS 2", "ros2/qnx_robot_mission/src/patrol_sim.cpp"),
            ("Deploy PiDog + PiCar Patrol", "lab/orchard_dashboard.py"),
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


def local_links(browser):
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    try:
        page.goto((SITE / "index.html").as_uri() + "#14-coordinate-picar-and-pidog-over-ros-2")
        lesson = page.locator("[data-lesson]:visible")
        expect(lesson).to_have_id("14-coordinate-picar-and-pidog-over-ros-2")
        expect(page.locator('#outline [aria-current="step"]')).to_be_in_viewport(ratio=1)
        expect(page.get_by_role("link", name="Run a local LLM on PiCar")).to_be_in_viewport(ratio=1)
        expect(lesson.locator("#patrol-demo")).to_be_visible()
        expect(lesson).to_contain_text("ros2 run qnx_robot_mission patrol_sim pidog")
        expect(lesson).to_contain_text("ros2 run qnx_robot_mission patrol_sim picar")
        lesson.get_by_role("link", name="PiDog + PiCar Patrol dashboard").click()
        expect(lesson).to_have_id("141-deploy-pidog--picar-patrol")
        patrol_shots = lesson.locator(".setup-shot img")
        expect(patrol_shots).to_have_count(2)
        assert patrol_shots.evaluate_all("images => images.every(img => img.alt && img.naturalWidth > 0)")
        expect(lesson).to_contain_text("lab.orchard_node picar --start-paused")
        expect(lesson.get_by_role("link", name="http://127.0.0.1:8767/")).to_have_attribute(
            "href", "http://127.0.0.1:8767/")
        expect(lesson.get_by_role("tabpanel", name="Windows")).to_contain_text("python -m lab.orchard_dashboard")
        page.goto((SITE / "index.html").as_uri() + "#141-deploy-the-orchard-dashboard")
        page.reload()
        expect(lesson).to_have_id("141-deploy-pidog--picar-patrol")
    finally:
        page.close()


def mobile(browser, url):
    page = browser.new_page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
    try:
        page.goto(url + "#preload-wi-fi-on-the-microsd-card")
        page.locator(".wifi-note summary").tap()
        page.locator(".wifi-note button").tap()
        viewer = page.get_by_role("dialog", name="Enlarged screenshot")
        viewer.get_by_role("button", name="Actual size").tap()
        assert viewer.locator("img").evaluate("img => img.clientWidth === img.naturalWidth")
        viewer.get_by_role("button", name="Fit to screen").tap()
        viewer.get_by_role("button", name="Close").tap()
        expect(viewer).not_to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        toggle = page.get_by_role("button", name="Lessons")
        expect(toggle).to_be_visible()
        toggle.click()
        page.get_by_role("link", name="Camera and QNX pulses").click()
        expect(page.get_by_role("heading", name="Follow camera data through QNX pulses")).to_be_visible()
        expect(toggle).to_have_attribute("aria-expanded", "false")
        menu = page.locator("[data-lesson]:visible .step-index")
        menu.locator("summary").tap()
        menu.locator("a").nth(1).tap()
        step = page.locator("[data-lesson]:visible .lesson-step").nth(1)
        expect(step).to_be_in_viewport()
        page.reload()
        expect(step).to_be_in_viewport()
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
        expect(page.get_by_role("heading", name="Integrate a local LLM on PiCar")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Give the PiCar a local LLM mission")).to_be_visible()
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Coordinate PiCar and PiDog over ROS 2")).to_be_visible()
        replay = page.locator("#patrol-demo")
        expect(replay).to_be_visible()
        replay.locator("#patrol-play").click()
        expect(replay).to_have_attribute("data-stage", "patrol")
        film = page.locator('[data-lesson]:visible .walkthrough[data-movie="videos/orchard.mp4"]')
        if film.count():
            assert (SITE / "videos/orchard.mp4").is_file()
            expect(film.locator(".film-label")).to_have_text("Hardware demo")
            film.click()
            expect(replay).to_have_attribute("data-running", "false")
            expect(page.locator(".film-screen video")).to_have_attribute("src", "videos/orchard.mp4")
            page.get_by_role("button", name="Close video", exact=True).click()
            expect(page.locator(".film-screen video")).to_have_count(0)
            replay.locator("#patrol-play").click()
            expect(replay).to_have_attribute("data-running", "true")
        replay.locator("#patrol-play").click()
        expect(replay).to_have_attribute("data-running", "false")
        replay.locator("#patrol-scenario").select_option("no-echo")
        expect(replay).to_have_attribute("data-stage", "ready")
        hardware = page.locator("[data-lesson]:visible")
        expect(hardware.locator(".lesson-step")).to_have_count(8)
        expect(hardware.locator(".patrol-live")).to_contain_text("Pause both robots")
        expect(hardware).to_contain_text("Start full demo")
        expect(hardware).to_contain_text("Send ROS handoff")
        routes = hardware.locator(".patrol-setup")
        expect(routes).to_have_count(2)
        for index, domain in enumerate(("29", "24")):
            setup = routes.nth(index)
            setup.locator("summary").click()
            nodes = setup.locator("pre").filter(has_text="lab.orchard_node")
            expect(nodes.first).to_be_visible()
            expect(nodes.first).to_contain_text("--start-paused --inspect-on-handoff-once")
            expect(nodes.first).to_contain_text("ROS_DOMAIN_ID=" + domain)
            expect(nodes.first).not_to_contain_text("--log-tilt-only")
            if index == 1:
                expect(nodes.last).to_contain_text("--start-paused --trajectory-patrol")
            assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
            setup.locator("summary").click()
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        page.get_by_role("button", name="Next lesson").click()
        expect(page.get_by_role("heading", name="Deploy PiDog + PiCar Patrol")).to_be_visible()
        expect(page.get_by_role("tabpanel", name="Linux")).to_contain_text(
            "python3 -m lab.orchard_dashboard --picar picar-qnx --pidog pidog-qnx --port 8767")
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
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
                local_links(browser)
                desktop(browser, url)
                mobile(browser, url)
        finally:
            server.shutdown()
            thread.join()
    print("PiCar-X desktop and mobile codelab checks passed.")


if __name__ == "__main__":
    main()
