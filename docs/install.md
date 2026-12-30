# Install

[Back to the EvenKeelOS README](../README.md)

## Install

From the live USB on any computer, or by switching a Fedora Silverblue or
Bluefin computer.

### From the live USB

The live USB runs EvenKeelOS from the stick, so you can try it.
Nothing touches the disk until you install.

1. **Make the stick:** on GitHub, **Actions**, **Build live ISO (test)**, **Run
   workflow**. Download `evenkeel-os-live-iso` from the run, unzip it, and write
   the ISO with Fedora Media Writer or GNOME Disks (**Restore Disk Image**). Or
   build it locally: `iso/build-local-iso.sh` from a normal terminal (sudo, about
   70 GB free; the ISO lands in `~/Downloads/evenkeel-os-iso/`).
2. Start from the stick and pick **EvenKeelOS Live**. Secure Boot can stay on.
   The computer's boot list may name the stick "Fedora": its boot loader is
   Fedora's signed one.
3. **Welcome window:** it checks the computer first, under **Will this computer work?**. Each part gets a green
   tick (fine), an amber warning (works with limits) or a red mark (won't work), with what to do:
   - **Start mode:** the stick must start in UEFI mode, not old BIOS (legacy) mode. Secure Boot on or off is fine.
   - **Firmware storage:** the free room in the computer's own firmware storage chip, read the same way the firmware
     updater reads it later (`df -B1000 /sys/firmware/efi/efivars` shows the same, in kB). Secure Boot security updates
     have needed up to 30.7 kB, so less than 32.8 kB is a warning: before
     installing, restore the factory Secure Boot keys in the BIOS (and, where offered, allow Microsoft's third-party
     certificate), then start the stick again. To see the warning on any computer, pick **EvenKeelOS Live (test:
     full firmware storage)** in the stick's start menu: it pretends only 8.2 kB are free. Firmware that can't tell
     its free room gets no line.
   - **Disk:** a disk inside the computer, 20 GB or more. If the BIOS's RAID setting (Intel RST) hides it, it says
     to set the storage mode to AHCI in the BIOS. The installer's Disk step says the same.
   - **Wi-Fi:** a wireless chip with no driver, or a Broadcom chip whose driver or firmware can't be included, is
     red: use a network cable or a USB Wi-Fi adapter.
   - **Graphics:** Intel, AMD and NVIDIA are fine. NVIDIA cards run on the open-source driver built into
     EvenKeelOS; the proprietary NVIDIA driver isn't used, since it breaks too often. If you need it, use Bazzite
     or Bluefin's NVIDIA editions. Started with **basic graphics**, it can't check them.
   - **Memory:** less than the recommended 8 GB is a warning (it may be slow).
   - **Sound, camera, Bluetooth and touchpad:** found or not. The newer kind of built-in laptop camera may not work
     yet, and when it does, only in Firefox and the Camera app.

   When the quick check finishes, a window asks **Run the sound and sleep test?** Nothing runs until you click
   **Start the test**:
   1. **Step 1: Connect to Wi-Fi (you can skip this).** Connecting lets the test check that Wi-Fi works by
      downloading a small test file, and if you install EvenKeelOS afterwards, the computer stays connected to that
      network. Click the name of your network; each one says **Needs a password** or **No password needed**, with its
      signal. For a password, the window says what to type and where: the same password your phone uses for that
      network, often printed on a sticker on the router, typed in the box **Wi-Fi password for** your network, then
      **Connect**. If the password is wrong, GNOME's own password box may ask again; cancel it and the window says the
      password may be wrong. **Skip Wi-Fi** skips it, and the
      results say Wi-Fi wasn't tested. If you're already connected, by Wi-Fi or a cable, it says so. A work or school
      network that needs a sign-in is joined from the menu at the top right of the screen instead.
   2. **Step 2: Choose what to test.** Each part the quick check found has a switch, all on, and says what it does
      before it happens:
      - **Speakers and microphone:** a tone plays a few times, before the sleeps and after each one. The microphone
        records a few seconds each time to hear it; the recordings are deleted right away and never saved or sent.
      - **Camera:** it takes a few pictures to check they aren't black, and its light may turn on. The pictures are
        deleted right away and never shown, saved or sent.
      - **Wi-Fi and Bluetooth:** Wi-Fi downloads a small test file from fedoraproject.org; Bluetooth looks for devices
        nearby but connects to none.
      - **Sleep:** the screen turns off 3 times for about 20 seconds and turns back on by itself. Don't close the lid
        or press any keys. If the screen stays black more than 30 seconds, press the power button: this computer
        doesn't wake up properly by itself. In a virtual machine, or when the computer's clock can't wake it, there's
        no Sleep switch, and the window says why.
      - **Touchpad:** at the end, a moving picture shows how to left-click, right-click and scroll, one at a time;
        each step ends when the touchpad senses it.

      Below the switches, the time it takes for the parts switched on. A part switched off shows in the results as
      **Not tested: you switched it off.** **Start the test** waits until at least one part is on, and, when Wi-Fi is
      on, until you connect to Wi-Fi or click **Skip Wi-Fi** (not needed when no Wi-Fi network is found); the line
      next to it says which. With Wi-Fi and Bluetooth switched off, Start doesn't wait for the Wi-Fi step.
   3. Click **Start the test**, or **Not now** to skip it. While it runs, the window says what it's doing, such as
      "Sleep 2 of 3. The screen turns off for about 20 seconds."
   4. **Touchpad**, at the end (after the last sleep): one step at a time, **Left click**, **Right click** and
      **Scrolling**, each with a moving picture of the fingers doing it and a sentence saying what to do. What each
      step asks for follows this computer's touchpad settings (Settings, Mouse and Touchpad):
      - **Tap to Click** on: tap once with one finger (left click), tap with two fingers at the same time (right
        click). Off: press the middle of the touchpad down until it clicks (left click).
      - **Secondary Click**: **Two Finger Push**, press down with two fingers; **Corner Push**, press down the
        bottom-right corner (the bottom-left one when the primary button is set to right).
      - A touchpad with separate buttons below it: press the left or right button (swapped when the primary button
        is set to right).
      - Two-finger scrolling: slide two fingers up and down. Edge scrolling: slide one finger along the right edge.

      The touchpad itself is read the way the desktop reads it (libinput, with the same settings), so a mouse or a
      touchscreen doesn't count. As you go, the window says what it sensed: **The touchpad feels your finger**,
      **Sensed. It works.** in green, or in yellow what you did instead, such as **That was a right click, not what
      this step asks for.** Keep the pointer inside the window: a tap or a scroll also acts where the pointer is.
      There's no time limit: each step waits until it senses its own action. The **space bar**
      says a step isn't working; **Esc** skips the touchpad test. A step the settings switch off, such as scrolling
      with both scrolling settings off, or right click set to a three-finger tap (a setting GNOME Settings doesn't
      show), shows as not tested with the reason. With the touchpad switched off in
      Settings, it isn't tested; with **Disable While a Mouse Is Connected** on and a mouse plugged in, the window
      asks you to unplug the mouse.
      Each one shows as **Works after waking up** or **Didn't work after waking up** (just **Works** or **Didn't
      work** when the computer didn't sleep: Sleep switched off, sleep not tested here, or a sleep that failed).

   When it's done, the window closes and the results show below, one section per part.

   What it tests:
   - **Speakers and mic:** a tone plays through the speakers while the mic records, and the test checks the mic
     heard it. It also reads the kernel's messages for sound chips Linux can't start fully: an Intel sound
     processor with no setup file, a Cirrus Logic speaker amplifier (CS35L41, or the newer CS35L54, CS35L56,
     CS35L57 and CS35L63) or Texas Instruments one (TAS2781) whose setup for this model was made only for Windows,
     a sound chip that lists no speakers, and an AMD laptop whose built-in mic isn't on Linux's list yet.
   - **Camera picture**, **Wi-Fi download** and **Bluetooth search:** the camera takes a picture that isn't black,
     Wi-Fi downloads a small file (when connected in step 1), and Bluetooth finds devices nearby.
   - **Sleep:** the computer sleeps 3 times for 20 seconds, the same way it does when you choose Suspend, and wakes
     up by itself; after each wake-up Wi-Fi gets time to join its network again, everything above is tested again,
     and a part that worked before and not after, or is gone, is red (it's tested once more 15 seconds later
     first, so a part that's only slow to come back isn't called broken; a Bluetooth search that finds nothing
     after a wake-up is a warning, as nearby devices come and go). A wake-up that took far longer than 20 seconds,
     such as one started by a key press, is a warning. Sleep isn't tested in a virtual machine, or when the
     computer's clock can't wake it. It catches a computer that won't
     sleep, one that wakes right away, and (on computers that report it) one that never reaches its low-power
     state, which drains the battery (other computers don't report it, and the results say so). If the screen is still black 30 seconds after a sleep, this computer doesn't
     wake up properly.
   - **Second graphics chip** (laptops): it must power down when not in use. **Processor power control:** an AMD
     processor on its older, slower power control because the BIOS lacks what the newer one needs is a warning.
     **Power modes** and **Battery charging** say what this computer offers, including whether a charge limit can be set.

   The results are grouped by part: Speakers and microphone, Camera, Wi-Fi, Bluetooth, Touchpad, Sleep, Battery
   and charging, Graphics, Processor, Disk and memory, and Start-up. A part that won't work is named at the top. The buttons at
   the top: **Run the test** (3 sleeps) and **Run the long test (10 sleeps)** (about 8 minutes) open the
   same window again; **Play a test sound** and **Record and play back the microphone** let you check by ear when
   the tone test couldn't tell (the recording is 5 seconds, played back once, then deleted). The test can't check fans and keyboard lights run by the maker's own
   chip, USB-C charging and docks, or battery drain over hours.

   **Save the results** puts them, with the list of the computer's parts, on a second USB stick. Then
   **Install EvenKeelOS** or **Try it first**.
4. **The installer:** it asks for language, keyboards, network, time zone, date
   and time, disk, encryption, accounts, the computer's name, **Coming from
   Windows** or **I already use Linux**, and the desktop layout (Standard, or
   Windows-style with a bottom bar and start menu), then shows a **Review**.
   Click **Install**, then **Restart** when it's done. The disk gets a 600 MB partition for the firmware's start
   files (EFI), a 2 GB boot partition for the kernels (`/boot`, as Fedora makes it since Fedora 43), and the rest
   for the system and your files.
   - **Coming from Windows** picks the Windows-style layout and opens **New to EvenKeelOS?** at login. **I already
     use Linux** picks the Standard layout and doesn't open it (it's still in Wheelhouse, Help). The layout
     step after it can still pick the other layout. Both get the setup checklist.
   - The Network step shows the Wi-Fi network you're already on, joined in the Welcome window or the top-right
     menu, as **Connected** (also when it's one of several access points with the same name), and says to click
     **Next**. A work or school network that needs a sign-in can't be joined there: use the menu at the top right. A Wi-Fi password goes straight to NetworkManager, never
     onto a command line where other programs could read it, and a network you joined before gets the new password
     instead of a second saved copy.
   - After you join a password Wi-Fi on the Network step, the installer asks "Where is NETWORK-NAME?" with **Home**,
     **Work** or **Public place**. The answer is saved with that network and carried over to the installed system.
     **Next** waits for an answer; **Back** skips the question, and the installed system asks at the first login.
   - If the install stops: **Save the log**, **Show a QR code**, or **Report on
     GitHub**. The log leaves out passwords and names. Sending a report, from the QR code or
     Firefox, needs a free GitHub account.
5. Log in. The [setup checklist](#first-login) opens.

The installed system takes its updates from the signed image on GitHub.

### From Silverblue or Bluefin

Once per machine. The first rebase is unverified because it installs the
signing key; the second is verified.

```
rpm-ostree rebase ostree-unverified-registry:ghcr.io/ctsdownloads/evenkeel-os:latest
systemctl reboot
rpm-ostree rebase ostree-image-signed:docker://ghcr.io/ctsdownloads/evenkeel-os:latest
systemctl reboot
```

### Updating and rolling back

Updates are automatic: `uupd` runs daily at 4 am (or at the next start) for the
system, Flatpaks, app boxes and Homebrew. A new system is used from the next
restart.

Automatic updates make no pop-ups, including uupd's own warnings (an update
failed, no update in over a month, Homebrew apps that need a manual step). When
one can't finish (offline, low battery or power saver, a busy computer, a server
that times out), it keeps trying by itself, and again at the next daily run. A
note says so only when they have failed on 3 different days over at least 3 days,
today included, and no retry has worked within 15 minutes (an hour if one is
still running). It shows at most once a day, with a button that opens Updates
and disk. Any update that works, automatic or System Update, starts the count
again, and so does the pause after an undo. An automatic update that was skipped,
on a metered connection (such as a phone hotspot) or because another update was
running, changes nothing in the count. System Update in Wheelhouse still reports
its own result.

**What updated** in Wheelhouse, Updates and disk lists each update by date with what
it changed, automatic ones included. See
[What updated](wheelhouse.md#what-updated).

**System Update** in Wheelhouse, Updates and disk updates now, with no password for the person at
the computer (from anywhere else, it asks). It shows the download and install
steps, lists what's new, and warns first on a low battery.
If the automatic update is already running, it follows that one. From a
terminal: `sudo uupd`.

To go back to the previous version, use **Undo the last update** in
[Wheelhouse](wheelhouse.md#wheelhouse), pick it in the boot menu, or run
`rpm-ostree rollback` and restart. Undo in Wheelhouse also pauses automatic
updates for 3 days; `rpm-ostree rollback` and the boot menu don't.

**Automatic rollback.** If a new version fails 2 starts in a row, the computer
goes back to the previous version by itself, says so at the next login, and
pauses automatic updates for 3 days. A start counts as bad when the login
screen or networking fails or doesn't start within 3 minutes, when it freezes
or hangs before the checks finish (turning it off and on counts, from the first
start of a new version), or, for a new
version, when a login doesn't reach a working desktop (no desktop after a
minute, or two logins that end within a minute: a login loop), or when the
graphics chip didn't start or stopped answering, or with new screen errors and
no login (**Black screen** below). Otherwise, being offline or nobody logging in
never counts as a failure. It works however long after an
update you restart (from the update after the one that brought this).

**Asked first.** When the problem is found after a login, a window opens on
the desktop by itself before each automatic restart, saying what broke and
what restarting does. **Restart now** (on the second bad start, **Go back
now**) restarts; **Keep this update** (or **Keep these options**, after a
Boot options change) asks for the admin password, then stops the automatic
restarts and keeps what broke as it is. With no answer in 2 minutes it
restarts by itself. Esc doesn't count as an answer: the window opens again.
With nobody logged in, or a start that breaks before the desktop, it
restarts without asking, as before.

For a new version, after a login, it also checks that what worked at the last
good start still works: sound, Wi-Fi, wired network, Bluetooth, graphics, the
built-in keyboard and touchpad, the camera, battery status, screen brightness,
the fingerprint reader, Thunderbolt or USB4 ports, printing, power modes, the
update program, Flatpak, the firmware updater, the firewall and network places,
SELinux, automatic disk unlock, clock sync, looking up website names (DNS),
your Boot options settings and Shared folders' settings, plus every device
keeping its driver, no running service failing, and no new crash of the system
core. The note at login names what broke. Limits: it checks only a new version
on trial, not every start; hardware that's unplugged, switched off in the BIOS
or by a privacy switch never counts, and only USB devices in ports the computer
calls fixed are checked (nothing on a hub or dock); a start that only changed
boot options (Wheelhouse, Boot options) checks programs, not hardware, since
those settings may switch hardware off on purpose; disk unlock doesn't count
after a firmware or Secure Boot change; what's checked is that each thing is
there and its program answers, not that sound plays, Wi-Fi connects or a page
prints. Not caught: external monitors, VPNs, print quality, sound or the camera
inside one app, app crashes, a graphics chip that hangs more than about 20
seconds after the login screen shows, Secure Boot switched off, and a freeze
long after login; use Undo for those. It works
on computers installed from a live USB made after it was added (November 2026):
the boot menu's counter is set up only at install. **Test automatic rollback**
in [Wheelhouse](wheelhouse.md#wheelhouse) checks it.

**Graphics chip.** While the login screen shows on a new version's first starts,
the system log is watched for about 20 seconds for the lines the Intel and AMD
drivers write when the chip didn't start, or stopped answering and restarting it
didn't help. A chip that recovers doesn't count, and neither does a line that was
there at the last good start. NVIDIA's open-source driver isn't covered.

**Black screen.** Other lines are signs of a black screen but can also come from
a screen that works: the graphics chip's software didn't load, the connection to
the screen failed, the screen stopped updating, the chip dropped out, or GNOME
couldn't draw. When one is new since the last good start, a login decides:

- **Nobody logs in within 5 minutes:** the start counts as bad, so after two the
  computer goes back. That can also happen when the screen works and nobody is
  there. Turning the computer off and on during the wait counts as a bad start
  too. Only the first 2 minutes of the login screen count: later the monitor
  turns off, which can log the same lines.
- **Someone logs in**, at the screen or over SSH: the update stays. A window shows the error, says what to
  watch for and that **Undo the last update** in Wheelhouse can take you back
  later. The same text is saved as `screen-errors-` and the date in Documents.
- **The computer logs in by itself:** that doesn't show that the screen works,
  so the window under **Asked first** opens. An error that comes only after
  that login leaves the note instead.

A black screen that leaves no such line isn't caught, and neither is one that
starts after the login or after those 2 minutes.

**Sleep test after an update.** Sleep can only be checked by sleeping, so after
an update that changed the kernel, systemd, or the graphics or processor
firmware, a window offers to test it at login, once the start has passed its
checks. **Test now** sleeps the computer for about 20 seconds; it wakes up by
itself, and what worked before the sleep must work after it (it waits up to a
minute). A window then says how it went. If something broke, it says what, with
**Go back now** and **Keep this update**; it waits for your answer, and what you
keep isn't counted against later updates until a test shows it working again. If
the computer froze or the screen stayed black, hold the power button until it
turns off, then turn it on: it goes back by itself. Either way the next login says why, and
automatic updates pause for 3 days. A power cut
during the test, or before you close that window (for up to 10 minutes), counts
as a freeze; a normal restart doesn't, and the test is offered again. **No
thanks** skips it for this update, **Don't ask again** for every update (**Ask
after updates again** in **Test sleep**, in Wheelhouse, turns it back on). It's offered only when the
computer has slept and woken up before on EvenKeelOS, its clock can wake it, and
sleep isn't switched off, and there's a version to go back to; never in a virtual
machine.

**Settings repair.** After each good start, a copy of the system settings
folder `/etc` is saved in `/sysroot/evenkeel-os/settings`. `/sysroot` stays
read-only for everything else (the copy is written in a private mount
namespace), and only root can read the copy. At every start, a check fails the
start when an important setting is broken. The important settings are the
account files (`passwd`, `shadow`, `group`, `gshadow`, `subuid`, `subgid`),
`fstab` (the list of disks), `sudoers`, `nsswitch.conf`,
`selinux/config`, `greenboot.conf`, `locale.conf`, `vconsole.conf`,
`containers/policy.json`, and, in the `pam.d`, `authselect` and `security`
folders, only the files the system itself comes with. Files you add in those
folders are yours: removing them is fine and they're never put back. The `pki`,
`ostree` and `containers/registries.d` folders aren't checked: removing a
certificate authority, an update source or a registry setting is a deliberate
change and stays. `sudoers.d` is never put back, so a removed admin grant stays
removed. Wi-Fi networks and other settings outside this list are never put
back. The one exception is the SELinux policy folder `/etc/selinux/targeted`:
when it's missing, it's put back whole, because without it an enforcing start
would freeze.

Broken means missing, or replaced by systemd's generic copy. At every start,
before the check, systemd puts its own generic `pam.d`, `nsswitch.conf`,
`locale.conf` and `vconsole.conf` in place when they're missing. Its generic
`pam.d` lets programs without their own login rules use the normal password
check, where Fedora's denies them.

`machine-id` isn't checked or put back: systemd makes a new one when it's
missing. A start without `/etc/machine-id` counts as a first start for systemd,
and Fedora's first-start setup would stop at a text question on the screen and
wait. EvenKeelOS stops it from asking questions (the installer already set
language, keyboard, time zone and accounts), so startup isn't held up before
the checks.

Not checked yet, only on real hardware: whether a start without
`/etc/machine-id` also switches services back on from their default settings
(for example automatic updates turned off in Wheelhouse), as a first start
can.

After a failed start, the repair puts back only the broken important settings
from the copy, replacing systemd's generic copies. It changes nothing else. The
account files are put back only when they're missing. Removing accounts on
purpose (even all of them) stays: old accounts and passwords don't come back.
Then greenboot restarts the computer, and the next login shows a message
listing what was put back (a folder counts as one). The message shows only once
that start passed its start-up checks, and only within 3 days.

If `/etc/fstab` was missing, `/boot` isn't mounted and greenboot can't count
bad starts or restart. The repair then mounts `/boot` read-only (from the saved
`fstab`'s `/boot` line, only inside greenboot's own mount namespace) so
greenboot can. If it still can't, the repair restarts the computer itself after
putting things back. After a repair that put something back, it sets the retry
counter to 1 when it isn't set or has reached 0, so greenboot restarts into the
repaired version instead of stopping (greenboot's own default is 3, which
matters if `greenboot.conf` was deleted). This extra try happens only once per
saved copy. To write the counter, the repair
unlocks `/boot` only in its own private mount namespace and locks it again only
there, as greenboot does, so an update writing to `/boot` at the same time isn't
affected. The boot menu repair and the retry-counter step after an update work
the same way.

The repair doesn't run on a rollback test copy or on a new version on trial:
going back to the earlier version is the fix there. If the repair doesn't fix
the start, then after the second bad start (not after an update) greenboot
doesn't restart by itself. Turn the computer off and on, and that start is the
earlier version, which has its own settings. When the repair put things back
but the start still fails and the computer goes back to the earlier version (no
update involved, and no good start since the repair), the next login says the
settings couldn't be put back and the computer went back. Automatic updates are
not paused. A rollback after an update is still reported as an update rollback,
with the 3-day pause, even if a repair worked earlier. greenboot is switched on
from `/usr/lib/systemd/system` as well as `/etc`, so deleting `/etc` can't
switch it off. greenboot stops before any check when `/etc/motd.d` is missing, so that
folder is made before it starts.

Next automatic update: `systemctl list-timers uupd.timer`.

### Checking that updates are real

Every update is signed. Your computer refuses any update without this project's
signature. To check yourself:

```
cosign verify --key https://raw.githubusercontent.com/ctsdownloads/EvenKeelOS/main/cosign.pub \
  ghcr.io/ctsdownloads/evenkeel-os:latest
```

### First login

**The setup checklist** opens at a new user's first login. Four steps, each
can be skipped:

1. **Media codecs:** see [Media codecs](building.md#media-codecs).
2. **Disk password at startup:** **Unlock disk automatically**, if the disk is
   encrypted and has a security chip.
3. **How to get apps:** opens Bazaar and Install a package file to show them.
4. **Webcam Control:** asks whether to add it to Brave and Chrome, with **No**
   as the default; nothing is added unless you pick **Yes**. If neither browser
   is installed, it then offers **Install Brave** or **Install Chrome** (both
   from Flathub) and installs only the one you pick. See
   [Webcam Control](wheelhouse.md#webcam-control).

The computer also asks once about each password Wi-Fi network: Home, Work or Public place (see
[Network safety](wheelhouse.md#network-safety)).

One restart at the end, if needed. **Later** shows it at the next login;
**Don't show again** stops it. It's in [Wheelhouse](wheelhouse.md#wheelhouse)
any time: **Finish setting up** on Home until the checklist gets to its end, then
**Setup checklist** under Quick fixes.

**New to EvenKeelOS?** opens in Wheelhouse after the setup checklist closes: where things are, coming from Windows,
and what's different. It's the first page of the [EvenKeelOS guide](guide.md). It opens at every login until **Don't
show this again at login** at its end is ticked, or never, after **I already use Linux** in the installer. The guide
is in Wheelhouse, Help, any time.
