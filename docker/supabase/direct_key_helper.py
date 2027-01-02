#!/usr/bin/env python3
"""Read SUPABASE_SERVICE_ROLE_KEY from the running storage container without
depending on docker compose exec or any container shell path.

We scan /proc for numeric pids from a host perspective using docker exec, then
read /proc/<pid>/environ for the first numeric pid we can open.
"""
import os
import subprocess
import sys


def numeric_pids(container):
    out = subprocess.run(
        ["docker", "exec", container, "ls", "-1", "/proc"],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0:
        raise RuntimeError(f"docker exec ls /proc failed: {out.stderr}")
    pids = []
    for name in out.stdout.splitlines():
        name = name.strip()
        if name and name.isdigit():
            pids.append(int(name))
    if not pids:
        raise RuntimeError(f"no numeric pids found for {container}")
    return pids


def environ_from_pid(container, pid):
    out = subprocess.run(
        ["docker", "exec", container, "cat", f"/proc/{pid}/environ"],
        capture_output=True,
    )
    if out.returncode != 0:
        raise RuntimeError(f"docker exec cat /proc/{pid}/environ failed: {out.stderr}")
    raw = out.stdout
    if not raw:
        raise RuntimeError(f"empty /proc/{pid}/environ for {container}")
    return raw


def parse_env(raw):
    env = {}
    for chunk in raw.split(b"\x00"):
        if not chunk:
            continue
        key, sep, val = chunk.decode("utf-8", errors="replace").partition("=")
        if sep:
            env[key] = val
    return env


def dump_one_env(container, pid):
    raw = environ_from_pid(container, pid)
    env = parse_env(raw)
    print(f"pid={pid}")
    print("keys_found=" + ",".join(sorted(env.keys())))
    print("SUPABASE_SERVICE_ROLE_KEY=" + env.get("SUPABASE_SERVICE_ROLE_KEY", "missing"))


def main():
    if len(sys.argv) < 2:
        print("Usage: python docker/supabase/direct_key_helper.py <container_name>")
        sys.exit(2)

    container = sys.argv[1]
    pids = numeric_pids(container)
    print(f"container={container} pids={pids}")

    if len(sys.argv) > 2 and sys.argv[2] == "--dump":
        for pid in pids:
            try:
                dump_one_env(container, pid)
                print("----")
            except RuntimeError as exc:
                print(f"pid={pid} failed: {exc}")
        return 0

    key = None
    for pid in pids:
        try:
            raw = environ_from_pid(container, pid)
        except RuntimeError:
            continue
        env = parse_env(raw)
        key = env.get("SUPABASE_SERVICE_ROLE_KEY")
        if key:
            print(f"key={key}")
            print(f"pid_used={pid}")
            return 0
    raise RuntimeError(f"SUPABASE_SERVICE_ROLE_KEY not found in any pid for {container}")


if __name__ == "__main__":
    sys.exit(main())
