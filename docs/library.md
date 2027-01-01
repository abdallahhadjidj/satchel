# The library

**Library**, in the sidebar on a computer and behind the bookmark at the top on Android, is for posts you want to find again. It keeps the link, what the post says and a small picture, and downloads nothing else.

- **Save a post:** on Android, open it and tap the bookmark, or hold posts to select several and tap **Library**. On a computer, right-click it on a profile and choose **Save to library…**, use the same button in an open post, or select several posts and use **To library…**.
- **Add links:** paste text with post links, or choose the data export you can ask TikTok and Instagram for (JSON is best). Satchel finds the saved, liked and favourite posts in it, and reads them one at a time. A long list takes hours, and goes on in the background.
- **Collections** sort the posts. A post can be in several.
- **Search** covers captions, sounds, places, names and dates, and works without internet. Opening a post needs internet, and **Save** there downloads its files.
- Posts that were deleted online are marked, in the library. Satchel marks one only if the platform says that it doesn't exist.

Links, captions and collections are in `~/.local/share/satchel/data/library.db`, the pictures in `library/` next to it (`%LOCALAPPDATA%\Satchel\data` on Windows). The Android app keeps its own library on the phone; they are not synced. It reads new links while the app is open.
