#!/usr/bin/env python3
"""Turn the package names installed on the router into build configuration.

apk names carry the library ABI version (libubus20260925, liblua5.4-5.4) that
the build system leaves out of its package names.  Names are resolved against
the package index of the prepared source tree, so a package renamed or removed
upstream fails the build early instead of silently missing from the image.
"""
import argparse
import re
import sys
from pathlib import Path

ABI_SUFFIX = re.compile(r"-?[0-9][0-9.]*$")


def read_names(path):
    lines = (line.split("#", 1)[0].strip() for line in Path(path).read_text().splitlines())
    return [line for line in lines if line]


def known_packages(source):
    index = Path(source, "tmp/.packageinfo").read_text(errors="replace")
    return set(re.findall(r"^Package: (\S+)$", index, re.M))


def resolve(name, known):
    """Return the build package for an apk name, or None when the source has none."""
    while name not in known:
        shorter = ABI_SUFFIX.sub("", name)
        if shorter in ("", name):
            return None
        name = shorter
    return name


def required_packages(source, wanted):
    known = known_packages(source)
    resolved = {name: resolve(name, known) for name in read_names(wanted)}
    missing = sorted(name for name, package in resolved.items() if package is None)
    if missing:
        sys.exit("Not in the source tree: " + " ".join(missing))
    return known, sorted(set(resolved.values()))


def report(dropped, kept, where):
    if dropped:
        print(f"Missing from {where}: " + " ".join(dropped), file=sys.stderr)
    if kept:
        print(f"Deselected but present in {where}: " + " ".join(kept), file=sys.stderr)
    if dropped or kept:
        sys.exit(1)
    print(f"Inventory matches {where}")


def select(args):
    _, packages = required_packages(args.source, args.packages)
    for package in packages:
        print(f"CONFIG_PACKAGE_{package}=y")
    for package in read_names(args.deselect):
        print(f"# CONFIG_PACKAGE_{package} is not set")


def verify_config(args):
    _, packages = required_packages(args.source, args.packages)
    config = set(Path(args.source, ".config").read_text().splitlines())
    dropped = [package for package in packages if f"CONFIG_PACKAGE_{package}=y" not in config]
    kept = [package for package in read_names(args.deselect) if f"CONFIG_PACKAGE_{package}=y" in config]
    report(dropped, kept, "the configuration")


def verify_manifest(args):
    known, packages = required_packages(args.source, args.packages)
    lines = Path(args.manifest).read_text().splitlines()
    installed = {line.split(" - ", 1)[0] for line in lines if line.strip()}
    built = {resolve(name, known) for name in installed}
    dropped = [package for package in packages if package not in built]
    kept = [package for package in read_names(args.deselect) if package in installed]
    report(dropped, kept, "the image")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name, handler in (("select", select), ("verify-config", verify_config), ("verify-manifest", verify_manifest)):
        command = commands.add_parser(name)
        command.add_argument("source", help="prepared source tree (after make defconfig)")
        command.add_argument("packages", help="file with the apk names the image must contain")
        command.add_argument("deselect", help="file with default packages the image must not contain")
        if name == "verify-manifest":
            command.add_argument("manifest", help="image manifest written by the build")
        command.set_defaults(handler=handler)
    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
