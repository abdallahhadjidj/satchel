#!/bin/sh
# Put the landing page together in dist/site, with the update repositories that build.sh and flatpak.sh made.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
out=$here/dist/site
version=${VERSION:-$(sed -n 's/^version = "\(.*\)"/\1/p' "$here/pyproject.toml")}
rm -rf "$out"
mkdir -p "$out/images" "$out/fonts"
cp -r "$here"/site/. "$out/"
cp "$here"/docs/images/*.png "$here/docs/logo/satchel-logo-white.svg" "$here/src/satchel/static/img/favicon.svg" "$out/images/"
for font in inter-latin.woff2 jetbrains-mono-latin.woff2 OFL-Inter.txt OFL-JetBrainsMono.txt; do cp "$here/src/satchel/static/fonts/$font" "$out/fonts/"; done
# Browsers keep a file for a while: a new address for each new style and script, or the new page would get the old ones
for file in style.css page.js; do
    sed -i "s/\"$file\"/\"$file?$(sha256sum "$out/$file" | cut -c1-10)\"/" "$out/index.html" "$out/privacy.html"
done
size() {          # of a file, or of that many bytes: 27 MB, 1.8 MB
    bytes=$1; [ ! -f "$1" ] || bytes=$(stat -c %s "$1")
    case $bytes in ''|*[!0-9]*) echo "a few MB" ;; *) awk -v b="$bytes" 'BEGIN { m = b / 1e6; printf(m < 10 ? "%.1f MB" : "%.0f MB", m) }' ;; esac
}
sed -i "s/@VERSION@/$version/; s/@APK_SIZE@/$(size "${APK_SIZE:-$here/dist/satchel.apk}")/
    s/@SETUP_SIZE@/$(size "${SETUP_SIZE:-$here/dist/satchel-setup.exe}")/
    s/@RPM_SIZE@/$(size "$(ls "$here"/dist/repo/rpm/*.rpm 2>/dev/null | head -1)")/
    s/@DEB_SIZE@/$(size "$(ls "$here"/dist/repo/deb/*.deb 2>/dev/null | head -1)")/" "$out/index.html"
[ ! -d "$here/dist/repo" ] || cp -r "$here/dist/repo" "$out/repo"
[ ! -f "$here/dist/satchel.flatpakref" ] || cp "$here/dist/satchel.flatpakref" "$out/"
touch "$out/.nojekyll"
echo "dist/site: $(du -sh "$out" | cut -f1)"
