import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import wave

from lab import voice_mission as mission
from lab.mission_vision import Objects, enroll


class VoiceMissionTests(unittest.TestCase):
    def test_only_positive_spoken_commands_admit_approach(self):
        self.assertEqual(mission.command_from("Look around and go towards the tree."), ("approach", "tree"))
        self.assertEqual(mission.command_from("Drive to Charizard."), ("approach", "charizard"))
        self.assertEqual(mission.command_from("Look around."), ("scan", ""))
        for words in ("Don't drive to the tree", "Go to the tree and reverse", "Approach it", "Stop"):
            self.assertEqual(mission.command_from(words)[0], "hold")

    def test_silence_rejected_before_whisper(self):
        with TemporaryDirectory() as tmp, patch.object(mission.subprocess, "run") as execute:
            path = Path(tmp) / "test.wav"
            for sample in (b"\0\0", b"\0\x04"):
                with wave.open(str(path), "wb") as out:
                    out.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                    out.writeframes(sample * 16000)
                with self.assertRaisesRegex(ValueError, "silent"):
                    mission.transcribe(path, Path("model"), Path(tmp))
            execute.assert_not_called()

    def test_planner_sends_only_text_and_rejects_an_invalid_action(self):
        for reason, answer in (("stop", "B"), ("length", "B"), ("stop", "Z")):
            response = {"choices": [{"finish_reason": reason, "message": {"content": answer}}]}
            with patch.object(mission, "urlopen", return_value=io.BytesIO(json.dumps(response).encode())) as call:
                if answer == "B" and reason == "stop":
                    self.assertEqual(mission.choose(8083, "tree forward", ["Drive forward", "Hold"]), 1)
                else:
                    with self.assertRaises(ValueError):
                        mission.choose(8083, "tree forward", ["Drive forward", "Hold"])
                data = json.loads(call.call_args.args[0].data)
                self.assertIsInstance(data["messages"][0]["content"], str)
                self.assertIn("tree forward", data["messages"][0]["content"])

    def test_bearings_exclude_missing_ambiguous_and_overlapping_views(self):
        views = {"FORWARD": {"tree": {"position": "center"}, "toy": {"position": "right"}}}
        self.assertEqual(mission.bearings(views), {"tree": "FORWARD"})
        for pos in ("center", "ambiguous"):
            views["RIGHT"] = {"tree": {"position": pos}, "toy": {"position": "center"}}
            self.assertEqual(mission.bearings(views), {"toy": "RIGHT"})

    def test_scan_order_and_fresh_confirmation_gate_the_native_step(self):
        tree = {"tree": {"position": "center"}}
        toy = {"charizard": {"position": "center"}}
        # Right-first scan. The resulting menu order is FORWARD tree, RIGHT charizard, HOLD.
        cases = [
            (0, tree, 10, True, "stop=time budget updates=5", 0, [0]),
            (0, tree, 10, False, "", 0, []),
            (0, {}, 10, True, "", 2, []),
            (0, tree, 1, True, "", 2, []),
            (1, tree, 10, True, "", 2, []),
            (2, tree, 10, True, "", 2, []),
            (0, tree, 10, True, "stop=cliff threshold updates=0", 2, [0]),
        ]
        for choice, fresh, stamp, arm, status, code, angles in cases:
            with self.subTest(choice=choice, fresh=fresh, status=status, stamp=stamp, arm=arm):
                args = Mock(audio=Path("test.wav"), steps=1, duty=50, arm=arm, replay_views=None)
                with patch.object(mission, "transcribe", return_value="go to the tree"), \
                     patch.object(mission, "Objects", return_value=Mock(templates={"tree": True})), \
                     patch.object(mission, "choose", side_effect=[1, choice]), \
                     patch.object(mission, "observe", side_effect=[(tree, 10), (toy, 10), ({}, 10),
                                                                   (fresh, stamp)]) as see, \
                     patch.object(mission, "control", return_value=status) as ctrl, \
                     patch.object(mission.time, "monotonic", return_value=12):
                    self.assertEqual(mission.run(args, Path(".")), code)
                    self.assertEqual([c.args[2] for c in see.call_args_list[:3]], ["FORWARD", "RIGHT", "LEFT"])
                    self.assertEqual([c.args[3] for c in ctrl.call_args_list if c.args[1] == "approach"], angles)

    def test_replay_uses_separate_confirmation_and_touches_no_hardware(self):
        with patch.object(mission, "control") as ctl, patch.object(mission.media, "snapshot") as snapshot:
            camera = Mock()
            camera.detect.return_value = {}
            args = Mock(replay_views=Path("saved"))
            mission.observe(args, camera, "RIGHT", Path("live.ppm"), confirm=True)
            camera.detect.assert_called_once_with(Path("saved/confirm-right.ppm"))
            ctl.assert_not_called()
            snapshot.assert_not_called()

    def test_other_visible_object_cannot_create_a_driving_menu_for_missing_target(self):
        args = Mock(audio=Path("test.wav"), steps=1, arm=True, replay_views=None)
        with patch.object(mission, "transcribe", return_value="go to the tree"), \
             patch.object(mission, "Objects", return_value=Mock(templates={"tree": True})), \
             patch.object(mission, "choose", return_value=0) as choose, \
             patch.object(mission, "observe", side_effect=[({}, 0), ({}, 0),
                                                            ({"charizard": {"position": "center"}}, 0)]), \
             patch.object(mission, "control") as ctl:
            self.assertEqual(mission.run(args, Path(".")), 2)
            self.assertEqual(choose.call_count, 1)
            ctl.assert_called_once_with(args, "stop")
        args.replay_views = Path("saved")
        with self.assertRaisesRegex(ValueError, "cannot authorize"):
            mission.run(args, Path("."))

    def test_opencv_finds_translated_reference_rejects_duplicates_and_darkness(self):
        try:
            import cv2
            import numpy as np
        except ImportError:
            self.skipTest("QNX OpenCV package or host OpenCV is required")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "scene.png"
            rng = np.random.default_rng(12)
            patch_pixels = rng.integers(0, 256, (36, 48), dtype=np.uint8)
            image = np.full((180, 320), 45, np.uint8)
            image[36:72, 32:80] = patch_pixels
            cv2.imwrite(str(path), image)
            enroll(cv2, path, (.1, .2, .25, .4), "tree", root / "objects")
            camera = Objects(root / "objects")
            image[:] = 45
            image[50:86, 245:293] = patch_pixels
            cv2.imwrite(str(path), image)
            self.assertEqual(camera.detect(path)["tree"]["position"], "right")
            image[50:86, 80:128] = patch_pixels
            cv2.imwrite(str(path), image)
            self.assertEqual(camera.detect(path)["tree"]["position"], "ambiguous")
            cv2.imwrite(str(path), np.zeros_like(image))
            self.assertEqual(camera.detect(path), {})
