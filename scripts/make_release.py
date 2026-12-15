#!/usr/bin/env python3
"""Build the release assets of this workspace for a tag.

  scripts/make_release.py v1.0.2                     # assets in ../release/v1.0.2
  scripts/make_release.py v1.0.2 --previous v1.0.1 --output /tmp/v1.0.2

The tag must point at HEAD, HEAD must be on the upstream branch (push first), and every
repository in repos/*.lock.repos must be checked out clean at its pinned version. The archive
holds the workspace at the lock versions, source only. Each repository and submodule keeps a
shallow .git with just its pinned commit (and the pinned tag), with origin set to the URL in the
lock file, so `git fetch` and `vcs import` still work after extraction.

Writes lookie_ws-<tag>.tar.gz, startup, SHA256SUMS and, if missing, a RELEASE_NOTES.md skeleton
with the fixed sections and the pinned-repository table. An existing RELEASE_NOTES.md is kept and
the table is printed instead.
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

WS = Path(__file__).resolve().parent.parent
LOCKS = (('repos/lookie.lock.repos', 'src'), ('repos/tools.lock.repos', 'tools'))
MANIFESTS = {'src': 'repos/lookie.repos', 'tools': 'repos/tools.repos'}
STARTUP = 'src/platform/rosboard-ros2/bin/startup'
ARCHIVE_ROOT = 'lookie_ws'


def git(cwd, *args, check=True):
    r = subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f'git {" ".join(args)} in {cwd} failed:\n{r.stderr.strip()}')
    return r.stdout.strip()


def commit_of(cwd, rev):
    return git(cwd, 'rev-parse', '--verify', '-q', f'{rev}^{{commit}}', check=False)


def is_tag(cwd, name):
    return bool(git(cwd, 'rev-parse', '--verify', '-q', f'refs/tags/{name}', check=False))


def load_lock(text):
    return yaml.safe_load(text)['repositories']


def lock_entries():
    for lock, base in LOCKS:
        for path, repo in load_lock((WS / lock).read_text()).items():
            yield lock, base, path, repo


def check_source(tag):
    errors = []
    if git(WS, 'status', '--porcelain'):
        errors.append('lookie_ws has uncommitted changes')
    head = commit_of(WS, 'HEAD')
    if commit_of(WS, tag) != head:
        errors.append(f'tag {tag} does not point at HEAD {head[:7]}')
    upstream = git(WS, 'rev-parse', '--abbrev-ref', '@{upstream}', check=False)
    if not upstream:
        errors.append('the lookie_ws branch has no upstream')
    elif subprocess.run(['git', '-C', str(WS), 'merge-base', '--is-ancestor', head, upstream]).returncode:
        errors.append(f'HEAD is not on {upstream}; push first')
    manifests = {base: load_lock((WS / m).read_text()) for base, m in MANIFESTS.items()}
    for lock, base, path, repo in lock_entries():
        if path not in manifests[base]:
            errors.append(f'{base}/{path}: in {lock} but not in {MANIFESTS[base]}')
        d = WS / base / path
        if not (d / '.git').exists():
            errors.append(f'{base}/{path}: missing, run vcs import < {lock}')
            continue
        if commit_of(d, 'HEAD') != commit_of(d, repo['version']):
            errors.append(f'{base}/{path}: HEAD is not {repo["version"]} from {lock}')
        if git(d, 'status', '--porcelain', '--ignore-submodules=none'):
            errors.append(f'{base}/{path}: uncommitted changes')
        for line in git(d, 'submodule', 'status', '--recursive').splitlines():
            if line[:1] in '+-U':
                errors.append(f'{base}/{path}: submodule not at its recorded commit: {line.strip()}')
    if not (WS / STARTUP).is_file():
        errors.append(f'{STARTUP} is missing')
    if errors:
        raise SystemExit('cannot release:\n  ' + '\n  '.join(errors))


def shallow_clone(src, dst, url, commit, tag=None, branch=None):
    """Clone just `commit` (and `tag`) of the local repository src into dst.

    With `branch`, the commit is also recorded as origin/<branch>, which `vcs export` needs to
    tell that the commit is on the remote.
    """
    dst.mkdir(parents=True, exist_ok=True)
    git(dst, 'init', '-q')
    ref = f'+{commit}:refs/remotes/origin/{branch}' if branch else commit
    git(dst, 'fetch', '-q', '--no-tags', '--depth', '1', f'file://{src}', ref)
    if tag:
        git(dst, 'fetch', '-q', '--no-tags', '--depth', '1', f'file://{src}', f'+refs/tags/{tag}:refs/tags/{tag}')
    git(dst, 'remote', 'add', 'origin', url)
    git(dst, 'checkout', '-q', '-f', '--detach', commit)
    clone_submodules(src, dst)


def clone_submodules(src, dst):
    if not (dst / '.gitmodules').is_file():
        return
    entries = git(dst, 'config', '-f', '.gitmodules', '--get-regexp', r'^submodule\..*\.path$', check=False)
    for line in entries.splitlines():
        key, path = line.split(' ', 1)
        name = key[len('submodule.'):-len('.path')]
        url = git(dst, 'config', '-f', '.gitmodules', f'submodule.{name}.url')
        commit = git(dst, 'ls-tree', 'HEAD', path).split()[2]
        shallow_clone(src / path, dst / path, url, commit)
        git(dst, 'submodule', 'init', '--', path)
    # Move each embedded .git into .git/modules with relative paths, as a recursive clone does.
    git(dst, 'submodule', 'absorbgitdirs')


def stage(root):
    head = commit_of(WS, 'HEAD')
    branch = git(WS, 'symbolic-ref', '--short', 'HEAD')
    remote, _, remote_branch = git(WS, 'rev-parse', '--abbrev-ref', '@{upstream}').partition('/')
    root.mkdir()
    git(root, 'init', '-q', '-b', branch)
    git(root, 'remote', 'add', remote, git(WS, 'remote', 'get-url', remote))
    git(root, 'fetch', '-q', '--no-tags', '--depth', '1', f'file://{WS}', f'+{head}:refs/remotes/{remote}/{remote_branch}')
    for t in git(WS, 'tag', '--points-at', head).split():
        git(root, 'fetch', '-q', '--no-tags', '--depth', '1', f'file://{WS}', f'+refs/tags/{t}:refs/tags/{t}')
    git(root, 'update-ref', f'refs/heads/{branch}', head)
    git(root, 'checkout', '-q', '-f', branch)
    git(root, 'branch', '-q', '-u', f'{remote}/{remote_branch}', branch)
    manifests = {base: load_lock((WS / m).read_text()) for base, m in MANIFESTS.items()}
    for _, base, path, repo in lock_entries():
        src = WS / base / path
        dst = root / base / path
        for placeholder in dst.glob('.gitkeep'):
            placeholder.unlink()
        version = repo['version']
        branch = manifests[base].get(path, {}).get('version')
        shallow_clone(src, dst, repo['url'], commit_of(src, version),
                      tag=version if is_tag(src, version) else None,
                      branch=None if not branch or is_tag(src, branch) else branch)
    target = root / STARTUP
    shutil.copy2(WS / STARTUP, target)
    target.chmod(0o755)


def verify(root):
    errors = []
    if git(root, 'status', '--porcelain'):
        errors.append('lookie_ws is not clean')
    for lock, base in LOCKS:
        r = subprocess.run(['vcs', 'export', '--exact-with-tags', base], cwd=root, capture_output=True, text=True)
        if r.returncode or load_lock(r.stdout) != load_lock((WS / lock).read_text()):
            errors.append(f'{base}/ does not match {lock}')
    for _, base, path, _ in lock_entries():
        d = root / base / path
        if git(d, 'status', '--porcelain', '--ignore-submodules=none'):
            errors.append(f'{base}/{path} is not clean')
        subs = git(d, 'submodule', 'foreach', '--quiet', '--recursive', 'echo $displaypath').split()
        for r in [d] + [d / s for s in subs]:
            if git(r, 'rev-list', '--count', '--all') != '1':
                errors.append(f'{r.relative_to(root)} keeps more than its pinned commit')
    if errors:
        raise SystemExit('staged workspace is wrong:\n  ' + '\n  '.join(errors))


def short(version):
    return version[:7] if len(version) == 40 else version


def pinned_table(previous):
    rows = []
    for lock, base in LOCKS:
        old = load_lock(git(WS, 'show', f'{previous}:{lock}')) if previous else {}
        for path, repo in load_lock((WS / lock).read_text()).items():
            name = path if base == 'src' else f'{base}/{path}'
            new = short(repo['version'])
            was = short(old.get(path, {}).get('version', ''))
            rows.append((name, f'`{was}` → `{new}`' if was and was != new else f'`{new}`'))
    return '| Path | Version |\n|---|---|\n' + ''.join(f'| {n} | {v} |\n' for n, v in sorted(rows))


def notes(tag, previous, archive):
    head = commit_of(WS, 'HEAD')[:7]
    since = previous or 'the previous release'
    return f"""## Summary

<!-- Say what kind of release this is, e.g. "Patch release of ...". -->
Release of the Lookie ROS 2 Humble workspace, at workspace commit `{head}`. Every repository
is pinned by `repos/lookie.lock.repos` and `repos/tools.lock.repos`. Setup is the same as
[v1.0.0](https://github.com/AgilexOpensource/lookie_ws/releases/tag/v1.0.0).

## Changes since {since}

<!-- Group by area and name the repository and version in each group heading, e.g.
**IMU** (`hi04_can_ros2` `266b1ac`). Describe the behaviour from the code diff. -->

## Assets

| File | Content |
|---|---|
| `{archive}` | The whole workspace, source only, checked out at the lock versions. Each repository keeps a shallow `.git` with just its pinned commit, so `git fetch` still works. No `build/`, `install/` or `log/`. Includes the rosboard binary at `{STARTUP}`. |
| `startup` | The prebuilt rosboard binary on its own. |
| `SHA256SUMS` | Checksums of both files. |

## Getting started

From the archive:

```bash
sha256sum -c SHA256SUMS
tar -xzf {archive} && cd {ARCHIVE_ROOT}
rosdep install --from-paths src --ignore-src -r -y \\
  --skip-keys "warehouse_ros_mongo xr_media"
pip3 install -r requirements.lock.txt
colcon build
```

From git:

```bash
git clone -b {tag} https://github.com/AgilexOpensource/lookie_ws.git && cd lookie_ws
vcs import --recursive src < repos/lookie.lock.repos
vcs import --recursive tools < repos/tools.lock.repos
cp <download>/startup {STARTUP}
chmod +x {STARTUP}
```

Then continue with `rosdep`, `pip3` and `colcon build` as above.

## Upgrading from {since}

Follow [Update an existing workspace](https://github.com/AgilexOpensource/lookie_ws#update-an-existing-workspace).

<!-- Add only what this release needs: git packages to reinstall, packages to rebuild,
whether build/ and install/ must be removed, nodes to restart. -->

The notes in [v1.0.0](https://github.com/AgilexOpensource/lookie_ws/releases/tag/v1.0.0) still apply:
no `--symlink-install`, `namespace:=lookie`, and the Livox-SDK2 / ROBIN and sysctl setup.

## Pinned repositories

{pinned_table(previous)}"""


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('tag')
    p.add_argument('--previous', help='tag to compare with (default: the tag before TAG)')
    p.add_argument('--output', type=Path, help='output directory (default: ../release/TAG)')
    p.add_argument('--force', action='store_true', help='replace an existing archive')
    a = p.parse_args()

    previous = a.previous or git(WS, 'describe', '--tags', '--abbrev=0', f'{a.tag}^', check=False) or None
    out = (a.output or WS.parent / 'release' / a.tag).resolve()
    archive = f'lookie_ws-{a.tag}.tar.gz'
    if (out / archive).exists() and not a.force:
        raise SystemExit(f'{out / archive} exists; use --force to replace it')
    check_source(a.tag)
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=out) as tmp:
        root = Path(tmp) / ARCHIVE_ROOT
        print(f'staging {a.tag} in {root}')
        stage(root)
        verify(root)
        print(f'writing {out / archive}')
        partial = out / f'{archive}.partial'
        subprocess.run(['tar', '--sort=name', '--owner=0', '--group=0', '--numeric-owner',
                        '-I', 'gzip -9 -n', '-cf', str(partial), '-C', tmp, ARCHIVE_ROOT], check=True)
        partial.replace(out / archive)

    shutil.copy2(WS / STARTUP, out / 'startup')
    (out / 'startup').chmod(0o755)
    (out / 'SHA256SUMS').write_text(''.join(f'{sha256(out / n)}  {n}\n' for n in (archive, 'startup')))
    notes_path = out / 'RELEASE_NOTES.md'
    if notes_path.exists():
        print(f'kept {notes_path}; pinned repositories since {previous}:\n\n{pinned_table(previous)}')
    else:
        notes_path.write_text(notes(a.tag, previous, archive))
        print(f'wrote {notes_path}; fill in the commented sections')
    print(f'done: {out}')


if __name__ == '__main__':
    sys.exit(main())
