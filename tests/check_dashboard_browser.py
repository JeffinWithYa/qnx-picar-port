"""Check startup and rehearsal controls in Chromium with all requests intercepted."""

from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "lab" / "orchard_web"


def check(page):
    files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
             "/style.css": ("style.css", "text/css")}
    online = {}
    starts = []
    posts = []

    def respond(route):
        request = route.request
        path = urlsplit(request.url).path
        if request.method == "POST":
            assert request.headers["x-orchard-command"] == "1"
            if path.endswith("/connect"):
                assert request.post_data_json == {}
                starts.append(route)
            else:
                posts.append((path, request.post_data_json))
                route.fulfill(json={"accepted": True})
        elif path in files:
            name, mime = files[path]
            route.fulfill(path=WEB / name, content_type=mime)
        elif path.endswith("/state"):
            robot = path.split("/")[2]
            if robot in online:
                route.fulfill(json={"mode": "agent", "events": [], "objective": "Patrol",
                                    "camera_ok": False, **online[robot]})
            else:
                route.fulfill(status=503, json={"error": "Robot disconnected"})
        elif path == "/howl.mp3":
            route.fulfill(status=404)  # The laptop audio cue is optional.
        else:
            route.abort()

    page.route("**/*", respond)
    page.goto("http://dashboard.test/")
    expect(page.get_by_role("heading", name="PiDog + PiCar Patrol", exact=True)).to_be_visible()
    car = page.get_by_role("region", name="PiCar", exact=True)
    dog = page.get_by_role("region", name="PiDog", exact=True)
    car_connect = car.get_by_role("button", name="Connect to PiCar")
    dog_connect = dog.get_by_role("button", name="Connect to PiDog")
    expect(car.locator(".status")).to_have_text("Disconnected")
    expect(dog.locator(".status")).to_have_text("Disconnected")
    expect(car.get_by_role("button", name="Pause")).to_be_disabled()

    with page.expect_request("**/api/picar/connect"):
        car_connect.click()
    expect(car_connect).to_be_disabled()
    expect(car.get_by_text("Starting services on PiCar…")).to_be_visible()
    car_connect.dispatch_event("click")  # Ignore repeated activation while the request is pending.
    with page.expect_request("**/api/pidog/connect"):
        dog_connect.click()
    expect(dog_connect).to_be_disabled()
    assert [urlsplit(route.request.url).path for route in starts] == [
        "/api/picar/connect", "/api/pidog/connect"]

    stages = ["full", "patrol", "detect", "handoff"]
    online["picar"] = {"status": "Paused", "demo_ready": True, "demo_stages": stages}
    starts[0].fulfill(json={"accepted": True, "message": "PiCar services ready."})
    starts[1].fulfill(status=503, json={"error": "SSH unavailable"})
    expect(car.locator(".connection-status")).to_have_text("PiCar services ready.")
    expect(car.locator(".status")).to_have_text("Paused")
    expect(car_connect).to_be_enabled()
    expect(dog.locator(".connection-status")).to_contain_text("SSH unavailable")
    expect(dog_connect).to_be_enabled()
    with page.expect_request("**/api/picar/command"):
        car.get_by_role("button", name="Pause").click()
    assert posts == [("/api/picar/command", {"text": "pause"})]
    posts.clear()

    def expect_locked():
        for label in ("Start full demo", "Send ROS handoff"):
            expect(page.get_by_role("button", name=label)).to_be_disabled()

    def request_stage(label, stage):
        button = page.get_by_role("button", name=label)
        expect(button).to_be_enabled()
        button.click()
        expect(page.locator("#demo-status")).to_contain_text(label + " requested.")
        assert posts == [("/api/picar/demo", {"stage": stage})]
        posts.clear()

    # PiCar can check a frame alone. Both joint stages need PiDog ready to arm.
    expect_locked()
    request_stage("Detect deer", "detect")
    online["pidog"] = {"status": "Standby", "demo_stages": ["inspect", "howl"],
                       "demo_ready": True, "demo_arm_ready": False}
    expect(dog.locator(".status")).to_have_text("Standby")
    expect_locked()

    online["pidog"].update(status="On station", demo_arm_ready=True)
    online["picar"].update(status="Patrolling", demo_ready=False)
    expect(dog.locator(".status")).to_have_text("On station")
    expect(car.locator(".status")).to_have_text("Patrolling")
    expect_locked()
    online["picar"].update(status="Paused", demo_ready=True, demo_stages=["detect"])
    expect(car.locator(".status")).to_have_text("Paused")
    expect_locked()

    online["picar"]["demo_stages"] = stages
    request_stage("Send ROS handoff", "handoff")
    request_stage("Start full demo", "full")
    page.get_by_role("button", name="Pause both robots").click()
    expect(page.locator("#notice")).to_have_text("Pause requested on both robots.")
    assert sorted(posts) == [("/api/picar/command", {"text": "pause"}),
                             ("/api/pidog/command", {"text": "pause"})]
    for card, name in ((car, "PiCar"), (dog, "PiDog")):
        expect(card.locator("output")).to_have_text(f"{name} received “pause”")


if __name__ == "__main__":
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        check(browser.new_page(viewport={"width": 375, "height": 812}))
    print("Dashboard connection and rehearsal controls passed.")
