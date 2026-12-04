# MCAP Image Subscription Suffixes

The active Python executable is installed from `scripts/record_mcap.py`.
`src/recordMcapNode.cpp` supports the same suffix mapping, but its CMake target
is currently disabled. Updating that C++ source alone does not update the
Python recorder.

## Configuration

Keep `topics` as base topic names. Optionally add `compressSuffix` under each
camera color/depth group:

```yaml
dataInfo:
  camera:
    color:
      topics:
      - /camera_head/color/image_rect_raw
      - /camera_fisheye/color/image_raw
      compressSuffix:
        /camera_head/color/image_rect_raw: vaapi_compress
        /camera_fisheye/color/image_raw: camera_compress
    depth:
      topics: []
```

The recorder subscribes to the base topic plus `/` plus the suffix, using
`sensor_msgs/msg/CompressedImage`. MCAP topic names remain the base names.
Camera info, metadata, arm and TF subscriptions are not changed.

## Backward Compatibility

- Missing/null `compressSuffix`: use `/compressed` for all image topics.
- Missing/null/empty entry: use `/compressed` for that image topic.
- Leading/trailing whitespace and slashes are removed from suffixes.
- A partial mapping is allowed; unmapped image topics use `/compressed`.
- The mapping is reloaded for each episode, without retaining removed entries.
- Disabling compressed subscriptions keeps the existing base-topic behavior.
- Frame-rate checks and QoS policies are unchanged.

Python rejects non-mapping `compressSuffix` and non-string non-null entries.
C++ uses YAML string conversion for entries and rejects non-mapping fields.

The C++ recorder now gives an explicit existing `paramsFile` priority over the
installed config. With no valid override it retains the installed-config and
`/home/agilex/.data_params.yaml` fallback paths. Python already uses the
`paramsFile` parameter when loading its config.

## Deployment and Diagnosis

Restart the recorder after updating its executable. New subscription logs show
the actual ROS topic and the stored MCAP topic name.

The initial `Topic / Status` table only checks whether each subscription has
received a message. It does not check frame rate. Recording waits for every
topic to become `[ok]`; lowering `checkFrameRate` does not resolve a wrong
subscription suffix.

Edit source configuration for persistent changes. A normal package build can
overwrite manually edited installed configuration.

Run the isolated Python parser/subscription regression tests without recording:

```bash
/usr/bin/python3 -m unittest discover -s src/data_tools/tests -p test_record_mcap_suffix.py -v
```
