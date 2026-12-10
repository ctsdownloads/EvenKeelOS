"""Finding the same app on Flathub, and installing from it."""
import json
import os
import re
import shutil
import urllib.request
from evenkeel_os_ui import _, notify, say
from evenkeel_os_packages import app_list, installed, update_notes, windows


MIN_ID_DOTS = 2
GENERIC = re.compile(r"(^|\s)(web browser|browser|desktop|for linux|client|launcher|app|stable|beta|bin)$")


def base_name(s):
    """A name without the generic words packages add: 'Brave Web Browser' and 'brave-browser' -> 'brave'."""
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).strip()
    for _n in range(3):
        s = GENERIC.sub("", s).strip()
    return s.replace(" ", "")


def app_ids(pkg):
    """App IDs the package names itself by (its app data file or launcher, e.g. com.visualstudio.code)."""
    ids = []
    for p in pkg.files:
        b = os.path.basename(p)
        ids.extend(
            b[:-len(end)]
            for end in (".metainfo.xml", ".appdata.xml", ".desktop")
            if b.endswith(end) and b.count(".") >= MIN_ID_DOTS + end.count(".")
        )
        if b.endswith((".metainfo.xml", ".appdata.xml")):
            m = re.search(r"<id>\s*([^<\s]+?)(\.desktop)?\s*</id>", pkg.texts.get(p, ""))
            if m and m.group(1).count(".") >= MIN_ID_DOTS:
                ids.append(m.group(1))
    return list(dict.fromkeys(ids))


def flathub_get(url, data=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(url, method="POST" if data else "GET", data=body,
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=8))


def same_app_id(pkg, info):
    """(app id, name) when Flathub has an app under an ID the package names itself by, else None."""
    for app_id in app_ids(pkg)[:4]:
        try:
            data = flathub_get(f"https://flathub.org/api/v2/appstream/{app_id}")
            if data and data.get("id"):
                return data["id"], data.get("name") or info["title"]
        except (OSError, ValueError):       # Flathub unreachable or its answer unreadable: no match from it
            continue
    return None


def search_hits(pkg, info):
    """What Flathub's search finds for the app's title and the package name, without repeats."""
    hits, seen = [], set()
    for query in dict.fromkeys([info["title"], pkg.name]):
        try:
            for h in flathub_get("https://flathub.org/api/v2/search", {"query": query}).get("hits", [])[:10]:
                if h.get("app_id") not in seen:
                    seen.add(h.get("app_id"))
                    hits.append(h)
        except (OSError, ValueError):       # Flathub unreachable or its answer unreadable: no match from it
            continue
    return hits


def same_name(hits, want):
    """(app id, name) of the first hit whose name or last ID part is one of the wanted names, else None."""
    for h in hits:
        app_id, name = h.get("app_id", ""), h.get("name", "")
        if installed.norm_name(name) in want or installed.norm_name(app_id.rsplit(".", 1)[-1]) in want:
            return app_id, name
    return None


def verified_like(hits, loose):
    """(app id, name) of the first verified hit whose base name is a wanted one, else None."""
    for h in hits:
        app_id, name = h.get("app_id", ""), h.get("name", "")
        if h.get("verification_verified") and (base_name(name) in loose or
                                               base_name(app_id.rsplit(".", 1)[-1]) in loose):
            return app_id, name
    return None


def flathub_match(pkg, info):
    """(app id, name) of the same app on Flathub, or None; looser name matches only for verified apps."""
    if not shutil.which("flatpak"):
        return None
    found = same_app_id(pkg, info)
    if found:
        return found
    want = {installed.norm_name(s) for s in (pkg.name, info["title"]) if s} - {""}
    loose = {base_name(s) for s in (pkg.name, info["title"]) if s} - {""}
    hits = search_hits(pkg, info)
    return same_name(hits, want) or verified_like(hits, loose)


def install_without_summary(app_id, name):
    """Install an app from Flathub and list it in Remove Apps."""
    if not windows.run_steps(_("Installing {name} from Flathub.").format(name=name),
                             [["flatpak", "install", "--system", "-y", "--noninteractive", "flathub", app_id]]):
        windows.failed(_("Installing {name}").format(name=name))
        return 1
    app_list.remember({"title": name, "package": app_id, "where": "flathub"})
    notify(_("{title} is installed.").format(title=name))
    return 0


def install(app_id, name):
    """Install an app from Flathub and list it in Remove Apps, and say so in a window when done."""
    if install_without_summary(app_id, name) != 0:
        return 1
    say(_("{title} is installed. Find it in Show Apps.").format(title=name) + "\n\n" +
        _(update_notes.UPDATES_FLATHUB))
    return 0
