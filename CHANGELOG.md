# Changelog

## 1.18

- Satchel has a new home: https://github.com/satchelapp/satchel, with the download page at https://satchelapp.github.io/satchel/. Versions up to 1.17 look for updates at the old address and won't find any, so download this one once by hand. Later updates work as before.
- Android: this version is installed next to the old app, not over it. Sign in again, and add the links from the old library that you want to keep before you remove the old app.
- Flatpak: the app has a new name, `io.github.satchelapp.Satchel`, so install it with the command on the page and remove the old one.
- Windows, `.rpm` and `.deb`: the new version replaces the old one and keeps the library and sign-ins.

## 1.17

- **Satchel for Windows** 10 and 11, with the same window and the same features as on Linux. One file to download, no administrator needed. It isn't signed yet, so Windows warns before it runs; the download page says what to do.
- Windows: **Accounts → Update** downloads the newest version, checks it, installs it and opens Satchel again.
- Linux: what a save leaves behind when Satchel is closed in the middle of it is tidied up at the next start.

## 1.16

- Android: fixed Satchel closing at every start. It could happen when the phone lost power right after the first start; the app now repairs itself and keeps the library and sign-ins.
- The download page picks the right download for each device.

## 1.15

The first public version. Until 1.12 the app was called Yoink.

- Linux: installs from an .rpm, a .deb or a Flatpak, and is updated with the rest of the system. No need to clone the repository any more.
- Android: **Accounts → Update** says when there is a newer Satchel, and downloads it.
- A page to download it from: https://satchelapp.github.io/satchel/

## 1.14

- Instagram: look up a hashtag, such as `#space`, or tap one in a caption, to see everyone's posts with it, popular or latest first. Several, such as `#space #mars`, show the posts that have all of them.
- The platform is chosen from a menu.
- A post opened from a link shows its caption, date and author.
- Fixed: a profile left open for a while could end its list early, also in a ZIP.
- Fixed: Satchel could rest a platform for hours because of numbers in a post's address, or say that an account doesn't exist when the platform had only changed its page.
- Fixed: two ZIPs of the same profile at once could miss files.
- A profile is one page, as in the apps: picture and info on top, highlights in a row under them, then the posts. The tabs are gone.
- A ring around the picture shows that there are stories, and turns grey once they were all seen. Tap it to play them; hold or right-click it for the picture.
- A full-screen player for stories and highlights that goes on by itself. Tap the sides to step, hold to pause, swipe across for the next highlight, swipe down to close. It saves one, all, or a screenshot.
- TikTok and Instagram links in bios, captions and comments open in Satchel, and all links of a profile are shown, also those written without `https://`.
- TikTok share links that lead to a profile open it.
- Click a profile's username to copy it.
- Without a TikTok sign-in, a private account says that its bio may be hidden.
- The number over the posts says how many of the profile's posts are loaded, follows the search, and starts over with each profile.
- Android's grey play sign no longer shows while a video loads.
- A Linux app: `make desktop` runs it, `make desktop-install` adds it to the app menu.
- Its window has its own title bar, filters above the grid, recent profiles in the sidebar, posts that use the whole window, shortcuts, a right-click menu, and links that can be pasted or dropped anywhere.
- A library of links to posts from any profile, with collections and a search in captions, sounds and dates. Nothing is downloaded until you save it.
- Links can be pasted there, or come from the data exports of TikTok and Instagram.
- Posts that were deleted online are marked.
- Photos zoom: pinch or double-tap on the phone; wheel, double-click or `+` `-` `0` on a computer.
- Carousels slide under the finger, trackpad or mouse, with dots for the position.
- A video player of its own: a smooth position bar, speed, hold for 2×, `J` `L` `F` keys, and controls that fade away.
- Each story in a highlight shows its own date, and is saved with it.
- Screenshots of videos: the picture on screen in full size, as a PNG. Camera button, `S`, or right-click.
- The sound of a photo post has only play and mute buttons.
- Videos start sooner and stop less on Linux: each one is downloaded once, instead of in many small connections, and a post is looked up when the pointer rests on it.
- Jumping to the last seconds of a video no longer sends it back to the start on Linux.

## 1.3

- Satchel is now an app only. The browser and home-network version is gone.
- Removed: the admin dashboard, passcodes, `yoink --lan`, Docker files, in-browser downloads and home-screen install.
- What every app needs is in one shared package, ready for desktop versions.

## 1.2

- Sounds of photo posts play by themselves, at 20%.
- An animated loading screen.
- The search history opens above the grid's toolbar.

## 1.1

- Posts come first on a profile. Filter and ZIP options open from the bottom.
- Touch and hold to select, then save the selection to the gallery.
- Posts fill the screen, with the save buttons always at the bottom.
- Pasted and shared links open at once, and the start screen lists recent profiles.

## 1.0

- The Android app: everything runs on the phone, with sign-in, gallery saving, sharing and downloader updates.

## Before the app

Satchel changed from a public service to something you run yourself.

### Added
- Passcode sign-in, CSRF protection, `yoink set-passcode` and `yoink --lan`.
- Swiping between slides and posts on phones, and home-screen install.
- Every profile has its own address, such as `/instagram/natgeo`, and Back closes popups first.
- A bar at the bottom shows the selection and ZIP progress; the ZIP panel is folded on phones.
- More posts load while scrolling.
- Posts you already downloaded are marked "Saved" in that browser.
- Profiles can be pinned to the top of the search history.
- The post popup can copy the caption and remembers the volume.
- Shortcuts: `/` jumps to search, `D` downloads the open post.
- Android: share a link from TikTok or Instagram to the installed app.
- Profile pictures open in a popup at the largest size available, with a download button.
- Fonts are served by Satchel instead of Google.
- A Cancel button for ZIP jobs.

### Changed
- Instagram media loads and saves directly from Instagram where the browser allows it.
- TikTok videos use H.265 where supported, about half the size.
- Lookups stop with a clear error after 45 seconds, and a rate-limited listing shows what it has.
- The code is split into focused modules.

### Removed
- Reposts, tagged posts, follower and following lists.
- Privacy, terms and contact pages, Sentry, and `YOINK_CONTACT_EMAIL`.

### Security
- Fixed: a crafted link could reach gallery-dl as a command-line option.
