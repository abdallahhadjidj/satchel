# Built by packaging/build.sh, which lays the files out first and passes `version` and `stage`.
Name:           satchel
Version:        %{version}
Release:        1
Summary:        Save TikTok and Instagram media
License:        GPL-2.0-only
URL:            https://abdallahhadjidj.github.io/satchel/
BuildArch:      noarch
# The Python packages it brings along aren't offered to other packages.
AutoReqProv:    no
Requires:       python3 >= 3.12
Requires:       python3-gobject
Requires:       gtk4
Requires:       webkitgtk6.0
Requires:       hicolor-icon-theme
Recommends:     gstreamer1-plugins-good
Recommends:     gstreamer1-plugins-bad-free
Recommends:     gstreamer1-plugin-openh264
Recommends:     gstreamer1-plugin-libav

%global __os_install_post %{nil}

%description
View and save media from TikTok and Instagram: profiles, posts, stories and
highlights, single files or a ZIP of a profile, and a library of links.
Everything runs on your own computer.

Installing it also adds Satchel's package repository, so that it is updated
with the rest of the system.

%install
cp -a %{stage}/. %{buildroot}/

%files
%license /usr/share/licenses/satchel
%config(noreplace) /etc/yum.repos.d/satchel.repo
/etc/pki/rpm-gpg/RPM-GPG-KEY-satchel
/usr/bin/satchel
/usr/lib/satchel
/usr/share/applications/*.desktop
/usr/share/icons/hicolor/*/apps/*
/usr/share/metainfo/*.xml
