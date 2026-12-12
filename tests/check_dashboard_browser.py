"""Check per-robot startup in Chromium with all board requests intercepted."""

from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "lab" / "orchard_web"


def check(page):
    files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
             "/style.css": ("style.css", "text/css")}
    online = set()
    starts = []
    pauses = []

    def respond(route):
        request = route.request
        path = urlsplit(request.url).path
        if path in files:
            name, mime = files[path]
            route.fulfill(path=WEB / name, content_type=mime)
        elif path.endswith("/state"):
            robot = path.split("/")[2]
            if robot in online:
                route.fulfill(json={"status": "Parked", "mode": "agent", "events": [],
                                    "objective": "Patrol", "camera_ok": False})
            else:
                route.fulfill(status=503, json={"error": "Robot disconnected"})
        elif path.endswith("/connect"):
            assert request.method == "POST" and request.post_data_json == {}
            assert request.headers["x-orchard-command"] == "1"
            starts.append(route)
        elif path == "/api/picar/command":
            pauses.append(request.post_data_json)
            route.fulfill(json={"accepted": True})
        else:
            route.abort()

    page.route("**/*", respond)
    page.goto("http://dashboard.test/")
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

    online.add("picar")
    starts[0].fulfill(json={"accepted": True, "message": "PiCar services ready."})
    starts[1].fulfill(status=503, json={"error": "SSH unavailable"})
    expect(car.locator(".connection-status")).to_have_text("PiCar services ready.")
    expect(car.locator(".status")).to_have_text("Parked")
    expect(car_connect).to_be_enabled()
    expect(dog.locator(".connection-status")).to_contain_text("SSH unavailable")
    expect(dog_connect).to_be_enabled()
    with page.expect_request("**/api/picar/command"):
        car.get_by_role("button", name="Pause").click()
    assert pauses == [{"text": "pause"}]


if __name__ == "__main__":
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        check(browser.new_page(viewport={"width": 375, "height": 812}))
    print("Dashboard connection controls passed.")
