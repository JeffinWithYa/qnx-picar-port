import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from lab import stage_demo, stage_voice


class StageTests(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(hardware=True, budget=8, duty=44)
        self.vision = SimpleNamespace(sightings=2, trees={1})
        self.peer = Mock()
        self.peer.ready.return_value = True
        self.camera = Mock()
        self.camera.frame.return_value = (0, None)

    def run_skill(self, skill, positions, range_cm=23, result="stop=time budget updates=4", travel=5):
        observations = [None if x is None else {"x": x, "aligned": .4 <= x <= .6} for x in positions]
        with (patch.object(stage_demo, "control", return_value=result) as controller,
              patch.object(stage_demo, "confirmed_range", return_value=range_cm),
              patch.object(stage_demo, "evidence_for", side_effect=observations),
              patch("lab.stage_vision.travel_pixels", return_value=travel),
              patch.object(stage_demo.time, "sleep")):
            success = stage_demo.mission(self.args, skill, self.peer, self.camera, self.vision)
        self.assertEqual(controller.call_args.args[1:], ("stop",))
        return success, [call.args[1] for call in controller.call_args_list]

    def test_both_missions_reuse_the_station(self):
        self.assertTrue(self.run_skill(0, [.47])[0])
        self.assertTrue(self.run_skill(1, [.51])[0])
        self.assertEqual(self.peer.survey.call_count, 2)

    def test_lost_line_is_not_a_deer_sighting(self):
        args = SimpleNamespace(hardware=True, budget=8, duty=44)
        with (patch.object(stage_demo, "control"), patch.object(stage_demo.time, "sleep"),
              patch.object(stage_demo, "control_command", return_value=["controller"]),
              patch.object(stage_demo, "evidence_for", return_value=None),
              patch.object(stage_demo.subprocess, "Popen") as spawn):
            worker = spawn.return_value.__enter__.return_value
            worker.poll.return_value = worker.returncode = 0
            worker.communicate.return_value = ("stop=line lost or ambiguous updates=0", "")
            ok = stage_demo.mission(args, 0, self.peer, self.camera, self.vision)
        self.assertFalse(ok)
        self.assertEqual(spawn.call_count, 1)
        self.peer.survey.assert_not_called()

    def test_large_patch_must_cross_the_centerline_in_both_views(self):
        detector = Mock()
        hit = {"position": "center", "x": .616, "left": .416, "right": .816}
        off_axis = dict(hit, left=.53)
        with patch.object(stage_demo.time, "sleep"):
            detector.observe.side_effect = [{"charizard": hit}, {"charizard": hit}]
            self.assertTrue(stage_demo.evidence_for(detector, self.camera, "charizard")["aligned"])
            detector.observe.side_effect = [{"charizard": off_axis}, {"charizard": hit}]
            self.assertFalse(stage_demo.evidence_for(detector, self.camera, "charizard")["aligned"])

    def test_nearby_obstacle_without_centered_figure(self):
        for position in (None, .13):
            ok, commands = self.run_skill(1, [position])
            self.assertFalse(ok)
            self.assertNotIn("approach", commands)
        self.peer.survey.assert_not_called()

    def test_stationary_scene_stops_after_two_steps(self):
        ok, commands = self.run_skill(1, [.5, .5, .5], range_cm=40, travel=.15)
        self.assertFalse(ok)
        self.assertEqual(commands.count("approach"), 2)
        self.peer.survey.assert_not_called()

    def test_live_echo_confirms_progress_when_image_travel_is_uncertain(self):
        with (patch.object(stage_demo, "control", return_value="stop=time budget updates=4"),
              patch.object(stage_demo, "evidence_for", return_value={"x": .51, "aligned": True}),
              patch.object(stage_demo, "confirmed_range", side_effect=[33.2, 31.7, 28.8, 24.9]),
              patch("lab.stage_vision.travel_pixels", return_value=None),
              patch.object(stage_demo.time, "sleep")):
            self.assertTrue(stage_demo.mission(self.args, 1, self.peer, self.camera, self.vision))
        self.peer.survey.assert_called_once()

    def test_cliff_aborts_without_another_step(self):
        ok, commands = self.run_skill(1, [.5], 48, "stop=cliff threshold updates=0")
        self.assertFalse(ok)
        self.assertEqual(commands.count("approach"), 1)
        self.peer.survey.assert_not_called()

    def test_prepared_plan_requires_exact_affirmative_phrase(self):
        cache = {"inspect the figure": 1}
        with patch.object(stage_voice, "urlopen") as model:
            self.assertEqual(stage_voice.select_skill("Please inspect the figure!", 8083, cache), 1)
            for words in ("don't inspect the figure", "inspect the figure then go", ""):
                self.assertIsNone(stage_voice.select_skill(words, 8083, cache))
            model.assert_not_called()
