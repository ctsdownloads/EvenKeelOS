# How it's built

[Back to the EvenKeelOS README](../README.md)

## How it's built

[GitHub Actions](../.github/workflows/build.yml) builds and signs the image on
every push (except writing-only changes) and daily at 10:05 UTC, from the latest
Fedora Remix GNOME 45 (Fedora Silverblue without Fedora's branding), and publishes it to `ghcr.io/ctsdownloads/evenkeel-os`.

| Path | Purpose |
|------|---------|
| `Containerfile`, `build_files/build.sh` | Start from Fedora Remix GNOME 45; `build.sh` holds the shared helpers (`fail`, locked versions, user units, a temporary gpg folder, `schemas`) and runs the steps below in order |
| `build_files/build-steps/10-packages.sh`, `20-programs.sh`, `30-startup.sh`, `40-desktop.sh` | The image, step by step: Fedora's packages, Ghostty, uupd, Homebrew and Bazaar; EvenKeelOS's own programs (Wheelhouse and its tools, network places, sharing, Windows Program) and its name and logo; starting safely (greenboot's automatic rollback, the settings repair, the rollback tests, the boot image); the desktop (fingerprint login, Flathub apps, codecs, wallpapers, icons, menus and layouts, the login screen, Firefox), then the translations, the update signature, one shim and the final checks |
| `build_files/check-modules-load.py`, `check-xml.py`, `build-values.py`, `patch-extensions.py` | Used by the build steps: the shared modules, Install Package File's parts and every Wheelhouse job load in the image; our polkit policies are well-formed XML; the values the build reads from our modules (the ArtCraft key fingerprint, the services the rollback test may break, how many fingerprint readers the trial check knows, what uupd says when an update worked); and the Logo Menu Wheelhouse entry and ArcMenu's text-size fix, each stopping the build if the extension's code changed |
| `build_files/bluefin-packages.txt` | Fedora packages carried over from Bluefin |
| `build_files/default-apps.txt`, `flathub-apps.txt`, `flathub-app-changes.txt`, `evenkeel-os-flathub-apps`, `evenkeel-os-flatpak-apps.service`, `evenkeel-os-flathub.service`, `flathub.flatpakrepo` | Default apps, and the Flathub ones installed at the first start with internet. A later change to the Flathub list also goes in `flathub-app-changes.txt` (`+app` adds, `-app` removes): at each start, computers installed earlier make each change they haven't made yet, once, so they match a new install; a new install counts every change as made. Never edit a merged line |
| `build_files/bazaar-content.yaml`, `build_files/branding/bazaar-banner-light.png`, `bazaar-banner-dark.png` (drawn from the `.svg` files next to them) | Bazaar's Curated tab: the EvenKeelOS banner and the picked apps, with section names in every language. `tests/test_bazaar_content.py` checks every language, the app IDs and the banner |
| `build_files/bazaar-main.yaml`, `build_files/bazaar-blocklist.yaml` | Bazaar's settings, which only point to its list of hidden apps: the unofficial Teams app, as Teams runs in the browser here |
| `build_files/evenkeel_os_ui.py` | Windows, notices and disk sizes shared by Wheelhouse and Install Package File, and its translation (`_`) |
| `build_files/make-pot.sh`, `po/`, `build_files/check-translatable.py`, `build_files/check-translations.sh`, `build_files/check-pr-title.sh` | [Translations](#translations): the list of words to translate, every language's file, and the checks that no screen text skips it, every language is complete and a PR's title is in "What is new" |
| `build_files/check-rules.py`, `.github/workflows/rules.yml` | The code rules, checked on every change: comments and docstrings one line (shell, Python, YAML, polkit rules, config and list files), no Python `except` that does nothing and no `contextlib.suppress`. A program's help text, printed from its docstring, may be longer. Shell `2>/dev/null` isn't checked: it's often a fair yes/no test |
| `boot_test/run-boot-test.sh`, `boot_test/boot-check`, `boot_test/boot-check-root`, `boot_test/check-lib.sh`, `boot_test/Containerfile` | The [boot test](#boot-test): starts each new build in a virtual machine before it's published |
| `boot_test/run-update-test.sh`, `boot_test/update-step` | The [update test](#update-test): an automatic update, then System Update twice with the full codecs on, before each build is published |
| `boot_test/run-rollback-tests.sh`, `boot_test/rollback-step` | The [rollback tests](#rollback-tests), when asked for |
| `build_files/evenkeel_os_health.py` (what works), `evenkeel_os_trial.py` (a new version on trial, asking first, and the program), `greenboot/evenkeel-os-health`, `greenboot/40-evenkeel-os-still-works.sh`, `greenboot/93-evenkeel-os-health-record.sh`, `greenboot/evenkeel-os-health-record.service` | The trial check: after each good start (4 minutes in) a list of what works is saved to `/var/lib/evenkeel-os/health-record.json`; while a new version is on trial, after a login, anything on that list that's broken now fails the start (it waits 2 minutes for slow devices first). Hardware counts only if it's still there (unplugged, switched off in the BIOS or by a privacy switch doesn't count); only USB devices in fixed ports are listed; things switched off by their owner aren't asked for; a start that only changed boot options checks programs only; a mistake in the check itself never fails a start. What broke goes to `/var/lib/evenkeel-os/health-lost`, and to `rolled-back-why` with the next rollback's note. `sudo /usr/libexec/evenkeel-os-health compare --no-wait` runs the comparison by hand |
| `build_files/check-graphics-messages.py` | Build check: the Intel and AMD graphics drivers and GNOME in the image still log the failures the trial check looks for, in the same words |
| `build_files/check-health.py`, `check_health_computer.py` | Build check: the trial check against a made-up computer (`check_health_computer.py`), with each of 62 changes counted as broken, or not, as it should be, and the driver each rollback test copy blocks; and who it asks before a restart, with what, and which answers keep the version |
| `build_files/check-touchpad.py`, `.github/workflows/touchpad.yml` | The touchpad check on every change: on GitHub, virtual touchpads (the kernel's uinput) in Fedora 45, tapped, pressed and slid with GNOME's touchpad settings for tap to click, the tap button map, the click method (Two Finger Push, Corner Push, none), two-finger and edge scrolling, left-handed, buttons below the touchpad, and switching off while a mouse is connected (middle-click emulation and tap-and-drag are set like the desktop but not tested there); the live USB's touchpad helper (`iso/src/evenkeel-os-touchpad-test`, which reads the touchpad through libinput) must report exactly what each one sensed |
| `build_files/check-restart-question.py` | Build check: the window before an automatic restart, with a made-up zenity: each test's and real problem's words and buttons, Not yet, Esc, the 2-minute countdown and Keep's password |
| `build_files/firewall/evenkeel-home.xml`, `evenkeel-work.xml`, `evenkeel-public.xml` | The three firewall zones for Network safety: Home, Work and Public place |
| `build_files/evenkeel_os_network.py` | Each network's place, shared by Wheelhouse, the question and the installer |
| `build_files/evenkeel_os_paths.py` | Where five of EvenKeelOS's own programs are installed (Wheelhouse, Install Package File, the layout switcher, Install Media Codecs, the admin helper), for Wheelhouse, the tools and the restart-question build check to read. Shell scripts, boot-time code and the other build checks still write the paths out; `tests/test_paths.py` fails if the build installs one of the five elsewhere or any copy in `build_files`, `iso`, `boot_test`, `system_files` or `.github` points somewhere else |
| `build_files/evenkeel_os_bootspace.py` | Room for starting the computer: the firmware storage's free room (the same number fwupd reads, in its kB; firmware that can't tell gives no number; the live USB's **test: full firmware storage** entry makes the fit check pretend 8.2 kB), Linux crash reports kept there, and whether `/boot` has room for one more version. Shared by Wheelhouse, its admin helper and the live USB's fit check |
| `build_files/evenkeel-os-network-ask`, `evenkeel-os-network-ask.desktop` | The once-per-network question, started at login |
| `build_files/evenkeel_os_letin.py`, `evenkeel_os_letin_page.py` | Network safety's Let an app in and Open a port: the list of what each place lets in (`/etc/evenkeel-os/let-in.json`), port and name checks, and the page section |
| `build_files/make-let-in-apps.py`, `let-in-checked.txt` | Builds the app list to pick from (`/usr/share/evenkeel-os/let-in-apps.json`) from the hand-checked apps (each with its source link), firewalld's services and IANA's `/etc/services`; fails the build if a source is missing |
| `build_files/evenkeel-os-work-update.service` | Once, on a computer installed earlier: takes ports 1025-65535, SSH and printer sharing out of a Work zone changed on that computer |
| `build_files/check-network.py` | Build check: the default zone is Public place, Public and Work let nothing in, Home keeps 1025-65535 and has no SSH, open Wi-Fi can't be made Home, the question is asked only for joined password Wi-Fi networks with no place, Let in reads ports and names right, never removes a place's own settings, and finds apps by name |
| `build_files/evenkeel_os_sharing.py` | Shared folders: the shared folders list, which folders may be shared, and the Samba settings written for them |
| `build_files/samba/smb.conf` | EvenKeelOS's Samba settings: no guest access, no printers, no NetBIOS, Mac-friendly settings, the computer's own name for Macs and Linux. It includes the list Wheelhouse writes |
| `build_files/samba/wsdd-evenkeel-os.conf` | Holds wsdd to Home networks and restarts it with Samba |
| `build_files/samba/50-evenkeel-os-sharing` | NetworkManager hook: checks again whenever a network comes or goes |
| `build_files/firewall/evenkeel-sharing.xml` | Firewall service: port 445 (wsdd's ports are already open on Home), added to Home only while sharing is on |
| `build_files/check-sharing.py` | Build check for Shared folders: no guest access, nothing shared until picked, and only your own, non-hidden folders can be shared |
| `build_files/evenkeel_os_bootopts.py`, `evenkeel-os-boot-options` | Boot options: the common fixes, the risky and refused settings, reading what the next start uses, and the root helper that changes them with `rpm-ostree kargs` (its own polkit action, the password every time) |
| `build_files/check-boot-options.py` | Build check for Boot options: rpm-ostree can make the changes, every common fix is allowed without a warning, risky settings are warned about however they're written, and settings the system sets itself, settings that run a program while starting, and text that isn't a setting are refused |
| `build_files/evenkeel-os-update`, `evenkeel-os-update-helper` | **System Update**, and its Python helper for progress text and what's new |
| `build_files/evenkeel-os-packages`, `evenkeel_os_packages/`, `evenkeel-os-box-run`, `evenkeel-os-hwrules` | **Install Package File**, **Remove Apps**, **Repair App Boxes**, **Start Apps at Login**, and their helpers |
| `build_files/evenkeel-os-tools`, `-admin`, `-safe`, `evenkeel_os_panel.py`, `evenkeel_os_panel_words.py`, `check-panel.py` | **Wheelhouse**: the window, the words its Network safety and Shared folders banners and rows work out from their state (in `evenkeel_os_panel_words.py`, with no window, so tests run them), what starts each job, its two root helpers, and the build check that every tool has a row |
| `build_files/evenkeel_os_tool_firmware.py`, `_disk.py`, `_updates.py`, `_problems.py`, `_setup.py`, `_tests.py`, `_notes.py`, `_common.py` | **Wheelhouse's jobs**, one file each: Update firmware and the startup partition's room; disk unlock, Free up disk space and Restart into BIOS settings; Automatic updates and Undo the last update; Save problem details; the setup checklist, the desktop layout and a browser for Webcam Control; Test automatic rollback and Test warning messages; the notes at login after a rollback or a settings repair, and the question before an automatic restart; and what they share (the password box, the progress window, the log). `evenkeel-os-tools` keeps the list of jobs and the command line; the window reads the update state from `evenkeel_os_tool_updates.py`. The build installs every `evenkeel_os_tool_*.py` |
| `build_files/evenkeel_os_apps_page.py`, `evenkeel_os_updates_page.py`, `evenkeel_os_network_page.py`, `evenkeel_os_sharing_page.py`, `evenkeel_os_look_page.py`, `evenkeel_os_help_page.py`, `evenkeel_os_webcam_page.py`, `evenkeel_os_guide_page.py`, `evenkeel_os_boot_page.py`, `evenkeel_os_letin_page.py`, `evenkeel_os_gtk.py` | **Wheelhouse's pages**, each in its own file: Apps, Updates and disk, Network, Shared folders, Look and feel, Help, Webcam Control, the EvenKeelOS guide, Boot options, and Apps and ports let in. The window holds them and lends them its toasts and its admin helper; `evenkeel_os_gtk.py` picks the GTK 4 and libadwaita versions once for all of them. The build installs every `evenkeel_os_*_page.py` |
| `build_files/evenkeel_os_window_tools.py`, `evenkeel_os_window_cards.py`, `evenkeel_os_window_top.py`, `evenkeel_os_window_state.py` | **Wheelhouse's window parts**: the tabs and the tools list (names, words search finds, what each runs), each tab built from its tools' cards and rows, the top bar with the tabs and search, and reading the state off screen. `evenkeel_os_panel.py` keeps the window itself: moving between pages, running one tool at a time, and the admin helper. The build installs every `evenkeel_os_window_*.py` |
| `build_files/evenkeel_os_dialogs.py`, `evenkeel-os-dialog`, `check-dialogs.py` | A tool's questions, lists, password box and progress inside the Wheelhouse window: the window's side, the program tools started from it use in place of zenity (same options and answers), and the build check that no tool runs zenity itself and that the answers match |
| `build_files/evenkeel-os-updates-pause-check`, `50-evenkeel-os-pause.conf` | Skips automatic updates during the pause after an undo |
| `build_files/51-evenkeel-os-quiet.conf`, `evenkeel-os-updates-stuck`, `evenkeel-os-updates-stuck.service`, `evenkeel-os-updates-stuck.timer` | Keeps automatic updates from making pop-ups (uupd sends them all through `machinectl`, which this run can't reach; the build checks uupd still does) and notes the first failure of each day. While one is noted, the timer looks every 20 minutes: once uupd's log says an automatic update or a System Update worked, the count is dropped (a run uupd skipped never says so); after failures on 3 different days over at least 3 days, today's at least 15 minutes old (an hour while an update runs or waits to retry), it tells the person on the screen, at most once a day. The pause after an undo starts the count again. The boot test makes an automatic update fail, checks the failure is noted and opens the note; the update test installs a release through this service |
| `build_files/evenkeel-os-update-history`, `evenkeel-os-update-history.service`, `evenkeel-os-update-history@.service`, `52-evenkeel-os-history.conf`, `evenkeel_os_history.py`, `evenkeel_os_history_page.py` | **What updated**: a root program compares the system version, its packages and the apps before and after each updater runs (uupd's two services and `evenkeel-os-app-updates`), and at every start, and saves what changed. The look before an update holds it up for 45 seconds at most, and an update runs whatever happens to it. The look after it runs in a service of its own once the update has ended, so a slow one can't make systemd count the update as failed; if the computer goes off first, the next start does it. Each person's own apps are read as that person, and app boxes without starting them. The other two files put the lists together in words and show them |
| `build_files/greenboot/`, `evenkeel-os-rolled-back.desktop` | Automatic rollback: greenboot's start-up checks (login screen, networking, a working desktop after a login), the retry counter (2 bad starts) started as soon as an update is installed, a one-time repair of boot menus where greenboot's file ran into the next one (it and the retry-counter step unlock `/boot` only in their own private mount namespace, so an update writing to `/boot` isn't affected), the graphics chip check (`25-evenkeel-os-graphics.sh`, with the screen errors in `build_files/evenkeel_os_screen.py`), the sleep test offered after an update (`build_files/evenkeel_os_sleep.py`; `94-evenkeel-os-sleep-offer.sh` starts it, `evenkeel-os-sleep-follow-up.service` goes back after one that froze the computer, `evenkeel-os-sleep-hook` notes that sleep worked here), the rollback tests (each breaks one real thing, only with its kernel argument; `check-rollback-tests.py` checks each listed test reaches its piece), the note and update pause after a rollback, and the settings repair (`build_files/greenboot/evenkeel-os-settings` saves, checks and repairs and does the test's delete step; `build_files/greenboot/evenkeel-os-settings-test` is the test, with its own polkit action in the Wheelhouse policy and the admin password every time; the greenboot steps `05-evenkeel-os-settings.sh` (start-up check), `50-evenkeel-os-settings-repair.sh` (after a failed start) and `95-evenkeel-os-settings-save.sh` (after a good start, last); `build_files/check-settings-repair.py` runs the check and repair on a made-up `/etc`, including systemd's generic copies; `build_files/50-evenkeel-os-firstboot.conf` makes the first-start setup ask no questions, so a start without `machine-id` isn't held up before the checks) |
| `build_files/evenkeel-os-ca-trust.service` | Rebuilds the trusted certificate list from Fedora's current list and the certificates added here at every start (`update-ca-trust extract`), so certificates Fedora replaces or drops are replaced or dropped here too |
| `build_files/evenkeel-os-codecs`, `-setup`, `-admin`, `-lib.sh`, `rpmfusion-*.repo`, `evenkeel-os-requested` | **Install Media Codecs** and its helpers (`evenkeel-os-requested` reads which codec packages the newest system version asks for) |
| `build_files/*.policy`, `*.rules` | polkit actions and the narrow no-password rules, all for the person at the computer only. `40-evenkeel-os-uupd.rules` narrows uupd's own rule, which let any account start, stop or restart updates, to starting and stopping them from the computer |
| `build_files/*.gschema.override`, `*.dconf`, `gnome-mimeapps.list`, `xdg-terminals.list`, `60-evenkeel-os-mic.conf` | Desktop defaults |
| `build_files/evenkeel-os-layout` | Switches a user between the current and the Windows-style layout |
| `build_files/evenkeel-os-text-size`, `evenkeel-os-text-size.service` | The start menu's icons, and the standard layout's start button, follow the text size (`text-scaling-factor`), as the person logged in, all session long (a user service switched on for every account from `/usr/lib/systemd/user`): ArcMenu's app, shortcut, button and search icons (16) and category icons (24), and Logo Menu's button (25), each times the text size and rounded; back to the menus' own defaults at 1.00. `patch-extensions.py` patches ArcMenu during the build so its user picture (32) and Back arrow (24), which share the shortcut and search icons' settings, grow with them too, also when the person picks those sizes in ArcMenu's own settings. The Windows layout's start button stays the size of the bar's app icons (40, set in `evenkeel-os-windows-layout.dconf`), like the rest of the bar, and a size this once set for it is put back. A size the person set themselves in the menu's settings is left alone (`~/.local/state/evenkeel-os/text-size` keeps the sizes it set last). Wheelhouse (at once, even while open), its lists, Let an app in, the Network safety question and the zenity windows of the Python tools (`grown()` in `evenkeel_os_ui.py`) and of System Update and Install Media Codecs (their `width()`) also start that much bigger, never smaller than normal: Wheelhouse and its own windows up to 90% of the smallest screen, the zenity windows (which don't measure the screen) up to 1200 wide and lists 640 tall. Other apps' windows don't change |
| `build_files/evenkeel_os_appearance.py`, `evenkeel-os-appearance`, `evenkeel-os-appearance.service`, `evenkeel-os-appearance.timer`, `evenkeel-os-appearance.desktop` | Light and dark on a schedule and the wallpaper slideshow: sunset and sunrise from the time zone's city in `zone.tab`, the settings in `~/.config/evenkeel-os/appearance.json`, run at login and every 5 minutes as the user |
| `build_files/evenkeel_os_yours.py` | Look and feel in Wheelhouse: the Light and dark, Wallpaper slideshow, and Fonts and text sections |
| `build_files/check-appearance.py` | Build check: sunrise and sunset within 6 minutes of known times in four cities, no sunset in a polar night, a city for every time zone the installer offers, the custom times, a switch by hand kept until the next change, and the slideshow order |
| `build_files/evenkeel-os-accent-icons`, `evenkeel-os-accent-icons.desktop`, `check-accent-icons.sh` | Folder icons in the accent color: the colored sets are built from Fedora's Adwaita at a pinned [Adwaita Colors](https://github.com/dpejoh/Adwaita-colors) commit; the helper switches sets when the accent color changes and leaves any other icon theme alone |
| `build_files/rebrand.sh`, `initramfs.sh`, `blank-logos.py`, `one-kernel.sh`, `evenkeel-os-boot-label` | EvenKeelOS name and logo (`blank-logos.py` replaces Fedora's mascot with see-through pictures), and the boot menu rename. Before the boot files are made, the build matches the zstd tool to its library version, since an update can bring one without the other. The boot files are made for the one installed kernel: when a kernel update during the build leaves the old kernel's folder behind, it is removed, unless a package still owns a file in it, which stops the build |
| `build_files/branding/` | Logos, the user picture, the wallpapers (`wallpapers/`, a day and a night picture each, listed for Settings in `evenkeel-os.xml`), and a screenshot of each desktop layout (`layout-current.png`, `layout-windows.png`), shown by Wheelhouse and by the installer from the image |
| `build_files/evenkeel-os-shell-theme.sh` | Adds one rule to GNOME Shell's own style file at build time so the lock screen's password box uses the accent color; fails the build if GNOME renames that part |
| `build_files/evenkeel-os-no-bootc.tuned.conf` | Keeps tuned from running bootc, and waiting on updates, at every power-mode switch |
| `build_files/check-*.py` | Build tests: packages are read correctly, printer drivers are recognized in any folder (`check-printer-drivers.py`), power modes skip bootc, docs keep up, and (`check-root-helpers.py`) every root helper refuses hostile input and bad device rules are refused, and (`check-polkit.py`) no-password rules stay at the computer and no rule skips a password-every-time action. |
| `build_files/locked-versions.txt`, `locked.sh`, `check-locked-versions.py`, `update-locked-versions.sh`, `build-resources.sh`, `build-ghostty.sh`, `run-pr-checks.py`, `.github/workflows/check-versions.yml` | The exact versions of the outside packages and the ISO build tool, the build check that they match, and the daily check for newer ones (see [Locked versions](#locked-versions)) |
| `iso/` | The live USB and its installer. `iso/src/build.sh` builds the live image and `iso/src/check-live-usb.py` checks the installer inside it; `iso/build-local-iso.sh` builds a test ISO locally; `iso/verify-image.sh` checks the built images |
| `system_files/` | Files copied into the image |
| `cosign.pub` | Public key for verifying the image |
| `quay.io-fedora-remix-atomic-desktops-preview.pub` | The Fedora Atomic Desktops team's public key for the Fedora Remix images, for checking the base image's signature before building |
| `build_files/verify-signed-image` | Checks an image's signature before anything is built on it (see [Signatures checked before building](#signatures-checked-before-building)) |
| `.github/workflows/base-age.yml` | The daily check that the base image still gets updates (see [Signatures checked before building](#signatures-checked-before-building)) |
| `build_files/webcam-control/`, `pack-webcam-control.py`, `webcam-control-public.pem`, `evenkeel-os-webcam-control.service` | [Webcam Control](#webcam-control), its packing and signing, and the copy job that puts it where the browsers read it |
| `tests/`, `build_files/check-tests.py` | The tests, and the check that every changed line of Python is run by one (see [Code checks](#code-checks)) |
| `build_files/run-code-checks.sh`, `check-rules.py`, `check-design.py`, `.github/code-checks/`, `pyproject.toml`, `.shellcheckrc`, `.github/workflows/rules.yml` | The code checks on every pull request (see [Code checks](#code-checks)) |

**The build fails, and nothing is published,** if:

- Fedora's logos or release packages remain, or the boot image can't unlock a
  disk;
- GNOME Software is still there, Bazaar is missing, Wheelhouse is missing from
  Utilities, another EvenKeelOS tool still has its own icon, the Wheelhouse
  window is missing a tool, an icon or a command, or text files wouldn't open in
  Text Editor;
- a default service is off, or RPM Fusion's codecs wouldn't install;
- Logo Menu, ArcMenu or Dash to Panel is missing or doesn't support the image's
  GNOME, or the Windows-style layout's defaults or switch don't work;
- a power mode would still run bootc on every switch;
- an outside package is not at its locked version or is not on the list (see
  [Locked versions](#locked-versions));
- a language in `po/LINGUAS` misses a line of EvenKeelOS, Dash to Panel, ArcMenu,
  Logo Menu, Bazaar or Ghostty, or an outside app's locked version has text that
  isn't translated (see [Translations](#translations));
- Install Package File misreads four real Fedora packages;
- a tool would open its windows outside Wheelhouse, or answer differently there;
- Network safety isn't set up right (a new network isn't a Public place, Work lets anything in, or Home lets in SSH), or the app list for Let an app in can't be made;
- Shared folders isn't set up right (guest access is on, Samba or wsdd starts on its own, the firewall service is wrong,
  a hidden folder or another user's folder is accepted, or the shares written don't match the list), or Samba,
  smbpasswd, testparm, setsebool, avahi-daemon or wsdd is missing.
- Boot options isn't set up right (rpm-ostree can't make the changes, a common fix is refused or warned about, a
  risky setting isn't warned about, or a setting the system sets itself, one that runs a program while starting, or
  text that isn't a setting, is accepted).
- Webcam Control isn't packed, its copy job isn't switched on, or the image
  itself turns it on for Brave or Chrome.

A separate docs check fails when the README's contents table or a link is out of
date.

The signing step tries 5 times, a minute apart, because Sigstore's public log sometimes fails for a moment.
The `latest` tag, the one computers update from, moves only after the image is signed, so a signing step that still fails leaves `latest` on the last signed image.

The signing key and the Webcam Control key are kept in the GitHub environment `release` (Settings, Environments), which only `main` may use.
Main's builds open it; every other build, a pull request's included, gets the empty `pull-request` environment, so a
change can't reach the key before it's merged. Each build reports whether it can read each key ("set" or "empty",
never the key itself).

### Signatures checked before building

- **Fedora's base image.** Before building, GitHub checks the signature on
  `quay.io/fedora-remix-atomic-desktops-preview/gnome:45` against the Fedora
  Atomic Desktops team's signing key for those images, kept in this repository
  as `quay.io-fedora-remix-atomic-desktops-preview.pub` (copied from
  [remix-preview](https://forge.fedoraproject.org/atomic-desktops/remix-preview)),
  then builds on exactly that copy, by its digest. A copy without that signature
  stops the build. Fedora Remix GNOME is Fedora Silverblue without Fedora's
  logos, which Fedora's Atomic Desktops team builds for projects like this one;
  it replaced `quay.io/fedora-ostree-desktops/silverblue`, which Fedora
  deprecated on December 11, 2026. It is still labeled a preview, and Fedora
  deletes each copy after one month: if Fedora stops publishing it, builds
  stop, and the daily check below opens an issue a week before that.
- **The base image still gets updates.**
  [`base-age.yml`](../.github/workflows/base-age.yml) runs every day before the
  build and opens an issue assigned to the owner when the base image is more than
  7 days old, so a base that stopped getting Fedora's fixes doesn't go unnoticed.
  The next check that finds a newer base closes the issue. It runs on its own,
  apart from the build, so it never stops one.
- **The published EvenKeelOS image.** Every build also checks the signature on
  `ghcr.io/ctsdownloads/evenkeel-os:latest` against `cosign.pub` (a warning
  only, so a newer build can still replace an unsigned image), and the live
  USB build checks it before building on it, again by digest. The image the USB
  installs is checked once more inside, by the image's own signature rule.

### Boot test

Before anything is published, the build starts the new image in a virtual machine on the same free GitHub machine
(`boot_test/run-boot-test.sh`) and checks, one line each (`boot_test/boot-check`):

- the computer finishes starting and the login screen runs;
- a test user logs in by itself and reaches the desktop;
- Logo Menu runs with the standard layout, then ArcMenu and Dash to Panel run after switching to Windows-style;
- Wheelhouse opens;
- greenboot started saving the list of what works, a list saved then passes the trial check, a doctored list fails
  it, and three real breaks are caught (checked in a private mount space, as greenboot runs it) and then put back:
  the update program swapped for one that fails (the same bind mount the rollback test uses), the firewall stopped,
  and printing stopped (`boot_test/boot-check-root`, which the test user may run with `sudo` in the test copy only).

The virtual machine runs a test-only copy (`boot_test/Containerfile`): the new image plus the automatic test login,
SSH for the checks, the check scripts and `sudo` for the three root test scripts,
without the Flathub app downloads of a first start (so a slow Flathub can't
fail the test). That copy is never published. Its disk is made with bootc-image-builder,
locked to one version in `run-boot-test.sh`. The test user's key and password are made for each run, kept for the
rollback tests, and thrown away with the run.

If the start or a check fails, it tries once more from a clean start. If that fails too, the build stops: nothing is
published, everyone keeps the last good version, and "The image build failed" issue opens. Pull request builds run
the same test, so a change that breaks starting shows up before it's merged.

Each run's results are under **Artifacts** at the bottom of the run's page, as **boot-test**: `report.txt` (each
check, PASS or FAIL), `desktop-1.png` (a screenshot of the desktop at the end of the checks; `desktop-2.png` after a
second try), the start messages (`serial-1.log`), the warnings of that start (`warnings-1.txt`) and the build
machine's free disk space (`disk-space.txt`). If the test stops before the checks, the report says where, and the
build log has the details.

The disk is made with the old `quay.io/centos-bootc/bootc-image-builder` container, which its makers keep as a
stand-in for their newer `image-builder`. When they retire it, the boot test moves to `image-builder`.

### Update test

After the boot test, on every build, the same virtual machine tests an automatic update, then System Update on a
computer with the full codecs, as most computers in use have (`boot_test/run-update-test.sh`; its root steps are
`boot_test/update-step`, which the test user may run with `sudo` in the test copy only). It runs on a layer over the
boot test's disk, so the rollback tests still start from a clean disk. One line each:

- the daily timer is turned off for the test, so no other update runs at the same time, and updates are set to their
  system part only, with no battery or network check first: Flathub and Homebrew aren't part of this test, so one of
  them being down can't stop a build;
- updates are pointed at a copy of this image kept on the virtual machine (the test's own release), so a newer
  release can be made there with no registry;
- the automatic update's own service (`uupd.service`, kept from making pop-ups) installs a newer release (this image
  plus one file) before anything is added to the system, and the release starts;
- the full codecs are turned on the way the setup window does (`evenkeel-os-codecs-setup full`), and after a
  restart ffmpeg from RPM Fusion is in use instead of ffmpeg-free, and a short H.264 video is made and played back;
- update 1: a newer release is made, System Update's own service (`uupd-manual.service`) finishes without an error
  and stages it, and after a restart the newer release is running, the full codecs still work and the boot test's
  desktop checks pass;
- update 2, with no newer release: System Update finishes without an error, so does `rpm-ostree upgrade` (what uupd
  runs on a computer with added packages), nothing is staged, and the full codecs still work;
- rpm-ostree's list of the image's own packages has ffmpeg-free and libavdevice-free, the two the update failure
  fixed in December 2026 was missing.

Any FAIL stops the build: nothing is published, and everyone keeps the last good version. It needs RPM Fusion to be
reachable; if it isn't, the test fails instead of skipping. Results are under **Artifacts** as **update-test**:
`report.txt`, a screenshot after each restart, and each step's own output (uupd's log of each update in
`uupd-automatic.txt`, `uupd-update-1.txt` and `uupd-update-2.txt`).

### Rollback tests

A build of a branch started by hand with **Also run every Test automatic rollback test** ticked
(`gh workflow run build.yml --ref BRANCH -f rollback_tests=true`) then runs the rollback tests
(`boot_test/run-rollback-tests.sh`, sharing `boot_test/vm.sh` with the boot test, and reading the test lists
with `check-rollback-tests.py names`) on the boot test's disk. It never
runs on `main`, so it can't hold up a published build. It takes about 4 hours:

- stages a real update with bootc, as automatic updates do on an install with no added packages: a second version
  of the image, made in the virtual machine; it must be marked for trial;
- adds a package the way Install Package File does, as on most computers in use (only then does greenboot ask
  rpm-ostree's service which version is new; on an untouched install it asks bootc);
- shows the failure this image fixes: with rpm-ostree's service quitting after 60 idle seconds, a new version
  restarted 90 seconds later isn't marked for trial; then that the fix marks it;
- runs every Test automatic rollback test for real, as a person would: make the test copy, wait 90 seconds, restart,
  and let it fail and go back by itself. A crash turns the virtual machine off and it's turned on again, like the
  power button; one that stops answering for 20 minutes gets a reset; for Login loop it logs in again every 2
  minutes, like a person trying again; Important settings deleted deletes them for real and must put them back by
  itself. Wi-Fi and Bluetooth driver blocked and Freeze after sleep are left for real hardware: a virtual machine has
  no Wi-Fi or Bluetooth chip and isn't put to sleep, and a test whose driver is built into the virtual machine (Graphics) is skipped. Each test checked after
  a login must ask first on both of its bad starts, with the right words; Enter answers Restart now, through the
  virtual machine's keyboard;
- the Keep answer: a Boot options change that breaks printing; at its window, Esc must open the window again, then
  Keep these options and the test user's password, typed in; that start must pass with the change kept.

The results (`rollback-test` download) have one PASS or FAIL line per step with what each test copy found broken,
greenboot's messages for each test, and each window's words (`window-*.txt`).

greenboot marks a new version for trial at shutdown, and on a computer with added packages it asks rpm-ostree's
service, which can't be started during a shutdown. Staging there goes through that service, so it now keeps running
once started (`IdleExitTimeout=0` in `/etc/rpm-ostreed.conf`); before, it quit after a minute and a later restart marked
nothing. The first update that brings this change is staged by the version before it, so that one update isn't
checked yet.

When a build of `main` fails (a merge, the daily build or a run by hand), the build workflow opens an issue named
"The image build failed", assigned to `ctsdownloads`, with a link to the failed run. Another failure adds a comment
to that issue instead of a new one, and the next good build closes it. Pull request builds and cancelled builds don't
open an issue.

Fedora's service presets are kept through the rebrand. Universal Blue's package
repository is used only during the build.

## Webcam Control

Webcam Control is a browser extension for Brave and Chrome (the Flatpaks) that
sets the camera's resolution, frame rate and settings in meetings in the
browser: exposure, white balance, focus, brightness, contrast, color strength,
sharpness, and pan, tilt and zoom on cameras that move. It needs no kernel
module, so Secure Boot needs nothing enrolled. It's off until someone turns it
on, in the setup checklist or with its switch in Wheelhouse, Apps (see
[Webcam Control](wheelhouse.md#webcam-control)).

**What it can reach.** Its only permission is its own storage, for the
profiles. It runs only on these meeting sites: Google Meet, Zoom, Microsoft
Teams, Jitsi Meet (and 8x8), Webex, Discord, Whereby, GoTo Meeting, Slack,
RingCentral and Zoho Meeting. It runs inside the meeting page, so it can only do
what that page can already do: it changes the camera the page turns on, and the
site still has to ask for the camera. One exception, by choice: a profile that
sets pan, tilt or zoom makes the browser ask whether the site may also move the
camera, and a site allowed that keeps it. ESLint and `tests/webcam-control.test.js`
fail the build on the usual ways code reaches the network or loads code (no check
can catch every way, so changes to it are also reviewed by hand), and a page
sending it a made-up profile only ever gets known settings with allowed values.

**What the popup shows.** Once a meeting has turned the camera on, the meeting page
tells the extension what that camera can do (its name, sizes, frame rates and
settings), and the popup shows only those, in plain words: Picture (size and
smoothness), Light, Color and Framing. The report stays in the browser's storage
for the extension, length-capped, and is checked before anything from it is
shown; a page making one up can only change which settings the popup offers.
The extension never asks for the camera itself. While the browser asks a meeting
site for the camera, a short note on the page says why to allow it, and for a
camera that moves, what moving it is for; the note goes once it's answered.

**Reset.** A camera keeps a value it was given until it's given another, and the
browser can tell the extension a setting's range but not the camera's own value.
So the first time the extension sees a camera, before it changes anything, the
meeting page reads the camera's values (light, color, focus, pan, tilt, zoom and
their automatic settings) and the extension keeps them in its storage, by camera
name, for up to 8 cameras. A value once kept is never replaced; each write adds
to what storage holds then, so two tabs don't erase each other's. Reset, Reset
everything, Camera's own and Camera decides then put the camera back right away:
each setting no longer chosen goes back to its kept value (inside the camera's
range), an automatic setting goes back to the mode the camera started in, and
the size and frame rate go back to what the meeting page asked for (the
browser's own 640 by 480 when it asked for no size). Changes reach each camera
one at a time, in order. The chosen settings go in one request, as they always
have; if the camera turns that request down, each chosen setting is sent on its
own, so one it won't take is skipped and can't stop the rest. Each value Reset
puts back goes in its own request after them, for the same reason. A camera that
doesn't answer holds the next change back for at most 2 seconds; the late change
then stops, so it can't undo the newer one. The kept values are checked like a profile: known
settings and plain values only.

The kept values are only as good as the camera was the first time: one still
holding values from an earlier program, or from a meeting site, keeps those, and
a meeting site could send made-up ones (inside the camera's range, as it could
set on the camera itself). **Forget** at the bottom of the popup clears them:
restart the computer so the camera starts fresh, click Forget, and the next
meeting reads them again. Two identical cameras share one name, so they share
kept values. Tested in Chrome with its test camera; a real camera only by its
owner.

**How it's built.** The source is `build_files/webcam-control/`. Before the image
build, `build_files/pack-webcam-control.py` zips it, gives it a version from the
commit's time (always higher for a later commit, so browsers take it as an
update), and signs it with the key `WEBCAM_CONTROL_KEY` in the `release` environment.
The key never leaves GitHub's run; its public half is
`build_files/webcam-control-public.pem`, and packing stops if the key doesn't
match it. A local `just build` packs the current code with a throwaway key. The extension's id is `cpobopmjdmphjcjkkkejfhhkdeahlfnf`. A pull
request's build gets no keys, so it packs with a throwaway key, and a published
build without the key fails. The key was replaced in December 2026 (the old
id was `khikbgmfilohijbdfaiekgkfifhalmip`): at every start, a browser policy
file naming the old id is rewritten for the new one (a browser without the file
isn't given one), so the browsers swap the old extension for the new one, and
its saved settings start fresh once.

**How it reaches the browsers.** The image keeps the signed file and its update
file in `/usr/share/evenkeel-os/webcam-control/`.
`evenkeel-os-webcam-control.service` copies them to
`/etc/evenkeel-os/webcam-control/` at every start, because a Flatpak browser's
sandbox sees the main system's `/etc` (at `/run/host/etc`) but not `/usr`. The
copy always matches the running image. Browsers only ever move to a higher
version, so after a rollback they keep the newer extension until an update
brings a newer one still.
Brave and Chrome install it only when a policy file in their policy folder
names it (`/etc/brave/policies/managed/` and
`/etc/opt/chrome/policies/managed/`); with the policy gone, they remove it.

**The switch.** `evenkeel-os-tools-admin webcam-control on|off` (root, through
polkit's administrator password) writes or deletes one file of its own,
`evenkeel-os-webcam-control.json`, in both folders, from
`build_files/evenkeel_os_webcam.py`: the extension's id and its update file,
nothing else, readable by everyone and written whole. Other policy files there
are left alone. It's in both browsers or neither: if writing the second file
fails, the first is taken out again. It reads the files back (also whether
everyone can read them, since the browsers run as you) and fails if they don't
match, so the switch never shows a change that didn't happen; a file left in
one browser only shows as such under the switch. The switch takes one change
at a time. The image ships with neither file, and the build fails if one is
there. It works with Brave and Chrome from Flathub, which see `/etc` at
`/run/host/etc`; Brave or Chrome added to the system another way reads the
policy but can't reach that address.

## Code checks

A pull request can't be merged until **Code checks**, the README and guides
check, the translatable text check and **Image build** all pass. Image build
passes when the image built and passed its boot test, or when the pull request
changes only writing (`.md` files and `docs/`). The owner reviews every change
as well (see [Reviews](#reviews)).

- **Python:** Ruff (errors, unclear code, unexplained numbers, unchecked
  programs), Pylint (copied code) and Vulture (unused code).
- **Function size:** Ruff keeps each function short and easy to follow: at most
  10 paths through it, 12 branches, 6 returns, 50 statements and 5 arguments.
  Files still being split are listed under `per-file-ignores` in
  `pyproject.toml`, and leave that list as they are split.
- **Shell scripts:** ShellCheck. **Workflows:** actionlint. **Security:**
  Bandit, on the parts that run as root.
- **JavaScript:** ESLint, with the same limits on function size, plus unused
  and unreachable code. The password rules (`build_files/*.rules`) run in
  polkit's own engine, which only knows older JavaScript (ES5), so ESLint holds
  them to it. `tests/polkit-rules.test.js` runs each rule file against made-up
  requests (at the computer or connected from elsewhere, an admin or not) and
  checks the answer polkit gets, with Node's built-in test runner.
- **Tests:** the tests in `tests/` run with pytest, and every line of Python a
  pull request changes must be run by a test. Every program, startup check and
  installer screen has at least one test of its own (the design check fails a
  new one without), run against stand-in commands and a stand-in window
  toolkit, so nothing needs root, a disk or a screen. Files whose changed lines
  can't all be run by a test yet are listed under
  `no-tests` in `pyproject.toml`. A file added to that list counts only after
  the change that adds it is merged, so it's always its own pull request.
- **House rules** (`check-rules.py`): comments are one line, say why, and don't
  repeat the code; no divider lines; no hidden errors (`except: pass`,
  `|| true`); no function that only passes its arguments on; no copied
  functions; no screen text used as a key; no bare window sizes; no unused
  Justfile recipes or workflow step ids; no unclear names. The name and
  comment lists are in `pyproject.toml`.
- **Design** (`check-design.py`): fails on any design problem that isn't on the
  known list, `.github/code-checks/known-design-problems.txt`. It looks for:
  files, classes or shell scripts over their size; the same code copied in any
  language (Python, shell or JavaScript, with jscpd); screen text used to look
  something up, directly or through a function that does; a yes/no argument
  that switches what a function does, including one handed over as options
  (an argument named `options`, `opts`, `flags` or `modes`, or `*args` or
  `**kwargs`) that is only asked whether a fixed option such as `NO_CANCEL` is
  in it; Python written inside a shell script (it goes in its own file); a
  switched-off warning (`noqa`, `shellcheck disable` and the like; in Python
  only real comments count, not text in strings; the import after the line
  that adds the install folder to `sys.path` is allowed), or one put together
  from quoted pieces, side by side (also across a `\` line break) or joined
  with `+`, so no comment shows it; a few lines of shell with a `$` in them
  read back through `$(cat <<EOF)` or backticks, which hides them from
  ShellCheck (five lines or fewer, not counting blank ones; plain sentences,
  and longer blocks for another shell like the image checks in
  `iso/verify-image.sh`, are fine); a
  system path written out in three or more programs (the `#!` line doesn't
  count; five of EvenKeelOS's own program paths are kept in
  `evenkeel_os_paths.py`, and a test fails if any copy elsewhere points
  somewhere else); the same sentence people
  read written in two programs; a program or module the image installs that no
  test names; a dialog option the dialog inside Wheelhouse doesn't support; and
  a workflow job that reads a key (any secret but GitHub's own token, or
  `secrets: inherit`) without the `release` environment, which only main's
  builds may open, so a pull request's build could read it.
  The known list holds the problems found when the check was added. It may only
  shrink: a pull request that adds a problem, or adds to the list, fails, and so
  does one that fixes a problem without taking it off the list. The limits in
  `[tool.design-limits]` in `pyproject.toml` may only get stricter. Each run
  writes a design report to the run's summary.
  A few problems are kept on purpose, each with its reason, in
  `.github/code-checks/allowed-on-purpose.txt`: standard Linux paths, the paths
  programs must name to find the shared code or call one another from shell,
  catch-all error handlers that report the error and keep going on purpose, and
  the automatic rollback note's countdown. The check leaves those out of the
  count, and fails on a line there with no reason or on one it no longer finds.
  That list may only shrink too.
- **Design review:** every pull request's notes end with a line starting
  `Design review:`, saying what the review of its design found and fixed (or
  "nothing found"). Code checks fails a pull request without it, except
  Dependabot's version bumps.

The tool versions are listed in `.github/code-checks/requirements.in` and
locked with checksums in `requirements.txt` next to it; Dependabot proposes
updates, one pull request per tool each week. They only change these version
files. Two of them often change the same lines, so merge one and Dependabot
updates the other by itself, or put both in one pull request of your own and
close Dependabot's. To change a version by hand, edit the `.in` file, then run
`pip install uv` and the command at the top of `requirements.txt`. The
JavaScript tools are in `.github/code-checks/package.json`, locked with
checksums in `package-lock.json`; to change one, edit `package.json` and run
`npm install --package-lock-only` in that folder.

When a check fails, the run keeps a `code-checks-report` file with one line per
problem. If the newest run on the current branch failed, `just failed-log` saves its
report and log to `~/Downloads`. To run the checks locally, install the tools
from `.github/code-checks/requirements.txt`, run
`npm ci --prefix .github/code-checks` (Node 24), install gettext (the tests
pack Webcam Control, whose translations `msgfmt` builds), add
`.github/code-checks/node_modules/.bin` to your `PATH`, commit your changes, and run
`build_files/run-code-checks.sh`. It refuses to run while anything isn't
committed, because the checks find files and changed lines through git and would
miss that work without saying so. The tests run in the `C.UTF-8` locale
whatever your own language is, so they give the same result on any computer.

## Reviews

A change from anyone but the owner (ctsdownloads) can't be merged until every
check above passes and the owner approves it. `.github/CODEOWNERS` names the
owner for every file, and the ruleset **Review by the owner** (Settings,
Rules, Rulesets) asks for the code owner's approval on main, approved again
after any new push. The owner's own changes skip the approval: the ruleset
lets the repository admin merge, through `gh pr merge --admin`; the checks
above still apply to them.

On main, a newer build waits for the running one instead of stopping it, so
every merge ships in the next build that finishes (if several wait, only the
newest runs, and it has all of them); a pull request's newer build stops its
older one.

Once a day (`.github/workflows/review-notice.yml`), each open change from
someone else whose checks have all finished gets one comment tagging the
owner: **Ready for your review** when all four required checks have run and
every check passed, **Failed:** with a link to each failed check (or because it
conflicts with main, which stops its checks running), or **Waiting for you**
when its checks haven't run (a first-time contributor's checks wait for the
owner to approve running them). It reads the checks' results from GitHub and
never fetches or runs the change's code. A new push, or a new result on the
same push (say the checks run after the owner approves them), gets a new
comment the next day; only the workflow's own comments count.

The checks catch broken, untested or sloppy code, not a change that works but
does something it shouldn't; that is what the owner's approval is for.

## Locked versions

These are locked to exact versions in
[`build_files/locked-versions.txt`](../build_files/locked-versions.txt):

- the Universal Blue packages (uupd, Bazaar, Homebrew setup, ujust and its
  disk-encryption helper), from Universal Blue's Copr;
- Dash to Panel, from Fedora's build archive (Koji), checked against Fedora's
  signature (the build reads that key's id with gpg, in a temporary folder);
- the GNOME extensions ArcMenu and Logo Menu, from extensions.gnome.org, checked
  against a sha256 checksum;
- Titanoboa, the ISO build tool, at one exact commit;
- Resources, the task manager, at one release of its source code, checked
  against that release's commit. `build_files/build-resources.sh` compiles it on
  Fedora's image in its own build stage (the `Containerfile`), and only the files
  it installs are copied into the image, so the compilers aren't;
- Ghostty, the terminal, from its makers' release file, and the Zig compiler
  that release asks for, from ziglang.org. Each is checked against a sha256
  checksum and against its makers' minisign signature (the public keys are the
  ones published on ghostty.org and ziglang.org). `build_files/build-ghostty.sh`
  compiles it in its own build stage, the same way as Resources, using Fedora's
  own font libraries (as GTK does) and with its man pages. Fedora's own Zig is too
  old for it; Ghostty isn't in Fedora at all.

`build_files/build-steps/10-packages.sh` installs the Copr packages at exactly those versions. At
the end of the build, `build_files/check-locked-versions.py` fails the build if a
package not signed by Fedora's key is missing from the list or is at a different
version, or if a listed package isn't installed. The ISO build
(`.github/workflows/build-iso.yml` and `iso/build-local-iso.sh`) uses Titanoboa at
the locked commit, and its upload step is pinned to a commit like the other
GitHub actions.

### The daily check

[`check-versions.yml`](../.github/workflows/check-versions.yml) runs every day at
9:35 UTC, before the 10:05 UTC image build. You can also run it by hand from the
Actions tab. It runs `build_files/update-locked-versions.sh`, which asks Copr and
Fedora for the newest version of each locked package (with Fedora's own package
tool, dnf5, in a Fedora container), asks extensions.gnome.org for the newest
ArcMenu and Logo Menu for the image's GNOME, asks GitHub for Titanoboa's
newest `main` commit and Resources' newest release, and looks for Ghostty's newest
release and the Zig version it asks for. A new Ghostty or Zig only builds if its
makers' signature checks out.

If anything is newer, it opens a pull request named "Update locked versions" on
the branch `update-locked-versions`. The pull request is assigned to
`ctsdownloads` and mentions him, and lists each change with a link (the Copr,
Fedora or extensions.gnome.org page, or the Titanoboa compare page). Its check
"Outside apps' text is translated" fails when a new version of Dash to Panel,
ArcMenu, Logo Menu, Bazaar or Ghostty has text that isn't translated yet (see
[Translations](#translations)). If that pull request is already
open, the check adds a new commit on top of its branch and a comment listing the
change, so anything you changed on that branch is kept. If the branch changes
while the check runs, it stops and tries again the next day.

Nothing changes in the image until that pull request is merged. Review it and
merge it. A pull request opened by a workflow starts no checks of its own, and
checks a workflow starts don't count for a pull request (both GitHub rules). So the
daily check (`build_files/run-pr-checks.py`) starts them itself on the branch,
waits for each one, and puts its result on the pull request under the check's own
name: Code checks, the README and guides check, the translatable text check and
the image build. The pull request can't be merged until they pass. If they failed
or never ran, the next daily check runs them again, even when nothing is newer; if
they all passed, it runs nothing. A build from any branch but `main` publishes
nothing.

### Things to know

- **Merge in time.** Copr keeps the newest build of a package and deletes older
  builds about 14 days after a newer one is out (from Copr's documentation, as
  quoted in [this bug report](https://bugzilla.redhat.com/show_bug.cgi?id=1630257)).
  If the pull request isn't merged in time, the locked version can disappear and
  the daily build stops (`build.sh` says the locked version did not install)
  until it is merged.
- **Closing without merging.** The pull request opens again the next day while a
  newer version is still out.
- **A new extra package.** If a newer version needs another Universal Blue
  package that isn't on the list, the build stops and names it. Add that package
  to the list by hand on the pull request's branch (the build run above shows
  it), or on `main` if it shows up after the merge.
- **One-time setting.** In the GitHub repository, go to Settings, Actions,
  General, Workflow permissions, tick **Allow GitHub Actions to create and
  approve pull requests**, and Save. Without it, the pull request step fails.

### Not locked

- The Fedora base image (`quay.io/fedora-remix-atomic-desktops-preview/gnome:45`) and
  its packages, taken by the tag and rebuilt daily (its signature is checked
  first: see [Signatures checked before building](#signatures-checked-before-building)).
- Titanoboa itself builds inside Fedora's own `quay.io/fedora/fedora:latest`
  container.
- The Flathub apps installed at the first start with internet, and Flathub apps
  added later.
- Software added after install: the optional codecs from RPM Fusion and Cisco,
  and VPN apps from each company's own download source.

Locked elsewhere: the folder icons, by an Adwaita Colors commit in
`build_files/build-steps/40-desktop.sh`.

## Media codecs

Some formats (H.264, H.265) are covered by patents in some countries, so Fedora
and this image leave them out. Adding them is your choice and your
responsibility.

The [setup checklist](install.md#first-login) offers **Web video only**,
**Everything** or **Not now**. **Media codecs** in Wheelhouse, Apps opens the
same window any time, or in a terminal:

    codecs          # explains the options, changes nothing
    codecs web      # web video in Firefox only
    codecs full     # the full ffmpeg set
    codecs remove   # takes them out again

- **Web video only:** Cisco's OpenH264 replaces Fedora's empty stand-in, under
  Cisco's own patent license.
- **Everything:** the full ffmpeg, x264 and x265 from
  [RPM Fusion](https://rpmfusion.org/), with its key (fingerprint
  `E9A4 91A3 DE24 7814 E7E0 67EA E06F 8ECD D651 FF2E`) from Fedora's
  `distribution-gpg-keys`. Updates take a little longer after.

The build makes rpm-ostree's own list of the image's packages match the image,
so swapping Fedora's ffmpeg for the full set keeps working through updates. The
build stops if the two lists differ.

### Passwords

Adding needs no password: one narrow polkit rule, for an admin at the computer,
accepting only `web`, `full` or `skip`, installing a fixed list. Removing asks
for the admin password. To always be asked, override the rule with an empty file
of the same name in `/etc/polkit-1/rules.d/`.

Restart afterwards. `rpm-ostree rollback` undoes it.

## Boot menu name

New installs from the live USB show EvenKeelOS in the boot menu. The live USB
boots Fedora's signed shim and grub, so it works with Secure Boot on (see
[From the live USB](install.md#from-the-live-usb)). Older installs keep their
old name ("Fedora", "Generic", "bluefin"), which lives in the firmware. To
rename it:

    sudo evenkeel-os-boot-label          # shows what would change
    sudo evenkeel-os-boot-label --apply  # makes the change

The disk gets one copy of Fedora's signed shim (`shimx64.efi`). Fedora also
ships it as `shim.efi`, and some PCs' firmware (Framework laptops, for one)
turns that copy into an extra "Fedora" boot entry, so the image leaves it out.
Installs from before this change keep it until they are installed fresh.

## Translations

Every word EvenKeelOS shows (the installer, Wheelhouse, the guide, every tool,
menu names and password prompts) goes through gettext, in one domain,
`evenkeel-os`. `build_files/make-pot.sh` collects it all into
`po/evenkeel-os.pot`, including what each Windows program does from
`windows-replacements.json`. [A GitHub check](../.github/workflows/translations.yml)
fails a change when that file is out of date, or when `check-translatable.py`
finds screen text that skips `_()` or `gettext`. In shell, `xgettext` never
collects a `gettext` that comes right after `{`, `then`, `else` or `do`, so the
check fails that too; write `printf '%s\n' "$(gettext "...")"` instead.

Each language is one file, `po/<language>.po`, and `po/LINGUAS` lists them (68
today). The build (`build_files/build-steps/40-desktop.sh`) turns each file into
`/usr/share/locale/<language>/LC_MESSAGES/evenkeel-os.mo`, and adds the
translated names and descriptions to the menu entries (`.desktop`) and the
password prompts (`.policy`). It fails if any language is missing.
`build_files/check-translations.sh` runs on GitHub too: it fails a change when
a language in `po/LINGUAS` has no file, a file has an error, or a line is
untranslated or marked fuzzy. Dates follow the region picked under Formats in
Settings, Region & Language ("26. November" for Germany, "11月26日" for Japan):
the patterns are translatable lines filled in from the Unicode Common Locale
Data Repository (CLDR), looked up by that region, with month and day names from
the system. Times follow the 12- or 24-hour clock in Settings, and are 24-hour
where the region has no AM and PM words. Finnish, Slovak and Tajik use the
month's number, since the system's month names there aren't in the form a date
needs. After changing screen text, run `build_files/make-pot.sh`, then update
every `po/*.po` file before merging.

Webcam Control's text is in the same files. Its English is
`build_files/webcam-control/_locales/en/messages.json`, the browser's own
format, and `make-pot.sh` adds each line to `po/evenkeel-os.pot`. Packing it
(`pack-webcam-control.py`) makes `_locales/<language>/messages.json` for every
language in `po/LINGUAS` from its `.po` file, so the popup and the note on the
meeting page follow the browser's language. A test fails if the extension shows
a text missing from the English file, or the English file has one it never shows.

Five outside apps EvenKeelOS ships are translated into every language in
`po/LINGUAS` too: Dash to Panel, ArcMenu, Logo Menu, Bazaar and Ghostty. Each
maker's own translations come first, and `po/apps/<app>/<language>.po` fills
every line they lack. A maker's lines are used only for the same language (its
Brazilian Portuguese never stands in for Portuguese), and its plural lines only
when its plural rule picks the same form as `po/<language>.po` for every number. `po/apps/<app>.pot` is the app's text at its locked
version; `build_files/app-texts.sh <app>` reads it from that version.
`build_files/install-app-translations.sh` merges both during the build (`build_files/plural-forms.py`
reads a file's plural rule) and
fails if any language misses a line. All five are locked to exact versions in
`build_files/locked-versions.txt` (Dash to Panel comes from Fedora's build
archive with Fedora's signature, the two menus from extensions.gnome.org with a
sha256), so new English text can't arrive on its own. The daily version check
opens a PR when a newer version is out, and its check "Outside apps' text is
translated" (`build_files/check-app-texts.sh`) fails if the new version has new
text. The image build runs the same check, so a merged version with untranslated
text is never published. To fix it, run `build_files/app-texts.sh` for the app
into `po/apps/<app>.pot` and translate the new lines in every language.

System Update's "What is new" list shows each change's title in the person's
language. The titles are in `po/whats-new.txt`, translated like any other line,
and System Update reads their translations from the new version it downloaded.
The translation check (`build_files/check-pr-title.sh`) fails a PR whose title
isn't in that file, and checks again when a PR is renamed. `run-code-checks.sh` runs
the same check on the latest commit's title (`--commit`), so a title that would
fail is caught before the branch is pushed; it skips bots' commits and is
skipped on GitHub. Not shown, so not translated: titles starting with
README or Build, and upkeep by Dependabot and the daily version check
("Update locked versions").

Disk sizes use each language's units and the region's decimal mark ("1,2 Go"
in French). Tools find Downloads and Desktop under their names in the person's
language (`xdg-user-dir`). After someone picks a new language in Settings
(or for the whole computer), `evenkeel-os-flatpak-languages.path` fetches Flatpak
apps' translations for it right away (the `.timer` checks again every 10
minutes), instead of at the next daily update. GNOME keeps dates, times and month
names on the old language once their formats were ever set apart from it; when
an account's language changes, `evenkeel-os-language-follow.service` sets the
formats back to follow it, so they match after the next login. Bazaar keeps a saved
copy of app names and descriptions in the language it was using; when the
account's language changes, `evenkeel-os-bazaar-language.service` deletes that
copy at the next login, before the desktop starts, so Bazaar fetches them again
in the new language.

Spell check: Fedora's
dictionary for every language that has one (`spellcheck-packages.txt`), Voikko
for Finnish in GNOME apps, Bosnian from `hunspell-sr`, and a Tajik dictionary
Fedora doesn't package (`extra-dictionaries.txt`, sha256-checked). Firefox has
no Finnish dictionary, and Chinese and Japanese have no spell checking anywhere.

The installer lists only the languages EvenKeelOS is translated into, read
from the image's `evenkeel-os.mo` files, so a language with no translation is
never offered. Logs and GitHub issue reports stay in English.
