"""Lookie 平台参数 + agx_3dnav_bringup/static_tf.launch.py。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lookie_platform import wrap  # noqa: E402


def generate_launch_description():
    return wrap('static_tf.launch.py', bridge=True)
