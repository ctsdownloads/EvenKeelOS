# Wheelhouse

[Back to the EvenKeelOS README](../README.md)

## Wheelhouse

**EvenKeelOS Wheelhouse** (just **Wheelhouse** under its icon) is one window with a navy bar at the top and a row
of tabs under it. A ship is steered from its wheelhouse; this is where you steer your computer.
The Search or ask box in the middle of the top bar takes a tool's name or a plain question, such as "my disk is full"
or "something broke after an update". The answer screen shows the best match first, marked Best match, then up to five
more tools and guide pages, each with an Open button; Enter opens the best match. It matches words on the computer,
with no internet: small words such as "my" and "is" are skipped (each language has its own list), a word in a tool's
name counts double, and a word of four letters or more also finds longer words it starts, so "update" finds "updates".
Tools also carry everyday words, such as "broke" for Undo the last update. Show Apps has only Wheelhouse for these
tools: Install Package File, Remove Apps, Start Apps at Login, Repair App Boxes, Install Media Codecs and System
Update no longer have their own icons, because they are inside it. Double-clicking an .rpm, .deb, .exe or .msi file
still opens the right tool. The Windows-style start menu's System Update entry opens Wheelhouse on its Updates and
disk tab. With the standard layout, the logo menu at the top left has a Wheelhouse entry, in place of Extensions.

The seven tabs, left to right:

| Tab | What is on it |
|-----|---------------|
| Home | How the computer is doing, Finish setting up, a card for each part, and Quick fixes (below, Home) |
| Apps | Getting, adding and removing apps, codecs, a VPN, Webcam Control and Zoom |
| Updates and disk | Updates, then Disk and startup, then Advanced, with Boot options (below, each under its own heading) |
| Network safety | Home, Work or Public place for each network, and what each lets in |
| Shared folders | Folders other computers on a Home network can open |
| Look and feel | Desktop layout, colors, light and dark, the wallpaper slideshow, and fonts and text size |
| Help | The EvenKeelOS guide, problem details and every tool's command |

Every tab starts with a colored banner (its icon, the part of the ship it is, its title and a line about it), then its
tools as cards under their headings, three or four in a row. A card's name and line open its tool; a card with a
switch, like Webcam Control, works from the switch too. In a narrow window the cards go one under another. Some cards
open a page inside the tab, with a button at the top back to the tab: What updated and Boot options (Updates and disk), Apps and ports
let in (Network safety), Webcam Control (Apps), Light and dark, Wallpaper slideshow and Fonts and text size (Look and
feel), and Prefer the terminal? (Help).

Wheelhouse opens on Home. The tab of the page shown is lit, also on a page inside it; the guide's pages light Help, and the answer screen lights
none. In a window narrower than about 900 pixels (more with bigger text) the tabs scroll sideways, an arrow at the
end of the row moves them along (and back to the start from the end), and the top bar shows the wheel without the
word Wheelhouse, leaving room for the search box.

A tool's questions, lists, password box and progress show inside the Wheelhouse window, under the tool's name,
with a Back arrow at the top left of the top bar. Back leaves the tool open: a bar at the top of every page says it is waiting for
an answer or still working, and its **Show** button goes back to it. One tool runs at a time: picking another while
one is open says to finish it first, and Wheelhouse stays open until the open tool is done. The admin password box is GNOME's own, and picking a file opens GNOME's file window. Run from a
terminal, or at login, the same tools still open their own small windows.

### Home

The top of Home is a picture of the sea at dawn, with a dial at the right that fills the first time Home shows.

| Item | What it does |
|------|--------------|
| Top of Home | Says **All good** and **Your computer is in good shape** with **Update now**, or that a new version is ready with **Restart now**, or that automatic updates are paused until a day with **Resume now**, or that automatic updates are off with **Turn on**. The paused and off warnings show before **The startup partition is nearly full** (with **Details**). A warning turns it amber and puts an exclamation mark in the dial |
| Chips | Under the title: automatic updates on, paused or off, or a new version ready; how much disk space is free; and whether this computer is on a Home or Work network, in a Public place, on another firewall setting, or not connected. In a narrow window they go one under another; narrower still, the dial goes |
| Finish setting up | **Continue** opens the setup checklist: codecs, disk unlock, apps and Webcam Control. It shows until the checklist gets to its end (**Setup is done**); Later or stopping partway keeps it. See [First login](install.md#first-login) |
| Setup checklist | Under Quick fixes once setup is done, to go through it again |
| Your computer | Six cards: Updates, Disk (with **Free up space**), Network safety (the place and the network's name), Apps (with **Get apps**), Shared folders (what its tab's banner says) and Look and feel (the desktop layout). A card's name opens its tab. The cards rise in one after another the first time Home shows |
| Undo the last update | Goes back to the version before the last update |
| Free up disk space | Removes unused app parts, old update files and container images. Your files aren't touched |
| Save problem details | Saves recent errors to one file to email your helper |

With **Reduce Animation** on in Settings, Accessibility, Seeing, nothing on Home moves: the dial is full and the cards are
there from the start.

### Updates

The first part of the Updates and disk tab. Its banner says what automatic updates are doing (on, paused, off, or a
new version ready), amber when they need you, and its button is always the same update step as the top of Home's.

| Item | What it does |
|------|--------------|
| Update button | On the banner, the same update step as the top of Home: **Restart now** when a new version is ready (open apps are asked to close first), **Resume now** when updates are paused, **Turn on** when they're off, otherwise **Update now**, which runs System Update |
| What updated | Opens a page inside the tab that lists each update by date. See [What updated](#what-updated) |
| Automatic updates | Turns daily updates on or off. On is recommended. Shows On, Paused or Off. After an undo it shows the pause, with **Resume now** |
| Update firmware | Installs BIOS and device firmware updates. Keep it plugged in. When a Secure Boot security update doesn't fit in the computer's firmware storage, it says how to make room. See below |
| Undo the last update | Goes back to the version before the last update |

While automatic updates are on, VPNs, codecs and apps added to the system are checked every day too.

### What updated

Each update of the last year by date, newest first: automatic updates, System Update, the daily check of added apps,
firmware updates, and going back to the version before. Click one to see:

- **EvenKeelOS changes**: every change to EvenKeelOS itself in that update.
- **System packages**: each one added, removed or changed, with its old and new version.
- **Apps**: from the app store, Homebrew and app boxes. An app box lists only the apps you put in it.

Under each update it says when its system version first started, that it starts at the next restart, or that it was
replaced or taken out before it was used. What you install or remove yourself between updates, and what an app like Bazaar
updates, is listed as **Changes outside updates**, on the day it was noticed. An app with no new version number just says
updated. Nothing pops up.

The first time a computer has this page, it lists only the update it came with and
the firmware updates of the last year. On a shared computer, everyone sees the
system and the apps everyone has, and only you see your own apps. The lists stay on the computer, in
`/var/lib/evenkeel-os/update-history`.

### Apps

Three headings: **Add apps**, **Apps you added** and **Extras**.

| Item | What it does |
|------|--------------|
| Drop a file here | The first card, with a dashed edge. Drop an .rpm or .deb to install it, or an .exe or .msi to get its Linux version |
| Get apps | Opens Bazaar. The navy card |
| Install a package file | Installs an .rpm or .deb. See [Apps](apps.md) |
| Remove apps | Removes apps you added from package files |
| Start apps at login | Switches apps on or off at login |
| Repair app boxes | Rebuilds an app box that stopped working |
| Media codecs | Adds video and audio formats. See [Media codecs](building.md#media-codecs) |
| Remove media codecs | Takes them out again, after asking. Needs your password and a restart |
| Get a VPN | Mullvad, Proton, IVPN or NordVPN, kept up to date. See below |
| Windows programs | Pick an .exe or .msi to get its Linux version |
| Zoom meetings | If you chose your usual browser for Zoom, this lets you be asked about Chrome again. See [Zoom meetings](zoom.md) |
| Webcam Control | A card with a switch, off until you turn it on; the card opens its own page. See [Webcam Control](#webcam-control) below |

### Webcam Control

**Webcam Control** (Wheelhouse, Apps, Extras, and its own page from that card) adds a browser extension to
Brave and Chrome (from Flathub) for meetings in the browser: your camera's size,
frame rate, light, color and framing. It's off until you turn it on, here or in
the setup checklist, and turning it on or off asks for an administrator
password. If Brave or Chrome is open, close it and open it again. In a meeting,
it's in the browser's extensions menu (the puzzle piece). Turning it off takes it
out of both browsers.

If neither browser is installed, the switch says so and shows **Install
Brave** and **Install Chrome**; each installs that browser from Flathub only
when clicked. Chrome from Flathub is Google's own Chrome, put in its package by
volunteers, not by Google, and the switch says so.

It runs only on meeting sites, can't reach the network, and the meeting site
still asks before it can use the camera. A setting changes when you let go of
its slider or click it; there's no Apply button. **Reset** puts a setting back to the
camera's own value right away; the first time a camera is used with Webcam
Control, its own values are kept for that. If Reset puts back wrong values,
restart the computer, click **Forget** at the bottom of the popup, then join a
meeting. How it works:
[Webcam Control](building.md#webcam-control).

### Network safety

Every network is one of three places: **Home**, **Work** or **Public place**. The place is saved with that one
network (its firewall zone, `connection.zone`, in the network's own NetworkManager profile), so it follows that
network. A network with no place set is a Public place.

- **Public place** (`evenkeel-public`): nothing gets in. Only finding printers and devices (mdns) and getting an
  address (dhcpv6-client) work. SSH is off.
- **Work** (`evenkeel-work`): like a Public place, nothing gets in and your folders are never shared. You can
  still open the office's own shared drives (samba-client), find printers and get an address.
- **Home** (`evenkeel-home`): like Fedora Workstation's own setting, apps you run can be reached on ports 1025 to
  65535 (for example phones, file sharing, web development test servers). System services below 1025 stay closed.
  Unlike Fedora, SSH is off. Turning on [Shared folders](#shared-folders) also lets file sharing in on Home.

Fedora's own FedoraWorkstation zone leaves ports 1025 to 65535 open on every network, including public Wi-Fi; here
that is only on Home. A computer whose Work zone still lets them in is changed once, at its next start
(`evenkeel-os-work-update.service`).

**Let in, by app or port.** Each place can let in more than its own settings, one app or port at a time:

- **Let an app in** opens a list to search by name or port number. It starts with apps checked by hand against
  their own documentation (Jellyfin, LocalSend, Sunshine, Home Assistant, Foundry Virtual Tabletop, Barotrauma, each
  with the link that states its ports, in `build_files/let-in-checked.txt`) and Fedora's own firewall list (264 apps
  and games, such as Minecraft, Plex, Syncthing, Steam In-Home Streaming and KDE Connect). Typing also searches IANA's
  official list of ports (`/etc/services`). Each entry shows its ports and where they come from.
- **Open a port** lets in one port or a range (like 8080 or 2456-2458) for TCP, UDP or both, with a name you give it.
- On a **Public place**, both ask first: strangers on the same network could reach it too.
- File sharing (Samba, and the ports Windows uses to find a computer) can't be let in on Work or a Public place:
  folders are shared only on Home, in [Shared folders](#shared-folders).

What's let in is listed under the place, with a button to close it again. Closing never closes a port another entry
or the place itself still uses. On Home, SSH and printers have their own switches instead.

**The question.** Once per network, after you join a password-protected Wi-Fi that has no place yet, a small
window asks "Where is NETWORK-NAME?" with **Home**, **Work** and **Public place** (Public place picked). It shows at
login and when you join a new network. Closing the window without saving means it asks again at the next login. The
installer asks the same question after you join a password Wi-Fi (see [From the live USB](install.md#from-the-live-usb)).

Never asked:

- **Open Wi-Fi** (no password, including Enhanced Open): a Public place, since anyone can make a network with the
  same name. The page doesn't offer Home or Work for it; if one was set another way (in a terminal), the page says
  so and offers **Make it a Public place**.
- **Wired networks**: the computer keeps one wired setting for every cable you plug in, so a Home setting would also
  apply to a hotel's or an office's cable. They stay a Public place unless you change them on this page.
- **A hotspot this computer makes**: it keeps NetworkManager's own sharing setting, so devices on it still get an
  address. It isn't listed.

**The page.** **Network safety** (shield icon, after Apps) shows:

| Item | What it does |
|------|--------------|
| Banner | Says which network you're on and what it lets in. Its color follows the place: teal for Home, navy for Work, dark amber for a Public place. If the firewall isn't running, or new networks aren't a Public place, it turns amber and says so |
| Your networks | A card for every saved Wi-Fi and wired network, the connected one outlined, with **Home**, **Work** and **Public place** buttons (open Wi-Fi just says it is a Public place). The picked one is teal for Home, navy for Work and dark amber for a Public place. A change takes effect at once for a connected network, or the next time it connects if that can't be done at once |
| Log in from another computer (SSH) | A card with a switch, under **Also let in, on Home**. Off to start. On starts the SSH server and lets it in on Home, never on Work or a Public place. Shows on only when both are true. Asks for the administrator password. If the change fails, it says why |
| Share my printer | A card with a switch, under **Also let in, on Home**. Off to start. On shares printers plugged into this computer and lets them be reached on Home, never on Work or a Public place. Shows on only when both are true. Asks for the administrator password. If the change fails, it says why |
| Apps and ports let in | The third card under **Also let in, on Home**; it opens its own page. Pick a place (it starts on the place of the network you're on) to see what it lets in beyond its own settings. **Let an app in** and **Open a port** add to it, and each entry's bin closes it again. Each change asks for the administrator password |

Changing a network's place doesn't ask for a password for an administrator user (Fedora's NetworkManager rule for
the wheel group). Other users are asked by NetworkManager.

If a computer updated from an older EvenKeelOS still has another default zone (for example Fedora's
FedoraWorkstation), the banner turns amber and says new networks aren't a Public place yet. Its **Fix** button
(asks for the password) makes Public place the default.

GNOME's own Public folder sharing (Settings, Sharing, File Sharing) uses a random port, so it only works on a Home
network.

In a terminal:

    nmcli connection modify NETWORK connection.zone evenkeel-home    # or evenkeel-work, evenkeel-public
    pkexec /usr/libexec/evenkeel-os-tools-admin firewall ssh on      # or off; same for ipp
    pkexec /usr/libexec/evenkeel-os-tools-admin firewall default
    pkexec /usr/libexec/evenkeel-os-tools-admin let-in work app minecraft          # home, work or public
    pkexec /usr/libexec/evenkeel-os-tools-admin let-in home ports "My game" 2456-2458/udp
    pkexec /usr/libexec/evenkeel-os-tools-admin let-in home remove "ports:2456-2458/udp"

All but the first ask for the administrator password. What's let in is listed in `/etc/evenkeel-os/let-in.json`.

### Shared folders

Lets other computers on a Home network open folders you pick, like Windows file sharing (it uses Samba). Nobody types
an address. A Mac finds this computer in Finder under Network, a Linux computer in Files under Network, and a
Windows PC under Network in File Explorer. Macs and Linux find it through Avahi (the computer announces itself).
Windows finds it through wsdd. A Windows PC lists other computers only when its own network is set to Private (in
Settings, Network and internet); on a Public network Windows turns network discovery off.

Sharing works only on networks set to **Home** in [Network safety](#network-safety). Never on Work or a Public place.
Samba and wsdd run only while a Home network is connected and at least one folder is shared by someone with a sharing
password, and stop by themselves when you leave it. Windows finds the computer only on the Home network. Macs and
Linux computers on another network connected at the same time may still see its name, but can't open it: turning
sharing on lets file sharing (port 445) into the Home firewall zone only, and turning it off takes it back out. The ports Windows
uses to find the computer are already open on Home. The switch is for everyone on this computer.

A wired network set to Home counts as Home on any cable you plug in, so the banner turns amber as a reminder when
sharing runs over a wired Home network.

**Passwords.** Other computers ask for your user name (your login name on this computer) and the sharing password.
The sharing password is separate from your login password, and has at least 8 characters. Each computer can remember
it. Nothing is ever shared as a guest (no password). Turning sharing on the first time asks you to set the sharing
password first. Changes ask for an administrator password (not again for a few minutes after).

**Folders.** Only folders inside your own home folder can be shared. Not the home folder itself, not hidden folders
(names starting with a dot, which hold settings and keys), and not folders that belong to someone else. A folder is
shared under its own name. A new folder starts as **Read only**. Change it in the list. Changing or removing a folder
drops only the connections open to that folder. A folder whose name isn't readable text (from an old zip file, say)
can't be shared: rename it first.

Everything another computer does in a shared folder is done as you. Files saved from other computers belong to you
(no permission errors), and other computers can't reach anything you couldn't. Shortcuts (symlinks) inside a shared
folder that point outside it don't open.

**The page.** **Shared folders** (folder icon, after Network safety) shows:

| Item | What it does |
|------|--------------|
| Banner | Says whether sharing is off, on (**Sharing on NETWORK**, and the name other computers see), waiting (**Sharing waits for a Home network**, on a Work network, a Public place or not connected), or **Nothing is shared yet** (no folder, or no sharing password). It turns amber for **Sharing didn't start**, for sharing over a wired Home network, and for **Shared folders can't start**, when `/etc/samba/smb.conf` was changed on the computer so it no longer includes the shared folders list (the switch can still turn sharing off) |
| Share folders on Home networks | A card with a switch, under **Sharing**. Turns sharing on or off. On a Work network or a Public place it shows off and greyed out, with **Off here:** and the network's name: sharing never runs there. If you turned it on, it comes back on by itself on a Home network; change it from a Home network |
| Sharing password | A card under **Sharing** with a **Set** or **Change** button |
| Add a folder | The dashed card under **Sharing**. Pick a folder in your home folder to share |
| Each shared folder | A card under **Folders** with its name, its place in the home folder, **Read only** and **Read and write** buttons, and a trash button to stop sharing it. A folder that was moved or deleted gets an amber edge and a warning icon, says **Folder not found**, and has only **Stop sharing it** |

GNOME's own Settings, Sharing, File Sharing (the Public folder, WebDAV) is a separate thing and is left as it is.

In a terminal:

    pkexec /usr/libexec/evenkeel-os-tools-admin sharing on             # or off
    pkexec /usr/libexec/evenkeel-os-tools-admin sharing add FOLDER ro  # or rw
    pkexec /usr/libexec/evenkeel-os-tools-admin sharing mode FOLDER ro # or rw
    pkexec /usr/libexec/evenkeel-os-tools-admin sharing remove FOLDER
    pkexec /usr/libexec/evenkeel-os-tools-admin sharing password       # reads the password from standard input

These ask for the administrator password. Root and system accounts can't share folders.

### Disk and startup

On the Updates and disk tab, after Updates.

| Item | What it does |
|------|--------------|
| Disk space | A wide card: how much is free and how much is used, with a bar, updated after Free up space |
| Free up space | The disk card's button: Free up disk space, which removes unused app parts, old update files and container images. Your files aren't touched |
| Unlock disk automatically | Lets the security chip (TPM) unlock an encrypted disk at startup. Shows On or Off |

Boot options and Restart into BIOS settings are under [Advanced](#advanced). See [Boot options](#boot-options).

### Boot options

Boot options are settings the computer starts with (kernel settings). Some fix screen flicker or a drive that freezes.
You can turn on a common fix, or type your own setting.

Switches and typed settings are only picked at first: a **Not saved yet** row appears with **Apply** and **Cancel**.
**Apply** saves everything picked as one change; **Cancel** puts the switches back. Saving takes about a minute. While
it saves, the status row says **Saving your change. This takes about a minute.** and **Don't restart until it says
it's done.**, nothing in the section can be clicked, and the system holds restarts and shutdowns until it's finished
(a restart in the middle would lose the change; an administrator can still force one). Then it reads back the next
start's settings and says **Done. Your change starts when you restart.** with **Restart now**, **Saved. The computer
already uses these settings, so no restart is needed.**, or **It didn't work** with the reason. Closing the password
window keeps your picks, to apply again. Each switch also says **On now**, **On after you restart** or **Off after
you restart**. A setting the computer already starts with on its own (like `quiet`) can't be typed here.

Each change asks for the administrator password, every time, and makes a new system version. The old version stays
as the fallback, and **Undo the last update** or automatic rollback can go back to it. A change starts at the next
restart. If an update is already waiting, it keeps the change, and updates after it carry the settings forward.

If the computer doesn't start properly with a new setting, automatic rollback goes back to the version before. The
note at the next login says the boot options caused it, and automatic updates aren't paused. **Undo the last update**
also knows a boot options change isn't an update: it offers to drop a waiting change, or to go back to the boot
options from before, and automatic updates aren't paused. When an update is waiting too, the change is part of the
waiting version, so dropping the update drops the change with it.

A setting the computer already had (like `quiet`) isn't counted as added, so taking out your settings never takes out
the system's own.

**The page.** **Boot options** is a card under **Advanced** on the Updates and disk tab; it opens its own page, with
**Updates and disk** at the top to go back, and three groups:

| Item | What it does |
|------|--------------|
| Boot options | A status row: **In use**, **No boot options added**, **Saving your change**, **Done. Your change starts when you restart.** with a **Restart now** button, or **It didn't work** with the reason. Under it, **Not saved yet** with **Apply** and **Cancel** while something is picked. It shows what the next start really uses, so after a rollback a setting that caused it isn't shown |
| Common fixes | One switch for each fix in the list below. A switch shows what's picked; its line says **On now**, **On after you restart** or **Off after you restart** |
| Your own settings | An entry, **Add a setting, like amdgpu.abmlevel=0**, and a row with a trash button for each setting you added. Risky ones say why under their name |

While a change is being saved, the section shows its progress and nothing in it can be clicked.

**Common fixes.** These are fixes people commonly report. Each one can cost a little battery, so turn one on only for a
problem you have.

| Fix | Setting | For |
|-----|---------|-----|
| AMD: white flickering | `amdgpu.sg_display=0` | The screen flashes white, often with an outside display |
| AMD: flicker, turn off Panel Self Refresh | `amdgpu.dcdebugmask=0x10` | Flicker or glitches when the picture is still |
| AMD: flicker, turn off Panel Replay | `amdgpu.dcdebugmask=0x400` | Glitches on newer AMD chips |
| AMD: flicker, turn off both | `amdgpu.dcdebugmask=0x410` | When neither of the two above is enough |
| AMD: screen dims or shifts colors on its own | `amdgpu.abmlevel=0` | Turns off adaptive backlight |
| Intel (older chips): flicker or freezes | `i915.enable_psr=0` | Turns off Panel Self Refresh |
| Intel (newest chips): flicker or black flashes | `xe.enable_psr=0` and `xe.enable_panel_replay=0` | Turns off Panel Self Refresh and Panel Replay |
| Drive freezes or disappears | `nvme_core.default_ps_max_latency_us=0` | Keeps the drive out of its deepest power saving |

The three `amdgpu.dcdebugmask` choices replace each other: turning one on replaces the one that was on.

**Typing your own.** Type one or more settings and press the apply button. Names are read the way the kernel reads
them: `-` and `_` are the same, and `0x0` or `00` is the same as `0`.

- Risky settings show **This setting is risky**, with the reason, and **Cancel** or **Add anyway**:
  - security turned off or weakened: `selinux=0`, `enforcing=0`, `security=`, `lsm=`, `lockdown=`,
    `module.sig_enforce=0`, `mitigations=off`, `nopti`, `pti=off`, `spectre_v2=off`, `nospectre_v1`, `nospectre_v2`,
    `nokaslr`, `iommu=off`, `intel_iommu=off`, `amd_iommu=off`, `audit=0`, `sysrq_always_enabled`,
    `spectre_v2_user=off`, `spec_store_bypass_disable=off`, `nospec_store_bypass_disable`, `l1tf=off`, `mds=off`,
    `retbleed=off`, `tsx=on`, `nosmap`, `nosmep`, `kvm.nx_huge_pages=off`;
  - starting without the desktop or into a shell: `rd.break`, `rd.shell`, `single`, `emergency`, `rescue`,
    `rd.rescue`, `rd.emergency`, `1` to `4`, `s`, `systemd.unit=` (anything but `graphical.target`),
    `rd.systemd.unit=`, `systemd.mask=`, and `rd.shell`, `systemd.debug_shell` or `rd.systemd.debug_shell` with any
    value but off (like `0` or `no`);
  - no picture: `nomodeset`, `amdgpu.dc=0`, and any `.modeset=0`;
  - may not start, or loses hardware: `acpi=off`, `acpi=noirq`, `noapic`, `nolapic`, `nosmp`, `noefi`, `mem=`,
    `memmap=`, `maxcpus=`, `nr_cpus=`, `efi=noruntime`, and anything with `blacklist` in its name.

  Settings that only make the computer stricter aren't warned about, like `selinux=1`, `enforcing=1`,
  `module.sig_enforce=1`, `rd.shell=0` or `mitigations=auto,nosmt`.
- Refused, because the system sets them itself and changing them stops it starting: `root`, `rootflags`,
  `rootfstype`, `ostree`, `rw`, `ro`, `BOOT_IMAGE`, `initrd`, `fstab`, `rd.fstab`, `rd.auto`, `systemd.volatile`,
  `luks`, and anything starting with `rd.luks`, `luks.`, `rd.lvm`, `rd.md`, `rd.dm`, `ostree.`, `composefs` or
  `mount.usr`.
- Refused, because they run a program with full control while the computer starts: `init=`, `rdinit=` and anything
  starting with `systemd.run`.
- Anything starting with `evenkeel_os.` is for **Test automatic rollback** and is refused. Changes are refused while a
  rollback test copy is running.
- Text that isn't a setting is refused, and so are values with quotes or spaces. Letters, numbers and `. _ - , : / +
  = @ !` work, like `video=eDP-1:1920x1080@60` or `acpi_osi=!`.
- You can add up to 20 settings, and each name only once.

In a terminal:

    pkexec /usr/libexec/evenkeel-os-boot-options set SETTING...

Give it the full list of settings you want added. With no settings, it takes them all out, and common fixes left out
are taken out too. It asks for the administrator password every time. It refuses what Wheelhouse refuses, but
doesn't warn about risky settings. Only Wheelhouse does.

### Look and feel

The tab shows the two desktop layouts as cards with a screenshot of each (the installer's layout step shows the same
two), then cards for Dark style (with **Off**, **Sunset to sunrise** and **Custom times** buttons), Accent color and
wallpaper, and Wallpaper slideshow (with its switch), then a wide Fonts and text card with **A-** and **A+** for the
text size, **Change fonts** and **Back to the original**. Dark style, Wallpaper slideshow and Change fonts open their
own pages with everything below.

| Item | What it does |
|------|--------------|
| Desktop layout | Pick Standard (the top bar) or Windows-style (the bottom bar and start menu, which opens on the desktop at login); the one in use says **In use**, and one picked now says **From your next login**. It takes effect after you log out and back in |
| Accent color and wallpaper | Opens Settings, Appearance. Folder icons follow the accent color |
| Light and dark | **Dark style**: Off, Sunset to sunrise, or Custom times (Dark from, Light from). Sunset and sunrise are worked out each day for your time zone's city, with no location service. It switches only at the change, so if you switch it yourself it stays that way until the next change. Night Light in Settings only warms the colors; this switches the whole style |
| Wallpaper slideshow | Pick a folder of your pictures (JPEG, PNG or WebP). The wallpaper changes to the next one, in name order, every hour, every day or at each login. Turn **Slideshow** off to keep the picture you have |
| Fonts and text | The fonts for menus and windows, documents, and code and the terminal, and **Text size** (1.00 is normal; Large text in Settings, Accessibility is 1.25). **Back to the original** puts all four back. Bigger text also makes the start menu's icons (and the standard layout's start button) bigger right away (other apps' windows are up to each app), Wheelhouse grows at once, and EvenKeelOS's other windows, such as System Update's, start that much bigger the next time they open (Wheelhouse no bigger than the screen, other windows no wider than 1200). GNOME's own Settings has none of these |

### Help

| Item | What it does |
|------|--------------|
| EvenKeelOS guide | How to do things, step by step. It opens on a list of topics: **New to EvenKeelOS?**, **The desktop**, **Files**, **Apps**, **Internet and networks**, **Printing**, **Updates and safety**, **Making it yours**, **Disk and startup** and **Getting help**, each also a card on Help. A topic is a page of numbered steps. **Show me** next to a step opens the Wheelhouse page, Settings page or topic it names, and the back arrow at the top left goes back one page at a time, to the guide. The same text is in [EvenKeelOS guide](guide.md). At login, **New to EvenKeelOS?** opens after the setup checklist, until **Don't show this again at login** at its end is ticked, and never after **I already use Linux** in the installer |
| Undo the last update | Goes back to the version before the last update |
| Test sleep | Puts the computer to sleep for 20 seconds, then checks that everything still works |
| Save problem details | Saves recent errors to one file to email your helper |
| Prefer the terminal? | A card under **When something goes wrong** that opens a page with every tool's command, each with a copy button |

### Advanced

The last part of the Updates and disk tab, as smaller cards: Boot options (above), Restart into BIOS settings, and
the two tests.

| Item | What it does |
|------|--------------|
| Restart into BIOS settings | Restarts straight into the BIOS screen |
| Test automatic rollback | Checks that the computer goes back by itself when a new version doesn't start, and that important settings are put back when they're deleted. See below |
| Test warning messages | Measures this computer now and shows the readings, then whether the real warning would show; when it would, the warning's text follows, filled in with the readings (without its buttons). **Firmware storage full**: free room in the firmware storage, then a check for updates (as Update firmware does) and whether fwupd holds one back for room, with fwupd's own numbers. **Startup partition nearly full**: `/boot`'s size and free room (counting the room ext4 keeps for root, which updates use) and what this kernel and its startup files take, to one decimal. **Automatic disk unlock stopped working**: whether unlock is on and this start's log shows the disk password was needed. If the firmware gives no number or `/boot` isn't mounted, it says so instead. Nothing changes. Also `evenkeel-os-tools test-messages` |

### Commands

`evenkeel-os-tools` opens the window on Home. `evenkeel-os-tools --page=updates` (or `home`, `apps`, `network`,
`sharing`, `look`, `help`, or `guide` for the EvenKeelOS guide) opens it on that tab; any other name opens Home. All the old commands still work, such as `evenkeel-os-tools firmware`,
`evenkeel-os-packages install`, `evenkeel-os-update` and `evenkeel-os-codecs`.

### Details

**Passwords.** No password for an admin at the computer: automatic updates on,
the pause after an undo and resuming it, disk unlock (it asks the disk password
instead) and freeing space. These keep the admin password, because a bad
program could misuse them: automatic updates off, undo, firmware, the rollback
test, adding apps to the system, and getting a VPN.
Desktop layout changes only your own desktop, so it never asks.

**Unlock disk automatically.**

- Needs a disk encrypted at install and a TPM 2.0 chip. Secure Boot should be on.
- Asks for the disk password once, then a restart. Five wrong passwords lock it
  for an hour.
- If the disk moves or startup settings change (a BIOS update, a firmware
  security update, Secure Boot keys restored or Secure Boot off), the disk
  password is asked at every start. After you log in, Wheelhouse asks
  **Set it up again?**, which needs the disk password once; once it's set up
  again, it doesn't ask again until a start needs the password.

**Full firmware storage.** The computer's firmware keeps Secure Boot's keys and
lists in a small storage chip of a fixed size. When a Secure Boot security update
won't fit, **Update firmware** says how much is free and what it needs, with the
numbers fwupd gives. If an
earlier Linux system left crash reports there, it offers to delete them (they're
only crash records; needs your password), then a restart and **Update firmware**
again. Otherwise it gives the steps: restore the factory Secure Boot keys in the
BIOS, allow Microsoft's third-party certificate where the BIOS offers it (without
it EvenKeelOS can't start with Secure Boot on), save, and run it again; if that's
not enough, a BIOS update from the maker. EvenKeelOS's own kernel doesn't write
crash reports there.

**Startup partition.** The partition with the kernels (`/boot`) holds about
268 MB per system version, and up to three during an update. When it has less
room than one more version, Home warns with **Details**
(`evenkeel-os-tools boot-space`): an update then drops the earlier version kept
for Undo the last update to make room, and later updates may stop installing. New
installs make it 2 GB; computers installed before that have 1 GB, and
reinstalling is the fix.

**Undo the last update.** Sets the previous version to start next time (like
`rpm-ostree rollback`). Versions from the same day show the time too. A
downloaded update waiting for a restart can be dropped with **Don't use it**. After an undo, **Use the newer version** goes forward
again. An undo (or **Don't use it**) pauses automatic updates for 3 days, so the
bad update doesn't come straight back; they turn back on by themselves. System
Update still works by hand. If the problem returns after the pause, turn off
Automatic updates and tell your helper.

**Test sleep.** The computer sleeps for about 20 seconds and wakes up by itself.
Then it says whether everything that worked before the sleep still works, or
lists what broke and offers **Undo the last update**. It says so when sleep can't
be tested: the computer hasn't slept and woken up here yet, its clock can't wake
it, sleep is switched off, or it's a virtual machine. If the computer freezes in
this test or the screen stays black, nothing goes back by itself: turn it off and on, then use Undo. Needs the admin password. When the sleep test
offered after updates was turned off with **Don't ask again**, **Ask after updates
again** here turns it back on (see [Updating and rolling
back](install.md#updating-and-rolling-back)).

**Test automatic rollback.** Pick a real problem to test: **Quick test** (a
start-up check fails), **No login screen**, **No networking**, **Stuck while
starting**, **Login loop**, or **Freeze** (a kernel crash at the login screen;
you turn it off and on), **Locks up while starting** (the same, before the login
screen), **Graphics chip stops answering** (it writes the line AMD's driver logs
when restarting the chip fails; nothing really breaks), **Black screen** (it
writes the line logged when the screen stops updating: with no login it goes back
after two 5-minute waits, and with a login the version stays and a window shows
the error; open this test again to remove its marker; a computer that logs in by itself
restarts without asking), **Freeze after sleep**
(click **Test now** when the sleep test is offered; the computer locks up as it
wakes, and turning it off and on once brings this version back; **No thanks** ends
the test at the next restart), or one that breaks something that worked: **Sound
driver blocked**, **Wi-Fi driver blocked**, **Bluetooth driver blocked**,
**Graphics driver blocked** (each blocks the driver this computer uses with
`module_blacklist=`), **Printing service off**, **Firewall off**, **Update
program broken** (a bind mount over `uupd` until the restart) or **A system
service fails** (ModemManager, or switcheroo-control). Those wait for a login;
about 3 minutes after it, a window asks before each restart: **Restart now**,
or **Not yet** to save your work first (nothing restarts until Restart now).
Graphics driver blocked restarts by itself after 2 minutes with no answer,
because the screen may stay black. With nobody logged in, each start waits 15
minutes, then restarts without asking. The note names what broke. A driver test keeps any driver blocks you set in
Boot options. They refuse, and say why, when this computer
doesn't have that thing or it wasn't working, when the driver is built into
the system, or when no list of what works has been saved yet (4 minutes after
a good start). It makes a test copy of the running version with that
problem (`rpm-ostree kargs --append=evenkeel_os.test_rollback=KIND`; nothing
breaks without that kernel argument). At the restart the test copy really
breaks: 2 bad starts in a row (each picked test says what you'll see), then the
computer goes back to the version it had, removes the test copy and says the
test worked at the next login (after every rollback, not just the first). The
other tests break the start before there's a desktop, so they restart without
asking, and can't be stopped once started; their start question says so. The
test copy takes the place of the earlier version kept for Undo, so Undo has
nothing to go back to until the next update. Needs the admin password, and a
computer installed from a newer live USB (see
[Automatic rollback](install.md#updating-and-rolling-back)). If the computer is
still running a test copy, the tool offers to remove its marker instead
(`rpm-ostree kargs --delete=evenkeel_os.test_rollback=KIND`, plus its driver block).

The other test is **Important settings deleted**. It is not a test copy (no
kernel argument): it really deletes `/etc/passwd`, `/etc/shadow`, `/etc/group`,
`/etc/gshadow`, `/etc/fstab`, `/etc/pam.d` and `/etc/sudoers`, then restarts
right away, so save your work first. The command behind it is
`/usr/libexec/evenkeel-os-settings-test`. It has its own permission and asks
for the admin password every time (a password typed a few minutes before isn't
reused). Before deleting, it starts greenboot's retry counter. The next start
finds them broken, puts them back and restarts. A message at login says the
test worked and lists what was put back. If the repair doesn't work and the
computer goes back to the earlier version, the message says the test didn't
work (no pause of automatic updates). It refuses, and says why, when the
computer was installed before automatic rollback, an update is waiting for a
restart, a test copy is running, no copy of the settings has been saved since
this start (wait a few minutes), there's no earlier version to fall back to
(run it after the next update), the earlier version doesn't have the settings
repair yet (run it after the next update), or another version is set to start next (after
Undo the last update or picking a version in the boot menu; restart first). It
also refuses when greenboot was switched off with `systemctl mask`. If deleting
stops partway or the restart doesn't start, it says the settings are already
deleted and to restart now. The test's marker is cleared at any good start.

**Get a VPN.** Pick Mullvad, Proton, IVPN or NordVPN. It asks you to confirm, then the password. It adds that
company's own download source and the app to the system (not a box), then offers a restart. Nothing is installed until
you pick one. After the restart it asks **Turn it on** at login. Also `evenkeel-os-tools vpn` and
`evenkeel-os-packages vpn`. See [VPNs](vpn.md).

**Save problem details.** Saves `problem-details-<date>.txt` to Documents:
system version and hardware, recent warnings and errors, the last 3 days of
updates, Flatpaks and boxes, and the logs of Install a package file and
Wheelhouse. Box apps' own logs stay out. Nothing is sent anywhere.
