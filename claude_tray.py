#!/usr/bin/env python3
"""Claude Tray: system tray indicators showing your Claude usage limits (5-hour and 7-day).

Reads the JSON file written by the Claude Code status line script (statusline.sh),
by default ~/.claude/usage.json:
  { "five_hour": {"used_percentage": 3, "resets_at": 1797913200},
    "seven_day": {"used_percentage": 5, "resets_at": 1798387200},
    "updated_at": 1797896529 }

Usage:
  claude_tray.py              start the tray indicators
  claude_tray.py --settings   open the settings window only
  claude_tray.py --version    print the version
"""

import fcntl
import json
import locale
import math
import os
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Notify", "0.7")
import cairo  # noqa: E402
from gi.repository import Gio, GLib, Gtk, Notify  # noqa: E402

try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
except (ValueError, ImportError):
    gi.require_version("AppIndicator3", "0.1")
    from gi.repository import AppIndicator3 as AppIndicator  # noqa: E402

__version__ = "1.0.0"

APP_ID = "claude-tray"
APP_NAME = "Claude Tray"
CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), APP_ID)
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
CACHE_DIR = os.path.join(GLib.get_user_cache_dir(), APP_ID)
STATE_FILE = os.path.join(CACHE_DIR, "notify-state.json")
LOCK_FILE = os.path.join(CACHE_DIR, "tray.lock")
ICON_DIR = os.path.join(CACHE_DIR, "icons")


# --------------------------------------------------------------------------- i18n

def _detect_lang():
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var)
        if val:
            return "fr" if val.split(":")[0].lower().startswith("fr") else "en"
    return "en"


LANG = _detect_lang()

FR = {
    "5-hour session": "Session 5h",
    "Weekly (7d)": "Semaine 7j",
    "7d": "7j",
    "File not found or unreadable": "Fichier introuvable ou illisible",
    "No usage data in the file": "Pas de données de limite dans le fichier",
    "just now": "à l'instant",
    "{} ago": "il y a {}",
    "{d}d {h}h": "{d}j {h}h",
    "Settings": "Configuration",
    "Tray display": "Affichage dans la barre",
    "Icons + text (e.g. “◯ 5h: 3%  ◯ 7d: 5%”)": "Icônes + texte (ex. « ◯ 5h: 3%  ◯ 7j: 5% »)",
    "Icons only": "Icônes seules",
    "Show 5h": "Afficher 5h",
    "Show 7d": "Afficher 7j",
    "Orange from (%)": "Orange à partir de (%)",
    "Red from (%)": "Rouge à partir de (%)",
    "Notifications": "Notifications",
    "Enable notifications": "Activer les notifications",
    "“Limit almost reached” alert at (%)": "Alerte « limite proche » à (%)",
    "Alert when a limit reaches 100%": "Alerte quand une limite atteint 100 %",
    "Alert when a maxed-out limit resets": "Alerte quand une limite atteinte est réinitialisée",
    "Data": "Données",
    "Usage file": "Fichier d'utilisation",
    "Data is stale after (min)": "Données anciennes après (min)",
    "Check every (s)": "Vérification toutes les (s)",
    "Defaults": "Valeurs par défaut",
    "Cancel": "Annuler",
    "Save": "Enregistrer",
    "Refresh": "Rafraîchir",
    "Settings…": "Configuration…",
    "Quit": "Quitter",
    "{name}: —": "{name} : —",
    "    no data": "    pas de donnée",
    "  ⛔ limit reached": "  ⛔ limite atteinte",
    "{name}: {pct} %{flag}": "{name} : {pct} %{flag}",
    "    resets {date} (in {left})": "    reset {date} (dans {left})",
    "    window expired, back to zero": "    fenêtre expirée, remise à zéro",
    "Updated {}": "Mis à jour {}",
    " (run Claude Code to refresh)": " (lance Claude Code pour actualiser)",
    "Last update unknown": "Date de mise à jour inconnue",
    "Claude: {short} limit reset": "Claude : limite {short} réinitialisée",
    "{name} is available again.": "{name} de nouveau disponible.",
    "Claude: {short} limit reached (100%)": "Claude : limite {short} atteinte (100 %)",
    "Resets {date} (in {left}).": "Reset {date} (dans {left}).",
    "Claude: {name} at {pct}%": "Claude : {name} à {pct} %",
    "{app} is already running. Settings: {cmd} --settings":
        "{app} est déjà lancé. Pour la configuration : {cmd} --settings",
}


def _(s):
    return FR.get(s, s) if LANG == "fr" else s


# (key in usage.json, short label, long label)
WINDOWS = (("five_hour", "5h", _("5-hour session")), ("seven_day", _("7d"), _("Weekly (7d)")))

DEFAULT_CONFIG = {
    "usage_file": os.path.expanduser("~/.claude/usage.json"),
    "display_mode": "text",          # "text" = icon + text, "icon" = icon only
    "show_5h": True,
    "show_7d": True,
    "warn_threshold": 50,            # orange from
    "crit_threshold": 80,            # red from
    "stale_minutes": 30,             # data considered stale after
    "refresh_seconds": 30,
    "notifications": True,
    "notify_threshold": 80,          # "limit almost reached" notification
    "notify_full": True,             # notification at 100%
    "notify_reset": True,            # notification when a maxed-out limit resets
}

COLORS = {
    "ok": (0.30, 0.75, 0.40),
    "warn": (0.96, 0.62, 0.15),
    "crit": (0.90, 0.25, 0.22),
    "stale": (0.55, 0.55, 0.55),
    "track": (0.5, 0.5, 0.5, 0.35),
}


# --------------------------------------------------------------------------- utils

def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    data = load_json(CONFIG_FILE, {})
    if isinstance(data, dict):
        cfg.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
    cfg["usage_file"] = os.path.expanduser(cfg["usage_file"] or DEFAULT_CONFIG["usage_file"])
    return cfg


def fmt_reset(ts, now=None):
    """Reset time: '14:20' if today, otherwise 'Sat 09:00' (localized)."""
    now = now or time.time()
    lt, ln = time.localtime(ts), time.localtime(now)
    if (lt.tm_year, lt.tm_yday) == (ln.tm_year, ln.tm_yday):
        return time.strftime("%H:%M", lt)
    return time.strftime("%a %H:%M", lt)


def fmt_full_date(ts):
    return time.strftime("%A %d %B %H:%M", time.localtime(ts))


def fmt_duration(seconds):
    seconds = max(0, int(seconds))
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return _("{d}d {h}h").format(d=d, h=h)
    if h:
        return f"{h}h {m:02d}min"
    return f"{m} min"


def fmt_ago(seconds):
    seconds = max(0, int(seconds))
    if seconds < 60:
        return _("just now")
    return _("{} ago").format(fmt_duration(seconds))


def read_usage(cfg, now):
    """Return {'windows': {key: {'pct', 'resets_at'}}, 'updated_at', 'stale', 'error'}."""
    data = load_json(cfg["usage_file"])
    result = {"windows": {}, "updated_at": None, "stale": True, "error": None}
    if not isinstance(data, dict):
        result["error"] = _("File not found or unreadable")
        return result
    updated = data.get("updated_at")
    result["updated_at"] = updated
    result["stale"] = not updated or (now - updated) > cfg["stale_minutes"] * 60
    for key, _short, _long in WINDOWS:
        w = data.get(key)
        if not isinstance(w, dict) or w.get("used_percentage") is None:
            continue
        pct = float(w["used_percentage"])
        resets_at = w.get("resets_at")
        # Window expired: the limit is back to zero even if the file has not been rewritten.
        if resets_at and now >= resets_at:
            pct, resets_at = 0.0, None
        result["windows"][key] = {"pct": pct, "resets_at": resets_at}
    if not result["windows"]:
        result["error"] = _("No usage data in the file")
    return result


def level(pct, cfg):
    if pct >= cfg["crit_threshold"]:
        return "crit"
    if pct >= cfg["warn_threshold"]:
        return "warn"
    return "ok"


# --------------------------------------------------------------------------- rendering

def shown(key, cfg):
    if not cfg["show_5h"] and not cfg["show_7d"]:   # nothing checked: show everything
        return True
    return cfg["show_5h" if key == "five_hour" else "show_7d"]


def build_labels(usage, cfg, now):
    """Text of each indicator, status-line style: {'five_hour': ' 5h: 8%', 'seven_day': ' 7d: 6%'}.

    The leading space separates the ring from the text.
    """
    labels = {}
    for key, short, _long in WINDOWS:
        if cfg["display_mode"] != "text" or not shown(key, cfg):
            labels[key] = ""
            continue
        w = usage["windows"].get(key)
        if w is None:
            txt = f"{short}: ?"
        elif w["pct"] >= 100 and w["resets_at"]:
            txt = f"{short}: ⛔ {fmt_reset(w['resets_at'], now)}"
        else:
            txt = f"{short}: {w['pct']:.0f}%"
        if usage["stale"] and w is not None:
            txt = "~" + txt
        labels[key] = " " + txt
    return labels


def render_ring(pct, stale, cfg):
    """PNG of a progress ring, cached: drawn only once per value."""
    os.makedirs(ICON_DIR, exist_ok=True)
    p = None if pct is None else round(pct)
    name = f"ring-{'x' if p is None else p}-{'s' if stale else 'f'}-{cfg['warn_threshold']}-{cfg['crit_threshold']}.png"
    path = os.path.join(ICON_DIR, name)
    if os.path.exists(path):
        return path

    size, radius, width = 64, 24, 12
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_width(width)
    ctx.set_source_rgba(*COLORS["track"])
    ctx.arc(size / 2, size / 2, radius, 0, 2 * math.pi)
    ctx.stroke()
    if p is not None:
        ctx.set_source_rgb(*(COLORS["stale"] if stale else COLORS[level(p, cfg)]))
        frac = min(max(p, 0), 100) / 100
        start = -math.pi / 2
        if frac >= 0.999:
            ctx.arc(size / 2, size / 2, radius, 0, 2 * math.pi)
        elif frac > 0:
            ctx.arc(size / 2, size / 2, radius, start, start + max(frac, 0.03) * 2 * math.pi)
        ctx.stroke()
    surf.write_to_png(path)

    # Housekeeping: keep the 60 most recent icons.
    files = sorted((os.path.join(ICON_DIR, f) for f in os.listdir(ICON_DIR)),
                   key=os.path.getmtime, reverse=True)
    for old in files[60:]:
        try:
            os.remove(old)
        except OSError:
            pass
    return path


# --------------------------------------------------------------------------- settings window

class SettingsWindow(Gtk.Window):
    def __init__(self, on_saved=None):
        super().__init__(title=f"{APP_NAME} — {_('Settings')}")
        self.on_saved = on_saved
        self.set_default_size(440, -1)
        self.set_border_width(16)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("preferences-system")
        cfg = load_config()

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.add(box)

        # Display
        disp = self._section(box, _("Tray display"))
        self.rb_text = Gtk.RadioButton.new_with_label(None, _("Icons + text (e.g. “◯ 5h: 3%  ◯ 7d: 5%”)"))
        self.rb_icon = Gtk.RadioButton.new_with_label_from_widget(self.rb_text, _("Icons only"))
        (self.rb_icon if cfg["display_mode"] == "icon" else self.rb_text).set_active(True)
        disp.pack_start(self.rb_text, False, False, 0)
        disp.pack_start(self.rb_icon, False, False, 0)
        row = Gtk.Box(spacing=12, margin_start=24)
        self.cb_5h = Gtk.CheckButton(label=_("Show 5h"), active=cfg["show_5h"])
        self.cb_7d = Gtk.CheckButton(label=_("Show 7d"), active=cfg["show_7d"])
        row.pack_start(self.cb_5h, False, False, 0)
        row.pack_start(self.cb_7d, False, False, 0)
        disp.pack_start(row, False, False, 0)

        grid = self._grid(disp)
        self.sp_warn = self._spin(grid, 0, _("Orange from (%)"), cfg["warn_threshold"], 1, 100)
        self.sp_crit = self._spin(grid, 1, _("Red from (%)"), cfg["crit_threshold"], 1, 100)

        # Notifications
        notif = self._section(box, _("Notifications"))
        self.cb_notif = Gtk.CheckButton(label=_("Enable notifications"), active=cfg["notifications"])
        notif.pack_start(self.cb_notif, False, False, 0)
        sub = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=24)
        notif.pack_start(sub, False, False, 0)
        g2 = self._grid(sub)
        self.sp_notif = self._spin(g2, 0, _("“Limit almost reached” alert at (%)"), cfg["notify_threshold"], 1, 99)
        self.cb_full = Gtk.CheckButton(label=_("Alert when a limit reaches 100%"), active=cfg["notify_full"])
        self.cb_reset = Gtk.CheckButton(label=_("Alert when a maxed-out limit resets"),
                                        active=cfg["notify_reset"])
        sub.pack_start(self.cb_full, False, False, 0)
        sub.pack_start(self.cb_reset, False, False, 0)
        self.cb_notif.connect("toggled", lambda b: sub.set_sensitive(b.get_active()))
        sub.set_sensitive(self.cb_notif.get_active())

        # Data
        data = self._section(box, _("Data"))
        g3 = self._grid(data)
        g3.attach(Gtk.Label(label=_("Usage file"), xalign=0), 0, 0, 1, 1)
        self.fc = Gtk.FileChooserButton(title="usage.json", action=Gtk.FileChooserAction.OPEN)
        self.fc.set_show_hidden(True)
        self.fc.set_filename(cfg["usage_file"])
        self.fc.set_hexpand(True)
        g3.attach(self.fc, 1, 0, 1, 1)
        self.sp_stale = self._spin(g3, 1, _("Data is stale after (min)"), cfg["stale_minutes"], 1, 1440)
        self.sp_refresh = self._spin(g3, 2, _("Check every (s)"), cfg["refresh_seconds"], 5, 600)

        # Buttons
        btns = Gtk.Box(spacing=8)
        btns.pack_start(Gtk.Label(), True, True, 0)
        b_def = Gtk.Button(label=_("Defaults"))
        b_def.connect("clicked", self._defaults)
        b_cancel = Gtk.Button(label=_("Cancel"))
        b_cancel.connect("clicked", lambda *_a: self.close())
        b_save = Gtk.Button(label=_("Save"))
        b_save.get_style_context().add_class("suggested-action")
        b_save.connect("clicked", self._save)
        btns.pack_start(b_def, False, False, 0)
        btns.pack_start(b_cancel, False, False, 0)
        btns.pack_start(b_save, False, False, 0)
        box.pack_start(btns, False, False, 4)
        self.show_all()

    @staticmethod
    def _section(parent, title):
        frame = Gtk.Frame()
        lbl = Gtk.Label()
        lbl.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        frame.set_label_widget(lbl)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, border_width=10)
        frame.add(inner)
        parent.pack_start(frame, False, False, 0)
        return inner

    @staticmethod
    def _grid(parent):
        g = Gtk.Grid(column_spacing=12, row_spacing=6)
        parent.pack_start(g, False, False, 0)
        return g

    @staticmethod
    def _spin(grid, row, label, value, lo, hi):
        grid.attach(Gtk.Label(label=label, xalign=0, hexpand=True), 0, row, 1, 1)
        sp = Gtk.SpinButton.new_with_range(lo, hi, 1)
        sp.set_value(value)
        grid.attach(sp, 1, row, 1, 1)
        return sp

    def _defaults(self, *_a):
        d = DEFAULT_CONFIG
        (self.rb_icon if d["display_mode"] == "icon" else self.rb_text).set_active(True)
        self.cb_5h.set_active(d["show_5h"])
        self.cb_7d.set_active(d["show_7d"])
        self.sp_warn.set_value(d["warn_threshold"])
        self.sp_crit.set_value(d["crit_threshold"])
        self.cb_notif.set_active(d["notifications"])
        self.sp_notif.set_value(d["notify_threshold"])
        self.cb_full.set_active(d["notify_full"])
        self.cb_reset.set_active(d["notify_reset"])
        self.fc.set_filename(d["usage_file"])
        self.sp_stale.set_value(d["stale_minutes"])
        self.sp_refresh.set_value(d["refresh_seconds"])

    def _save(self, *_a):
        warn, crit = int(self.sp_warn.get_value()), int(self.sp_crit.get_value())
        if warn > crit:
            warn, crit = crit, warn
        cfg = {
            "usage_file": self.fc.get_filename() or DEFAULT_CONFIG["usage_file"],
            "display_mode": "icon" if self.rb_icon.get_active() else "text",
            "show_5h": self.cb_5h.get_active(),
            "show_7d": self.cb_7d.get_active(),
            "warn_threshold": warn,
            "crit_threshold": crit,
            "stale_minutes": int(self.sp_stale.get_value()),
            "refresh_seconds": int(self.sp_refresh.get_value()),
            "notifications": self.cb_notif.get_active(),
            "notify_threshold": int(self.sp_notif.get_value()),
            "notify_full": self.cb_full.get_active(),
            "notify_reset": self.cb_reset.get_active(),
        }
        save_json(CONFIG_FILE, cfg)
        if self.on_saved:
            self.on_saved()
        self.close()


# --------------------------------------------------------------------------- tray

class ClaudeTray:
    """Two indicators: a ring + "5h: x%", then a ring + "7d: x%"."""

    def __init__(self):
        self.cfg = load_config()
        self.settings_win = None
        self.timer_id = None
        self.notify_state = load_json(STATE_FILE, {}) or {}
        self.slots = {}          # key -> {'ind', 'mi', 'label', 'icon'}
        Notify.init(APP_NAME)

        self.monitors = []
        self._watch_files()
        # GNOME's AppIndicator extension inserts each new icon to the left of the existing
        # ones: create 7d first, then 5h one second later, so they read "5h  7d".
        self._create_slot("seven_day")
        self.refresh()
        GLib.timeout_add(1000, self._create_first_slot)
        self._start_timer()

    def _create_first_slot(self):
        self._create_slot("five_hour")
        self.refresh()
        return False

    def _create_slot(self, key):
        long_name = dict((k, l) for k, _s, l in WINDOWS)[key]
        ind = AppIndicator.Indicator.new(
            f"{APP_ID}-{'5h' if key == 'five_hour' else '7d'}", "dialog-information",
            AppIndicator.IndicatorCategory.APPLICATION_STATUS)
        ind.set_title(f"Claude — {long_name}")
        ind.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        slot = {"ind": ind, "mi": {}, "label": None, "icon": None, "name": long_name}
        ind.set_menu(self._build_menu(slot["mi"]))
        # Some AppIndicator hosts (e.g. GNOME's AppIndicator extension) ignore the label
        # present when the icon registers, but apply later updates (XAyatanaNewLabel signal).
        # So the label is sent again shortly after each (re)connection to the tray.
        ind.connect("connection-changed", self._on_connection_changed, key)
        GLib.timeout_add_seconds(2, self._resend_label, key)
        self.slots[key] = slot

    def _build_menu(self, mi):
        menu = Gtk.Menu()
        for key, _short, _long in WINDOWS:
            mi[key] = self._info_item(menu)
            mi[key + "_reset"] = self._info_item(menu)
            menu.append(Gtk.SeparatorMenuItem())
        mi["updated"] = self._info_item(menu)
        menu.append(Gtk.SeparatorMenuItem())
        for label, cb in ((_("Refresh"), lambda *_a: self.refresh()),
                          (_("Settings…"), lambda *_a: self.open_settings()),
                          (_("Quit"), lambda *_a: Gtk.main_quit())):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", cb)
            menu.append(item)
        menu.show_all()
        return menu

    def _on_connection_changed(self, _ind, connected, key):
        if connected:
            GLib.timeout_add_seconds(2, self._resend_label, key)

    def _resend_label(self, key):
        # The host ignores a value identical to its cached one: go through an empty label,
        # give it time to read it, then restore the real text.
        slot = self.slots.get(key)
        if slot and slot["label"]:
            slot["ind"].set_label("", "")
            GLib.timeout_add(1000, self._restore_label, key)
        return False

    def _restore_label(self, key):
        slot = self.slots[key]
        slot["ind"].set_label(slot["label"] or "", "")
        return False

    @staticmethod
    def _info_item(menu):
        item = Gtk.MenuItem(label="")
        item.set_sensitive(False)
        menu.append(item)
        return item

    def _watch_files(self):
        for m in self.monitors:
            m.cancel()
        self.monitors = []
        # Watch the directories: the file is replaced with mv, not modified in place.
        for path, cb in ((self.cfg["usage_file"], self._on_usage_changed),
                         (CONFIG_FILE, self._on_config_changed)):
            directory = os.path.dirname(path)
            os.makedirs(directory, exist_ok=True)
            mon = Gio.File.new_for_path(directory).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
            mon.connect("changed", cb, os.path.basename(path))
            self.monitors.append(mon)

    def _on_usage_changed(self, _mon, file, other, _event, name):
        if name in (file.get_basename(), other.get_basename() if other else None):
            GLib.timeout_add(200, self._refresh_once)

    def _on_config_changed(self, _mon, file, other, _event, name):
        if name in (file.get_basename(), other.get_basename() if other else None):
            GLib.timeout_add(200, self._reload_once)

    def _refresh_once(self):
        self.refresh()
        return False

    def _reload_once(self):
        self.reload_config()
        return False

    def _start_timer(self):
        if self.timer_id:
            GLib.source_remove(self.timer_id)
        self.timer_id = GLib.timeout_add_seconds(max(5, int(self.cfg["refresh_seconds"])), self._tick)

    def _tick(self):
        self.refresh()
        return True

    def reload_config(self):
        old_file = self.cfg["usage_file"]
        self.cfg = load_config()
        if self.cfg["usage_file"] != old_file:
            self._watch_files()
        self._start_timer()
        self.refresh()

    def open_settings(self):
        if self.settings_win:
            self.settings_win.present()
            return
        self.settings_win = SettingsWindow(on_saved=self.reload_config)
        self.settings_win.connect("destroy", lambda *_a: setattr(self, "settings_win", None))

    # ---- rendering

    def refresh(self):
        now = time.time()
        cfg = self.cfg
        usage = read_usage(cfg, now)
        labels = build_labels(usage, cfg, now)

        for key, _short, long_name in WINDOWS:
            slot = self.slots.get(key)
            if not slot:
                continue
            ind = slot["ind"]
            ind.set_status(AppIndicator.IndicatorStatus.ACTIVE if shown(key, cfg)
                           else AppIndicator.IndicatorStatus.PASSIVE)
            w = usage["windows"].get(key)
            icon = render_ring(None if w is None else w["pct"], usage["stale"], cfg)
            if icon != slot["icon"]:
                ind.set_icon_full(icon, long_name)
                slot["icon"] = icon
            if labels[key] != slot["label"]:   # D-Bus signal only when the text changes
                ind.set_label(labels[key], "")
                # Hosts without label support (e.g. KDE) show the title on hover.
                ind.set_title(f"Claude —{labels[key]}" if labels[key] else f"Claude — {long_name}")
                slot["label"] = labels[key]
            self._update_menu(slot["mi"], usage, now)

        self._check_notifications(usage, now)

    def _update_menu(self, mi, usage, now):
        for key, _short, long_name in WINDOWS:
            w = usage["windows"].get(key)
            if w is None:
                mi[key].set_label(_("{name}: —").format(name=long_name))
                mi[key + "_reset"].set_label(_("    no data"))
                continue
            flag = _("  ⛔ limit reached") if w["pct"] >= 100 else ""
            mi[key].set_label(_("{name}: {pct} %{flag}").format(
                name=long_name, pct=f"{w['pct']:.0f}", flag=flag))
            if w["resets_at"]:
                mi[key + "_reset"].set_label(_("    resets {date} (in {left})").format(
                    date=fmt_full_date(w["resets_at"]), left=fmt_duration(w["resets_at"] - now)))
            else:
                mi[key + "_reset"].set_label(_("    window expired, back to zero"))
        if usage["error"] and not usage["windows"]:
            mi["updated"].set_label(f"⚠ {usage['error']}")
        elif usage["updated_at"]:
            txt = _("Updated {}").format(fmt_ago(now - usage["updated_at"]))
            if usage["stale"]:
                txt += _(" (run Claude Code to refresh)")
            mi["updated"].set_label(txt)
        else:
            mi["updated"].set_label(_("Last update unknown"))

    # ---- notifications

    def _notify(self, title, body, urgency=Notify.Urgency.NORMAL):
        try:
            n = Notify.Notification.new(title, body, "dialog-warning")
            n.set_urgency(urgency)
            n.set_app_name(APP_NAME)
            n.show()
        except GLib.Error as e:
            print(f"notification failed: {e}", file=sys.stderr)

    def _check_notifications(self, usage, now):
        cfg = self.cfg
        changed = False
        data = load_json(cfg["usage_file"], {}) or {}
        for key, short, long_name in WINDOWS:
            raw = data.get(key) if isinstance(data, dict) else None
            raw_reset = raw.get("resets_at") if isinstance(raw, dict) else None
            raw_pct = raw.get("used_percentage") if isinstance(raw, dict) else None
            st = self.notify_state.get(key) or {"resets_at": None, "sent": []}
            reset_msg = (_("Claude: {short} limit reset").format(short=short),
                         _("{name} is available again.").format(name=long_name))

            # New window (reset time moved by more than 10 min): start over.
            if raw_reset and (not st["resets_at"] or abs(raw_reset - st["resets_at"]) > 600):
                if st["resets_at"] and "full" in st["sent"] and "reset" not in st["sent"] \
                        and cfg["notifications"] and cfg["notify_reset"]:
                    self._notify(*reset_msg)
                st = {"resets_at": raw_reset, "sent": []}
                changed = True

            if raw_pct is not None and raw_reset:
                if now >= raw_reset:
                    if "full" in st["sent"] and "reset" not in st["sent"]:
                        if cfg["notifications"] and cfg["notify_reset"]:
                            self._notify(*reset_msg)
                        st["sent"].append("reset")
                        changed = True
                else:
                    pct = float(raw_pct)
                    body = _("Resets {date} (in {left}).").format(
                        date=fmt_full_date(raw_reset), left=fmt_duration(raw_reset - now))
                    if pct >= 100 and "full" not in st["sent"]:
                        if cfg["notifications"] and cfg["notify_full"]:
                            self._notify(_("Claude: {short} limit reached (100%)").format(short=short),
                                         body, Notify.Urgency.CRITICAL)
                        st["sent"] += ["full", "warn"]
                        changed = True
                    elif pct >= cfg["notify_threshold"] and "warn" not in st["sent"]:
                        if cfg["notifications"]:
                            self._notify(_("Claude: {name} at {pct}%").format(
                                name=long_name, pct=f"{pct:.0f}"), body)
                        st["sent"].append("warn")
                        changed = True
            self.notify_state[key] = st
        if changed:
            try:
                save_json(STATE_FILE, self.notify_state)
            except OSError:
                pass


# --------------------------------------------------------------------------- main

def main():
    if "--version" in sys.argv:
        print(f"{APP_NAME} {__version__}")
        return
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass
    os.makedirs(CACHE_DIR, exist_ok=True)

    if "--settings" in sys.argv:
        win = SettingsWindow()
        win.connect("destroy", Gtk.main_quit)
        Gtk.main()
        return

    lock = open(LOCK_FILE, "w")  # noqa: SIM115 - kept open for the process lifetime
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(_("{app} is already running. Settings: {cmd} --settings").format(app=APP_NAME, cmd=sys.argv[0]))
        sys.exit(0)

    ClaudeTray()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 2, Gtk.main_quit)   # SIGINT
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 15, Gtk.main_quit)  # SIGTERM
    Gtk.main()


if __name__ == "__main__":
    main()
