#!/usr/bin/env python3
"""Fail when a sysupgrade image does not fit the router's flash layout.

The image build has no size check for this board, and sysupgrade writes the
kernel to a fixed partition: an oversized kernel must never reach the router.
"""
import math
import sys
import tarfile
from pathlib import Path


def read_layout(path):
    lines = (line.strip() for line in Path(path).read_text().splitlines())
    pairs = (line.split("=", 1) for line in lines if line and not line.startswith("#"))
    return {key: int(value) for key, value in pairs}


def main(image, layout_path):
    layout = read_layout(layout_path)
    with tarfile.open(image) as archive:
        sizes = {Path(member.name).name: member.size for member in archive.getmembers() if member.isfile()}
    kernel, root = sizes["kernel"], sizes["root"]
    leb = layout["UBI_LEB_BYTES"]
    rootfs_data = (layout["UBI_VOLUME_LEBS"] - math.ceil(root / leb)) * leb
    partition = layout["KERNEL_PARTITION_BYTES"]
    print(f"kernel: {kernel} of {partition} bytes ({partition - kernel} free)")
    print(f"rootfs: {root} bytes, leaving {rootfs_data} bytes for rootfs_data "
          f"(minimum {layout['MIN_ROOTFS_DATA_BYTES']})")
    failures = []
    if kernel > partition:
        failures.append("kernel does not fit its partition")
    if rootfs_data < layout["MIN_ROOTFS_DATA_BYTES"]:
        failures.append("rootfs_data would be too small")
    if failures:
        sys.exit("; ".join(failures))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: check-image-limits.py SYSUPGRADE_IMAGE FLASH_LAYOUT")
    main(sys.argv[1], sys.argv[2])
