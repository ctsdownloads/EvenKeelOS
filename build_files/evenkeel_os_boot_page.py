"""Boot options in Wheelhouse: common fixes as switches and your own settings, saved together with Apply."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402
import evenkeel_os_bootopts as bootopts  # noqa: E402
from evenkeel_os_tiles import icon_button  # noqa: E402
from evenkeel_os_ui import N_, _  # noqa: E402

BOOT_OPTIONS = ["pkexec", "/usr/libexec/evenkeel-os-boot-options"]
RESTART_FAILED = N_("The restart didn't start. Use the menu at the top right.")
PASSWORD_NOT_GIVEN = (126, 127)     # pkexec: the password window was closed, or the password wasn't accepted
LINE = N_("Settings the computer starts with. Pick them, then click Apply. Saving takes about a minute and asks for an "
          "administrator password; the change starts at the next restart, and the version before stays as the "
          "fallback.")


def restart_now():
    """Restart the way the top bar's menu does: open apps are asked to close first."""
    try:
        GLib.spawn_async(["gnome-session-quit", "--reboot"], flags=GLib.SpawnFlags.SEARCH_PATH)
    except GLib.Error:
        return False
    return True


class BootOptions:
    """What's in use and next, common fixes and your own; window is Wheelhouse's (its toasts and its helper)."""

    def __init__(self, window):
        self.window = window
        g = Adw.PreferencesGroup()
        self.boot_status = Adw.ActionRow(title=_("Checking…"))
        self.boot_spinner = Adw.Spinner(visible=False)
        self.boot_status.add_prefix(self.boot_spinner)
        self.boot_button = Gtk.Button(label=_("Restart now"), valign=Gtk.Align.CENTER, visible=False)
        self.boot_button.connect("clicked", self.on_boot_button)
        self.boot_status.add_suffix(self.boot_button)
        g.add(self.boot_status)
        self.boot_pending = Adw.ActionRow(title=_("Not saved yet"), subtitle=_("Click Apply when you're ready."),
                                          visible=False)
        for label, handler, style in ((_("Cancel"), self.on_boot_cancel, []),
                                      (_("Apply"), self.on_boot_apply, ["suggested-action"])):
            b = Gtk.Button(label=label, valign=Gtk.Align.CENTER, css_classes=style)
            b.connect("clicked", lambda *_args, h=handler: h())
            self.boot_pending.add_suffix(b)
        g.add(self.boot_pending)
        self.groups = [g]
        g = Adw.PreferencesGroup(title=_("Common fixes"), description=_(
            "Fixes many people use. Each one can cost a little battery, so turn one on only for a problem you "
            "have."))
        self.boot_switches = []
        for settings, title, about in bootopts.COMMON:
            row = Adw.SwitchRow(title=_(title), sensitive=False)
            row.connect("notify::active", self.on_boot_switch, settings)
            self.boot_switches.append((row, settings, about))
            g.add(row)
        self.groups.append(g)
        self.boot_own = Adw.PreferencesGroup(title=_("Your own settings"))
        self.boot_entry = Adw.EntryRow(title=_("Add a setting, like amdgpu.abmlevel=0"), show_apply_button=True)
        self.boot_entry.connect("apply", self.on_boot_add)
        self.boot_own.add(self.boot_entry)
        self.groups.append(self.boot_own)
        self.boot_rows, self.boot_on, self.boot_want = [], [], []
        self.boot_seen = (None, [])         # (the next start's settings, this start's), as last read
        self.boot_busy = self.boot_updating = self.boot_dirty = False
        self.boot_failed = ""

    def show_boot(self, upcoming, running):
        """upcoming: the settings the next start uses (None: unreadable); running: the ones this start used."""
        if upcoming != self.boot_seen[0]:       # the next start changed: an old failure no longer applies
            self.boot_failed = ""
        self.boot_seen = (upcoming, running)
        if self.boot_busy:      # saving: the progress stays until it has finished
            return
        upcoming = upcoming or []
        common = [s for s in upcoming if s in bootopts.COMMON_SETTINGS]
        self.boot_on = bootopts.merged(common, [s for s in bootopts.added() if s in upcoming])   # typed ones win
        if not self.boot_dirty:      # picks not saved yet stay picked
            self.boot_want = list(self.boot_on)
        self.show_boot_choices()
        self.show_boot_status()

    def show_boot_choices(self):
        """The switches and your own settings as picked; each switch also says what's in use and what's next."""
        upcoming, running = self.boot_seen
        free = upcoming is not None and not self.boot_busy
        self.boot_updating = True
        for row, settings, about in self.boot_switches:
            row.set_sensitive(free)
            row.set_active(all(s in self.boot_want for s in settings))
            status = bootopts.switch_status(settings, running, upcoming or [])
            row.set_subtitle(" ".join(x for x in (_(status) if status else "", f"{_(about)}.", " ".join(settings))
                                      if x))
        self.boot_updating = False
        self.boot_entry.set_sensitive(free)
        for row in self.boot_rows:
            self.boot_own.remove(row)
        self.boot_rows = []
        for s in (s for s in self.boot_want if s not in bootopts.COMMON_SETTINGS):
            row = Adw.ActionRow(title=s, subtitle=bootopts.risk(s) or _("Added by you"))
            row.add_suffix(icon_button(
                "user-trash-symbolic", _("Take it out"), _("Take out {setting}").format(setting=s),
                lambda s=s: self.boot_pick([x for x in self.boot_want if x != s]), sensitive=free))
            self.boot_own.add(row)
            self.boot_rows.append(row)
        self.boot_dirty = self.boot_dirty and sorted(self.boot_want) != sorted(self.boot_on)
        self.boot_pending.set_visible(free and self.boot_dirty)

    def show_boot_status(self):
        upcoming, running = self.boot_seen
        title, sub, restart = bootopts.status_words(upcoming, running, self.boot_on, self.boot_failed)
        self.boot_status.set_title(title)
        self.boot_status.set_subtitle(sub)
        self.boot_spinner.set_visible(False)
        self.boot_button.set_visible(restart)

    def boot_pick(self, want):
        """A change picked but not saved: Apply saves it, Cancel puts back what's saved."""
        self.boot_want, self.boot_failed, self.boot_dirty = want, "", True
        self.show_boot_choices()
        self.show_boot_status()

    def on_boot_button(self, _button):
        if not restart_now():
            self.window.toast(_(RESTART_FAILED))

    def on_boot_switch(self, row, _param, settings):
        if self.boot_updating or self.boot_busy:
            return
        self.boot_pick(bootopts.merged(self.boot_want, list(settings)) if row.get_active()
                       else [s for s in self.boot_want if s not in settings])

    def on_boot_cancel(self):
        self.boot_dirty, self.boot_failed = False, ""
        self.show_boot(*self.boot_seen)

    def on_boot_apply(self):
        self.boot_apply(self.boot_want)

    def on_boot_add(self, entry):
        if self.boot_busy:
            return
        settings = entry.get_text().split()
        problems = [bootopts.problem(s) for s in settings if bootopts.problem(s)]
        if not settings or problems:
            self.window.toast(problems[0] if problems else _("Type a setting first."))
            return
        upcoming = self.boot_seen[0] or []
        had = [s for s in settings if s in upcoming and s not in self.boot_on]
        if had:     # the system's own: taking it out isn't Wheelhouse's to do, so it isn't listed here
            self.window.toast(_("The computer already starts with {setting}.").format(setting=had[0]))
            return
        risky = [(s, bootopts.risk(s)) for s in settings if bootopts.risk(s)]
        new = bootopts.merged(self.boot_want, settings)
        if not risky:
            entry.set_text("")
            self.boot_pick(new)
            return
        d = Adw.AlertDialog(heading=_("This setting is risky"),
                            body="\n\n".join(f"{s}: {why}" for s, why in risky) + "\n\n" +
                            _("Add it only if you know you need it. If the computer then won't start, automatic "
                              "rollback goes back to the version before."))
        d.add_response("cancel", _("Cancel"))
        d.add_response("add", _("Add anyway"))
        d.set_response_appearance("add", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_default_response("cancel")
        d.set_close_response("cancel")

        def answered(_dialog, response):
            if response == "add":
                entry.set_text("")
                self.boot_pick(new)
        d.connect("response", answered)
        d.present(self.window)

    def boot_apply(self, settings):
        """One change at a time, shown as it goes: saving, then done (restart) or why it didn't work."""
        self.boot_busy, self.boot_failed = True, ""
        self.show_boot_choices()
        self.boot_status.set_title(_("Saving your change. This takes about a minute."))
        self.boot_status.set_subtitle(_("Don't restart until it says it's done."))
        self.boot_spinner.set_visible(True)
        self.boot_button.set_visible(False)
        self.window.helper_reply(BOOT_OPTIONS + ["set", *settings], None, after_any=self.boot_done)

    def boot_done(self):
        """The helper ended: until the refresh reads the next start, the row says it's checking."""
        self.boot_busy = False
        rc, said = self.window.last_reply
        cancelled = rc in PASSWORD_NOT_GIVEN       # the picks stay picked, to apply again
        self.boot_failed = said if rc and not cancelled else ""
        self.boot_dirty = cancelled
        self.boot_status.set_title(_("Checking…"))
        self.boot_status.set_subtitle("")
        self.boot_spinner.set_visible(False)
