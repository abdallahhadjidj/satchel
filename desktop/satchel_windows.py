"""Satchel for Windows: a window around the pages in src/satchel, using the WebView2 that Windows has.

The window is a WinForms one, through pythonnet. Its title bar is titlebar.html, in a web view of its own above the
pages. What WinForms can't do, such as a window without the usual title bar, goes straight to Windows; see window_message.
"""

import ctypes
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import traceback
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path[:0] = [str(APP / "src"), str(APP / "vendor"), str(HERE)]

user32, kernel32, comctl32, dwmapi, shell32, ole32 = (
    ctypes.WinDLL(name, use_last_error=True) for name in ("user32", "kernel32", "comctl32", "dwmapi", "shell32", "ole32"))
APP_ID = "io.github.abdallahhadjidj.Satchel"
DATA = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Satchel"

kernel32.CreateMutexW.argtypes = ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = (wintypes.HANDLE,)
kernel32.WaitForSingleObject.argtypes = wintypes.HANDLE, wintypes.DWORD


def say_why(kind, error, trace):
    """Without this, a start that fails would show nothing at all."""
    traceback.print_exception(kind, error, trace)
    user32.MessageBoxW(None, f"Satchel couldn't start.\n\n{str(error).splitlines()[0]}\n\nMore is in {DATA}\\satchel.log", "Satchel", 0x10)


def begin():
    """Opening Satchel again shows the window that is already open. Returns the signal that asks for it."""
    signal = kernel32.CreateEventW(None, False, False, "Local\\SatchelShow")
    kernel32.CreateMutexW(None, False, "Local\\SatchelIsOpen")       # kept until the end. The uninstaller looks for it, too
    if ctypes.get_last_error() == 183:                  # exists already
        user32.AllowSetForegroundWindow(-1)
        kernel32.SetEvent(signal)
        sys.exit()
    DATA.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(DATA / "satchel.log", "w", encoding="utf-8", errors="replace", buffering=1)
    sys.excepthook = say_why
    shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(APP_ID))       # its own button in the taskbar
    return signal


if __name__ == "__main__":
    signal = begin()            # before .NET, which takes a moment

user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))       # sharp on every screen. Before any window exists
ole32.OleInitialize(None)                                       # before .NET starts, which would choose another way

from pythonnet import load

load("netfx")                   # the .NET that is part of Windows
import clr

clr.AddReference("System.Drawing")
clr.AddReference("System.Windows.Forms")
clr.AddReference(str(APP / "webview2" / "Microsoft.Web.WebView2.Core.dll"))
clr.AddReference(str(APP / "webview2" / "Microsoft.Web.WebView2.WinForms.dll"))
from Microsoft.Web.WebView2.Core import (
    CoreWebView2Environment,
    CoreWebView2EnvironmentOptions,
    CoreWebView2HostResourceAccessKind,
    CoreWebView2ProcessFailedKind,
)
from Microsoft.Web.WebView2.WinForms import WebView2
from requests_from_page import PageRequests
from saver import Refused
from System import Action
from System.Drawing import (
    Color,
    ContentAlignment,
    Font,
    Icon,
    Point,
    Rectangle,
    Size,
    SolidBrush,
)
from System.Drawing.Text import PrivateFontCollection
from System.Windows.Forms import (
    Application,
    AutoScaleMode,
    Clipboard,
    CloseReason,
    DialogResult,
    Form,
    FormStartPosition,
    FormWindowState,
    Label,
    NotifyIcon,
    OpenFileDialog,
    Screen,
    ToolTipIcon,
)

BAR_HEIGHT, SIDEBAR = 42, 310   # as in titlebar.html
GRIP = 5                        # the topmost part of the bar, which resizes the window
SMALLEST = 860, 560
BAR_PAGE = "satchel.example"    # not a real address: the files next to this one
log = logging.getLogger("satchel.desktop")

from satchel import host

LRESULT = ctypes.c_ssize_t
SUBCLASS = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_size_t, ctypes.c_size_t)
comctl32.SetWindowSubclass.argtypes = wintypes.HWND, SUBCLASS, ctypes.c_size_t, ctypes.c_size_t
comctl32.DefSubclassProc.argtypes = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
comctl32.DefSubclassProc.restype = LRESULT
user32.SetWindowPos.argtypes = wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT
user32.GetWindowLongPtrW.argtypes = wintypes.HWND, ctypes.c_int
user32.GetWindowLongPtrW.restype = LRESULT
user32.SetWindowLongPtrW.argtypes = wintypes.HWND, ctypes.c_int, LRESULT
user32.ScreenToClient.argtypes = wintypes.HWND, ctypes.POINTER(wintypes.POINT)
user32.GetDpiForWindow.argtypes = (wintypes.HWND,)
user32.IsZoomed.argtypes = (wintypes.HWND,)
user32.PostMessageW.argtypes = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
dwmapi.DwmSetWindowAttribute.argtypes = wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD

WM_WINDOWPOSCHANGING, WM_WINDOWPOSCHANGED, WM_NCCALCSIZE, WM_NCHITTEST, WM_SYSCOMMAND, WM_DPICHANGED = 0x46, 0x47, 0x83, 0x84, 0x112, 0x2E0
HTCLIENT, HTTOP, HTTOPLEFT, HTTOPRIGHT = 1, 12, 13, 14
SC_MINIMIZE, SC_MAXIMIZE, SC_RESTORE = 0xF020, 0xF030, 0xF120
SWP_FRAMECHANGED = 0x20 | 0x4 | 0x10        # read the frame again, keep the order, don't activate
SWP_STAY = 0x1 | 0x2                        # the same place and size
GWL_STYLE, WS_FRAME = -16, 0x00CF0000       # title bar, border, and the boxes in it


class WindowPos(ctypes.Structure):
    _fields_ = (("window", wintypes.HWND), ("after", wintypes.HWND), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("width", ctypes.c_int), ("height", ctypes.c_int), ("flags", wintypes.UINT))


def known_folder(number: str) -> Path | None:
    """One of the person's folders, wherever they have moved it."""
    guid = (ctypes.c_byte * 16)()
    place = ctypes.c_wchar_p()
    ole32.CLSIDFromString(number, guid)
    found = shell32.SHGetKnownFolderPath(guid, 0, None, ctypes.byref(place)) == 0
    folder = Path(place.value) if found and place.value else None
    ole32.CoTaskMemFree(place)
    return folder


def downloads() -> Path:
    return (known_folder("{374DE290-123F-4565-9164-39C4925E467B}") or Path.home() / "Downloads") / "Satchel"


def own_version() -> str:
    """Written by packaging/windows/build.ps1."""
    try:
        return (APP / "version.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def guarded(handler):
    """An error in a handler goes to the log. .NET would stop the window over it."""
    def run(*args):
        try:
            return handler(*args)
        except Exception:
            log.exception("window handler failed")
    return run


def when_done(task, then):
    """Call then(result) in the window's thread after a .NET task, or then(None, error)."""
    def finished():
        if task.IsFaulted:
            then(None, task.Exception.GetBaseException())
        else:
            then(task.Result if hasattr(task, "Result") else None)
    task.GetAwaiter().OnCompleted(Action(guarded(finished)))


class Window(PageRequests):
    def __init__(self, folder: Path):
        self.folder = folder
        self.closing = self.covering = self.asked = False
        self.changed, self.sizing = 0, False            # see window_message
        self.before = None                              # size and style before it covered the screen
        self.page_ready = False
        self.cookie = None
        self.notice = None
        self.requests = {"checkUpdates": lambda _arg: host.check_updates(), "installUpdate": self.install_update}

        self.form = Form()
        self.form.Text = "Satchel"
        self.form.BackColor = Color.Black
        self.form.AutoScaleMode = getattr(AutoScaleMode, "None")
        self.form.Icon = Icon(str(HERE / "icons" / "satchel.ico"))
        self.handle_ = self.form.Handle.ToInt64()       # makes the window
        self.scale = user32.GetDpiForWindow(self.handle_) / 96
        self.subclass = SUBCLASS(self.window_message)   # kept, as Windows calls it
        comctl32.SetWindowSubclass(self.handle_, self.subclass, 1, 0)
        for attribute, value in ((20, 1), (34, 0x2A2A2A)):          # dark, with a border as in the pages (Windows 11)
            dwmapi.DwmSetWindowAttribute(self.handle_, attribute, ctypes.byref(ctypes.c_int(value)), 4)

        self.note = Label()
        self.note.ForeColor = Color.FromArgb(0xA3, 0xA3, 0xA3)
        self.note.TextAlign = ContentAlignment.MiddleCenter
        self.note.Text = "Starting Satchel…"
        self.fonts = PrivateFontCollection()
        self.fonts.AddFontFile(str(HERE / "fonts" / "jetbrains-mono-latin.ttf"))
        self.bar, self.web = WebView2(), WebView2()
        for view in (self.bar, self.web):
            view.DefaultBackgroundColor = Color.Black
            view.Visible = False
        for part in (self.note, self.bar, self.web):
            self.form.Controls.Add(part)

        maximized = self.restore_size()
        user32.SetWindowPos(self.handle_, None, 0, 0, 0, 0, SWP_FRAMECHANGED | SWP_STAY)
        self.form.Resize += guarded(lambda *_: self.arrange())
        self.form.Paint += guarded(self.paint)
        self.form.Activated += guarded(lambda *_: self.show_state())
        self.form.Deactivate += guarded(lambda *_: self.show_state())
        self.form.FormClosing += guarded(self.on_close)
        self.arrange()
        self.form.Show()
        if maximized:                                   # no effect before the window is shown
            self.form.WindowState = FormWindowState.Maximized
        self.form.Refresh()                             # draw it now: the web views keep this thread busy for a while
        self.open_web_views()
        threading.Thread(target=self.start, name="satchel-start", daemon=True).start()

    def later(self, call, *args):
        if not self.form.IsDisposed:
            self.form.BeginInvoke(Action(guarded(lambda: call(*args))))

    # ---- window

    def px(self, length):
        return round(length * self.scale)

    def window_message(self, window, message, wide, long, _id, _data):
        """What Windows asks the window, where Satchel answers something else than usual."""
        try:
            if message == WM_NCCALCSIZE and wide and not self.covering:
                # The usual frame, but without the title bar. A maximized window is larger than the screen by its frame.
                inside = ctypes.cast(long, ctypes.POINTER(wintypes.RECT)).contents
                top = inside.top
                answer = comctl32.DefSubclassProc(window, message, wide, long)
                inside.top = top
                if user32.IsZoomed(window):
                    dpi = user32.GetDpiForWindow(window)
                    inside.top += user32.GetSystemMetricsForDpi(33, dpi) + user32.GetSystemMetricsForDpi(92, dpi)
                return answer
            if message == WM_NCCALCSIZE and wide:
                return 0
            if message == WM_WINDOWPOSCHANGED:
                # After each restore, WinForms adds the height of the title bar that isn't there. See the next one.
                self.changed += 1
                try:
                    return comctl32.DefSubclassProc(window, message, wide, long)
                finally:
                    self.changed -= 1
            if message == WM_WINDOWPOSCHANGING and self.changed and not self.sizing:
                ctypes.cast(long, ctypes.POINTER(WindowPos)).contents.flags |= SWP_STAY
            if message == WM_NCHITTEST:
                answer = comctl32.DefSubclassProc(window, message, wide, long)
                if answer == HTCLIENT and self.grip():
                    point = wintypes.POINT(ctypes.c_short(long & 0xFFFF).value, ctypes.c_short(long >> 16 & 0xFFFF).value)
                    user32.ScreenToClient(window, ctypes.byref(point))
                    if point.y < self.grip():
                        corner = self.px(12)
                        return HTTOPLEFT if point.x < corner else HTTOPRIGHT if point.x >= self.form.ClientSize.Width - corner else HTTOP
                return answer
            if message == WM_DPICHANGED:
                self.scale = (wide & 0xFFFF) / 96
                to = ctypes.cast(long, ctypes.POINTER(wintypes.RECT)).contents
                self.set_smallest()
                self.sizing = True
                user32.SetWindowPos(window, None, to.left, to.top, to.right - to.left, to.bottom - to.top, SWP_FRAMECHANGED)
                self.sizing = False
                self.arrange()
                return 0
        except Exception:
            log.exception("window message failed")
        return comctl32.DefSubclassProc(window, message, wide, long)

    def maximized(self):
        return self.form.WindowState == FormWindowState.Maximized

    def grip(self):
        return 0 if self.covering or self.maximized() else self.px(GRIP)

    def set_smallest(self):
        self.form.MinimumSize = Size(self.px(SMALLEST[0]), self.px(SMALLEST[1]))

    def arrange(self):
        if self.form.WindowState == FormWindowState.Minimized:
            return
        width, height = self.form.ClientSize.Width, self.form.ClientSize.Height
        above, bar = self.grip(), 0 if self.covering else self.px(BAR_HEIGHT)
        self.bar.Bounds = Rectangle(0, above, width, max(bar - above - self.line(), 0))
        self.web.Bounds = self.note.Bounds = Rectangle(0, bar, width, max(height - bar, 0))
        self.note.Font = Font(self.fonts.Families[0], 9.0 * self.scale * 96 / 72 * 0.75)
        self.form.Invalidate(Rectangle(0, 0, width, bar + 1))
        self.show_state()

    def line(self):
        return max(round(self.scale), 1)

    def paint(self, _form, e):
        """The strip above the title bar's web view, as if the bar went up to the edge, and the line below it.
        The line is not in the web view: with a scaling such as 150 % it would be cut off there."""
        if self.covering:
            return
        line = self.line()
        parts = [(0x22, 0, self.px(BAR_HEIGHT) - line, self.form.ClientSize.Width, line)]
        if self.grip() and self.place(self.address_shown())[1]:
            side = self.px(SIDEBAR - 1)
            parts += [(0x0A, 0, 0, side, self.grip()), (0x22, side, 0, line, self.grip())]
        for colour, *where in parts:
            brush = SolidBrush(Color.FromArgb(colour, colour, colour))
            e.Graphics.FillRectangle(brush, *where)
            brush.Dispose()

    def restore_size(self):
        self.state_file = self.folder / "window.json"
        try:
            saved = json.loads(self.state_file.read_text(encoding="utf-8"))
            size = int(saved["width"]), int(saved["height"])
            corner = Point(int(saved["x"]), int(saved["y"]))
        except (OSError, ValueError, KeyError, TypeError):
            saved, size, corner = {}, (1280, 860), None
        self.set_smallest()
        on_screen = corner and any(s.WorkingArea.Contains(Point(corner.X + 100, corner.Y + 20)) for s in Screen.AllScreens)
        room = (Screen.FromPoint(corner) if on_screen else Screen.PrimaryScreen).WorkingArea
        width, height = min(self.px(size[0]), room.Width), min(self.px(size[1]), room.Height)
        if not on_screen:
            corner = Point(room.X + (room.Width - width) // 2, room.Y + (room.Height - height) // 2)
        # The screen or its scaling may have changed since.
        corner = Point(max(min(corner.X, room.Right - width), room.X), max(min(corner.Y, room.Bottom - height), room.Y))
        self.form.StartPosition = FormStartPosition.Manual
        self.form.Bounds = Rectangle(corner.X, corner.Y, width, height)
        return bool(saved.get("maximized"))

    def remember_size(self):
        self.cover_screen(False)
        normal = self.form.WindowState == FormWindowState.Normal
        at = self.form.Bounds if normal else self.form.RestoreBounds
        try:
            self.state_file.write_text(json.dumps({
                "x": at.X, "y": at.Y, "width": round(at.Width / self.scale), "height": round(at.Height / self.scale),
                "maximized": self.maximized()}), encoding="utf-8")
        except OSError:
            log.warning("couldn't remember the window size")

    def on_close(self, _form, e):
        if self.working and not self.closing and self.page_ready and e.CloseReason == CloseReason.UserClosing:
            e.Cancel = True
            self.asked = True
            self.run("window.satchelAskToClose()")
            self.web.Focus()
            return
        self.remember_size()
        if self.notice:
            self.notice.Dispose()

    def close_anyway(self):
        self.closing = True
        self.form.Close()

    def cover_screen(self, cover):
        """Full screen: no frame, no title bar, above the taskbar."""
        if cover == self.covering:
            return
        style = user32.GetWindowLongPtrW(self.handle_, GWL_STYLE)
        if cover:
            at = self.form.Bounds if self.form.WindowState == FormWindowState.Normal else self.form.RestoreBounds
            self.before = at, self.maximized()
            if self.maximized():
                self.form.WindowState = FormWindowState.Normal
                style = user32.GetWindowLongPtrW(self.handle_, GWL_STYLE)
            self.covering = True
            user32.SetWindowLongPtrW(self.handle_, GWL_STYLE, style & ~WS_FRAME)
            to = Screen.FromHandle(self.form.Handle).Bounds
        else:
            self.covering = False
            user32.SetWindowLongPtrW(self.handle_, GWL_STYLE, style | WS_FRAME)
            to = self.before[0]
        user32.SetWindowPos(self.handle_, None, to.X, to.Y, to.Width, to.Height, SWP_FRAMECHANGED)
        if not cover and self.before[1]:
            self.form.WindowState = FormWindowState.Maximized
        self.arrange()

    def show(self):
        """Bring the window to the front, when Satchel is opened a second time."""
        if self.form.WindowState == FormWindowState.Minimized:
            user32.PostMessageW(self.handle_, WM_SYSCOMMAND, SC_RESTORE, 0)
        self.form.Activate()
        user32.SetForegroundWindow(wintypes.HWND(self.handle_))

    def command(self, name):
        """A button of the title bar, or a key pressed in the page."""
        core = self.web.CoreWebView2
        if name in ("minimize", "maximize"):
            what = SC_MINIMIZE if name == "minimize" else SC_RESTORE if self.maximized() else SC_MAXIMIZE
            user32.PostMessageW(self.handle_, WM_SYSCOMMAND, what, 0)
        elif name == "close":
            self.later(self.form.Close)
        elif name == "close-anyway":
            self.later(self.close_anyway)
        elif name == "folder":
            self.show_folder()
        elif name == "fullscreen":
            self.cover_screen(not self.covering)
        elif self.page_ready and name == "back":
            core.GoBack()
        elif self.page_ready and name == "accounts":
            core.Navigate(self.address + "/accounts")
        elif self.page_ready and name == "reload":
            core.Reload()
        if name in ("back", "accounts", "folder"):
            self.web.Focus()

    # ---- server

    def start(self):
        shutil.rmtree(self.folder / "update", ignore_errors=True)       # the installer of this version
        try:
            _address, cookie = self.start_server(self.folder, downloads(), own_version())
        except Exception as exc:
            log.exception("start failed")
            self.later(self.say, f"Satchel couldn't start.\n\n{exc}")
            return
        self.cookie = cookie
        self.later(self.open_pages)

    def say(self, text):
        self.web.Visible = False
        self.note.Visible = True
        self.note.Text = text

    def open_pages(self):
        """Once both are there: the server and the web view."""
        core = self.web.CoreWebView2
        if not core or not self.cookie:
            return
        name, _, value = self.cookie.split(";")[0].partition("=")
        ours = core.CookieManager.CreateCookie(name, value, "127.0.0.1", "/")
        ours.IsHttpOnly = True
        core.CookieManager.AddOrUpdateCookie(ours)
        core.Navigate(self.address)

    # ---- web views

    def open_web_views(self):
        # All of its parameters: with fewer, pythonnet picks an internal constructor.
        options = CoreWebView2EnvironmentOptions("--autoplay-policy=no-user-gesture-required", None, None, False, None)
        options.IsCustomCrashReportingEnabled = True    # crash reports stay on this computer
        # History, pins and "Saved" marks live in this folder.
        when_done(CoreWebView2Environment.CreateAsync(None, str(self.folder / "window"), options), self.have_environment)

    def have_environment(self, environment, error=None):
        if error:
            log.error("no web view: %s", error.Message)
            self.say("Satchel needs the WebView2 Runtime from Microsoft.\n\nInstall it, then open Satchel again:\n"
                     "https://developer.microsoft.com/microsoft-edge/webview2")
            return
        for view, ready in ((self.bar, self.have_bar), (self.web, self.have_web)):
            when_done(view.EnsureCoreWebView2Async(environment), lambda _done, error=None, ready=ready: (
                self.say(f"Satchel couldn't start.\n\n{error.Message}") if error else ready()))

    def set_up(self, core):
        """What both web views have in common."""
        settings = core.Settings
        settings.AreBrowserAcceleratorKeysEnabled = False
        settings.AreDevToolsEnabled = False
        settings.AreHostObjectsAllowed = False
        settings.IsBuiltInErrorPageEnabled = False
        settings.IsPinchZoomEnabled = False
        settings.IsReputationCheckingRequired = False   # Satchel's own pages needn't be looked up at Microsoft
        settings.IsStatusBarEnabled = False
        settings.IsZoomControlEnabled = False

    def have_bar(self):
        core = self.bar.CoreWebView2
        self.set_up(core)
        core.Settings.AreDefaultContextMenusEnabled = False
        core.Settings.IsNonClientRegionSupportEnabled = True        # drags, double-clicks and right-clicks like any title bar
        core.SetVirtualHostNameToFolderMapping(BAR_PAGE, str(HERE), CoreWebView2HostResourceAccessKind.DenyCors)
        core.WebMessageReceived += guarded(lambda _core, e: self.command(e.TryGetWebMessageAsString()))
        core.NavigationCompleted += guarded(lambda *_: (setattr(self.bar, "Visible", True), self.show_state()))
        core.Navigate(f"https://{BAR_PAGE}/titlebar.html")

    def have_web(self):
        core = self.web.CoreWebView2
        self.set_up(core)
        core.NavigationStarting += guarded(self.on_navigation)
        core.FrameNavigationStarting += guarded(self.on_navigation)
        core.NewWindowRequested += guarded(self.on_new_window)
        core.DownloadStarting += guarded(self.on_download)
        core.ContextMenuRequested += guarded(self.on_menu)
        core.WebMessageReceived += guarded(self.on_message)
        core.ContentLoading += guarded(self.on_load)
        core.SourceChanged += guarded(lambda *_: self.show_state(moved=True))
        core.HistoryChanged += guarded(lambda *_: self.show_state())
        core.ContainsFullScreenElementChanged += guarded(lambda *_: self.cover_screen(core.ContainsFullScreenElement))
        core.ProcessFailed += guarded(self.on_failure)
        scripts = "\n".join((HERE / name).read_text(encoding="utf-8") for name in ("bridge.js", "windows.js"))
        when_done(core.AddScriptToExecuteOnDocumentCreatedAsync(scripts), lambda *_: self.open_pages())

    def address_shown(self):
        return self.web.Source.AbsoluteUri if self.page_ready and self.web.Source else ""

    def show_state(self, moved=False):
        """Tell the title bar what to show."""
        bar, core = self.bar.CoreWebView2, self.web.CoreWebView2
        if not bar or not self.bar.Visible:
            return
        text, sidebar = self.place(self.address_shown())
        bar.PostWebMessageAsJson(json.dumps({
            "place": text, "sidebar": sidebar, "ready": self.page_ready, "back": bool(core and core.CanGoBack),
            "maximized": self.maximized(), "active": Form.ActiveForm is not None, "above": self.grip() / self.scale}))
        if moved:
            self.form.Invalidate(Rectangle(0, 0, self.form.ClientSize.Width, self.grip()))

    def on_load(self, *_):
        if not self.page_ready:
            self.page_ready = True
            self.web.Visible = True
            self.note.Visible = False
            self.web.Focus()
        self.show_state(moved=True)

    def on_navigation(self, _core, e):
        """Only Satchel's own pages open here, so nothing else can reach the bridge."""
        if not self.is_ours(e.Uri):
            e.Cancel = True
            self.open_outside(e.Uri)

    def on_new_window(self, core, e):
        e.Handled = True
        if self.is_ours(e.Uri):
            core.Navigate(e.Uri)
        else:
            self.open_outside(e.Uri)

    @staticmethod
    def open_outside(uri):
        if uri.startswith(("https://", "http://")):
            os.startfile(uri)

    def on_download(self, _core, e):
        uri = e.DownloadOperation.Uri
        e.Cancel = e.Handled = True
        if self.is_ours(uri):
            self.save_link(uri)

    @staticmethod
    def on_menu(_core, e):
        """Cut, copy and paste. The rest of the browser's menu doesn't fit an app."""
        if not (e.ContextMenuTarget.IsEditable or e.ContextMenuTarget.HasSelection):
            e.Handled = True
            return
        wanted = {"cut", "copy", "paste", "selectAll", "undo", "redo"}
        for item in list(e.MenuItems):
            if item.Name not in wanted:
                e.MenuItems.Remove(item)

    def on_failure(self, core, e):
        log.error("web view: %s", e.ProcessFailedKind)
        if e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited:
            core.Reload()
        elif e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited:
            self.page_ready = False
            self.say("The page stopped working. Close Satchel and open it again.")

    def run(self, script):
        self.web.CoreWebView2.ExecuteScriptAsync(script)

    def toast(self, message, look="ok"):
        self.run(f"window.satchelToast?.({json.dumps(message)}, {json.dumps(look)})")

    # ---- requests from the page; see PageRequests

    def on_message(self, core, e):
        if not self.is_ours(e.Source):
            return
        asked = json.loads(e.WebMessageAsJson)
        if isinstance(asked, str):                      # windows.js
            return self.command(asked)
        number, method, arg = asked

        def reply(ok, message):
            core.PostWebMessageAsJson(json.dumps([number, ok, message]))
        self.handle(method, arg, lambda message: reply(True, message), lambda reason: reply(False, reason))

    def install_update(self, _arg):
        """Download the installer, close, and let it open Satchel again. Not in the window's thread."""
        if self.working > 1:
            raise Refused("Satchel is still saving. Install the update when that's done.")
        setup = host.fetch_newer_app(self.folder / "update")
        self.later(self.make_way, setup)
        return "Installing the update…"

    def make_way(self, setup):
        subprocess.Popen([str(setup), "/SILENT", "/UPDATE"])
        self.close_anyway()

    def all_saved(self):
        if self.asked:
            self.asked = False
            self.run("window.satchelKeepSaving()")      # nothing left to ask about

    def tell(self, title, text):
        """A notification, when Satchel isn't the window being used."""
        if Form.ActiveForm is not None:
            return
        if not self.notice:
            self.notice = NotifyIcon()
            self.notice.Icon, self.notice.Text = self.form.Icon, "Satchel"
            self.notice.BalloonTipClicked += guarded(lambda *_: (self.hide_notice(), self.show_saved()))
            self.notice.BalloonTipClosed += guarded(lambda *_: self.hide_notice())
            self.notice.Click += guarded(lambda *_: self.show())
        self.notice.Visible = True
        self.notice.ShowBalloonTip(5000, title, text, getattr(ToolTipIcon, "None"))

    def hide_notice(self):
        self.notice.Visible = False

    @staticmethod
    def read_clipboard(answer):
        answer(Clipboard.GetText() if Clipboard.ContainsText() else "")

    def choose_files(self, title, read, answer, failed):
        def choose():
            dialog = OpenFileDialog()
            dialog.Title, dialog.Multiselect = title, True
            dialog.Filter = "All files|*.*"
            dialog.InitialDirectory = str(downloads().parent)       # where browsers put such files
            picked = list(dialog.FileNames) if dialog.ShowDialog(self.form) == DialogResult.OK else []
            dialog.Dispose()
            if picked:
                self.work(lambda: read(picked), answer, failed)
            else:
                failed("Nothing was changed.")
        self.later(choose)                              # not inside the web view's own call

    def show_saved(self):
        """Open the folder with the file saved last picked out."""
        if not self.last_saved or not self.last_saved.exists():
            return self.show_folder()
        subprocess.Popen(f'explorer.exe /select,"{self.last_saved}"')

    @staticmethod
    def show_folder():
        folder = downloads()
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)


if __name__ == "__main__":
    Application.EnableVisualStyles()
    window = Window(DATA)

    def wait():
        while kernel32.WaitForSingleObject(signal, 0xFFFFFFFF) == 0:
            window.later(window.show)
    threading.Thread(target=wait, name="satchel-show", daemon=True).start()
    Application.Run(window.form)
