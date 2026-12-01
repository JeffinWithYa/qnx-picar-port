import io
import json
import unittest
from unittest.mock import patch

from lab.agent_mission import choose_intent


class AgentTests(unittest.TestCase):
    def test_marker_visibility_masks_the_approach_skill(self):
        with patch("lab.agent_mission.urlopen", return_value=io.BytesIO(b'{"content":"1"}')) as call:
            with self.assertRaisesRegex(ValueError, "unrecognized mission"):
                choose_intent(8081, "Approach the marker", {"visible": False})
        request = call.call_args.args[0]
        self.assertEqual(json.loads(request.data)["grammar"], 'root ::= "2" | "3"')

    def test_a_bounded_digit_selects_the_native_approach_skill(self):
        with patch("lab.agent_mission.urlopen", return_value=io.BytesIO(b'{"content":"1"}')):
            self.assertEqual(choose_intent(8081, "Approach the marker", {"visible": True}),
                             "APPROACH_AND_LOOK")
