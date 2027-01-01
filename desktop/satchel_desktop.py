"""Satchel for Linux: a window around the pages in src/satchel, using the system's GTK 4 and WebKit."""

import json
import logging
import sys
import threading
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "src"), str(HERE.parent / "vendor")]     # vendor: what the packages bring along

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("JavaScriptCore", "6.0")
gi.require_version("PangoCairo", "1.0")
gi.require_version("Soup", "3.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gdk, Gio, GLib, Gtk, JavaScriptCore, Soup, WebKit
from saver import Refused, Saver
from titlebar import TitleBar, load_style

from satchel import host

APP_ID = "io.github.abdallahhadjidj.Satchel"
MAX_COOKIE_BYTES = 1_000_000
log = logging.getLogger("satchel.desktop")


def downloads() -> Path:
    folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
    return Path(folder or Path.home() / "Downloads") / "Satchel"


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, folder: Path):
        super().__init__(application=app, title="Satchel", icon_name=APP_ID)
        self.add_css_class("satchel")
        self.set_size_request(860, 560)
        self.folder = folder
        self.restore_size()
        self.add_actions()
        self.last_saved = None
        self.platforms = {}                             # id -> name, known once the server runs
        self.working = 0                                # saves and ZIPs still going on
        self.address, self.saver = "", None

        self.bar = TitleBar(self)
        self.set_titlebar(self.bar)

        self.note = Gtk.Label(label="Starting Satchel…", wrap=True, justify=Gtk.Justification.CENTER)
        self.note.add_css_class("sl-note")
        self.web = self.make_web_view()
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.note, "note")
        self.stack.add_named(self.web, "web")
        self.question = self.make_question()
        layers = Gtk.Overlay(child=self.stack)
        layers.add_overlay(self.question)
        self.set_child(layers)

        back = Gtk.GestureClick(button=8)               # the mouse's Back button
        back.connect("pressed", lambda *_: self.web.go_back())
        self.add_controller(back)
        self.connect("close-request", self.on_close)
        threading.Thread(target=self.start_server, name="satchel-start", daemon=True).start()

    # ---- window

    def add_actions(self):
        actions = {
            "back": lambda: self.web.go_back(),
            "accounts": lambda: self.web.load_uri(self.address + "/accounts"),
            "show-folder": self.show_folder,
            "reload": lambda: self.web.reload(),
            "fullscreen": lambda: self.unfullscreen() if self.is_fullscreen() else self.fullscreen(),
            "sl-close": self.close,
            "sl-minimize": self.minimize,
            "sl-maximize": lambda: self.unmaximize() if self.is_maximized() else self.maximize(),
        }
        for name, run in actions.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_, run=run: run())
            self.add_action(action)
        for name in ("back", "accounts", "reload"):     # once the pages are there
            self.lookup_action(name).set_enabled(False)

    def restore_size(self):
        self.state_file = self.folder / "window.json"
        try:
            saved = json.loads(self.state_file.read_text())
            size = int(saved["width"]), int(saved["height"])
        except (OSError, ValueError, KeyError, TypeError):
            saved, size = {}, (1280, 860)
        self.set_default_size(*size)
        if saved.get("maximized"):
            self.maximize()

    def on_close(self, _window):
        width, height = self.get_default_size()
        try:
            self.state_file.write_text(json.dumps(
                {"width": width, "height": height, "maximized": self.is_maximized()}))
        except OSError:
            log.warning("couldn't remember the window size")
        if not self.working:
            return False
        self.question.set_visible(True)
        self.keep.grab_focus()
        return True

    def make_question(self):
        """Asked over the page when the window is closed during a save."""
        title = Gtk.Label(label="Satchel is still saving", xalign=0)
        title.add_css_class("sl-title")
        detail = Gtk.Label(label="Closing now stops it. Files already saved stay.", xalign=0, wrap=True)
        detail.add_css_class("sl-detail")
        close = Gtk.Button(label="Close anyway", hexpand=True)
        self.keep = Gtk.Button(label="Keep saving", hexpand=True)
        self.keep.add_css_class("sl-solid")
        close.connect("clicked", self.close_anyway)
        self.keep.connect("clicked", self.keep_saving)
        buttons = Gtk.Box(spacing=8, homogeneous=True, margin_top=14)
        buttons.append(close)
        buttons.append(self.keep)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, width_request=360, hexpand=True, vexpand=True,
                       halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        card.add_css_class("sl-card")
        for part in (title, detail, buttons):
            card.append(part)
        shade = Gtk.Box(visible=False)
        shade.add_css_class("sl-shade")
        shade.append(card)
        keys = Gtk.ShortcutController(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                           Gtk.CallbackAction.new(lambda *_: self.keep_saving() or True)))
        shade.add_controller(keys)
        return shade

    def keep_saving(self, *_):
        self.question.set_visible(False)
        self.web.grab_focus()

    def close_anyway(self, *_):
        self.working = 0
        self.close()

    def show_place(self, *_):
        """Say in the title bar what the pages show."""
        parts = [unquote(part) for part in urlsplit(self.web.get_uri() or "").path.split("/") if part]
        first = parts[0] if parts else ""
        text = self.platforms.get(first, first.capitalize())
        if first in self.platforms and len(parts) > 1:
            text += f" / {parts[1]}" if parts[1].startswith("#") else f" / @{parts[1]}"
        self.bar.show_place(text, sidebar=first in self.platforms)

    # ---- server

    def start_server(self):
        try:
            address, cookie = host.start(self.folder, device="computer")
        except Exception as exc:
            log.exception("start failed")
            GLib.idle_add(self.note.set_label, f"Satchel couldn't start.\n\n{exc}")
            return
        from satchel.config import PLATFORMS
        self.platforms = {name: about["name"] for name, about in PLATFORMS.items()}
        GLib.idle_add(self.open_pages, address, cookie)

    def open_pages(self, address, cookie):
        self.address = address
        self.saver = Saver(address, cookie, downloads())
        name, _, value = cookie.split(";")[0].partition("=")
        ours = Soup.Cookie.new(name, value, "127.0.0.1", "/", -1)
        ours.set_http_only(True)
        self.web.get_network_session().get_cookie_manager().add_cookie(
            ours, None, lambda *_: self.web.load_uri(address))

    # ---- web view

    def make_web_view(self):
        # History, pins and "Saved" marks live here.
        session = WebKit.NetworkSession.new(str(self.folder / "window"),
                                            str(Path(GLib.get_user_cache_dir()) / "satchel"))
        session.connect("download-started", self.on_download)
        content = WebKit.UserContentManager()
        content.register_script_message_handler_with_reply("satchel", None)
        content.connect("script-message-with-reply-received::satchel", self.on_request)
        content.add_script(WebKit.UserScript.new(
            (HERE / "bridge.js").read_text(encoding="utf-8"), WebKit.UserContentInjectedFrames.TOP_FRAME,
            WebKit.UserScriptInjectionTime.START, None, None))
        web = WebKit.WebView(
            network_session=session, user_content_manager=content,
            website_policies=WebKit.WebsitePolicies(autoplay=WebKit.AutoplayPolicy.ALLOW))
        black = Gdk.RGBA()
        black.parse("#000")
        web.set_background_color(black)
        settings = web.get_settings()
        settings.set_media_playback_requires_user_gesture(False)
        settings.set_enable_back_forward_navigation_gestures(True)
        web.connect("decide-policy", self.on_policy)
        web.connect("load-changed", self.on_load)
        web.connect("notify::uri", self.show_place)
        web.connect("context-menu", lambda _web, _menu, hit: not (hit.context_is_editable() or hit.context_is_selection()))
        web.get_back_forward_list().connect(
            "changed", lambda *_: self.lookup_action("back").set_enabled(web.can_go_back()))
        web.connect("web-process-terminated", lambda *_: web.reload())
        return web

    def is_ours(self, uri):
        return bool(self.address) and (uri == self.address or uri.startswith(self.address + "/"))

    def on_load(self, _web, event):
        if event == WebKit.LoadEvent.COMMITTED:
            self.stack.set_visible_child_name("web")
            for name in ("accounts", "reload"):
                self.lookup_action(name).set_enabled(True)

    def on_policy(self, web, decision, kind):
        """Only Satchel's own pages open here, so nothing else can reach the bridge."""
        if kind == WebKit.PolicyDecisionType.RESPONSE:
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        if self.is_ours(uri):
            if kind != WebKit.PolicyDecisionType.NEW_WINDOW_ACTION:
                return False
            web.load_uri(uri)
        elif uri.startswith(("https://", "http://")):
            Gtk.UriLauncher.new(uri).launch(self, None, None)
        decision.ignore()
        return True

    def on_download(self, _session, download):
        """Plain download links, such as a post's sound."""
        uri = download.get_request().get_uri()
        download.cancel()
        if self.is_ours(uri):
            self.work(lambda: self.save(uri.removeprefix(self.address)),
                      lambda _path: self.toast("Saved to your computer"), lambda problem: self.toast(problem, "err"))

    def toast(self, message, look="ok"):
        self.web.evaluate_javascript(f"window.satchelToast?.({json.dumps(message)}, {json.dumps(look)})",
                                     -1, None, None, None, None)

    # ---- requests from the page

    def work(self, job, done, failed):
        """Run job() in the background, then done(result) or failed(message) in the window's thread."""
        def finish(callback, result):
            self.working -= 1
            if self.working == 0 and self.question.get_visible():
                self.keep_saving()                      # nothing left to ask about
            callback(result)

        def run():
            try:
                result = job()
            except Refused as exc:
                GLib.idle_add(finish, failed, str(exc))
            except Exception:
                log.exception("request failed")
                GLib.idle_add(finish, failed, "That didn't work. Check your connection and free space.")
            else:
                GLib.idle_add(finish, done, result)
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
        GLib.idle_add(self.tell, "ZIP saved", path.name)
        return "Saved"

    def tell(self, title, text):
        """A desktop notification, when Satchel isn't the window being used."""
        if self.is_active():
            return
        note = Gio.Notification.new(title)
        note.set_body(text)
        note.set_default_action("app.show-saved")
        self.get_application().send_notification("saved", note)

    def on_request(self, _content, value, reply):
        method, arg = json.loads(value.to_string())
        context = value.get_context()

        def answer(text):
            reply.return_value(JavaScriptCore.Value.new_string(context, text))

        jobs = {
            "save": lambda: [self.save(f["path"], f["name"]) for f in json.loads(arg)] and "Saved",
            "saveZip": lambda: self.save_zip(arg),
            "signOut": lambda: host.sign_out(arg) or "Cookies removed.",
            "updateDownloader": host.update_downloader,
        }
        if method in jobs:
            self.work(jobs[method], answer, reply.return_error_message)
        elif method == "readClipboard":
            self.read_clipboard(answer)
        elif method == "showSaved":
            self.show_saved()
            answer("")
        elif method == "importCookies":
            self.choose_files("Choose cookies.txt files", self.read_cookies, answer, reply.return_error_message)
        elif method == "readExport":
            self.choose_files("Choose the export from TikTok or Instagram", self.read_export, answer, reply.return_error_message)
        else:
            reply.return_error_message("This version of the app can't do that.")
        return True

    def read_clipboard(self, answer):
        def finished(clipboard, result):
            try:
                answer(clipboard.read_text_finish(result) or "")
            except GLib.Error:                          # empty, or not text
                answer("")
        self.get_clipboard().read_text_async(None, finished)

    @staticmethod
    def read_cookies(files):
        found = []
        for file in files:
            with open(file, encoding="utf-8", errors="replace") as text:
                names = host.import_cookies(text.read(MAX_COOKIE_BYTES))
            if names:
                found.append(names)
        return f"Imported: {', '.join(found)}" if found else "No TikTok or Instagram cookies in that file."

    @staticmethod
    def read_export(files):
        return host.read_export(files)

    def choose_files(self, title, read, answer, failed):
        def picked(dialog, result):
            try:
                files = [file.get_path() for file in dialog.open_multiple_finish(result)]
            except GLib.Error:                          # closed without choosing
                return failed("Nothing was changed.")
            self.work(lambda: read(files), answer, failed)
        Gtk.FileDialog(title=title).open_multiple(self, None, picked)

    def show_saved(self):
        """Open the folder with the file saved last picked out."""
        if not self.last_saved or not self.last_saved.exists():
            return self.show_folder()
        Gtk.FileLauncher.new(Gio.File.new_for_path(str(self.last_saved))).open_containing_folder(self, None, None)

    def show_folder(self):
        folder = downloads()
        folder.mkdir(parents=True, exist_ok=True)
        Gtk.FileLauncher.new(Gio.File.new_for_path(str(folder))).launch(self, None, None)

class App(Gtk.Application):
    """Opening Satchel again shows the window that is already open."""

    def __init__(self, folder: Path | None = None):
        super().__init__(application_id=APP_ID)
        self.folder = folder or Path(GLib.get_user_data_dir()) / "satchel"

    def do_startup(self):
        Gtk.Application.do_startup(self)
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        load_style()
        show = Gio.SimpleAction.new("show-saved", None)
        show.connect("activate", lambda *_: (self.activate(), self.get_active_window().show_saved()))
        self.add_action(show)
        for action, keys in {"win.back": ["<Alt>Left"], "win.reload": ["F5", "<Ctrl>r"], "win.fullscreen": ["F11"],
                             "win.sl-close": ["<Ctrl>w", "<Ctrl>q"]}.items():
            self.set_accels_for_action(action, keys)

    def do_activate(self):
        window = self.get_active_window()
        if window is None:
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            window = Window(self, self.folder)
        window.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
