#!/usr/bin/env bash
# Merge an OpenWrt main revision that ImmortalWrt has not merged yet.
set -Eeuo pipefail
SOURCE=${1:?Usage: merge-openwrt.sh SOURCE OPENWRT_REF}
OPENWRT_REF=${2:?Usage: merge-openwrt.sh SOURCE OPENWRT_REF}
# Conflicts in targets this build does not use; the ImmortalWrt side is kept.
KEEP_OURS=(target/linux/sunxi/Makefile)
IDENTITY=(-c user.name=be12pro-build -c user.email=be12pro-build@users.noreply.github.com)
cd "$SOURCE"

git fetch --no-tags https://github.com/openwrt/openwrt.git "$OPENWRT_REF"
if ! git "${IDENTITY[@]}" merge --no-edit FETCH_HEAD; then
  mapfile -t conflicts < <(git diff --name-only --diff-filter=U)
  [ "${#conflicts[@]}" -gt 0 ] || { echo "Merge failed without conflicts" >&2; exit 1; }
  for path in "${conflicts[@]}"; do
    [[ " ${KEEP_OURS[*]} " == *" $path "* ]] || { echo "Unexpected merge conflict: $path" >&2; exit 1; }
  done
  git checkout --ours -- "${conflicts[@]}"
  git add -- "${conflicts[@]}"
  git "${IDENTITY[@]}" commit --no-edit
fi
git log -1 --format='Merged tree: %H %s'
grep -E '^PKG_SOURCE_(DATE|VERSION)' package/kernel/mt76/Makefile
