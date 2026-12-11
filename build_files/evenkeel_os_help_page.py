"""Wheelhouse's Help tab: its banner, and every tool's command with a copy button for the terminal."""
from dataclasses import dataclass

from evenkeel_os_gtk import Adw
import evenkeel_os_tiles as tiles
from evenkeel_os_window_tools import tr
from evenkeel_os_ui import N_, _

TERMINAL_LINE = N_("Every tool here has a command. The copy button puts it on the clipboard, to paste in a "
                   "terminal.")


@dataclass(eq=False)
class HelpPage:
    window: Adw.ApplicationWindow

    def fill(self, page):
        page.add(tiles.Banner("help-about-symbolic", tiles.WHEELHOUSE, _("Help"),
                              _("Step-by-step guides. Show me buttons open the right page for you.")).root)
        self.window.last_cards["help"] = [tiles.Tile(
            "utilities-terminal-symbolic", _("Prefer the terminal?"), _("Every tool's command, with a copy button"),
            lambda: self.window.go("terminal"))]

    def terminal_list(self):
        g = Adw.PreferencesGroup(title=_("Prefer the terminal?"), description=_(TERMINAL_LINE))
        seen = set()
        for tool in self.window.tools:
            if tool.command and tool.command not in seen:
                seen.add(tool.command)
                r = Adw.ActionRow(title=tool.command, subtitle=tr(tool.title), css_classes=["property"])
                r.set_subtitle_selectable(True)
                r.add_suffix(tiles.icon_button("edit-copy-symbolic", _("Copy the command"),
                                               _("Copy {command}").format(command=tool.command),
                                               lambda c=tool.command: self.copy_command(c)))
                g.add(r)
        return g

    def copy_command(self, command):
        self.window.get_clipboard().set(command)
        self.window.toast(_("Copied: {command}").format(command=command))
