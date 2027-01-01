"""What the pages ask of the window around them. Shared by the windows for Linux and Windows."""

import json
import logging
import threading
from pathlib import Path
from typing import ClassVar
from urllib.parse import unquote, urlsplit

from saver import Refused, Saver

from satchel import host

MAX_COOKIE_BYTES = 1_000_000
log = logging.getLogger("satchel.desktop")


class PageRequests:
    """Mixed into a window, which provides:
        later(call, *args)                          run call(*args) soon, in the window's thread
        toast(message, look), tell(title, text)     a line in the page, and a notification of the desktop
        read_clipboard(answer)
        choose_files(title, read, answer, failed)   work on read(paths) with the files that the person picks
        show_saved()                                open the folder, with last_saved picked out
        all_saved()                                 called when nothing is being saved any more
    """

    address, saver = "", None
    last_saved = None
    platforms: ClassVar = {}                # id -> name, known once the server runs
    working = 0                             # saves and ZIPs still going on
    requests: ClassVar = {}                 # more of them, for one system: method -> job(arg)

    def start_server(self, folder: Path, downloads: Path, version=""):
        """Start the server and return its [address, cookie]. Not in the window's thread, as it takes a moment."""
        address, cookie = host.start(folder, device="computer", version=version)
        from satchel.config import PLATFORMS
        self.platforms = {name: about["name"] for name, about in PLATFORMS.items()}
        self.saver = Saver(address, cookie, downloads)
        self.address = address
        return address, cookie

    def is_ours(self, uri):
        return bool(self.address) and (uri == self.address or uri.startswith(self.address + "/"))

    def place(self, uri):
        """What the title bar says about a page, and whether that page has a sidebar."""
        parts = [unquote(part) for part in urlsplit(uri or "").path.split("/") if part]
        first = parts[0] if parts else ""
        text = self.platforms.get(first, first.capitalize())
        if first in self.platforms and len(parts) > 1:
            text += f" / {parts[1]}" if parts[1].startswith("#") else f" / @{parts[1]}"
        return text, first in self.platforms

    # ---- answers

    def handle(self, method, arg, answer, failed):
        """Do what a page asked for, then call answer(message) or failed(reason) in the window's thread."""
        jobs = {
            "save": lambda: [self.save(f["path"], f["name"]) for f in json.loads(arg)] and "Saved",
            "saveZip": lambda: self.save_zip(arg),
            "signOut": lambda: host.sign_out(arg) or "Cookies removed.",
            "updateDownloader": host.update_downloader,
            **{name: lambda job=job: job(arg) for name, job in self.requests.items()},
        }
        if method in jobs:
            self.work(jobs[method], answer, failed)
        elif method == "readClipboard":
            self.read_clipboard(answer)
        elif method == "showSaved":
            self.show_saved()
            answer("")
        elif method == "importCookies":
            self.choose_files("Choose cookies.txt files", self.read_cookies, answer, failed)
        elif method == "readExport":
            self.choose_files("Choose the export from TikTok or Instagram", host.read_export, answer, failed)
        else:
            failed("This version of the app can't do that.")

    def work(self, job, done, failed):
        """Run job() in the background, then done(result) or failed(message) in the window's thread."""
        def finish(callback, result):
            self.working -= 1
            if self.working == 0:
                self.all_saved()
            callback(result)

        def run():
            try:
                result = job()
            except Refused as exc:
                self.later(finish, failed, str(exc))
            except Exception:
                log.exception("request failed")
                self.later(finish, failed, "That didn't work. Check your connection and free space.")
            else:
                self.later(finish, done, result)
        self.working += 1
        threading.Thread(target=run, daemon=True).start()

    def save(self, path, name=None):
        self.last_saved = self.saver.save(path, name)
        return self.last_saved

    def save_zip(self, job):
        path = self.saver.save_zip(job)
        if not path:
            return "Cancelled"
        self.last_saved = path
        self.later(self.tell, "ZIP saved", path.name)
        return "Saved"

    def save_link(self, uri):
        """A plain download link of a page, such as a post's sound."""
        self.work(lambda: self.save(uri.removeprefix(self.address)),
                  lambda _path: self.toast("Saved to your computer", "ok"), lambda problem: self.toast(problem, "err"))

    @staticmethod
    def read_cookies(files):
        found = []
        for file in files:
            with open(file, encoding="utf-8", errors="replace") as text:
                names = host.import_cookies(text.read(MAX_COOKIE_BYTES))
            if names:
                found.append(names)
        return f"Imported: {', '.join(found)}" if found else "No TikTok or Instagram cookies in that file."
