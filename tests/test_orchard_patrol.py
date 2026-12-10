import time
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock, patch

from lab import orchard_patrol as car
from lab import orchard_station as dog


class OrchardTests(unittest.TestCase):
    def test_station_keeps_the_seated_body_and_releases_after_hold(self):
        released = Mock()
        @contextmanager
        def open_body(hardware, clearance):
            try:
                yield object()
            finally:
                released()
        station = dog.InspectionStation(open_body)
        with patch.object(dog, "visit", side_effect=[dog.Inspection("seated", True), dog.Inspection("held")]) as run:
            self.assertTrue(station.inspect(None, 0, time.monotonic()+30).arrived)
            released.assert_not_called()
            self.assertFalse(station.inspect(None, 0, time.monotonic()+30).arrived)
            self.assertIs(run.call_args_list[0].args[0], run.call_args_list[1].args[0])
        station.close()
        released.assert_called_once()

    def test_sweep_can_only_invoke_a_driving_tool_offered_for_this_position(self):
        available = {"turn_left":"Pivot left", "hold":"Park"}
        deadline = time.monotonic()+10
        with patch.object(car, "chat", side_effect=[{"content":"turn_left()"}, {"content":"drive_ahead()"}]) as model:
            self.assertEqual(car.pick_tool(1, available, [{"type":"text","text":"Sweep"}], deadline), "turn_left")
            self.assertIn('"hold()"', model.call_args.kwargs["grammar"])
            with self.assertRaises(ValueError):
                car.pick_tool(1, available, [], deadline)

    def test_automatic_patrol_uses_its_standing_objective_without_speech(self):
        args = SimpleNamespace(qwen_port=1, budget=60, hardware=True, duty=50, max_segments=1)
        with (patch.object(car, "chat", side_effect=AssertionError("unexpected voice gate")),
              patch.object(car, "confirmed_range", return_value=65),
              patch.object(car, "control", return_value="stop=time budget updates=39 forward_ms=3800") as drive,
              patch.object(car, "camera_jpeg", return_value=(b"ahead", 0)), patch.object(car, "describe_scene") as describe,
              patch.object(car, "sweep", return_value=b"strip"), patch.object(car, "pick_tool", return_value="hold")):
            self.assertIn("segment limit", car.patrol(args, car.OBJECTIVES["picar"], Mock(), automatic=True))
            drive.assert_called_once_with(args, "explore", "ahead", car.LEG_SECONDS, 50)
            describe.assert_not_called()

    def test_tree_only_frame_cannot_alert(self):
        with patch.object(car, "picture_answer", return_value="NO"):
            self.assertEqual(car.inspect_view(1, lambda: b"trees", time.monotonic()+10), ("absent", None))

    def test_sighting_needs_fresh_confirmation(self):
        capture = Mock(side_effect=[b"first", b"second"])
        with patch.object(car, "picture_answer", side_effect=["YES", "ABSENT"]):
            self.assertEqual(car.inspect_view(1, capture, time.monotonic()+10), ("unknown", None))
        self.assertEqual(capture.call_count, 2)

    def test_patrol_uses_model_direction_then_alerts_once(self):
        args = SimpleNamespace(qwen_port=1, budget=60, hardware=True, duty=50, max_segments=3)
        alert = Mock(return_value="dog acknowledged")
        with (patch.object(car, "chat", return_value={"content": "PATROL"}),
              patch.object(car, "confirmed_range", return_value=78),
              patch.object(car, "control", return_value="stop=time budget updates=39 forward_ms=3700") as drive,
              patch.object(car.time, "sleep"),
              patch.object(car, "sweep", return_value=b"three photos"),
              patch.object(car, "inspect_view", return_value=("deer", "center")),
              patch.object(car, "pick_tool", side_effect=["drive_left", "check_deer_left", "call_pidog"])):
            self.assertEqual(car.patrol(args, "Patrol and call the dog when you spot deer", alert), "dog acknowledged")
        self.assertEqual([c.args[2] for c in drive.call_args_list if c.args[1] == "explore"], ["ahead", "left"])
        alert.assert_called_once_with()

    @staticmethod
    def standing_dog(start=135):
        body = Mock(tilt_limit=25, clearance=30, settle=0,
                    HEAD={"ahead": [0, 0, 0], "left": [40, 0, 0], "right": [-40, 0, 0]})
        body.dog.pitch = body.dog.roll = 0
        body._distance.return_value = start
        body._touch.return_value = False
        return body

    @staticmethod
    def travel_call(arguments, name="travel_forward"):
        return {"tool_calls": [{"type": "function", "function": {"name": name, "arguments": arguments}}]}

    def test_centered_deer_calls_measured_distance_once(self):
        for start, travel in ((135, 125), (127.4, 117.4), (150, 140), (11, 1), (10.1, 0.1)):
            with self.subTest(start=start):
                body = self.standing_dog(start)
                deadline = time.monotonic() + 30
                photo = Mock(return_value=b"wooden exhibit")
                with (patch.object(dog, "picture_answer", return_value="REINDEER") as vision,
                      patch.object(dog, "chat", return_value=self.travel_call(f'{{"distance_cm":{travel}}}')) as model,
                      patch("lab.finish_test.travel_forward", return_value=dog.Inspection("arrived", True)) as walk):
                    result = dog.visit(body, photo, 8087, deadline)
                self.assertTrue(result.arrived)
                photo.assert_called_once_with()
                self.assertEqual(body._distance.call_count, 3)
                body.dog.read_distance.assert_not_called()
                self.assertEqual(vision.call_count, 1)
                self.assertEqual(vision.call_args.args[2],
                                 "Which wooden ornament is in the foreground? Choose REINDEER, TREE, or OTHER.")
                self.assertEqual(vision.call_args.args[4], ("REINDEER", "TREE", "OTHER"))
                self.assertEqual(model.call_args.kwargs["tool_choice"], "required")
                fn = model.call_args.kwargs["tools"][0]["function"]
                self.assertEqual(fn["name"], "travel_forward")
                self.assertEqual(fn["parameters"]["properties"]["distance_cm"], {"type": "number", "enum": [travel]})
                self.assertEqual(fn["parameters"]["required"], ["distance_cm"])
                walk.assert_called_once_with(body, travel, start, deadline, log_tilt_only=False)
                self.assertEqual(body._head.call_args.args, ([0, 0, 0],))
                body.turn.assert_not_called()

    def test_side_view_requires_turn_and_fresh_centered_sighting(self):
        body = self.standing_dog()
        with (patch.object(dog, "picture_answer", side_effect=["TREE", "REINDEER", "REINDEER"]) as vision,
              patch.object(dog, "chat", return_value=self.travel_call('{"distance_cm":125}')),
              patch("lab.finish_test.travel_forward") as walk):
            dog.visit(body, lambda: b"photo", 1, time.monotonic()+30)
        self.assertEqual(vision.call_count, 3)
        body.turn.assert_called_once_with("left", 1)
        walk.assert_called_once()

    def test_missing_or_unaligned_deer_never_offers_travel(self):
        for views, turns in ((["OTHER", "TREE", "unknown"], 0), (["TREE", "TREE", "REINDEER", "TREE"], 1),
                             (["TREE", "REINDEER", "OTHER"], 1)):
            with self.subTest(views=views):
                body = self.standing_dog()
                with (patch.object(dog, "picture_answer", side_effect=views),
                      patch.object(dog, "chat") as model, patch("lab.finish_test.travel_forward") as walk):
                    self.assertFalse(dog.visit(body, lambda: b"photo", 1, time.monotonic()+30).arrived)
                model.assert_not_called()
                walk.assert_not_called()
                self.assertEqual(body.turn.call_count, turns)

    def test_tight_clearance_offers_side_routes_and_exits_if_turn_finds_no_opening(self):
        args = SimpleNamespace(qwen_port=1, budget=60, hardware=True, duty=50, max_segments=2)
        with (patch.object(car, "chat", return_value={"content":"PATROL"}),
              patch.object(car, "confirmed_range", return_value=38),
              patch.object(car, "control", return_value="stop=no clear opening updates=20 forward_ms=0") as actuator,
              patch.object(car, "sweep", return_value=b"sweep"),
              patch.object(car, "pick_tool", side_effect=["drive_left","hold"]) as choose):
            car.patrol(args, "Patrol and call PiDog when you see deer", Mock())
        first, last = choose.call_args_list
        self.assertNotIn("drive_ahead", first.args[1])
        self.assertIn("drive_right", first.args[1])
        self.assertFalse(any(tool.startswith("drive_") for tool in last.args[1]))
        actuator.assert_called_once_with(args, "explore", "left", car.LEG_SECONDS, 50)

    def test_invalid_echo_and_range_never_offer_travel(self):
        for readings in ([90, 51, 90], [float("nan"), 90, 90], [None]*3, [151]*3, [9]*3):
            with self.subTest(readings=readings):
                body = self.standing_dog()
                body._distance.side_effect = readings
                with (patch.object(dog, "picture_answer", return_value="REINDEER"),
                      patch.object(dog, "chat") as model, patch("lab.finish_test.travel_forward") as walk):
                    result = dog.visit(body, lambda: b"photo", 1, time.monotonic()+30)
                self.assertFalse(result.arrived)
                model.assert_not_called()
                walk.assert_not_called()

    def test_zero_travel_skips_the_model_travel_call(self):
        body = self.standing_dog(start=10)
        deadline = time.monotonic()+30
        with (patch.object(dog, "picture_answer", return_value="REINDEER"),
              patch.object(dog, "chat") as model,
              patch("lab.finish_test.travel_forward", return_value=dog.Inspection("arrived", True)) as finish):
            self.assertTrue(dog.visit(body, lambda: b"photo", 1, deadline).arrived)
        model.assert_not_called()
        finish.assert_called_once_with(body, 0, 10, deadline, log_tilt_only=False)

    def test_legacy_measured_distance_checks_parked_sonar_before_detection(self):
        body = self.standing_dog(start=125)
        @contextmanager
        def open_body(*_):
            yield body
        station = dog.InspectionStation(open_body)
        with patch.object(dog, "visit", return_value=dog.Inspection("inspected", True)) as visit:
            deadline = time.monotonic()+30
            result = station.inspect(None, 1, deadline, measured_cm=135)
            self.assertIn("does not match", result.message)
            visit.assert_not_called()
            body._distance.return_value = 133
            self.assertTrue(station.inspect(None, 1, deadline, measured_cm=135).arrived)
            visit.assert_called_once_with(body, None, 1, deadline, log_tilt_only=False)
        station.close()

    def test_tilt_override_is_scoped_to_one_inspection(self):
        body = self.standing_dog()
        body.dog.roll = 50.1
        @contextmanager
        def open_body(*_):
            yield body
        station = dog.InspectionStation(open_body)
        deadline = time.monotonic() + 30
        with (patch.object(dog, "picture_answer", return_value="REINDEER"),
              patch.object(dog, "request_travel", return_value=125),
              patch("lab.finish_test.travel_forward", return_value=dog.Inspection("arrived", True)) as walk,
              patch.object(dog, "emit") as log):
            self.assertTrue(station.inspect(lambda: b"photo", 1, deadline, log_tilt_only=True).arrived)
            walk.assert_called_once_with(body, 125, 135, deadline, log_tilt_only=True)
            self.assertFalse(station.inspect(lambda: b"photo", 1, deadline).arrived)
            walk.assert_called_once()
        imu = [c.args[1] for c in log.call_args_list if c.args[0] == "imu"]
        self.assertTrue(all("50.1" in event and "25" in event for event in imu))
        self.assertEqual(len(imu), 2)
        station.close()

    def test_demo_records_unavailable_tilt_and_still_holds_on_touch(self):
        body = self.standing_dog()
        body.dog.roll = None
        deadline = time.monotonic() + 30
        with (patch.object(dog, "picture_answer", return_value="REINDEER"),
              patch.object(dog, "request_travel", return_value=125),
              patch("lab.finish_test.travel_forward", return_value=dog.Inspection("arrived", True)) as walk,
              patch.object(dog, "emit") as log):
            self.assertTrue(dog.visit(body, lambda: b"photo", 1, deadline, log_tilt_only=True).arrived)
            self.assertTrue(any(c.args[0] == "imu" and "unavailable" in c.args[1] for c in log.call_args_list))
            body._touch.return_value = "front pad"
            result = dog.visit(body, lambda: b"photo", 1, deadline, log_tilt_only=True)
            self.assertFalse(result.arrived)
            self.assertIn("touch", result.message)
            walk.assert_called_once()

    def test_numeric_string_from_model_is_checked_and_normalized(self):
        with patch.object(dog, "chat", return_value=self.travel_call('{"distance_cm":"117.4"}')):
            value = dog.request_travel(1, 117.4, 127.4, time.monotonic()+30)
        self.assertEqual(value, 117.4)
        self.assertIsInstance(value, float)

    def test_onboard_tool_roundoff_uses_the_planned_distance(self):
        reply = self.travel_call('{"distance_cm":120.60000000000002}')
        with patch.object(dog, "chat", return_value=reply), patch.object(dog, "emit") as log:
            value = dog.request_travel(1, 120.6, 130.6, time.monotonic()+30)
        self.assertEqual(value, 120.6)
        log.assert_called_once_with("tool", "travel_forward(distance_cm=120.6)")
        for wrong in ("120.59999", "120.60001"):
            with self.subTest(distance=wrong), patch.object(dog, "chat", return_value=self.travel_call(
                    '{"distance_cm":' + wrong + '}')):
                with self.assertRaises(ValueError):
                    dog.request_travel(1, 120.6, 130.6, time.monotonic()+30)

    def test_invalid_tool_reply_never_reaches_legs(self):
        invalid = [self.travel_call(s) for s in ('{"distance_cm":135}', '{"distance_cm":true}',
                   '{"distance_cm":"125 cm"}', '{"distance_cm":"135"}', '{"distance_cm":NaN}', '{"distance_cm":Infinity}',
                   '{"distance_cm":125,"speed":100}', '{}', 'oops', 'null')]
        valid = self.travel_call('{"distance_cm":125}')
        invalid.extend([self.travel_call('{"distance_cm":125}', "turn_left"), None, {},
                        {"tool_calls": valid["tool_calls"] * 2}, {"tool_calls": [None]}])
        for reply in invalid:
            with self.subTest(reply=reply):
                with (patch.object(dog, "picture_answer", return_value="REINDEER"),
                      patch.object(dog, "chat", return_value=reply), patch("lab.finish_test.travel_forward") as walk):
                    with self.assertRaises(ValueError):
                        dog.visit(self.standing_dog(), lambda: b"photo", 1, time.monotonic()+30)
                walk.assert_not_called()

    def test_operator_pause_during_model_call_prevents_travel(self):
        board = Mock()
        def pause_and_reply(*args, **kwargs):
            board.check_running.side_effect = RuntimeError("Paused")
            return self.travel_call('{"distance_cm":125}')
        token = car.runtime.set(board)
        try:
            with (patch.object(dog, "picture_answer", return_value="REINDEER"),
                  patch.object(dog, "chat", side_effect=pause_and_reply), patch("lab.finish_test.travel_forward") as walk):
                with self.assertRaisesRegex(RuntimeError, "Paused"):
                    dog.visit(self.standing_dog(), lambda: b"photo", 1, time.monotonic()+30)
            walk.assert_not_called()
        finally:
            car.runtime.reset(token)
