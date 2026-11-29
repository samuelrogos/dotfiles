#!/usr/bin/env bash
# Locks the screen with a wallpaper-only snapshot, and turns the monitors off
# after SCREEN_OFF_SECONDS while locked (0 = never).

SCREEN_OFF_SECONDS=120

# Already locked? Do nothing.
pidof hyprlock >/dev/null && exit 0

CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}"
OUT="$CACHE_DIR/hyprlock-wallpaper.jpg"
TMP="$CACHE_DIR/.hyprlock-wallpaper.$$.jpg"
META="$CACHE_DIR/hyprlock-wallpaper.meta"
mkdir -p "$CACHE_DIR"

# Capture a fast JPEG frame of ONLY the wallpaper (no open windows or bars):
#   1. Live current frame from running mpvpaper via its IPC socket (~25 ms)
#   2. Cached/direct frame from Glass Settings' saved wallpaper file (0 ms cached, ~80 ms first time)
#   3. Final fallback: ~/Pictures/lockscreen.png if nothing else succeeded
capture_wallpaper() {
    python3 - "$OUT" "$TMP" "$META" <<'PY' 2>/dev/null
import glob, json, os, shutil, signal, socket, subprocess, sys

final_out, tmp_out, meta_path = sys.argv[1], sys.argv[2], sys.argv[3]
runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/glass-settings-{os.getuid()}"
cfg_path = os.path.join(
    os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
    "glass-settings",
    "config.json",
)
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".avif", ".jxl"}


def focused_monitor():
    try:
        res = subprocess.run(["hyprctl", "monitors", "-j"], capture_output=True, text=True, timeout=0.35)
        if res.returncode == 0:
            for m in json.loads(res.stdout):
                if m.get("focused") and m.get("name"):
                    return m["name"]
    except Exception:
        pass
    return None


def mpvpaper_pids_by_output():
    res = {}
    me = os.getuid()
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            base = f"/proc/{name}"
            if os.stat(base).st_uid != me:
                continue
            with open(f"{base}/cmdline", "rb") as fh:
                raw = fh.read()
            args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
            if args and os.path.basename(args[0]) == "mpvpaper" and len(args) >= 3:
                with open(f"{base}/stat", "rb") as fh:
                    state = fh.read().rsplit(b")", 1)[1].split()[0]
                res[args[-2]] = (int(name), state == b"T")
        except OSError:
            continue
    return res


def grab_ipc(sock_path, pid_info):
    pid, was_stopped = pid_info
    if was_stopped:
        try:
            os.kill(pid, signal.SIGCONT)
        except OSError:
            return False
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(0.35)
        s.connect(sock_path)
        payload = json.dumps({"command": ["screenshot-to-file", tmp_out, "video"], "request_id": 1}) + "\n"
        s.sendall(payload.encode())
        buf = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if msg.get("request_id") == 1:
                    s.close()
                    return msg.get("error") == "success" and os.path.isfile(tmp_out) and os.path.getsize(tmp_out) > 0
        s.close()
        return os.path.isfile(tmp_out) and os.path.getsize(tmp_out) > 0
    except OSError:
        return False
    finally:
        if was_stopped:
            try:
                os.kill(pid, signal.SIGSTOP)
            except OSError:
                pass


# 1. Try live mpvpaper IPC sockets (only for monitors with an actually running mpvpaper PID)
pids = mpvpaper_pids_by_output()
if pids:
    live_socks = []
    for sp in glob.glob(os.path.join(runtime, "glass-mpvpaper-*.sock")):
        mon = os.path.basename(sp)[len("glass-mpvpaper-"):-len(".sock")]
        if mon in pids:
            live_socks.append((mon, sp))
    if live_socks:
        foc = focused_monitor() if len(live_socks) > 1 else None
        live_socks.sort(key=lambda item: (1 if pids[item[0]][1] else 0, 0 if item[0] == foc else 1))
        for mon, sp in live_socks[:2]:
            if grab_ipc(sp, pids[mon]):
                os.replace(tmp_out, final_out)
                sys.exit(0)

# 2. Fallback: direct/cached frame from Glass Settings' saved wallpaper path
try:
    with open(cfg_path, encoding="utf-8") as fh:
        wp = os.path.expanduser(str(json.load(fh).get("wallpaper", {}).get("path") or ""))
except Exception:
    wp = ""

if wp and os.path.isfile(wp):
    st = os.stat(wp)
    sig = f"{os.path.abspath(wp)}|{st.st_mtime_ns}|{st.st_size}"
    try:
        if os.path.isfile(final_out) and os.path.getsize(final_out) > 0 and open(meta_path).read().strip() == sig:
            sys.exit(0)
    except OSError:
        pass
    ext = os.path.splitext(wp)[1].lower()
    ok = False
    if ext in (".jpg", ".jpeg"):
        shutil.copyfile(wp, tmp_out)
        ok = True
    else:
        seeks = (["-ss", "1"], []) if ext not in IMAGE_EXT else ([],)
        for seek in seeks:
            r = subprocess.run(
                ["ffmpeg", "-v", "error", "-y", *seek, "-i", wp, "-frames:v", "1", "-q:v", "3", tmp_out],
                timeout=3,
            )
            if r.returncode == 0 and os.path.isfile(tmp_out) and os.path.getsize(tmp_out) > 0:
                ok = True
                break
    if ok:
        os.replace(tmp_out, final_out)
        try:
            with open(meta_path, "w", encoding="utf-8") as fh:
                fh.write(sig)
        except OSError:
            pass
        sys.exit(0)

sys.exit(1)
PY
    rm -f "$TMP"
    if [ ! -s "$OUT" ] && [ -f "$HOME/Pictures/lockscreen.png" ]; then
        cp "$HOME/Pictures/lockscreen.png" "$OUT"
    fi
}

capture_wallpaper

# Ensure liquid-glass sheen textures and fallback media assets are cached before hyprlock starts
bash "$HOME/.config/hypr/scripts/hyprlock-media.sh" init >/dev/null 2>&1

# Turn monitors off after SCREEN_OFF_SECONDS while locked (0 = never).
# Cancels the timer cleanly as soon as hyprlock exits (no race on quick re-lock).
if [ "${SCREEN_OFF_SECONDS:-0}" -gt 0 ]; then
    (
        sleep "$SCREEN_OFF_SECONDS" &
        sleep_pid=$!
        trap 'kill "$sleep_pid" 2>/dev/null; exit 0' TERM INT
        wait "$sleep_pid" || exit 0
        pidof hyprlock >/dev/null && hyprctl dispatch 'hl.dsp.dpms("off")'
    ) &
    timer_pid=$!
    trap 'kill "$timer_pid" 2>/dev/null; wait "$timer_pid" 2>/dev/null' EXIT
fi

hyprlock
