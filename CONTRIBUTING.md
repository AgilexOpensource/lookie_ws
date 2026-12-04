# Contributing

[中文](CONTRIBUTING.zh-CN.md)

## Where code goes

- Tied to this workspace: commit it with this repository. `src/robot/` is the suggested home for integration code, not a requirement. Example: `src/robot/imu_bringup`, which starts this robot's IMUs with its CAN interface names and serial port.
- Reusable by other projects: keep it in its own repository and add it to a list (see below). Example: `src/drivers/camera/realsense-ros`, the RealSense camera driver used by many robots.

Code may start in this repository and move to its own repository once it becomes reusable (see [Move code to its own repository](#move-code-to-its-own-repository)).

## Add a repository

1. Add an entry to the list that matches the content:
   - `repos/lookie.repos`: ROS packages; the key is the path under `src/`, e.g. `drivers/chassis/lookie_neo_base`.
   - `repos/tools.repos`: host tools; the key is the path under `tools/`.

   ```yaml
   drivers/chassis/lookie_neo_base:
     type: git
     url: https://github.com/AgilexOpensource/lookie_neo_base.git
     version: main
   ```

   Put the repository in an existing category directory, and name its directory after the remote repository. Do not write comments in `repos/*.repos`.
2. Add the path to the end of `.gitignore`, e.g. `/src/drivers/chassis/lookie_neo_base/`.
3. If the target directory holds a `.gitkeep` placeholder, delete it; vcstool does not clone into a non-empty directory.
4. Import and build:

   ```bash
   vcs import --recursive src < repos/lookie.repos
   vcs import --recursive tools < repos/tools.repos
   colcon build
   ```

5. Update the lock files (see below), then commit. Before committing, run `git add -A -n` and make sure no file inside a vcstool-managed repository is listed.

## Move code to its own repository

1. Create the repository and push the code to it. To keep its history:

   ```bash
   git subtree split --prefix=<path> -b <name>
   git push https://github.com/<owner>/<name>.git <name>:main
   git branch -D <name>
   ```

2. Remove it from this repository with `git rm -r <path>`.
3. Add the new repository at the same path by following [Add a repository](#add-a-repository).

## Add a Python dependency

Declare dependencies that rosdep can resolve in `package.xml`. For a Python SDK installed with pip, add it to `requirements.txt` and its pinned version to `requirements.lock.txt`, or reference a repository's own files with `-r <path>`, e.g. `-r src/robot/lookie_ros/requirements.txt`.

## Update the lock files

Make sure every repository's commits are pushed (`vcs status src tools` shows no ahead), then:

```bash
vcs export --exact-with-tags src > repos/lookie.lock.repos
vcs export --exact-with-tags tools > repos/tools.lock.repos
```
