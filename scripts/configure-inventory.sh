#!/usr/bin/env bash
# Configure an image that contains every package installed on the router.
set -Eeuo pipefail
CONTROL=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
SOURCE=${1:?Usage: configure-inventory.sh SOURCE CONFIG_DIR}
CONFIG_DIR=$(cd -- "${2:?Usage: configure-inventory.sh SOURCE CONFIG_DIR}" && pwd)
INVENTORY=(python3 "$CONTROL/scripts/inventory-config.py")
LISTS=("$CONFIG_DIR/packages.txt" "$CONFIG_DIR/deselect.txt")
cd "$SOURCE"

target_config() {
  cat <<'EOF'
CONFIG_TARGET_mediatek=y
CONFIG_TARGET_mediatek_filogic=y
CONFIG_TARGET_mediatek_filogic_DEVICE_tenda_be12-pro=y
CONFIG_TARGET_ROOTFS_SQUASHFS=y
CONFIG_TARGET_ROOTFS_INITRAMFS=y
CONFIG_IPV6=y
CONFIG_CCACHE=y
EOF
}
build_options() {
  grep -E '^(CONFIG_|# CONFIG_[A-Za-z0-9_]+ is not set$)' "$CONFIG_DIR/options.config"
}

# The first pass builds the package index the apk names are resolved against.
target_config > .config
make defconfig
selection=$("${INVENTORY[@]}" select "$SOURCE" "${LISTS[@]}")
{ target_config; build_options; printf '%s\n' "$selection"; } > .config
make defconfig

for key in TARGET_mediatek_filogic_DEVICE_tenda_be12-pro TARGET_ROOTFS_INITRAMFS IPV6; do
  grep -Fqx "CONFIG_$key=y" .config || { echo "Missing target option: $key" >&2; exit 1; }
done
# defconfig drops the "is not set" line of an option whose dependencies are unmet,
# so a disabled option is checked by its symbol having no value.
while IFS= read -r option; do
  if [[ $option == "# "* ]]; then
    symbol=${option#"# "}
    symbol=${symbol%" is not set"}
    ! grep -q "^$symbol=" .config || { echo "Build option still enabled: $symbol" >&2; exit 1; }
  else
    grep -Fqx -- "$option" .config || { echo "Build option not applied: $option" >&2; exit 1; }
  fi
done < <(build_options)
"${INVENTORY[@]}" verify-config "$SOURCE" "${LISTS[@]}"
./scripts/diffconfig.sh
