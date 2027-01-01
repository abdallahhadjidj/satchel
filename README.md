# <img src="docs/logo/icon.png" width="40" alt=""> Satchel

View and save media from TikTok and Instagram, on Android, Windows and Linux. Everything runs on your own device: no server, no ads, no tracking.

**[Download](https://satchelapp.github.io/satchel/)** · [Library](docs/library.md) · [Privacy](https://satchelapp.github.io/satchel/privacy.html) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

<p>
  <img src="docs/images/linux-profile.png" width="74%" alt="A TikTok profile in the Linux app: picture, numbers and bio above a grid of videos">
  <img src="docs/images/android-profile.png" width="21%" alt="The same profile in the Android app">
</p>

## What it does

- **Profiles:** posts, stories and Instagram highlights on one page.
- **Links:** open a post, reel, story or highlight, or share one to Satchel from another app on Android.
- **Saving:** single files, whole carousels, sounds, a selection, or a ZIP of a profile.
- **Screenshots of videos:** in full size and without loss, as a PNG.
- **Captions and comments**, and **hashtags on Instagram**, several at once if you like: `#space #mars`.
- **[A library](docs/library.md)** of links to posts, with collections and search. It can read your saved and liked posts from TikTok's and Instagram's data exports.

<p>
  <img src="docs/images/linux-post.png" width="74%" alt="An open video in the Linux app, with its caption and numbers">
  <img src="docs/images/android-post.png" width="21%" alt="The same video in the Android app">
</p>

## Download

| | Needs | Get it | Updates |
| --- | --- | --- | --- |
| **Android** | Android 7 or newer, 64-bit | [APK](https://github.com/satchelapp/satchel/releases/latest/download/satchel.apk) | **Accounts → Update** |
| **Windows** | Windows 10 or 11, 64-bit; tested on 11 | [Installer](https://github.com/satchelapp/satchel/releases/latest/download/satchel-setup.exe) | **Accounts → Update** |
| **Fedora** | 44 or newer | [.rpm](https://github.com/satchelapp/satchel/releases/latest/download/satchel.rpm) | With the system |
| **Ubuntu, Debian, Mint** | 24.04, 13, 22 or newer | [.deb](https://github.com/satchelapp/satchel/releases/latest/download/satchel.deb) | With the system |
| **Other Linux** | Flatpak | The command below | With your other Flatpaks |

```bash
flatpak install --from https://satchelapp.github.io/satchel/satchel.flatpakref
```

Android and Windows may warn about Satchel, because it isn't registered with Google and isn't signed for Windows yet. The download page says what to do on [Android](https://satchelapp.github.io/satchel/#android-help) and on [Windows](https://satchelapp.github.io/satchel/#windows-help).

**TikTok** works without an account. **Instagram** needs yours, under **Accounts**: on Android you sign in on its own page, and on a computer you import a cookies.txt file from your browser. Saved media goes to your gallery on Android, and to `Downloads/Satchel` on a computer.

If lookups stop working, a platform has probably changed something. Press **Accounts → Update**: on every system it also fetches a newer gallery-dl, which usually repairs that.

## Use it responsibly

- Save only what you own or are allowed to save. What people post belongs to them: ask before you share it again, and give credit.
- Don't use it to follow somebody against their will. Satchel shows only what your own account can see, and doesn't open private accounts.
- The platforms' terms may not allow saving media this way, and heavy use can get an account limited or locked. That is your own risk.
- Your sign-in stays on your device and is sent only to its platform. Never give your cookies to anyone.

Satchel is not affiliated with TikTok or Instagram.

## Help out

Bug reports, fixes and ideas are welcome: [Contributing](CONTRIBUTING.md) says how, and [How Satchel is built](docs/building.md) explains the code and how to run it. Please report security problems [privately](SECURITY.md).

## License

[GPL, version 2](LICENSE). Satchel stands on [gallery-dl](https://codeberg.org/mikf/gallery-dl), which reads the platforms and has the same license. The Android app contains Python through [Chaquopy](https://chaquo.com/chaquopy/), and the Windows app [Python](https://www.python.org/), [Python.NET](https://pythonnet.github.io/) and Microsoft's WebView2 library. The fonts, [Inter](src/satchel/static/fonts/OFL-Inter.txt) and [JetBrains Mono](src/satchel/static/fonts/OFL-JetBrainsMono.txt), have the SIL Open Font License.
