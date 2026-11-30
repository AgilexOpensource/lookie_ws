# lookie_ws

[中文](README.zh-CN.md)

ROS 2 Humble workspace for the Lookie robots. This repository holds only the integration-layer code and the repository lists; all other repositories are pulled by [vcstool](https://github.com/dirk-thomas/vcstool) from the lists in `repos/`.

## Quick start

```bash
git clone https://github.com/AgilexOpensource/lookie_ws.git && cd lookie_ws
vcs import --recursive src < repos/lookie.repos        # development: follow each repository's branch
# vcs import --recursive src < repos/lookie.lock.repos # reproduce: exact release versions
rosdep install --from-paths src --ignore-src -r -y
colcon build
```

## Layout

```text
lookie_ws/
├── repos/                 vcstool lists
│   ├── lookie.repos       development, follows branches
│   └── lookie.lock.repos  release, exact versions (generated)
├── tools/                 host maintenance scripts, not ROS packages
└── src/
    ├── robot/             robot integration (model specific)
    ├── description/       robot models and model generators
    ├── control/           control algorithms
    ├── navigation/        navigation
    ├── teleop/            teleoperation
    ├── drivers/           hardware drivers
    │   ├── actuator/      joint actuators: head, lift, fold
    │   ├── arm/           arms
    │   ├── camera/        camera drivers, management and compression
    │   ├── chassis/       chassis
    │   └── imu/           IMU
    ├── platform/          system platform (process manager, web dashboard)
    └── data/              data collection
```

The paths listed at the end of `.gitignore` are managed by vcstool, and each is a separate git repository. All other directories belong to this repository.

## Naming

- Category directories: one lowercase English word, singular, no `ros2` suffix; at most two levels.
- A repository directory has the name of its remote repository; a package directory has the `<name>` in its `package.xml`.

## Daily use

```bash
vcs status src                                              # branch and changes of each repository
vcs diff src                                                # uncommitted changes of each repository
vcs pull src                                                # update to the latest commit of each branch
vcs export --exact-with-tags src > repos/lookie.lock.repos  # pin versions before a release
```

- To change a vcstool-managed repository, commit and push inside its directory, following that repository's own workflow.
- To change this repository, commit at the root as usual.
- Before pinning versions, make sure every repository's commits are pushed (`vcs status src` shows no ahead).
- Do not write comments in `repos/*.repos`: `vcs export` regenerates the lock file as a whole and drops them. Keep notes in the README.
- To add a repository, add an entry to `repos/lookie.repos` and its path to the end of `.gitignore`. Before committing, run `git add -A -n` to make sure no nested repository is added.

## VS Code

Open `lookie_ws.code-workspace` at the root in VS Code (**File → Open Workspace from File**; the title bar then shows `lookie_ws (Workspace)`). The Source Control view lists this repository and every git repository within 4 levels of the workspace, together with their submodules (`build`, `install` and `log` are skipped). New repositories need no configuration change; if one is deeper than 4 levels, raise `git.repositoryScanMaxDepth`.
