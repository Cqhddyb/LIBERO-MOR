import unittest

from fastwam_safetensors import CheckpointFormatError, split_state_dict


class FastWamSafetensorsContractTest(unittest.TestCase):
    def test_prefix_split_is_deterministic(self):
        mot, proprio, receipt = split_state_dict({
            "model.mot.layer.weight": object(),
            "model.mot.layer.bias": object(),
            "model.proprio_encoder.weight": object(),
        })
        self.assertEqual(set(mot), {"layer.weight", "layer.bias"})
        self.assertEqual(set(proprio), {"weight"})
        self.assertEqual(receipt["mot_keys"], 2)
        self.assertEqual(receipt["proprio_encoder_keys"], 1)
        self.assertEqual(receipt["unknown_keys"], 0)

    def test_unknown_prefix_fails_closed(self):
        with self.assertRaises(CheckpointFormatError):
            split_state_dict({"model.video.weight": object(), "model.mot.x": object()})

    def test_empty_mot_fails_closed(self):
        with self.assertRaises(CheckpointFormatError):
            split_state_dict({"model.proprio_encoder.x": object()})

    def test_empty_post_prefix_key_fails_closed(self):
        with self.assertRaises(CheckpointFormatError):
            split_state_dict({"model.mot.": object()})


if __name__ == "__main__":
    unittest.main()
