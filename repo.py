#!/usr/bin/env python3
"""Steps of the publish workflow.

  repo.py plan                 print the missing builds as JSON (file names of the pool on stdin)
  repo.py superseded <new>...  print the pool files replaced by the new ones (file names of the pool on stdin)
  repo.py build <pool> <site>  create the signed repository from the packages in <pool>
"""
import gzip
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CONFIG = json.loads((Path(__file__).parent / "config.json").read_text())
SUITES = CONFIG["suites"]
ARCHITECTURES = list(CONFIG["runners"])


def run(*command, **options):
    return subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True, **options).stdout


def file_name(package, version, architecture):
    # release assets cannot contain "~"; apt reads the real version from the package
    return f"{package}_{version}_{architecture}.deb".replace("~", ".")


def suite_of(name):
    """The suite for which the file was built, None = usable in all suites."""
    version = name.split("_")[1]
    return next((s for s, suite in SUITES.items() if version.endswith("." + suite["suffix"])), None)


def plan(pool):
    builds = []
    for package in CONFIG["packages"]:
        with tempfile.TemporaryDirectory() as source:
            run("git", "clone", "--quiet", "--depth=1", "--branch", package["branch"], package["repository"], source)
            commit = run("git", "-C", source, "log", "-1", "--format=%H").strip()
            revtime = run("git", "-C", source, "log", "-1", "--format=%cd", "--date=format-local:%Y%m%d%H%M",
                          env={"TZ": "UTC", "PATH": "/usr/bin:/bin"}).strip()
            changelog = (Path(source) / "debian/changelog").read_text()
        # same version scheme as the Launchpad recipes: {debupstream}-0~{revtime}
        upstream = re.match(r"\S+ \((.+?)(-[^-]*)?\)", changelog)[1]
        version = f"{upstream}-0~{revtime}"
        if package["architecture"] == "all":
            # one build for all suites, made on the oldest system
            targets = [(next(iter(SUITES)), "all", version)]
        else:
            targets = [(suite, architecture, f"{version}~{SUITES[suite]['suffix']}")
                       for suite in SUITES for architecture in ARCHITECTURES]
        for suite, architecture, version in targets:
            if file_name(package["name"], version, architecture) not in pool:
                builds.append({
                    "name": package["name"], "repository": package["repository"], "commit": commit,
                    "version": version, "suite": suite, "architecture": architecture,
                    "image": SUITES[suite]["image"],
                    "runner": CONFIG["runners"].get(architecture, CONFIG["runners"]["amd64"]),
                })
    return builds


def superseded(pool, new):
    def key(name):
        package, _, architecture = name.split("_")
        return package, suite_of(name), architecture
    replaced = {key(name) for name in new}
    return [name for name in pool if name not in new and key(name) in replaced]


def build(pool, site):
    packages = sorted(pool.glob("*.deb"))
    if not packages:
        sys.exit("No packages in the pool")
    public_key = run("gpg", "--batch", "--armor", "--export")
    if not public_key:
        sys.exit("No signing key")
    signed_by = "\n".join(" " + (line or ".") for line in public_key.splitlines())

    for suite in SUITES:
        directory = site / "pool" / suite
        directory.mkdir(parents=True)
        for package in packages:
            if suite_of(package.name) in (None, suite):
                shutil.copy(package, directory)
        dist = site / "dists" / suite
        for architecture in ARCHITECTURES:
            index = run("apt-ftparchive", "--arch", architecture, "packages", f"pool/{suite}", cwd=site)
            binary = dist / "main" / f"binary-{architecture}"
            binary.mkdir(parents=True)
            (binary / "Packages").write_text(index)
            (binary / "Packages.gz").write_bytes(gzip.compress(index.encode(), mtime=0))
        fields = {"Origin": "Lamarqe", "Label": "Lamarqe", "Suite": suite, "Codename": suite,
                  "Architectures": " ".join(ARCHITECTURES), "Components": "main"}
        options = [f"-oAPT::FTPArchive::Release::{name}={value}" for name, value in fields.items()]
        release = run("apt-ftparchive", *options, "release", str(dist))
        run("gpg", "--batch", "--clearsign", "--digest-algo", "SHA512", "-o", str(dist / "InRelease"), input=release)
        # contains the public key, so this is the only file needed on the computer of the user
        (site / f"{suite}.sources").write_text(
            f"Types: deb\nURIs: {CONFIG['url']}\nSuites: {suite}\nComponents: main\n"
            f"Signed-By:\n{signed_by}\n")

    systems = "".join(f"<li>{html.escape(suite['system'])}</li>" for suite in SUITES.values())
    names = "".join(f'<li><a href="{html.escape(p["repository"])}">{html.escape(p["name"])}</a></li>'
                    for p in CONFIG["packages"])
    (site / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>apt repository</title>
<h1>apt repository</h1>
<pre>. /etc/os-release
sudo curl -fo /etc/apt/sources.list.d/lamarqe.sources {CONFIG['url']}$VERSION_CODENAME.sources
sudo apt update</pre>
<h2>Packages</h2><ul>{names}</ul>
<h2>Systems (amd64, arm64)</h2><ul>{systems}</ul>
</html>
""")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["plan"]:
            print(json.dumps(plan(sys.stdin.read().split())))
        case ["superseded", *new] if new:
            print("\n".join(superseded(sys.stdin.read().split(), new)))
        case ["build", pool, site]:
            build(Path(pool), Path(site))
        case _:
            sys.exit(__doc__)
