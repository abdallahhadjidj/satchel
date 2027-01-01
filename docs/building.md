# How Satchel is built

```text
src/satchel/     shared by every app: lookups, downloads, ZIPs and the pages
android/         the Android app
desktop/         the Linux and Windows apps
packaging/       the Linux packages, the Windows installer and the download page's build
site/            the download page
tools/           a browser preview for working on the pages
tests/
```

An app is a window around the pages in `src/satchel`. It calls `satchel.host.start(folder)`, which starts a server on 127.0.0.1 and returns its address and a session cookie, puts that cookie into its window, and opens the address. The key behind the cookie is new for each launch, so no other program can use the server.

What depends on the device goes through one small bridge, `window.SatchelNative`: saving files, signing in, picking a cookies file and reading the clipboard. `tools/preview.js` lists everything it must provide.

| In `src/satchel` | |
| --- | --- |
| `host.py` | what an app calls: start, sign-ins, gallery-dl updates |
| `security.py`, `web.py`, `app.py` | the session key, headers, logging and setup |
| `links.py` | parsing pasted links |
| `tiktok.py`, `instagram.py`, `avatars.py` | platform lookups |
| `listing.py`, `lookup.py`, `comments.py` | paging, caching and deadlines |
| `resolve.py`, `media.py`, `delivery.py` | finding files and passing them on |
| `library.py`, `exports.py`, `store.py` | the library of links, reading data exports, and the database behind them |
| `reader.py` | reads new links in the background |
| `videos.py` | one shared download for each video that is watched on a computer |
| `archive.py` | ZIP jobs and cache cleanup |
| `routes/`, `templates/`, `static/` | requests and pages |

## Set up

```bash
make install
make test
make preview
```

The preview reads cookies from `data/tiktok_cookies.txt` and `data/instagram_cookies.txt` (Netscape format) if they exist. These files give full access to those accounts: keep them private and out of git.

## Run the Linux app from the source

Needs GTK 4, WebKitGTK 6 and PyGObject, which Fedora Workstation already has.

```bash
make desktop            # run it
make desktop-install    # add it to the app menu; it keeps running from this folder
make packages           # build the .rpm, the .deb and the Flatpak into dist/ (needs podman)
```

## Build the Windows app

On 64-bit Windows, in PowerShell. Every push also builds the installer on GitHub: it is in the run's artifacts.

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1     # dist\satchel-setup.exe; needs Inno Setup 6
dist\windows\python\python.exe dist\windows\desktop\satchel_windows.py   # run it without installing
```

`-AppOnly` stops before the installer. What the last run did is in `%LOCALAPPDATA%\Satchel\satchel.log`.

## Build the Android app

Needs JDK 21, the Android SDK (platform 36) and Python 3.14. By default they are expected in `~/Android/jdk` and `~/Android/Sdk`.

```bash
make apk                # dist/satchel.apk
```

It needs a signing key of your own, named `satchel`, which is read from `~/Android/satchel/signing.properties` (`storeFile=`, `password=`). Keep a backup: Android only installs an update signed with the same key. For the emulator, run `./gradlew assembleDebug -Pabi=x86_64` in `android/`.
