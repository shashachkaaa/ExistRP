#!/usr/bin/env python3
"""Normalize unambiguous local native include paths for case-sensitive builds.

Only existing, tracked headers are eligible; system headers, generated
headers and ambiguous names are left untouched. Preserve source bytes.
"""
from collections import defaultdict
from pathlib import Path
import os
import posixpath
import re
import subprocess

root = Path(__file__).resolve().parents[1]
native = "app/src/main/cpp"
samp = native + "/samp"
roots = [samp + s for s in ("", "/util", "/vendor/armhook",
         "/vendor/imgui", "/vendor", "/game/RW", "/game/Core")]
roots += [native + "/opus/include"]
paths = {os.fsdecode(p) for p in subprocess.check_output(
    ["git", "ls-files", "-z", "--", native], cwd=root).split(b"\0") if p}
index = defaultdict(list)
for path in sorted(paths):
    if (root / path).is_file():
        index[path.casefold()].append(path)

include = re.compile(rb'(?m)^([ \t]*(?:\xef\xbb\xbf)?[ \t]*#[ \t]*include[ \t]*)(["<])([^">\r\n]+)([">])')
extensions = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inl"}
changed = 0
for path in sorted(paths):
    if not path.startswith(samp + "/") or Path(path).suffix.lower() not in extensions:
        continue
    file = root / path
    if not file.is_file():
        continue
    before = file.read_bytes()
    def normalize(match):
        if (match[2], match[4]) not in ((b'"', b'"'), (b'<', b'>')):
            return match[0]
        try:
            name = match[3].decode("ascii")
        except UnicodeDecodeError:
            return match[0]
        if name.startswith("/") or "\\" in name:
            return match[0]
        dirs = ([posixpath.dirname(path)] if match[2] == b'"' else []) + roots
        candidates = [(d, posixpath.normpath(posixpath.join(d, name))) for d in dirs]
        if any((root / p).is_file() for _, p in candidates):
            return match[0]
        matches = [(d, target) for d, p in candidates for target in index.get(p.casefold(), [])]
        if len({target for _, target in matches}) != 1:
            return match[0]
        directory, target = matches[0]
        replacement = posixpath.relpath(target, directory)
        print(f"{path}: {name} -> {replacement}")
        return match[1] + match[2] + replacement.encode("ascii") + match[4]
    after = include.sub(normalize, before)
    if after != before:
        file.write_bytes(after)
        changed += 1
print(f"Normalized include case in {changed} source files.")
