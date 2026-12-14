"""Joins Wi-Fi as nmcli does but through NetworkManager's library, so no password is on a command line."""
import gi

gi.require_version("NM", "1.0")
from gi.repository import GLib, NM  # noqa: E402

WAIT_SECONDS = 90               # how long nmcli waits for a connection to come up
AP_FLAGS = getattr(NM, "80211ApFlags")             # Python names can't start with a digit
SECURITY = getattr(NM, "80211ApSecurityFlags")
OWE = SECURITY.KEY_MGMT_OWE | SECURITY.KEY_MGMT_OWE_TM
KEYED = SECURITY.KEY_MGMT_PSK | SECURITY.KEY_MGMT_SAE
JOINING = []                    # each join's client, kept until it's told: without it libnm stops sending news


def join(ssid, password, done):
    """Starts joining ssid (password "" when open); done(ok) is called on the main loop once it's up or failed."""
    try:
        client = NM.Client.new(None)
    except GLib.Error:
        GLib.idle_add(done, False)
        return
    seen = [(device, ap) for device in client.get_devices() if isinstance(device, NM.DeviceWifi)
            for ap in device.get_access_points() if name(ap) == ssid]
    if not seen:
        GLib.idle_add(done, False)
        return
    device, ap = max(seen, key=lambda seen_ap: seen_ap[1].get_strength())
    saved = next((c for c in device.get_available_connections() if ap.connection_valid(c)), None)
    job = {"client": client, "device": device, "done": done, "new": saved is None}
    JOINING.append(job)
    connection = saved or NM.SimpleConnection.new()
    if password and needs_key(ap):
        add_key(connection, ap, password)
    if saved and password:      # as nmcli does: the new password goes into the saved profile, then it's used
        saved.update2(saved.to_dbus(NM.ConnectionSerializationFlags.ALL), NM.SettingsUpdate2Flags.BLOCK_AUTOCONNECT,
                      None, None, updated, (job, ap))
    elif saved:
        client.activate_connection_async(saved, device, ap.get_path(), None, started, job)
    else:
        client.add_and_activate_connection_async(connection, device, ap.get_path(), None, started, job)


def name(ap):
    """The network's name, as nmcli shows it."""
    ssid = ap.get_ssid()
    return NM.utils_ssid_to_utf8(ssid.get_data()) if ssid else ""


def needs_key(ap):
    """Whether the network takes a password: WEP or WPA, not Enhanced Open (OWE), as nmcli decides."""
    wpa, rsn = ap.get_wpa_flags(), ap.get_rsn_flags()
    return bool(ap.get_flags() & AP_FLAGS.PRIVACY or (wpa and not wpa & OWE) or (rsn and not rsn & OWE))


def add_key(connection, ap, password):
    """The password where this kind of network keeps it: a WEP key, or a WPA or WPA3 passphrase."""
    security = connection.get_setting_wireless_security()
    if not security:
        security = NM.SettingWirelessSecurity.new()
        connection.add_setting(security)
    wpa, rsn = ap.get_wpa_flags(), ap.get_rsn_flags()
    if not wpa and not rsn:
        security.set_wep_key(0, password)
        security.set_property(NM.SETTING_WIRELESS_SECURITY_WEP_KEY_TYPE, NM.WepKeyType.KEY)
    elif (wpa | rsn) & KEYED:
        security.set_property(NM.SETTING_WIRELESS_SECURITY_PSK, password)


def updated(saved, result, job_ap):
    job, ap = job_ap
    try:
        saved.update2_finish(result)
    except GLib.Error:
        finish(job, False)
        return
    job["client"].activate_connection_async(saved, job["device"], ap.get_path(), None, started, job)


def started(client, result, job):
    try:
        if job["new"]:
            active = client.add_and_activate_connection_finish(result)
        else:
            active = client.activate_connection_finish(result)
    except GLib.Error:
        finish(job, False)
        return
    watch(active, job)


def watch(active, job):
    """Tells the job once: up, down (a wrong password GNOME's own box asks again for), or WAIT_SECONDS gone by."""
    client = job["client"]
    ends = {NM.ActiveConnectionState.ACTIVATED: True, NM.ActiveConnectionState.DEACTIVATED: False,
            NM.ActiveConnectionState.DEACTIVATING: False}

    def changed(*_args):
        if not job.get("told") and active.get_state() in ends:
            GLib.source_remove(job["timer"])
            finish(job, ends[active.get_state()])

    def give_up():
        if not job.get("told"):
            client.deactivate_connection_async(active, None, None, None)
            finish(job, False)
        return False            # a timer that has run out removes itself by returning False
    job["handlers"] = [(active, active.connect("notify::state", changed))]
    job["timer"] = GLib.timeout_add_seconds(WAIT_SECONDS, give_up)
    changed()


def finish(job, ok):
    job["told"] = True
    for watched, handler in job.get("handlers", []):
        watched.disconnect(handler)
    JOINING.remove(job)
    job["done"](ok)
