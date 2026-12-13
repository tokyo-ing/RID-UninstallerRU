import json
import os
import re
import subprocess


def api(endpoint):
    return json.loads(subprocess.check_output(["gh", "api", "--paginate", "--slurp", endpoint]))


def versions(repo):
    for page in api(f"repos/{repo}/releases?per_page=100"):
        for r in page:
            if not r["draft"] and not r["prerelease"]:
                yield r["tag_name"]


repo = os.environ["GITHUB_REPOSITORY"]
upstream = "Buggo404/RID-Uninstaller"
requested = os.environ.get("REQUESTED", "")
published = set(versions(repo))
candidates = {}
for tag in versions(upstream):
    if re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        version = tuple(map(int, tag[1:].split(".")))
        if version > (0, 1, 8) and tag + "-ru" not in published:
            candidates[version] = tag
test = os.environ["GITHUB_EVENT_NAME"] == "push" or requested == "v0.1.8"
if test:
    tag = "v0.1.8"
elif candidates:
    tag = candidates[min(candidates)]
    if requested and requested != tag:
        raise SystemExit(f"Next pending release is {tag}, not {requested}")
else:
    print("No pending releases")
    raise SystemExit(0)
refs = subprocess.check_output(["git", "ls-remote", f"https://github.com/{upstream}.git",
                                f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"], text=True)
refs = {ref: sha for sha, ref in (line.split() for line in refs.splitlines())}
sha = refs.get(f"refs/tags/{tag}^{{}}", refs[f"refs/tags/{tag}"])
if test and sha != "60c4128a9684484f27925bca45d0aea971a262f9":
    raise ValueError("Unexpected baseline")
with open(os.environ["GITHUB_OUTPUT"], "a") as out:
    print(f"tag={tag}\nsha={sha}\npublish={str(not test).lower()}", file=out)
print(tag, sha, "test" if test else "release")
