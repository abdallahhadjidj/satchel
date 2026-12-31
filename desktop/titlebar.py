"""The window's own title bar: the top of the app, in the pages' colours and font.

The part above the sidebar carries the name, so the sidebar seems to run to the top of the window.
"""

from pathlib import Path

from gi.repository import Gdk, Gtk, Pango, PangoCairo

HERE = Path(__file__).resolve().parent
FONTS = HERE / "fonts"           # the pages' own fonts, as .ttf: GTK doesn't read .woff2
SIDEBAR = 310                   # --sb-width in the pages
BUTTONS = {"close": "Close", "maximize": "Maximize", "minimize": "Minimize"}

STYLE = """
window.satchel { background: #000; color: #fff; }
window.satchel.csd:not(.maximized):not(.fullscreen):not(.tiled) { border-radius: 10px 10px 0 0; }
.sl-bar { background: #000; min-height: 42px; border-bottom: 1px solid #222; font-family: "Inter", sans-serif; }
.sl-side { background: #0a0a0a; border-right: 1px solid #222; padding: 0 10px 0 14px; }
.sl-bar.plain .sl-side { background: none; border-color: transparent; }
.sl-main { padding: 0 10px; }
.sl-mark { color: #fff; }
.sl-name { font-weight: 800; font-size: 16px; letter-spacing: -0.4px; }
.sl-place { font-family: "JetBrains Mono", monospace; font-size: 12px; color: #a3a3a3; }
.sl-bar button { background: none; border: none; box-shadow: none; outline: none; padding: 0; margin: 0;
    min-width: 30px; min-height: 28px; border-radius: 6px; color: #a3a3a3; transition: background 160ms, color 160ms; }
.sl-bar button:hover { background: #1a1a1a; color: #fff; }
.sl-bar button:active { background: #262626; }
.sl-bar button:focus-visible { box-shadow: inset 0 0 0 1px #a3a3a3; }
.sl-bar button:disabled { color: #3a3a3a; background: none; }
.sl-bar button.sl-close:hover { background: #fff; color: #000; }
.sl-bar:backdrop .sl-name, .sl-bar:backdrop button { color: #666; }
.sl-bar:backdrop .sl-mark { color: #666; }
.sl-note { font-family: "JetBrains Mono", monospace; font-size: 12px; color: #a3a3a3; }
.sl-shade { background: rgba(0, 0, 0, 0.7); }
.sl-card { background: #0a0a0a; border: 1px solid #3a3a3a; border-radius: 12px; padding: 20px; font-family: "Inter", sans-serif; }
.sl-title { font-size: 17px; font-weight: 700; color: #fff; }
.sl-detail { font-size: 13px; color: #a3a3a3; }
.sl-card button { background: none; border: 1px solid #3a3a3a; border-radius: 6px; box-shadow: none; outline: none;
    min-height: 36px; padding: 0 14px; color: #fff; font-size: 13px; font-weight: 600; transition: background 160ms; }
.sl-card button:hover { background: #1a1a1a; border-color: #a3a3a3; }
.sl-card button.sl-solid { background: #fff; border-color: #fff; color: #000; }
.sl-card button.sl-solid:hover { background: #e5e5e5; }
.sl-card button:focus-visible { outline: 1.5px solid #fff; outline-offset: 2px; }
tooltip { background: #111; border: 1px solid #3a3a3a; border-radius: 6px; box-shadow: none; }
tooltip label { color: #fff; font-family: "Inter", sans-serif; font-size: 12px; }
"""


def load_style():
    fonts = PangoCairo.FontMap.get_default()
    for name in ("inter-latin.ttf", "jetbrains-mono-latin.ttf"):
        try:
            fonts.add_font_file(str(FONTS / name))
        except Exception:       # an older Pango, or a missing file: the system font will do
            break
    display = Gdk.Display.get_default()
    style = Gtk.CssProvider()
    style.load_from_string(STYLE)
    # Above the desktop theme's own window colours, which KDE writes as user styles.
    Gtk.StyleContext.add_provider_for_display(display, style, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
    Gtk.IconTheme.get_for_display(display).add_search_path(str(HERE / "icons"))


def icon_button(icon, tip, action, *classes):
    button = Gtk.Button(icon_name=f"satchel-{icon}-symbolic", tooltip_text=tip, action_name=action,
                        valign=Gtk.Align.CENTER, focus_on_click=False)
    for name in classes:
        button.add_css_class(name)
    return button


class TitleBar(Gtk.WindowHandle):
    """Drags, double-clicks and right-clicks like any title bar."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.bar = Gtk.Box()
        self.bar.add_css_class("sl-bar")
        self.set_child(self.bar)

        side = Gtk.Box(spacing=9, width_request=SIDEBAR)
        side.add_css_class("sl-side")
        main = Gtk.Box(spacing=4, hexpand=True)
        main.add_css_class("sl-main")
        self.bar.append(side)
        self.bar.append(main)

        left, right = self.window_buttons()
        if left:
            side.append(left)
        side.append(self.brand())

        self.place = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, xalign=0, hexpand=True, margin_start=6)
        self.place.add_css_class("sl-place")
        main.append(icon_button("back", "Back (Alt+Left)", "win.back"))
        main.append(self.place)
        main.append(icon_button("folder", "Open the folder with saved files", "win.show-folder"))
        main.append(icon_button("account", "Accounts", "win.accounts"))
        if right:
            right.set_margin_start(10)
            main.append(right)

    def brand(self):
        box = Gtk.Box(spacing=8)
        mark = Gtk.Image(icon_name="satchel-mark-symbolic", pixel_size=18)
        mark.add_css_class("sl-mark")
        name = Gtk.Label(label="Satchel")
        name.add_css_class("sl-name")
        box.append(mark)
        box.append(name)
        return box

    def window_buttons(self):
        """Boxes with the window buttons, on the sides and in the order the desktop uses."""
        layout = Gtk.Settings.get_default().get_property("gtk-decoration-layout") or ":minimize,maximize,close"
        sides = []
        for names in (layout.split(":") + [""])[:2]:
            box = Gtk.Box(spacing=2)
            for name in names.split(","):
                if name not in BUTTONS:
                    continue
                button = icon_button(name, BUTTONS[name], f"win.sl-{name}", f"sl-{name}")
                if name == "maximize":
                    self.window.connect("notify::maximized", self.show_maximized, button)
                box.append(button)
            sides.append(box if box.get_first_child() else None)
        return sides

    @staticmethod
    def show_maximized(window, _property, button):
        big = window.is_maximized()
        button.set_icon_name("satchel-restore-symbolic" if big else "satchel-maximize-symbolic")
        button.set_tooltip_text("Restore" if big else "Maximize")

    def show_place(self, text, sidebar):
        self.place.set_label(text)
        (self.bar.remove_css_class if sidebar else self.bar.add_css_class)("plain")
