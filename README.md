# <img src="docs/logo/icon.png" width="40" alt=""> Satchel

View and save media from TikTok and Instagram, on Android, Windows and Linux. Everything runs on your own device: no server, no ads, no tracking.

<p>
  <img src="docs/images/linux-profile.png" width="74%" alt="A TikTok profile in the Linux app: picture, numbers and bio above a grid of videos">
  <img src="docs/images/android-profile.png" width="21%" alt="The same profile in the Android app">
</p>

**[Download](https://abdallahhadjidj.github.io/satchel/)** · [Android](#android) · [Windows](#windows) · [Linux](#linux) · [Use it responsibly](#use-it-responsibly) · [Changelog](CHANGELOG.md)

## What it does

- Look up a hashtag on Instagram, such as `#space`, or several at once: `#space #mars`.
- Look up a profile: posts, stories and Instagram highlights on one page. A ring around the picture means there are stories; tap it to play them.
- Open a link to a post, reel, story or highlight, or share one to Satchel from another app.
- Save single files, whole carousels, sounds or a selection to your gallery, or a ZIP of a profile.
- Read captions and comments.
- Save a screenshot of a video, in its full size and without loss (PNG): the camera button, or `S` on a computer.
- Keep links to posts in a library with collections and search, and add your saved and liked posts to it.

<p>
  <img src="docs/images/linux-post.png" width="74%" alt="An open video in the Linux app, with its caption and numbers">
  <img src="docs/images/android-post.png" width="21%" alt="The same video in the Android app">
</p>

## Use it responsibly

- Save only what you own or are allowed to save. What people post belongs to them: ask before you share it again, and give credit.
- Don't use it to follow somebody against their will. Satchel shows only what your own account can see, and doesn't open private accounts.
- The platforms' terms may not allow saving media this way, and heavy use can get an account limited or locked. That is your own risk.
- Your sign-in stays on your device and is sent only to its platform. Never give your cookies to anyone.

Satchel is not affiliated with TikTok or Instagram.

## Android

Needs Android 7 or newer on a 64-bit phone. [Download the APK](https://github.com/abdallahhadjidj/satchel/releases/latest/download/satchel.apk) and open it on the phone; Android asks once whether to allow apps from there. If it says that the developer isn't verified, [the page explains what to do](https://abdallahhadjidj.github.io/satchel/#unverified).

TikTok works without an account. For Instagram, open **Accounts** and sign in on its own page. The session stays on the phone.

**Accounts → Update** says when there is a newer Satchel. It also fetches a newer gallery-dl, which usually helps when lookups stop working because a platform changed something.

## Windows

Needs Windows 10 or 11, 64-bit; so far it has been tested on 11. [Download the installer](https://github.com/abdallahhadjidj/satchel/releases/latest/download/satchel-setup.exe) and open it; it installs for you only and needs no administrator. Satchel isn't signed yet, so Edge may hold the download back (**···** → **Keep**, then the small arrow beside **Delete** → **Keep anyway**) and Windows may warn when you open it (**More info** → **Run anyway**). [The page says more about that](https://abdallahhadjidj.github.io/satchel/#unsigned).

TikTok works without an account. For Instagram, open **Accounts → Import cookies.txt** and choose the file exported from your browser. It is kept in `%LOCALAPPDATA%\Satchel`, and saved media goes to `Downloads\Satchel`.

**Accounts → Update** says when there is a newer Satchel and installs it. Removing Satchel in the Windows settings asks whether to delete your library and sign-ins, too.

## Linux

| | |
| --- | --- |
| Fedora 44 or newer | [Download the .rpm](https://github.com/abdallahhadjidj/satchel/releases/latest/download/satchel.rpm) and open it |
| Ubuntu 24.04, Debian 13, Mint 22 or newer | [Download the .deb](https://github.com/abdallahhadjidj/satchel/releases/latest/download/satchel.deb) and open it |
| Any other distro, with Flatpak | The command below |

```bash
flatpak install --from https://abdallahhadjidj.github.io/satchel/satchel.flatpakref
```

All three also add Satchel's own package repository, so updates come with the rest of the system.

Open **Accounts → Import cookies.txt** and choose the files exported from your browser. They are kept in `~/.local/share/satchel` (the Flatpak has its own folder, `~/.var/app/io.github.abdallahhadjidj.Satchel`), and saved media goes to `Downloads/Satchel`.

### Library

**Library**, in the sidebar on a computer and behind the bookmark at the top on Android, is for posts you want to find again. It keeps the link, what the post says and a small picture, and downloads nothing else.

- **Save a post:** on Android, open it and tap the bookmark, or hold posts to select several and tap **Library**. On a computer, right-click it on a profile and choose **Save to library…**, use the same button in an open post, or select several posts and use **To library…**.
- **Add links:** paste text with post links, or choose the data export you can ask TikTok and Instagram for (JSON is best). Satchel finds the saved, liked and favourite posts in it, and reads them one at a time. A long list takes hours, and goes on in the background.
- **Collections** sort the posts. A post can be in several.
- **Search** covers captions, sounds, places, names and dates, and works without internet. Opening a post needs internet, and **Save** there downloads its files.
- Posts that were deleted online are marked, in the library. Satchel marks one only if the platform says that it doesn't exist.

Links, captions and collections are in `~/.local/share/satchel/data/library.db`, the pictures in `library/` next to it (`%LOCALAPPDATA%\Satchel\data` on Windows). The Android app keeps its own library on the phone; they are not synced. It reads new links while the app is open.

## How it is built

```text
src/satchel/     shared by every app: lookups, downloads, ZIPs and the pages
android/       the Android app
desktop/       the Linux and Windows apps
packaging/     the Linux packages, the Windows installer and the download page's build
site/          the download page
tools/         a browser preview for working on the pages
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

## Work on it

```bash
make install
make test
make preview
```

The preview reads cookies from `data/tiktok_cookies.txt` and `data/instagram_cookies.txt` (Netscape format) if they exist. These files give full access to those accounts: keep them private and out of git.

### Run the Linux app from the source

Needs GTK 4, WebKitGTK 6 and PyGObject, which Fedora Workstation already has.

```bash
make desktop            # run it
make desktop-install    # add it to the app menu; it keeps running from this folder
make packages           # build the .rpm, the .deb and the Flatpak into dist/ (needs podman)
```

### Build the Windows app

On 64-bit Windows, in PowerShell. Every push also builds the installer on GitHub: it is in the run's artifacts.

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1     # dist\satchel-setup.exe; needs Inno Setup 6
dist\windows\python\python.exe dist\windows\desktop\satchel_windows.py   # run it without installing
```

`-AppOnly` stops before the installer. What the last run did is in `%LOCALAPPDATA%\Satchel\satchel.log`.

### Build the Android app

Needs JDK 21, the Android SDK (platform 36) and Python 3.14. By default they are expected in `~/Android/jdk` and `~/Android/Sdk`.

```bash
make apk                # dist/satchel.apk
```

It needs a signing key of your own, named `satchel`, which is read from `~/Android/satchel/signing.properties` (`storeFile=`, `password=`). Keep a backup: Android only installs an update signed with the same key. For the emulator, run `./gradlew assembleDebug -Pabi=x86_64` in `android/`.

[Contributing](CONTRIBUTING.md) says what helps, and [Security](SECURITY.md) how to report a problem privately.

## License

[GPL, version 2](LICENSE). Satchel stands on [gallery-dl](https://github.com/mikf/gallery-dl), which reads the platforms and has the same license. The Android app contains Python through [Chaquopy](https://chaquo.com/chaquopy/), and the Windows app [Python](https://www.python.org/), [Python.NET](https://pythonnet.github.io/) and Microsoft's WebView2 library. The fonts, [Inter](src/satchel/static/fonts/OFL-Inter.txt) and [JetBrains Mono](src/satchel/static/fonts/OFL-JetBrainsMono.txt), have the SIL Open Font License.
