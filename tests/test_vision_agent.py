import itertools
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from lab import vision_agent as agent


def plan(subject="", *, within_cm=0, watch=False, **rules):
    return {"subject": subject, "within_cm": within_cm, "watch": watch,
            "actions": [{"tool": tool, "when": when} for tool, when in rules.items()]}


class VisionAgentTests(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(hardware=False, qwen_port=8085, budget=150, duty=40, max_segments=3)
        self.capture = Mock(return_value=(b"jpeg", None))
        self.clock = 0.
        self.menus = []
        self.messages = []

    def elapse(self, seconds):
        self.clock += seconds

    def run_tools(self, intent, labels, names, *, station=None, controller=None, times=None, ranges=()):
        observations, requests = iter(labels), iter(names)
        durations = iter(times or itertools.repeat(1))
        def observe(port, jpeg, subject, centered, timeout):
            self.assertEqual(subject, intent["subject"])
            self.elapse(1)
            return next(observations)
        def choose(port, messages, allowed, timeout):
            name = next(requests)
            self.menus.append(set(allowed))
            self.messages.append(messages.copy())
            self.assertIn(name, allowed)
            self.elapse(next(durations))
            return {"role": "assistant", "tool_calls": []}, name, f"id-{len(self.menus)}"
        with (patch.object(agent, "infer_plan", return_value=intent) as interpretation,
              patch.object(agent, "observe", side_effect=observe),
              patch.object(agent, "choose", side_effect=choose),
              patch.object(agent.time, "monotonic", side_effect=lambda: self.clock),
              patch.object(agent.time, "sleep", side_effect=self.elapse),
              patch.object(agent, "confirmed_range", side_effect=ranges),
              patch.object(agent, "control", controller or Mock())):
            words = "Could you do as we discussed?"
            outcome = agent.run_mission(self.args, words, self.capture, station)
            self.assertEqual(interpretation.call_args.args[1], words)
            return outcome

    def test_multiple_subjects_across_missions_and_linked_tool_replies(self):
        station = Mock(return_value="station acknowledged")
        for subject in ("deer", "blue mug"):
            self.assertEqual(self.run_tools(plan(subject, report_observation="visible", call_pidog="visible"),
                             ["PRESENT"], ["report_observation", "call_pidog", "finish"], station=station), "finished")
            self.assertIn("finish", self.menus[-1])
            self.assertIn("Reported " + subject, self.messages[-1][-1]["content"])
            self.assertEqual(self.messages[-1][-1]["tool_call_id"], f"id-{len(self.menus)-1}")
        self.assertEqual(station.call_count, 2)

    def test_condition_can_call_peer_without_a_report(self):
        station = Mock(return_value="ack")
        self.run_tools(plan("mug", call_pidog="absent"), ["ABSENT"], ["call_pidog", "finish"], station=station)
        station.assert_called_once()
        self.assertNotIn("report_observation", self.menus[0])
        self.assertEqual(len(self.menus), 1)

    def test_periodic_and_immediate_images_and_unknown_never_means_absent(self):
        self.run_tools(plan("kite", watch=True, report_observation="absent"),
                       ["PRESENT", "UNKNOWN", "ABSENT"], ["wait", "snapshot", "report_observation", "finish"])
        self.assertEqual(self.capture.call_count, 3)
        self.assertNotIn("report_observation", self.menus[0] | self.menus[1])
        self.assertGreaterEqual(self.clock, 30)

    def test_standalone_station_request_needs_no_prop(self):
        station = Mock(return_value="ack")
        self.run_tools(plan(call_pidog="always"), [], ["call_pidog", "finish"], station=station)
        station.assert_called_once()

    def test_changed_scene_cancels_late_station_call(self):
        station = Mock()
        outcome = self.run_tools(plan("deer", call_pidog="visible"), ["PRESENT", "ABSENT"],
                                 ["call_pidog", "finish"], station=station, times=[30, 1])
        station.assert_not_called()
        self.assertIn("Unfulfilled", outcome)
        self.assertEqual(len(self.menus), 1)

    def test_numeric_condition_needs_fresh_centered_view_and_echo(self):
        self.args.hardware = True
        station = Mock(return_value="ack")
        intent = plan("dragon", within_cm=20, watch=True, call_pidog="near")
        self.run_tools(intent, ["OFFCENTER", "PRESENT", "PRESENT", "PRESENT"],
                       ["snapshot", "snapshot", "snapshot", "call_pidog", "finish"],
                       ranges=[ValueError("no echo"), 21, 20], station=station)
        self.assertTrue(all("call_pidog" not in menu for menu in self.menus[:3]))
        station.assert_called_once()

    def test_peer_failure_is_sent_only_once(self):
        station = Mock(side_effect=TimeoutError("station timeout"))
        with self.assertRaises(TimeoutError):
            self.run_tools(plan(call_pidog="always"), [], ["call_pidog"], station=station)
        station.assert_called_once()

    def test_early_finish_does_not_claim_success(self):
        station = Mock()
        outcome = self.run_tools(plan(call_pidog="always"), [], ["finish", "finish"], station=station)
        self.assertIn("incomplete", outcome)
        station.assert_not_called()

    def test_sweep_exhaustion_ends_patrol(self):
        self.args.hardware = True
        ctrl = Mock(return_value="stop=tape search exhausted updates=21 search_ticks=21 last_side=0")
        self.run_tools(plan(patrol_forest="always"), [], ["patrol_forest"], controller=ctrl)
        ctrl.assert_called_once_with(self.args, "track", 2., 40, 0)

    def test_checkpoints_carry_last_edge_into_next_native_call(self):
        self.args.hardware = True
        ctrl = Mock(side_effect=["stop=time budget updates=16 last_side=1",
                                 "stop=time budget updates=19 last_side=-1",
                                 "stop=time budget updates=19 last_side=-1"])
        self.run_tools(plan(patrol_forest="always"), [], ["patrol_forest"], controller=ctrl)
        self.assertEqual([call.args[-1] for call in ctrl.call_args_list], [0, 1, -1])

    def test_preview_and_observation_only_missions_never_drive(self):
        ctrl = Mock()
        self.run_tools(plan(navigate="always"), [], ["navigate"], controller=ctrl)
        self.args.hardware = True
        self.run_tools(plan("blue mug", report_observation="visible"), ["PRESENT"], ["report_observation", "finish"],
                       controller=ctrl)
        self.assertFalse(self.menus[-1] & agent.MOTION)
        ctrl.assert_not_called()

    def test_invalid_plan_and_unsupported_tasks_hold(self):
        for fields in ({"if_visible": "deer", "then": ["shell"]}, {"shell": "always"},
                       {"within_cm": 20, "then": ["step"]}, {"if_visible": "deer", "if_absent": "kite"},
                       {"now": ["patrol", "step"]}, {"if_visible": "kite", "then": ["survey"], "now": ["survey"]},
                       {"now": ["report"]}, {"watch": True}, {"within_cm": True}):
            with (self.subTest(fields=fields), patch.object(agent, "chat", return_value={"content": json.dumps(fields)}),
                  self.assertRaises(ValueError)):
                agent.infer_plan(1, "a command", 10)
        self.assertIn("parked", self.run_tools(plan(), [], []))
        self.capture.assert_not_called()

    def test_interpreter_accepts_independent_rules_from_complete_transcript(self):
        words = "Make the rounds and bring in the other unit only when the kite is gone."
        fields = {"now": ["patrol"], "if_absent": "kite", "then": ["survey"]}
        replies = [{"content": value} for value in (json.dumps(fields), "MISSING", "MOVE")]
        with patch.object(agent, "chat", side_effect=replies) as chat:
            self.assertEqual(agent.infer_plan(1, words, 10), plan("kite", patrol_forest="always", call_pidog="absent"))
            self.assertEqual(chat.call_args_list[0].args[1][-1], {"role": "user", "content": words})
            self.assertIn("presence or the absence of 'kite'", chat.call_args_list[1].args[1][-1]["content"])

    def test_semantic_disagreement_stops_before_camera_or_tools(self):
        replies = [{"content": '{"now":["survey"]}'}, {"content": "NO"}] * 2
        with (patch.object(agent, "chat", side_effect=replies),
                  self.assertRaisesRegex(ValueError, "could not confirm")):
            agent.run_mission(self.args, "Leave the station idle", self.capture)
        self.capture.assert_not_called()

    def test_rejected_plan_can_be_repaired_once_before_execution(self):
        replies = [{"content": value} for value in ('{"now":["survey"]}', "NO",
                   '{"if_visible":"kite","then":["survey"]}', "PRESENT")]
        with patch.object(agent, "chat", side_effect=replies):
            self.assertEqual(agent.infer_plan(1, "Get backup when the kite appears.", 10),
                             plan("kite", call_pidog="visible"))

    def test_conflicting_image_answers_are_unknown(self):
        with patch.object(agent, "chat", side_effect=[{"content": "ABSENT"}, {"content": "DEER"}]):
            self.assertEqual(agent.observe(1, b"image", "deer", False, 5), "UNKNOWN")

    def test_model_cannot_drop_or_invent_a_distance(self):
        for task, cm in [("Call for help when the cup is within twenty centimetres.", 0),
                         ("I'm here. Call when the cup appears.", 20)]:
            intent = plan("cup", within_cm=cm, call_pidog="near" if cm else "visible")
            with self.subTest(task=task), patch.object(agent, "chat", return_value={"content": "PRESENT"}):
                self.assertIn("distance", agent.check_interpretation(1, task, intent, agent.time.monotonic() + 5))

    def test_unknown_or_unoffered_tool_is_rejected(self):
        for name, args in [("drive_shell", {}), ("call_pidog", {}), ("finish", {"speed": 80})]:
            reply = {"tool_calls": [{"id": "1", "type": "function",
                                     "function": {"name": name, "arguments": json.dumps(args)}}]}
            with patch.object(agent, "chat", return_value=reply), self.assertRaises(ValueError):
                agent.choose(1, [], {"finish"}, 10)

    def test_visual_query_uses_requested_subject_and_rejects_malformed_output(self):
        with patch.object(agent, "chat", return_value={"content": "probably"}) as chat:
            self.assertEqual(agent.observe(1, b"image", "purple umbrella", False, 5), "UNKNOWN")
            content = chat.call_args.args[1][0]["content"]
            self.assertIn("purple umbrella", content[1]["text"])
            self.assertTrue(content[0]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
