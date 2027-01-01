#!/bin/sh
# Build the .rpm, the .deb, the Flatpak and the repositories that update them, into dist/.
#   SIGNING_KEY   file with the private key. Without it nothing is signed: fine for a try, not for a release.
#   SITE          where the repositories will be found
#   SOURCE_DATE_EPOCH   the version's date: building it again then gives the same files, apart from the .rpm's signature
# `make packages` runs it in a container that has the tools.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
site=${SITE:-https://abdallahhadjidj.github.io/satchel}
version=${VERSION:-$(sed -n 's/^version = "\(.*\)"/\1/p' "$here/pyproject.toml")}
dist=$here/dist
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
rm -rf "$dist/repo" "$dist/satchel.rpm" "$dist/satchel.deb"
mkdir -p "$dist/repo/rpm" "$dist/repo/deb"

signed=0
if [ -n "${SIGNING_KEY:-}" ]; then
    export GNUPGHOME="$work/gnupg"
    mkdir -m 700 "$GNUPGHOME"
    gpg --batch --quiet --import "$SIGNING_KEY"
    key=$(gpg --batch --with-colons --list-secret-keys | sed -n 's/^fpr:*\([0-9A-F]*\):/\1/p' | head -1)
    [ "$(gpg --batch --with-colons --show-keys "$here/packaging/satchel.asc" | sed -n 's/^fpr:*\([0-9A-F]*\):/\1/p' | head -1)" = "$key" ] \
        || { echo "SIGNING_KEY doesn't belong to packaging/satchel.asc" >&2; exit 1; }
    signed=1
    export KEY="$key"
fi

"$here/packaging/stage.sh" "$work/common"

# ---- .rpm, for Fedora
cp -a "$work/common" "$work/rpm"
install -Dm644 "$here/packaging/satchel.asc" "$work/rpm/etc/pki/rpm-gpg/RPM-GPG-KEY-satchel"
mkdir -p "$work/rpm/etc/yum.repos.d"
cat > "$work/rpm/etc/yum.repos.d/satchel.repo" <<END
[satchel]
name=Satchel
baseurl=$site/repo/rpm
enabled=1
gpgcheck=1
repo_gpgcheck=1
gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-satchel
skip_if_unavailable=True
metadata_expire=1d
END
rpmbuild -bb --quiet --define "_topdir $work/rpmbuild" --define "version $version" --define "stage $work/rpm" \
    --define "_buildhost satchel" --define "use_source_date_epoch_as_buildtime 1" --define "clamp_mtime_to_source_date_epoch 1" \
    --define "_binary_payload w19.zstdio" "$here/packaging/satchel.spec"
rpm=$dist/repo/rpm/satchel-$version-1.noarch.rpm
cp "$work"/rpmbuild/RPMS/noarch/*.rpm "$rpm"
[ $signed = 0 ] || rpmsign --define "__gpg /usr/bin/gpg" --define "_gpg_name $key" --addsign "$rpm" >/dev/null
createrepo_c --quiet "$dist/repo/rpm"
[ $signed = 0 ] || gpg --batch --yes --armor --detach-sign "$dist/repo/rpm/repodata/repomd.xml"
cp "$rpm" "$dist/satchel.rpm"

# ---- .deb, for Ubuntu, Debian and Mint
cp -a "$work/common" "$work/deb"
mkdir -p "$work/deb/DEBIAN" "$work/deb/usr/share/keyrings" "$work/deb/etc/apt/sources.list.d" "$work/deb/usr/share/doc/satchel"
mv "$work/deb/usr/share/licenses/satchel/LICENSE" "$work/deb/usr/share/doc/satchel/copyright"
rm -r "$work/deb/usr/share/licenses"
gpg --batch --dearmor < "$here/packaging/satchel.asc" > "$work/deb/usr/share/keyrings/satchel.gpg"
chmod 644 "$work/deb/usr/share/keyrings/satchel.gpg"
cat > "$work/deb/etc/apt/sources.list.d/satchel.sources" <<END
Types: deb
URIs: $site/repo/deb
Suites: ./
Signed-By: /usr/share/keyrings/satchel.gpg
END
echo /etc/apt/sources.list.d/satchel.sources > "$work/deb/DEBIAN/conffiles"
sed "s/@VERSION@/$version/; s/@SIZE@/$(du -sk "$work/common" | cut -f1)/" "$here/packaging/deb/control" > "$work/deb/DEBIAN/control"
dpkg-deb --root-owner-group -Zxz --build "$work/deb" "$dist/repo/deb/satchel_${version}_all.deb" >/dev/null
cp "$dist/repo/deb/satchel_${version}_all.deb" "$dist/satchel.deb"
cd "$dist/repo/deb"
apt-ftparchive packages . > Packages
gzip -9kn Packages
apt-ftparchive -o APT::FTPArchive::Release::Origin=Satchel -o APT::FTPArchive::Release::Label=Satchel release . > "$work/Release"
mv "$work/Release" Release
if [ $signed = 1 ]; then
    gpg --batch --yes --clearsign -o InRelease Release
    gpg --batch --yes --armor --detach-sign -o Release.gpg Release
fi
"$here/packaging/flatpak.sh"
echo "dist/: satchel.rpm, satchel.deb, satchel.flatpakref and repo/, version $version$([ $signed = 1 ] || echo ', NOT SIGNED')"
