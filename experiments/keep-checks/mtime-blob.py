#!/usr/bin/env python3
"""Prototype of `pit undercut stable-mtime --time blob`.

Usage: mtime-blob.py <dir> fixed|blob
Sets the modification time of each file, folder and link under <dir>.
  fixed: 2000-01-01T00:00:00Z for everything (but not inside .git).
  blob:  2000-01-01 plus a number of seconds from the git blob id of the
         file (first 7 hex digits). Folders get the fixed time. A file that
         git does not track keeps its time. The ids come from one
         `git ls-files -s -z`. No file content is read.
Prints: files=<n> dirs=<n>
"""
import os
import subprocess
import sys

BASE = 946684800  # 2000-01-01T00:00:00Z


def main(root, mode):
    root = os.path.abspath(root)
    ids = {}
    if mode == "blob":
        out = subprocess.run(["git", "-C", root, "ls-files", "-s", "-z"],
                             check=True, capture_output=True).stdout
        for rec in out.split(b"\0"):
            if not rec:
                continue
            meta, _, path = rec.partition(b"\t")
            parts = meta.split()
            ids[os.fsdecode(path)] = int(parts[1][:7], 16)
    files = dirs = 0
    for cur, names, fnames in os.walk(root):
        if ".git" in names:
            names.remove(".git")
        for n in fnames + names:
            p = os.path.join(cur, n)
            is_dir = os.path.isdir(p) and not os.path.islink(p)
            if is_dir:
                t = BASE
                dirs += 1
            elif mode == "fixed":
                t = BASE
                files += 1
            else:
                rel = os.path.relpath(p, root)
                if rel not in ids:
                    continue
                t = BASE + ids[rel]
                files += 1
            os.utime(p, (t, t), follow_symlinks=False)
    os.utime(root, (BASE, BASE))
    print(f"files={files} dirs={dirs}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
