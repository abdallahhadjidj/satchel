#!/bin/sh
# Build the Flatpak repository and satchel.flatpakref into dist/. Settings as in build.sh, which runs this last.
# Nothing has to be compiled, so Flatpak's own tools do it without an SDK.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
site=${SITE:-https://abdallahhadjidj.github.io/satchel}
app=io.github.abdallahhadjidj.Satchel
runtime=51                      # GNOME's; a new one comes every half year, and each lasts about a year
dist=$here/dist
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
rm -rf "$dist/repo/flatpak" "$dist/satchel.flatpakref"
mkdir -p "$dist/repo"

mkdir -p "$work/app/files" "$work/app/var"
"$here/packaging/stage.sh" "$work/stage" /app
cp -a "$work/stage/app/." "$work/app/files/"
# What software centres show about it
appstreamcli compose --prefix=/ --origin=$app --components=$app --result-root="$work/app/files" \
    --data-dir="$work/app/files/share/app-info/xmls" --icons-dir="$work/app/files/share/app-info/icons/flatpak" \
    "$work/app/files" >"$work/compose.log" 2>&1 || { cat "$work/compose.log" >&2; exit 1; }
# The key is in GNUPGHOME when build.sh has one.
sign=
[ -z "${KEY:-}" ] || sign="--gpg-sign=$KEY"
for arch in x86_64 aarch64; do
    cp -a "$work/app" "$work/$arch"
    # What `flatpak build-init` writes; that command wants the SDK installed.
    cat > "$work/$arch/metadata" <<END
[Application]
name=$app
runtime=org.gnome.Platform/$arch/$runtime
sdk=org.gnome.Sdk/$arch/$runtime
END
    flatpak build-finish "$work/$arch" --command=satchel \
        --share=network --share=ipc --socket=wayland --socket=fallback-x11 --socket=pulseaudio --device=dri \
        --filesystem=xdg-download >/dev/null
    flatpak build-export --arch=$arch --disable-sandbox --no-update-summary --timestamp="$(date -u -d "@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%FT%TZ)" $sign "$dist/repo/flatpak" "$work/$arch" stable >/dev/null
done
flatpak build-update-repo --title=Satchel --default-branch=stable --generate-static-deltas $sign "$dist/repo/flatpak" >/dev/null

cat > "$dist/satchel.flatpakref" <<END
[Flatpak Ref]
Name=$app
Branch=stable
Title=Satchel
Url=$site/repo/flatpak
Homepage=$site/
SuggestRemoteName=satchel
RuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo
IsRuntime=false
END
[ -z "${KEY:-}" ] || echo "GPGKey=$(gpg --batch --export "$KEY" | base64 -w0)" >> "$dist/satchel.flatpakref"
