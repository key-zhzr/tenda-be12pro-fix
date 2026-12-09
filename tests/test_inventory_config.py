#!/usr/bin/env python3
"""Exercise the router inventory resolution and the flash-layout gate with fixture trees."""
import io
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "scripts/inventory-config.py"
LIMITS = ROOT / "scripts/check-image-limits.py"
# Build packages the fixture source tree knows.
SOURCE_PACKAGES = ["firewall", "firewall4", "liblua", "liblua5.4", "libpcre", "libpcre2", "libubus",
                   "libbz2", "odhcpd", "odhcpd-ipv6only", "curl"]


def run(*args):
    return subprocess.run([sys.executable, *map(str, args)], text=True, capture_output=True)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name)
        (self.source / "tmp").mkdir()
        (self.source / "tmp/.packageinfo").write_text(
            "".join(f"Package: {name}\nVersion: 1\n@@\n" for name in SOURCE_PACKAGES))
        self.packages = self.source / "packages.txt"
        self.deselect = self.source / "deselect.txt"
        self.deselect.write_text("# replaced by odhcpd\nodhcpd-ipv6only\n")

    def lists(self, *names):
        self.packages.write_text("# installed on the router\n" + "\n".join(names) + "\n")
        return self.source, self.packages, self.deselect

    def test_abi_suffixes_resolve_to_the_owning_package_only(self):
        result = run(INVENTORY, "select", *self.lists(
            "firewall4", "liblua5.1.5", "liblua5.4-5.4", "libpcre2", "libubus20260628", "libubus20260925",
            "libbz2-1.0", "curl", "odhcpd"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "CONFIG_PACKAGE_curl=y", "CONFIG_PACKAGE_firewall4=y", "CONFIG_PACKAGE_libbz2=y",
            "CONFIG_PACKAGE_liblua=y", "CONFIG_PACKAGE_liblua5.4=y", "CONFIG_PACKAGE_libpcre2=y",
            "CONFIG_PACKAGE_libubus=y", "CONFIG_PACKAGE_odhcpd=y",
            "# CONFIG_PACKAGE_odhcpd-ipv6only is not set"])

    def test_package_missing_from_source_is_named(self):
        result = run(INVENTORY, "select", *self.lists("curl", "uugamebooster", "libgone3"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Not in the source tree: libgone3 uugamebooster", result.stderr)

    def test_configuration_must_keep_every_package_and_drop_deselected(self):
        lists = self.lists("curl", "libubus20260925", "odhcpd")
        config = self.source / ".config"
        config.write_text("CONFIG_PACKAGE_curl=y\nCONFIG_PACKAGE_libubus=y\nCONFIG_PACKAGE_odhcpd=y\n"
                          "# CONFIG_PACKAGE_odhcpd-ipv6only is not set\n")
        self.assertEqual(run(INVENTORY, "verify-config", *lists).returncode, 0)
        config.write_text("CONFIG_PACKAGE_curl=m\nCONFIG_PACKAGE_libubus=y\nCONFIG_PACKAGE_odhcpd=y\n"
                          "CONFIG_PACKAGE_odhcpd-ipv6only=y\n")
        result = run(INVENTORY, "verify-config", *lists)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing from the configuration: curl", result.stderr)
        self.assertIn("Deselected but present in the configuration: odhcpd-ipv6only", result.stderr)

    def test_manifest_accepts_a_newer_abi_and_reports_a_missing_package(self):
        lists = self.lists("curl", "libubus20260925", "liblua5.1.5")
        manifest = self.source / "image.manifest"
        manifest.write_text("curl - 8.24.0-r1\nlibubus20270101 - 2027.01.01~abc-r1\nliblua5.1.5 - 5.1.5-r11\n")
        self.assertEqual(run(INVENTORY, "verify-manifest", *lists, manifest).returncode, 0)
        manifest.write_text("curl - 8.24.0-r1\nliblua5.1.5 - 5.1.5-r11\nodhcpd-ipv6only - 1\n")
        result = run(INVENTORY, "verify-manifest", *lists, manifest)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing from the image: libubus", result.stderr)
        self.assertIn("Deselected but present in the image: odhcpd-ipv6only", result.stderr)


class ImageLimitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.layout = self.dir / "flash-layout.env"
        self.layout.write_text("# fixture\nKERNEL_PARTITION_BYTES=1000\nUBI_LEB_BYTES=100\n"
                               "UBI_VOLUME_LEBS=10\nMIN_ROOTFS_DATA_BYTES=500\n")

    def image(self, kernel, root):
        path = self.dir / "sysupgrade.bin"
        with tarfile.open(path, "w") as archive:
            for name, size in (("CONTROL", 21), ("kernel", kernel), ("root", root)):
                member = tarfile.TarInfo(f"sysupgrade-tenda_be12-pro/{name}")
                member.size = size
                archive.addfile(member, io.BytesIO(bytes(size)))
        with path.open("ab") as trailer:  # sysupgrade metadata follows the archive
            trailer.write(b'{"metadata_version": "1.1"}' + bytes(16))
        return path

    def test_limits_are_inclusive_and_partial_blocks_count_whole(self):
        result = run(LIMITS, self.image(1000, 500), self.layout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("kernel: 1000 of 1000 bytes (0 free)", result.stdout)
        result = run(LIMITS, self.image(1001, 500), self.layout)
        self.assertIn("kernel does not fit its partition", result.stderr)
        self.assertNotEqual(result.returncode, 0)
        result = run(LIMITS, self.image(1000, 501), self.layout)
        self.assertIn("rootfs_data would be too small", result.stderr)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
