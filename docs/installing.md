# Installing Satchel

Download it from [the page](https://satchelapp.github.io/satchel/), then follow the part for your system.

## Android

1. Download the APK and open it.
2. Android asks whether your browser may install apps. Allow it, go back, and press **Install**.
3. TikTok works right away. For Instagram, open **Accounts** and sign in on its own page.
4. For a newer version, look under **Accounts** now and then and press **Update**.

### My phone says the developer isn't verified

Google is introducing this check during 2027 for apps from outside its store. Satchel isn't registered with Google, so such a phone needs a setup once:

1. Turn on developer mode in the phone's settings.
2. In the developer options, allow apps from unverified developers, and confirm that nobody is talking you into it.
3. Restart the phone and wait one day.
4. Confirm with your fingerprint, face or PIN. Then open the APK again.

[What Google says about it](https://developer.android.com/developer-verification/guides/faq)

## Windows

1. Edge may hold the download back, because Satchel isn't signed yet. Point at it in the list of downloads, choose **···**, then **Keep**. In the next window, press the small arrow beside **Delete** and choose **Keep anyway**.
2. Open the file. If Windows warns about it too, choose **More info**, then **Run anyway**.
3. Press **Install**. It needs no administrator, and Satchel is then in your Start menu.
4. TikTok works right away. For Instagram, open **Accounts** and import a cookies.txt file from your browser.
5. For a newer version, look under **Accounts** now and then and press **Update**.

So far it has been tested on Windows 11. If something is wrong on Windows 10, [please report it](https://github.com/satchelapp/satchel/issues).

### Why does Windows warn me, and is it safe?

Windows shows "Windows protected your PC" for programs that few people have installed or whose maker it can't check. A signature costs money every year, and Satchel is free.

You don't have to take that on trust: the [source code is public](https://github.com/satchelapp/satchel), and GitHub builds the installer from it. The [release page](https://github.com/satchelapp/satchel/releases/latest) lists the file's SHA-256, which you can compare with yours.

If Smart App Control is on, Windows 11 blocks unsigned programs without a button to go on, and offers no exception for a single one. Satchel can't be used there yet.

## Linux

The .rpm is for Fedora 44 or newer, and the .deb for Ubuntu 24.04, Debian 13, Linux Mint 22 or newer. Everything else can use the Flatpak.

1. Open the downloaded file and press **Install**. Satchel is then in your app menu.
2. TikTok works right away. For Instagram, open **Accounts** and import a cookies.txt file from your browser.
3. Updates come with the rest of your system.

The first Flatpak install may also download the GNOME runtime and graphics drivers: 600 MB or more, shared with other apps.
