#!/bin/sh
# Lay out the files that every Linux package contains.
#   packaging/stage.sh <empty folder> [<prefix>]      the prefix is /usr, or /app in a Flatpak
set -eu
root=$1 prefix=${2:-/usr}
here=$(cd "$(dirname "$0")/.." && pwd)
app=io.github.abdallahhadjidj.Satchel
version=$(sed -n 's/^version = "\(.*\)"/\1/p' "$here/pyproject.toml")
epoch=${SOURCE_DATE_EPOCH:-$(date +%s)}          # so that building a version again gives the same files
lib=$root$prefix/lib/satchel share=$root$prefix/share

mkdir -p "$lib/desktop" "$lib/src" "$share/icons/hicolor/scalable/apps" "$share/applications" "$share/metainfo" "$root$prefix/bin"
cp -r "$here/src/satchel" "$lib/src/"
cp -r "$here"/desktop/*.py "$here/desktop/bridge.js" "$here/desktop/fonts" "$lib/desktop/"
mkdir -p "$lib/desktop/icons"
cp -r "$here/desktop/icons/hicolor" "$lib/desktop/icons/"

# The exact versions in requirements.txt. Without their compiled parts, which are only for speed,
# one package works with every Python and on every processor.
python3 -m pip install --quiet --disable-pip-version-check --no-deps --no-compile --no-warn-script-location --root-user-action=ignore \
    --target "$lib/vendor" -r "$here/requirements.txt"
rm -rf "$lib/vendor/bin" "$lib/vendor/share"
find "$lib" \( -name '*.so' -o -name RECORD -o -name direct_url.json -o -name INSTALLER -o -name REQUESTED \) -delete
find "$lib" -name __pycache__ -prune -exec rm -rf {} +

# Python can't keep its compiled files next to the code there, so they go to the user's cache.
cat > "$root$prefix/bin/satchel" <<END
#!/bin/sh
export PYTHONPYCACHEPREFIX="\${XDG_CACHE_HOME:-\$HOME/.cache}/satchel/python"
exec /usr/bin/python3 -s $prefix/lib/satchel/desktop/satchel_desktop.py "\$@"
END

cp "$here/src/satchel/static/img/favicon.svg" "$share/icons/hicolor/scalable/apps/$app.svg"
for size in 48 128 256; do
    install -Dm644 "$here/desktop/icons/app/$size.png" "$share/icons/hicolor/${size}x$size/apps/$app.png"
done
sed 's|^Exec=.*|Exec=satchel|' "$here/desktop/$app.desktop.in" > "$share/applications/$app.desktop"
sed "s|@VERSION@|$version|; s|@DATE@|$(date -u -d "@$epoch" +%F)|" "$here/packaging/$app.metainfo.xml.in" > "$share/metainfo/$app.metainfo.xml"
install -Dm644 "$here/LICENSE" "$share/licenses/satchel/LICENSE"

find "$root" -type d -exec chmod 755 {} +
find "$root" -type f -exec chmod 644 {} +
chmod 755 "$root$prefix/bin/satchel"
find "$root" -exec touch -h -d "@$epoch" {} +
