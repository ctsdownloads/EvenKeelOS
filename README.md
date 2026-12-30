# EvenKeelOS

A desktop that just works. It is a derivative of **Fedora®**, built on Fedora
Remix GNOME 45 (Fedora Silverblue without Fedora's branding), with packages, the
updater and Homebrew setup from
[Bluefin](https://projectbluefin.io/).

[![Build](https://github.com/ctsdownloads/EvenKeelOS/actions/workflows/build.yml/badge.svg)](https://github.com/ctsdownloads/EvenKeelOS/actions/workflows/build.yml)
[![Status](https://img.shields.io/badge/status-alpha-orange.svg)](#status)
[![Base](https://img.shields.io/badge/base-Fedora%20Remix%20GNOME%2045-1f6feb.svg)](https://forge.fedoraproject.org/atomic-desktops/remix-preview)
[![Desktop](https://img.shields.io/badge/desktop-GNOME%20%7C%20Wayland-green.svg)](https://www.gnome.org/)
[![Signed](https://img.shields.io/badge/images-signed%20with%20cosign-lightgrey.svg)](docs/install.md#checking-that-updates-are-real)
[![License](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)

## Contents

<!-- contents -->
- [Status](#status)
- [Who it's for](#who-its-for)
- [How this system works](#how-this-system-works)
- [What's in it](#whats-in-it)
- [System requirements](#system-requirements)
- [Documentation](#documentation)
- [Known limitations](#known-limitations)
- [Source code](#source-code)
- [Credits](#credits)
- [License](#license)
- [Trademarks](#trademarks)
<!-- /contents -->

## Status

> ⚠️ **Alpha.** Something can break on any day, there's no warranty or
> support, and you can roll back with `rpm-ostree rollback`.

A failed image build doesn't update installed computers: they keep the last good build,
and the failure opens an issue in this repository ([how it's built](docs/building.md#how-its-built)).

Not an official Universal Blue or Bluefin product.

## Who it's for

Gaming? Get [Bazzite](https://bazzite.gg/). Cloud-native developer? Get
[Bluefin](https://projectbluefin.io/). Just want a computer that works?
EvenKeelOS.

## How this system works

EvenKeelOS is **image-based**: the system arrives as one tested piece that apps
can't change, so it stays working.

- **Updates** download a new image in the background, used from the next restart.
- **The previous version stays on disk**, so you can go back
  ([Updating and rolling back](docs/install.md#updating-and-rolling-back)).
- **Apps** come from Bazaar or go into a box, and onto the system only when they
  have to.

## What's in it

| Part | Details |
|------|---------|
| Base | [Fedora Remix GNOME 45](https://forge.fedoraproject.org/atomic-desktops/remix-preview), Fedora Silverblue without Fedora's logos, from Fedora's Atomic Desktops team, with Fedora's release packages replaced by the generic ones |
| Packages | firefox, v4l-utils, toolbox, distribution-gpg-keys (RPM Fusion's signing keys), and the Bluefin packages (xdg-terminal-exec among them) in [`build_files/bluefin-packages.txt`](build_files/bluefin-packages.txt) |
| Updates | Automatic with `uupd`: system, Flatpaks, app boxes and Homebrew, paused for 3 days after an undo. A failed automatic update retries quietly, with no pop-ups; a note shows only after failures on 3 different days. What updated in Wheelhouse lists each update by date with what it changed. Apps added to the system by name (VPNs, codecs) are also checked daily in their own download sources. See [Updating and rolling back](docs/install.md#updating-and-rolling-back) |
| Automatic rollback | [greenboot](https://github.com/fedora-iot/greenboot-rs): a new version that fails 2 starts in a row (no login screen, no networking, stuck or frozen while starting, a login loop, a black screen, a graphics chip that fails, or something that worked at the last good start now broken) goes back to the previous one by itself, and the next login names what broke. After a failed start it also puts back broken important settings from a copy of /etc saved after the last good start. After an update that can affect sleep, a window offers a 20-second sleep test: if sleep is broken it offers to go back, and after a freeze or a black screen it goes back by itself. New installs only. Each case can be tested for real in Wheelhouse. See [Updating and rolling back](docs/install.md#updating-and-rolling-back) |
| Trusted certificate list | The list of certificates the computer trusts for secure websites and connections is rebuilt at every start from Fedora's current list plus any certificate files added to it, so certificates Fedora replaces or drops are replaced or dropped here too. Add certificates in `/etc/pki/ca-trust/source/anchors`; a link added by hand in `/etc/pki/tls/certs` is gone after a restart |
| Homebrew and ujust | As on Bluefin, for terminal users |
| Services on by default | Fedora's defaults, plus Tailscale (idle until you sign in) and Podman's container auto-updates, as on Bluefin |
| Codecs | Not included (patents). The [setup checklist](docs/install.md#first-login) and **Media codecs** in Wheelhouse, Apps offer them, with no password for an admin. Updates keep working after adding them. See [Media codecs](docs/building.md#media-codecs) |
| Apps from .rpm and .deb files | **Install a package file** in Wheelhouse, Apps puts them in a box; **Remove apps** there takes them out. An .rpm printer driver is recognized wherever the maker puts its files, and offered for the system instead. See [Apps from .rpm and .deb files](docs/apps.md#apps-from-rpm-and-deb-files) |
| Windows programs (.exe and .msi) | Opening one offers a Linux app: the same program's Linux version (Flathub, Fedora or Ubuntu), ArtCraft for Adobe programs, a hand-picked replacement for programs with no Linux version (Office, iTunes, Skype), or an app of the same kind. See [Windows programs](docs/apps.md#windows-programs-exe-and-msi) |
| Zoom meetings | Joining from a Zoom invite opens the meeting in Zoom's web version in Google Chrome; the first time, it offers to install Chrome from Flathub (or use the usual browser). See [Zoom meetings](docs/zoom.md) |
| Teams and Webex meetings | They run in the browser: meeting links open there. Their .rpm and .deb files aren't installed (the window offers the website instead), Windows installers offer the website, and Bazaar hides the unofficial Teams app. See [Files that cannot be installed](docs/apps.md#files-that-cannot-be-installed) |
| Webcam Control | A browser extension for meetings in Brave and Chrome: your camera's size, frame rate, light, color and framing. Settings change when you let go of a slider, and Reset puts the camera back the way it was. Off until you say yes in the setup checklist or turn on its switch in Wheelhouse, Apps; with neither browser installed, it offers Brave or Chrome (from Flathub, where Chrome is packaged by volunteers, not Google) and installs only the one picked. No kernel module, no Secure Boot key to enroll. See [Webcam Control](docs/wheelhouse.md#webcam-control) |
| VPNs | Get a VPN in Wheelhouse adds Mullvad, Proton, IVPN or NordVPN from that company's own download source, which is locked to its signing key and checked at every build. Nothing is installed until you pick one. Downloaded VPN files and Windows VPN installers install it the same way, and it is checked daily for updates. See [VPNs](docs/vpn.md) |
| Flathub | Added on first boot; Fedora's own Flathub entry is removed |
| EvenKeelOS Wheelhouse | One window with a navy top bar, seven tabs (Home, Apps, Updates and disk, Network safety, Shared folders, Look and feel, Help) that scroll sideways in a narrow window, each tab a banner and cards (some opening a page inside the tab, with a way back), and a Search or ask box: type a tool's name or a plain question such as "my disk is full" and an answer screen shows the best match first, then other tools and guide pages that fit. It has system updates, automatic updates, firmware, undo the last update, installing and removing apps, media codecs, getting a VPN, Webcam Control, network safety, shared folders, disk space and unlock, boot options, BIOS settings, the desktop layout (with a screenshot of each), light and dark on a schedule, a wallpaper slideshow, fonts and text size (the start menu's icons and EvenKeelOS's own windows grow with the text), problem details, the setup checklist, the automatic rollback test and test warning messages. Home shows how the computer is doing over a picture of the sea at dawn (the Updates and disk tab always offers the same update step as Home: Restart now, Resume now, Turn on or Update now), with a card for each part and Finish setting up until the setup checklist got to its end, and warns when the partition with the kernels runs low, Update firmware says how to make room when a Secure Boot update doesn't fit in the firmware's storage, and after a firmware or Secure Boot change it offers to set up disk unlock again. Each tool's questions and progress show inside the window. See [Wheelhouse](docs/wheelhouse.md#wheelhouse) |
| Network safety | Every network is Home, Work or Public place, saved with that network, and the banner's color shows which. Public place and Work let nothing in, and folders are shared only on Home. Home lets in apps you run on ports 1025 to 65535, with SSH off. **Let an app in** (from a hand-checked list, Fedora's firewall list and IANA's port list) and **Open a port** let in more, per place, with a warning first on a Public place. See [Network safety](docs/wheelhouse.md#network-safety) |
| Shared folders | Lets other computers on a Home network open folders you pick, like Windows file sharing. Macs, Linux computers and Windows PCs find it by themselves, with no address to type; other computers ask for your user name and a separate sharing password once. It never shares as a guest and works only on Home networks. See [Shared folders](docs/wheelhouse.md#shared-folders) |
| EvenKeelOS guide | How to do things, step by step, in Wheelhouse, Help: New to EvenKeelOS? (for people coming from Windows), the desktop, files, apps, internet and networks, printing, updates and safety, making it yours, disk and startup, and getting help. Show me buttons open the place a step names, and the back arrow returns to the guide. New to EvenKeelOS? opens at login after the setup checklist until its box is ticked; not after **I already use Linux** in the installer. See [EvenKeelOS guide](docs/guide.md) |
| Boot options | In Wheelhouse, Updates and disk, Advanced, on a page of its own. Switches for common fixes to screen flicker (AMD and Intel), screens that dim on their own, and drive freezes, and a box to add your own kernel settings, like `amdgpu.abmlevel=0`. A setting that could stop the computer starting or weaken its security asks first, and settings the system sets itself are refused. Picks are saved together with **Apply**, which asks for the administrator password every time and shows its progress; restarting is held until it's saved, and it says when it's done (and whether a restart is needed) or why it didn't work. A change makes a new system version (the old one stays as the fallback) and starts at the next restart. See [Boot options](docs/wheelhouse.md#boot-options) |
| Desktop | Teal accent color, with folder icons that follow whatever accent color you pick in Settings, Appearance; 7 EvenKeelOS wallpapers, each with a day picture for light mode and a night one for dark mode; minimize and maximize buttons, no hot corner, battery percentage shown |
| Dock | Firefox, Calendar, Files, Bazaar and Text Editor |
| Logo Menu | The [Logo Menu](https://github.com/Aryan20/Logomenu) extension on the top-left logo: About My System, Activities, App Grid, Bazaar, Resources, Ghostty, and Wheelhouse, which the build puts in place of Extensions |
| Windows-style layout | Optional, per user: a bottom bar from [Dash to Panel](https://github.com/home-sweet-gnome/dash-to-panel) and a start menu from [ArcMenu](https://gitlab.com/arcmenu/ArcMenu) on the EvenKeelOS logo, opening to the app categories, with Settings, System Update and Wheelhouse. It opens on the desktop at login, with no overview. Pick it in the installer (**Coming from Windows** picks it for you), or switch any time in Wheelhouse, Desktop layout (or `evenkeel-os-layout windows` / `current`), then log out and in |
| Terminal | [Ghostty](https://ghostty.org/), replacing Ptyxis everywhere. Built into the image from its makers' signed source code ([`build_files/build-ghostty.sh`](build_files/build-ghostty.sh)), not from an outside package source. It reports itself as the stable release it was built from (`ghostty +version`) |
| System monitor | [Resources](https://apps.gnome.org/Resources/), built into the image from its own source code at a locked version ([`build_files/build-resources.sh`](build_files/build-resources.sh)), so it's on the live USB too. Fedora's System Monitor is removed. Computers that had the Flathub copy have it removed after updating |
| Security | The few helpers that run as root take a fixed set of commands and refuse anything else; every build tests them with hostile input, and the VPN helper takes only the four VPN names, or an app already added to the system. No-password actions are for the person at the computer only, not a remote login or a program running outside the desktop session. Device rules from apps can't open the computer's own disks, or every keyboard and mouse at once (a rule must name the device's maker). See [Apps from .rpm and .deb files](docs/apps.md#apps-from-rpm-and-deb-files) |
| Fingerprint | On where the laptop has a supported reader; enroll in Settings, Users. A password is still set at install |
| Firefox | Mozilla's own home page, no Fedora tile |
| Microphone | Starts at 50% volume; a volume you set is kept |
| Power modes | tuned, as on Fedora, set so a power-mode switch never waits on a running update |
| Default apps | Fedora packages in [`build_files/default-apps.txt`](build_files/default-apps.txt), GNOME's own Music, Video Player and Audio Player among them, plus six from Flathub on the first start with internet ([`build_files/flathub-apps.txt`](build_files/flathub-apps.txt)): Errands, Pika Backup, ONLYOFFICE (for Word, Excel and PowerPoint files), Camera, Document Scanner and Pinta (a Paint-style drawing app). When a version adds or drops a default app, computers installed earlier get the same change once, after the update ([`build_files/flathub-app-changes.txt`](build_files/flathub-app-changes.txt)); apps you add or remove yourself are left alone. Firewall, Htop, nvtop, Input Remapper, Tweaks and Extensions are installed but not in Show Apps or its search: open them in a terminal with `firewall-config`, `htop`, `nvtop`, `input-remapper-gtk`, `gnome-tweaks` or `gnome-extensions-app`. No email app |
| App store | [Bazaar](https://github.com/kolunmi/bazaar), replacing GNOME Software. Its Curated tab has apps picked for EvenKeelOS (among them Brave, Discord, Telegram, ONLYOFFICE and Bitwarden), under an EvenKeelOS banner, with section names in every language |
| Utilities folder | Holds Wheelhouse, with every EvenKeelOS tool inside it. Show Apps has no separate icons for them |
| File types | Text files open in Text Editor, .rpm and .deb in Install Package File, .exe and .msi in Windows Program, Flatpak files in Bazaar |
| Login screen and boot menu | EvenKeelOS logo and name, and the teal accent on the login and lock screens. New users get the EvenKeelOS logo as their picture. The live USB and the installed system both work with Secure Boot on, with one shim on the disk, so the firmware adds no extra "Fedora" boot entry |
| Live USB fit check | The live USB's Welcome window checks the computer before you install: start mode and Secure Boot, room in the firmware's storage for Secure Boot updates (with a test entry in the stick's start menu), the disk (including a disk hidden by the BIOS's RAID setting), Wi-Fi (including Broadcom chips with no driver), graphics (NVIDIA runs on the open-source driver; the proprietary one isn't used), sound, memory, camera, Bluetooth and touchpad, each marked fine, limited or a problem, with plain advice. Then a window offers the sound and sleep test and runs it only when you click Start the test. Step 1 connects to Wi-Fi, explaining what to type and why, or Skip Wi-Fi. Step 2 has a switch for each part the quick check found, saying before it happens what it does (camera pictures and mic recordings are deleted right away and never saved or sent), with the time it takes; a part switched off shows as not tested. It tests: a speaker-to-mic tone, sound chips Linux can't start fully (Intel's sound processor, Cirrus Logic and Texas Instruments speaker amplifiers, an AMD mic not on Linux's list), a camera picture, a Wi-Fi download, a Bluetooth search, 3 real 20-second sleeps with everything tested again after each wake-up, the second graphics chip powering down, the processor's power control, power modes and the battery (10 sleeps in the long test, about 8 minutes). At the end, left click, right click and scrolling on the touchpad, one at a time: a moving picture shows how, following this computer's touchpad settings (tap to click, two-finger or corner push, two-finger or edge scrolling, left-handed), and the touchpad itself is read the way the desktop reads it (libinput, with the same settings), saying what it sensed as you go, with no time limit (the space bar says a step isn't working, Esc skips). A check on every change taps, presses and slides on virtual touchpads in Fedora 45's libinput, with tap to click, Two Finger Push, Corner Push, two-finger and edge scrolling, left-handed, buttons below the touchpad and the mouse setting, to confirm each senses what the steps ask for. The results are grouped by part. **Save the results** puts them on a second USB stick. The installer's Network step shows a Wi-Fi network you already joined as Connected, and a Wi-Fi password never goes on a command line. See [Install](docs/install.md#from-the-live-usb) |
| Languages | The installer, Wheelhouse, the guide, every EvenKeelOS tool, its menu names and its password prompts are in 68 languages, listed in [`po/LINGUAS`](po/LINGUAS). Dates are written in the order and words of the region picked under Formats in Settings, Region & Language. Dash to Panel, ArcMenu, Logo Menu, Bazaar and Ghostty are translated into the same languages, as are System Update's "What is new" lines; disk sizes, folder names, spell check, dates and Bazaar's app descriptions (where the app's developer wrote them) follow the language too, right after a change. The installer offers only those languages. See [Translations](docs/building.md#translations) |
| fastfetch | Shows the EvenKeelOS logo |

## System requirements

- **Recommended:** 8 GB RAM.

## Documentation

- **[Install](docs/install.md)** - live USB, switching from Silverblue or
  Bluefin, updates, rollback and first login.
- **[Apps from .rpm and .deb files](docs/apps.md)** - installing, removing and
  repairing apps, and Windows programs.
- **[Zoom meetings](docs/zoom.md)** - joining Zoom meetings in the browser, and
  why Chrome.
- **[VPNs](docs/vpn.md)** - getting Mullvad, Proton, IVPN or NordVPN, and how they
  update.
- **[Wheelhouse](docs/wheelhouse.md)** - the one window for updates, apps, disk and startup, and help.
- **[EvenKeelOS guide](docs/guide.md)** - how to do things, step by step, the same as in Wheelhouse.
- **[How it's built](docs/building.md)** - the build, translations, media codecs and the boot
  menu name.

## Known limitations

- If Universal Blue's package repository goes away, builds fail and machines
  stay on the last good image.
- If RPM Fusion falls behind a new Fedora, builds fail until it catches up.
  Machines with the full codecs may then skip an update; nothing breaks.
- Apps from plain .rpm or .deb files don't update by themselves unless the
  package adds its own repository (Chrome and VS Code do).
- Apps that manage disks or hardware as root (GParted) can't do their job in a
  box.

## Source code

This repository is how the image is built. The software in the image comes from
other projects, under their own licenses, with their source available there:

- **Fedora packages** (almost everything): <https://src.fedoraproject.org/>.
  `rpm -q --qf '%{SOURCERPM}\n' <package>` names the source package and
  `dnf download --source <source package>` gets it.
- **Optional codecs** are not in the image. The full ffmpeg set comes from
  [RPM Fusion](https://rpmfusion.org/), source at
  <https://download1.rpmfusion.org/free/fedora/updates/45/SRPMS/>. OpenH264
  comes from Cisco through Fedora's Cisco repository.
- **The updater and Homebrew setup:** <https://github.com/ublue-os/uupd>, built in
  <https://copr.fedorainfracloud.org/coprs/ublue-os/packages/>.
- **Ghostty:** compiled during the image build from its makers' signed release at
  <https://release.files.ghostty.org/>, source at <https://github.com/ghostty-org/ghostty>,
  with the Zig compiler from <https://ziglang.org/download/>.
- **Resources:** compiled during the image build from
  <https://github.com/nokyan/resources> at a locked release.
- **Locked versions:** the Universal Blue packages, Dash to Panel, ArcMenu, Logo
  Menu, Resources, Ghostty, Zig and the ISO build tool are locked to exact versions and
  checked daily for newer ones; Dash to Panel must carry Fedora's signature. See
  [Locked versions](docs/building.md#locked-versions).
- **Signatures checked first:** every GitHub build checks the Fedora Atomic Desktops
  team's signature on the Fedora Remix GNOME image before building on it, and the
  live USB build checks EvenKeelOS's own signature before building on it. A daily
  check opens an issue if that image stops getting updates for more than 7 days. See
  [Signatures checked before building](docs/building.md#signatures-checked-before-building).
- **Boot test:** every build starts in a virtual machine and must reach the desktop
  before it's published, with its disk made by
  [bootc-image-builder](https://github.com/osbuild/image-builder), locked to
  one version. See [Boot test](docs/building.md#boot-test). Then, in the same
  virtual machine, the full codecs are turned on and System Update must work
  twice (a newer version, then nothing new) before anything is published. See
  [Update test](docs/building.md#update-test). Every Test automatic
  rollback test can also run for real in that virtual machine when a build is
  started by hand. See [Rollback tests](docs/building.md#rollback-tests).
- **Code checks:** every pull request must pass standard code checkers (Ruff,
  Pylint, Vulture, Bandit, ShellCheck, ESLint, actionlint) and the project's own rules
  (comments that say why, no hidden errors, no copied or unused code, short
  functions), the design checks (no oversized files, none is left; copied code in any
  language, screen text used as a key, a yes/no argument that switches what a
  function does, a switched-off warning or one hidden from the checkers, Python
  written inside a shell script (none is left), the same sentence written in two
  programs, a program with no test, a key a pull request's build could read and more; known
  problems may only go down, and the few kept on purpose each need a written
  reason), every
  changed line of Python must be run by a test, the JavaScript tests (including
  the password rules, run against made-up requests) must pass, and, unless
  it only changes writing, its image must build and pass the boot test, before it
  can be merged. Its title must be one System Update's "What is new" can show
  translated (the translation check). A change from anyone but the owner also
  needs the owner's approval; once a day, the owner is tagged on each one whose
  checks have finished, ready or failed.
  See [Code checks](docs/building.md#code-checks) and
  [Reviews](docs/building.md#reviews).
- **Webcam Control** (for Brave and Chrome, off until turned on) is in this
  repository and signed in GitHub with its own key, which only main's builds can use. It
  only runs on meeting sites, and its code checks refuse network calls. See
  [Webcam Control](docs/building.md#webcam-control).
- **Boot files:** before making them, the build matches the zstd tool to its
  library version, since a Fedora update can bring one without the other. See
  [How it's built](docs/building.md#how-its-built).
- **Logo Menu:** <https://github.com/Aryan20/Logomenu> (GPL-2.0), from
  <https://extensions.gnome.org/extension/4451/logo-menu/>. Changed by the build: its menu gets a
  Wheelhouse entry (`build_files/patch-extensions.py`).
- **ArcMenu:** <https://gitlab.com/arcmenu/ArcMenu> (GPL-2.0), from
  <https://extensions.gnome.org/extension/3628/arcmenu/>. Changed by the build: its user picture and Back
  arrow grow with the text size (`build_files/patch-extensions.py`).
- **Folder icons in the accent color:** <https://github.com/dpejoh/Adwaita-colors>
  (GPL-3.0), built at a pinned commit from Fedora's own Adwaita icons.
- **Everything else** added is in this repository.

Can't find the source for something? Open an issue at
<https://github.com/ctsdownloads/EvenKeelOS/issues>.

## Credits

- [Universal Blue](https://universal-blue.org/), its
  [image-template](https://github.com/ublue-os/image-template), and
  [Bluefin](https://projectbluefin.io/) ([source](https://github.com/ublue-os/bluefin),
  [docs](https://docs.projectbluefin.io/)).
- [Fedora](https://fedoraproject.org/), [bootc](https://bootc.dev/) and
  [rpm-ostree](https://coreos.github.io/rpm-ostree/).
- [cosign](https://github.com/sigstore/cosign), [Homebrew](https://brew.sh/),
  [Tailscale](https://tailscale.com/) and [RPM Fusion](https://rpmfusion.org/).
- [GNOME](https://www.gnome.org/), [Firefox](https://www.mozilla.org/firefox/)
  and [v4l-utils](https://linuxtv.org/wiki/index.php/V4l-utils).
- [winget](https://github.com/microsoft/winget-pkgs)'s program index, the app lists of
  [Flathub](https://flathub.org/), Fedora and Ubuntu, [ArtCraft](https://getartcraft.com/)'s apps, [msitools](https://gitlab.gnome.org/GNOME/msitools)
  and [pefile](https://github.com/erocarrera/pefile), for Windows Program.

## License

**This repository** is [GPL-3.0-or-later](LICENSE), except **files from
Universal Blue's [image template](https://github.com/ublue-os/image-template)**,
which stay [Apache-2.0](LICENSES/Apache-2.0.txt): the `Justfile`,
`Containerfile`, the build workflow and a few settings files. The
live-ISO build in `iso/`, based on Universal Blue's
[titanoboa](https://github.com/ublue-os/titanoboa), is Apache-2.0 too, except the
EvenKeelOS installer (`iso/src/evenkeel-os-installer/`,
`iso/src/evenkeel-os-install-engine`, and their launcher and polkit action),
which is GPL-3.0-or-later. The base image's public key,
`quay.io-fedora-remix-atomic-desktops-preview.pub`, is Fedora's and is
[CC0-1.0](LICENSES/CC0-1.0.txt).

[`REUSE.toml`](REUSE.toml) lists the license of each file, and the texts are in
[`LICENSES/`](LICENSES).

**The image itself is not under those licenses.** It collects software from
many projects, each under its own license; Fedora explains its licensing at
<https://docs.fedoraproject.org/en-US/legal/>. See [Source code](#source-code).
The optional RPM Fusion codecs are under their own licenses too: ffmpeg GPLv3+,
x264 GPLv2+, x265 GPLv2+ and BSD.

---

## Trademarks

EvenKeelOS is not Fedora and is not affiliated with or endorsed by the Fedora Project or Red Hat. Fedora® is a registered trademark of Red Hat, Inc.
