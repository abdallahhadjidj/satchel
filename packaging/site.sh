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
sed -i "s/@VERSION@/$version/" "$out/index.html"
[ ! -d "$here/dist/repo" ] || cp -r "$here/dist/repo" "$out/repo"
[ ! -f "$here/dist/satchel.flatpakref" ] || cp "$here/dist/satchel.flatpakref" "$out/"
touch "$out/.nojekyll"
echo "dist/site: $(du -sh "$out" | cut -f1)"
