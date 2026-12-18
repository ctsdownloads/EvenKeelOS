#!/usr/bin/python3 -I
"""Build step: Wheelhouse in Logo Menu, or ArcMenu's picture and Back arrow following the text size; or it stops."""
import sys
from pathlib import Path

sys.path.insert(0, "/usr/lib/evenkeel-os")
from evenkeel_os_paths import TOOLS_PROGRAM  # noqa: E402

# Logo Menu has no setting for its entries: Wheelhouse takes Extensions' place (one switch there turns off the menu).
LOGO_MENU_EXTENSIONS = "        this._addItem(new MenuItem(_('Extensions'), () => this._openExtensionsApp()));\n"
LOGO_MENU_ENTRY = f"        this._addItem(new MenuItem('Wheelhouse', () => Util.spawn(['{TOOLS_PROGRAM}'])));\n"
# ArcMenu's user picture and Back arrow share the icon size settings the text size changes, but not their size.
ARGUMENTS = 3                   # the program, the patch and the extension's file
ARCMENU_AVATAR_USES = 2         # the picture is sized in two places
ARCMENU_AVATAR = ("Utils.getIconSize(iconSizeSetting, USER_AVATAR_SIZE)",
                  "(iconSizeSetting > 0 ? iconSizeSetting * 2 : USER_AVATAR_SIZE)")
ARCMENU_BACK = ("get_int('icon-size-misc');\n        const iconSize = Utils.getIconSize(iconSizeSetting, "
                "Constants.IconSizes.MEDIUM);",
                "get_int('icon-size-misc');\n        const iconSize = iconSizeSetting > 0 ? "
                "Math.round(iconSizeSetting * 1.5) : Constants.IconSizes.MEDIUM;")


def logo_menu(js):
    """Logo Menu's extension.js with Wheelhouse in place of Extensions, or None if its menu code changed."""
    if js.count(LOGO_MENU_EXTENSIONS) != 1 or LOGO_MENU_ENTRY in js:
        return None
    return js.replace(LOGO_MENU_EXTENSIONS, LOGO_MENU_ENTRY)


def arcmenu(js):
    """ArcMenu's menuWidgets.js with the picture and Back arrow sized from the setting, or None if that code changed."""
    if js.count(ARCMENU_AVATAR[0]) != ARCMENU_AVATAR_USES or js.count(ARCMENU_BACK[0]) != 1:
        return None
    return js.replace(*ARCMENU_AVATAR).replace(*ARCMENU_BACK)


PATCHES = {
    "logo-menu": (logo_menu, "Logo Menu's menu code changed, so Wheelhouse can't be added to it"),
    "arcmenu": (arcmenu, "ArcMenu's icon size code changed, so its picture and Back arrow can't follow the text size"),
}


def main(arguments):
    if len(arguments) != ARGUMENTS or arguments[1] not in PATCHES:
        return f"usage: patch-extensions.py {' | '.join(PATCHES)} <the extension's file>"
    patch, changed = PATCHES[arguments[1]]
    path = Path(arguments[2])
    patched = patch(path.read_text(encoding="utf-8"))
    if patched is None:
        return f"ERROR: {changed}"
    path.write_text(patched, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
