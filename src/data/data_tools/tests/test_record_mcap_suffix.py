import ast
import functools
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock

import yaml


SOURCE = Path(__file__).resolve().parents[1] / "scripts" / "record_mcap.py"
HEAD = "/camera_head/color/image_rect_raw"
FISHEYE = "/camera_fisheye/color/image_raw"


def load_recorder():
    # Execute the real parser/subscription methods without ROS or an MCAP writer.
    tree = ast.parse(SOURCE.read_text())
    selected = ast.Module(body=[
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name in ("CountInfo", "RecordMcapNode")
    ], type_ignores=[])
    namespace = {
        "Node": object,
        "os": __import__("os"),
        "yaml": yaml,
        "functools": functools,
        "threading": types.SimpleNamespace(Thread=Mock()),
        "QoSProfile": Mock(),
        "QoSDurabilityPolicy": types.SimpleNamespace(TRANSIENT_LOCAL=1),
        "SUB_COMPRESSED_CAMERA": True,
        "SENSOR_TOPIC_TYPE_DICT": {
            "camera_color": "compressed", "camera_depth": "compressed",
            "camera_color_info": "info", "arm": "joint",
        },
        "TYPE_NAME_DICT": {"compressed": "CompressedImage", "info": "CameraInfo", "joint": "JointState"},
    }
    exec(compile(selected, str(SOURCE), "exec"), namespace)
    recorder = namespace["RecordMcapNode"].__new__(namespace["RecordMcapNode"])
    recorder.hz = 20
    recorder.get_logger = Mock(return_value=Mock())
    recorder.create_topic_to_mcap = Mock()
    recorder.create_subscription = Mock()
    return recorder, namespace


class SuffixCompatibilityTest(unittest.TestCase):
    def setUp(self):
        self.recorder, self.namespace = load_recorder()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.config_path = Path(self.temp_dir.name) / "params.yaml"

    def configure(self, suffix_config=None, include_suffix=True):
        color = {"topics": [HEAD, FISHEYE], "checkFrameRate": 2,
                 "configTopics": ["/camera_head/color/camera_info"]}
        if include_suffix:
            color["compressSuffix"] = suffix_config
        config = {"dataInfo": {"camera": {"color": color, "depth": {"topics": []}}}}
        self.config_path.write_text(yaml.safe_dump(config))
        result = self.recorder.get_topic_config_from_yaml(str(self.config_path))
        self.recorder.sensor_topic_dict = result[0]
        return result

    def subscriptions(self):
        self.recorder.start_sub_and_thread()
        return [call.args[1] for call in self.recorder.create_subscription.call_args_list]

    def test_current_config_and_stored_names(self):
        _, counts, rates = self.configure({HEAD: "vaapi_compress", FISHEYE: "camera_compress"})
        self.assertEqual(self.subscriptions(), [HEAD + "/vaapi_compress", FISHEYE + "/camera_compress",
                                               "/camera_head/color/camera_info"])
        self.assertIn(HEAD, counts)
        self.assertEqual(rates[HEAD], 2)
        self.assertEqual(self.recorder.create_topic_to_mcap.call_args_list[0].args,
                         (HEAD, "CompressedImage"))

    def test_legacy_missing_field(self):
        self.configure(include_suffix=False)
        self.assertEqual(self.subscriptions()[:2], [HEAD + "/compressed", FISHEYE + "/compressed"])

    def test_partial_mapping_and_slashes(self):
        self.configure({HEAD: " /vaapi_compress/ "})
        self.assertEqual(self.subscriptions()[:2], [HEAD + "/vaapi_compress", FISHEYE + "/compressed"])

    def test_null_empty_suffix_and_empty_mapping(self):
        for suffix_config in (None, {}, {HEAD: None, FISHEYE: ""}, {HEAD: "/", FISHEYE: " "}):
            with self.subTest(suffix_config=suffix_config):
                self.configure(suffix_config)
                self.assertEqual(self.recorder.compress_suffix_dict,
                                 {HEAD: "compressed", FISHEYE: "compressed"})

    def test_reload_does_not_keep_old_suffix(self):
        self.configure({HEAD: "vaapi_compress"})
        self.configure(include_suffix=False)
        self.assertEqual(self.recorder.compress_suffix_dict[HEAD], "compressed")
        self.assertEqual(self.recorder.get_topic_config_from_yaml(str(self.config_path) + ".missing"),
                         ({}, {}, {}))
        self.assertEqual(self.recorder.compress_suffix_dict, {})

    def test_disabled_compression_keeps_base_topics(self):
        self.configure({HEAD: "vaapi_compress"})
        self.namespace["SUB_COMPRESSED_CAMERA"] = False
        self.assertEqual(self.subscriptions()[:2], [HEAD, FISHEYE])

    def test_invalid_config_is_rejected(self):
        for suffix_config in ("vaapi_compress", "", [], ["compressed"], {HEAD: 123}):
            with self.subTest(suffix_config=suffix_config), self.assertRaises(ValueError):
                self.configure(suffix_config)

    def test_repository_configs_remain_readable(self):
        config_dir = SOURCE.parents[1] / "config"
        for name in ("data_params.yaml", "aloha_data_params.yaml", "lift_data_params.yaml",
                     "multi_data_params.yaml"):
            with self.subTest(config=name):
                topics, counts, rates = self.recorder.get_topic_config_from_yaml(str(config_dir / name))
                self.assertTrue(topics)
                self.assertEqual(set(counts), set(rates))
        self.recorder.get_topic_config_from_yaml(str(config_dir / "data_params.yaml"))
        self.assertEqual(self.recorder.compress_suffix_dict[HEAD], "vaapi_compress")
        self.assertEqual(self.recorder.compress_suffix_dict[FISHEYE], "camera_compress")

    def test_depth_suffix_and_non_image_topics(self):
        depth_topic = "/camera_head/aligned_depth_to_color/image_raw"
        config = {"dataInfo": {
            "camera": {"color": {"topics": [HEAD]},
                       "depth": {"topics": [depth_topic], "compressSuffix": {depth_topic: "vaapi_compress"}}},
            "arm": {"jointState": {"topics": ["/joint_states"],
                                   "compressSuffix": {"/joint_states": "ignored"}}},
        }}
        self.config_path.write_text(yaml.safe_dump(config))
        self.recorder.sensor_topic_dict = self.recorder.get_topic_config_from_yaml(str(self.config_path))[0]
        subscriptions = self.subscriptions()
        self.assertIn(depth_topic + "/vaapi_compress", subscriptions)
        self.assertIn("/joint_states", subscriptions)
        self.assertNotIn("/joint_states", self.recorder.compress_suffix_dict)


if __name__ == "__main__":
    unittest.main()
