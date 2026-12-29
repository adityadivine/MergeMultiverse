# Proposed M02 isolation preflight

Status: approved baseline preflight executed successfully. This does not approve test execution. This preflight runs no repository code and mounts no workspace, secrets, Docker socket or host files. It checks only baseline container controls and is not evidence that containers prevent kernel escape.

Image: `python@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f` (locally pulled `python:3.13-slim`, linux/amd64). Docker 29.10.2 was reported by the local daemon. Use `--pull=never`; no further image downloads are authorized by this plan.

Proposed command, with a 30-second external timeout:

```powershell
docker run --rm --pull=never --network none --read-only --user 65532:65532 --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m --cpus 1 --tmpfs /tmp:rw,nosuid,nodev,noexec,size=16m python@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f python -c 'import os; s=open("/proc/self/status").read(); m=open("/proc/self/mountinfo").read(); assert os.getuid()==65532; assert "NoNewPrivs:\t1" in s; assert "CapEff:\t0000000000000000" in s; assert "Seccomp:\t2" in s; assert any(x.split()[4]=="/" and "ro" in x.split()[5].split(",") for x in m.splitlines()); print("baseline controls observed")'
```

The command uses a non-root UID, read-only root, no network, no capabilities, no-new-privileges, default seccomp, process, CPU and memory limits and a small disposable tmpfs. A successful result establishes only the listed observations for that invocation. Failure or timeout blocks further execution. Inspect daemon configuration and verify effective resource/network constraints independently before proposing any test execution.

This is not an approval to run tests. An eventual test plan must identify the exact source snapshot and image digest, provision pinned Git and locked Python dependencies without mounting source or credentials into a networked build, describe source and artifact mounts and output limits, verify the isolation policy, and obtain a separate explicit approval for the exact test commands and limits. The slim image's availability of Git and test dependencies has not been checked.

## Results and next proposed probe

The approved baseline command returned `baseline controls observed` on 2026-12-28. Docker reported seccomp builtin and cgroup v2. A separate stopped container with the same relevant options reported network `none`, read-only root, memory 268435456 bytes, one CPU, 64 processes, UID/GID 65532, all capabilities dropped, no-new-privileges and no bind mounts. It was removed without being started. These observations are limited to those invocations; container isolation does not eliminate kernel escape risk.

An attempted `docker cp` of `/usr/bin/git` from a stopped container was rejected by automatic approval review because copying an executable to the host risks crossing the isolation boundary. The stopped container was removed; nothing was copied.

The following separate source-free inspection was approved and run. It runs only the trusted image's Python interpreter under the same limits; it mounts no workspace or host files, has no network, does not execute Git or tests, and reports whether Git and required test modules are present. It uses `--pull=never` and an external 30-second timeout.

```powershell
docker run --rm --pull=never --network none --read-only --user 65532:65532 --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m --cpus 1 --tmpfs /tmp:rw,nosuid,nodev,noexec,size=16m python@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f python -c 'import importlib.util,shutil; print("git:", bool(shutil.which("git"))); print("modules:", {n:bool(importlib.util.find_spec(n)) for n in ("pytest","typer","jsonschema","pydantic","mypy","ruff")})'
```

A successful inspection will guide an exact dependency provisioning and test plan; it does not authorize provisioning, project-code execution or test execution.


## Image availability and offline preparation

The approved probe returned `git: False` and false for pytest, typer, jsonschema, pydantic, mypy and ruff. No repository code was mounted or run. Hash-verified prebuilt Linux wheels were downloaded without executing them using the existing lockfile, and a copy of the relevant source and test files was made for a future read-only mount. The manifest is `.m02-test-materials/manifest.json`, SHA-256 `0b1d3cdf8e7d2effc8417e7c1b4a6632c73db808ee76f73c88bebc829aee2e92`. This snapshot includes uncommitted, unverified changes and must be checked again before any execution.

A Git-capable image is required to execute the real Git fixtures. The official non-slim `python:3.13-bookworm` image is a candidate: the [official Python image documentation](https://github.com/docker-library/docs/blob/master/python/README.md) describes the default variant as based on buildpack-deps, whose [SCM image](https://github.com/docker-library/buildpack-deps/blob/master/debian/bookworm/scm/Dockerfile) installs Git. This is not a verification of a particular image digest. Downloading it requires separate user approval, and no image has been downloaded. After a pull, verify its immutable digest and propose a new exact, source-free probe. No execution of project code or tests is authorized by approving the image download.


## Proposed full-image preflight and offline tests

Status: approved for execution by the maintainer; not yet executed. The maintainer approved downloading the official full image; Docker pulled `python:3.13-bookworm` as `python@sha256:13fd93ea124518ab0c504b2eabd13e11d22706a958c82c0091b0399f22c2f82f` (linux/amd64). Git availability and the runtime controls for this image remain unverified.

### Stage A: source-free preflight

Run the following command with an external 30-second timeout. It mounts no workspace or credentials and uses no network. Proceed to Stage B only if it returns success, Git 2.36 or newer is observed, and the cgroup, seccomp, UID, root-mount and network assertions pass. Any failure or inability to verify stops the plan.

```powershell
docker run --rm --pull=never --network none --read-only --user 65532:65532 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 1g --memory-swap 1g --cpus 2 --tmpfs /tmp:rw,nosuid,nodev,noexec,size=128m,uid=65532,gid=65532,mode=0700 --tmpfs /deps:rw,nosuid,nodev,exec,size=256m,uid=65532,gid=65532,mode=0700 python@sha256:13fd93ea124518ab0c504b2eabd13e11d22706a958c82c0091b0399f22c2f82f python -c 'import os,pathlib,re,subprocess; s=pathlib.Path("/proc/self/status").read_text(); m=pathlib.Path("/proc/self/mountinfo").read_text().splitlines(); c=pathlib.Path("/sys/fs/cgroup"); q,p=(c/"cpu.max").read_text().split(); v=subprocess.run(["git","--version"],capture_output=True,text=True,timeout=5,check=True).stdout; x=re.search(r"git version (\d+)\.(\d+)",v); assert x and tuple(map(int,x.groups())) >= (2,36); assert os.getuid()==65532 and "NoNewPrivs:\t1" in s and "CapEff:\t0000000000000000" in s and "Seccomp:\t2" in s; assert any(a.split()[4]=="/" and "ro" in a.split()[5].split(",") for a in m); assert set(os.listdir("/sys/class/net")) <= {"lo"}; assert int((c/"memory.max").read_text()) <= 1073741824 and int((c/"pids.max").read_text()) <= 128 and q != "max" and int(q) <= 2*int(p); print("preflight passed:",v.strip())'
```

### Stage B: offline engine checks

Only after Stage A succeeds, verify that `.m02-test-materials/manifest.json` has SHA-256 `0b1d3cdf8e7d2effc8417e7c1b4a6632c73db808ee76f73c88bebc829aee2e92` and `.m02-test-materials/runner.py` has SHA-256 `e3b898e2ff514a58051b454f096a073a9bdfaa789d209d8dbf21e2aeb41c98cf`. The manifest pins the the copied source and fixture files, 27 wheels and requirements file; it includes uncommitted M02 changes. Stop if any hash differs.

The following command mounts only that snapshot and wheelhouse read-only. It has no network, credentials, Docker socket or other host mounts; root is read-only; all capabilities are dropped; and memory, CPU, processes, time and temporary storage are bounded. `/deps` is an executable tmpfs because Python native wheels and Ruff need executable mappings; `/tmp` is noexec. The runner checks the manifest, input mount, cgroup limits and baseline controls again, then installs hash-verified wheels offline and runs `git --version`, `pip check`, Ruff, mypy and pytest in that order. It writes logs only to the bounded `/tmp` and prints at most the last 32 KiB per step. A 480-second internal alarm and an external 510-second timeout bound the run. Any failed check stops the sequence.

```powershell
docker run --rm --pull=never --network none --read-only --user 65532:65532 --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 1g --memory-swap 1g --cpus 2 --tmpfs /tmp:rw,nosuid,nodev,noexec,size=128m,uid=65532,gid=65532,mode=0700 --tmpfs /deps:rw,nosuid,nodev,exec,size=256m,uid=65532,gid=65532,mode=0700 --mount "type=bind,source=$((Resolve-Path '.m02-test-materials').Path),target=/input,readonly" python@sha256:13fd93ea124518ab0c504b2eabd13e11d22706a958c82c0091b0399f22c2f82f python /input/runner.py
```

The reviewed runner source is the local-only `.m02-test-materials/runner.py`; the wheelhouse and runner are not committed to the repository. Tests exercise synthetic local Git fixtures only. The project has not yet verified that this exact image works with these constraints, so failures remain possible. Containers share the host kernel; this plan does not establish protection against kernel escape. This is a test authorization proposal only, not permission to execute arbitrary repositories or download additional images.

The initial full-image preflight passed with Git 2.39.5. The first offline run installed dependencies and passed pip check, but Ruff rejected `RUFF_NO_CACHE=1`. The runner now uses `true`; the updated hash above identifies the pending rerun.

Latest offline run: the pinned full-image preflight and runner passed Ruff, mypy and 39 pytest tests on Linux with the current manifest and runner hashes above. The source snapshot is not a production security certification.

The latest runner also sets `MM_OFFLINE_NETWORK_TEST=1`; the real GitHub fetch subprocess is exercised only with container networking disabled. Other adapter cases use mocked subprocess responses.
