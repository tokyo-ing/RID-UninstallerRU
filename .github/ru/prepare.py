"""Prepare the Russian client from a pinned stable upstream commit, without running it."""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = "60c4128a9684484f27925bca45d0aea971a262f9"
UI = Path("client/crates/rid-app/ui/src")
REMOTE = "https://github.com/Buggo404/RID-Uninstaller.git"


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8").strip()


def dictionary(source, name):
    block = re.search(r"^const " + name + r"[^=\n]*= \{\n(.*?)^\};", source, re.M | re.S)
    if not block:
        raise ValueError(f"Unknown dictionary format: {name}")
    result = {}
    for line in block[1].splitlines():
        if not line.strip() or line.strip().startswith("//"):
            continue
        entry = json.loads("{" + line.strip().removesuffix(",") + "}")
        if len(entry) != 1 or result.keys() & entry.keys():
            raise ValueError(line)
        result.update(entry)
    return result


def translate(old, new, ru):
    result, missing = {}, []
    for key, text in new.items():
        value = ru.get(key)
        if not value or old.get(key) != text or value.count("%s") != text.count("%s"):
            missing.append(key)
            value = text
        result[key] = value
    if len(missing) == len(new):
        raise ValueError("No matching translations")
    return result, missing


def prepare(sha, tag):
    if not re.fullmatch(r"[a-f0-9]{40}", sha) or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Invalid version")
    if git("status", "--porcelain", "--", "client"):
        raise ValueError("Use a clean checkout")
    if sha != BASE:
        git("fetch", "--no-tags", "--depth=1", REMOTE, sha)
    if git("ls-tree", "-r", sha, "client").splitlines() == [] or any(
        not line.startswith(("100644 ", "100755 ")) for line in git("ls-tree", "-r", sha, "client").splitlines()
    ):
        raise ValueError("Unexpected client tree")
    git("restore", "--source", sha, "--staged", "--worktree", "--", "client")
    config = json.loads((UI.parents[1] / "tauri.conf.json").read_text("utf-8"))
    if config["version"] != tag[1:]:
        raise ValueError("Version mismatch")
    for filename in ["App.vue", "PrefsDialog.vue", "prefs.ts", "i18n.ts"]:
        path = UI / filename
        base = git("show", f"{BASE}:{path.as_posix()}") + "\n"
        fork = git("show", f"HEAD:{path.as_posix()}") + "\n"
        current = path.read_text("utf-8")
        if filename == "i18n.ts":
            values, missing = translate(dictionary(fork, "en"), dictionary(current, "en"), dictionary(fork, "ru"))
            body = "".join(f'  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},\n' for k, v in values.items())
            fork = re.sub(r"(?ms)(^const ru[^\n]+\n).*?(?=^\};)", lambda m: m[1]+body, fork, count=1)
            print(f"{len(values)-len(missing)} translated. English fallback: {missing}")
        with tempfile.TemporaryDirectory() as tmp:
            inputs = [Path(tmp) / s for s in ("upstream", "base", "fork")]
            for f, data in zip(inputs, (current, base, fork)):
                f.write_text(data, encoding="utf-8", newline="\n")
            merged = git("merge-file", "-p", *inputs) + "\n"
        if filename == "i18n.ts" and dictionary(merged, "ru") != values:
            raise ValueError("Translation merge failed")
        path.write_text(merged, encoding="utf-8", newline="\n")
    git("add", "-u", "--", "client")
    print(git("write-tree"))


if __name__ == "__main__":
    prepare(*sys.argv[1:])
