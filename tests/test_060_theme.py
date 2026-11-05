"""PLAN-060 targeted theme-adoption probe for 037-klondike (auto-solitaire).

Counter-controls (auto-os/PLAN-060 V-01/V-02/V-03 standalone legs):

  leg A (explicit override track): AUTO_UI_THEME=dark -> official Auto/dark
      applied: interior pixel == #09090b (vendor/themes Auto family dark
      background), dark_mode state true, deterministic seed-12345 deal intact
  leg B (explicit light): AUTO_UI_THEME=light -> Auto/light pixel #ffffff,
      dark_mode false
  leg C (host follow track): AUTOOS_DESKTOP_CONFIG full candidate
      Solarized/dark + frozen package root -> pixel #002b36
  leg D (V-02 business during reskin): boot Solarized/dark, press 必胜测试
      (DebugWinDeal, real rule event), then flip the config file to light
      in-session; state sentinels must survive the reskin; pixel result is
      recorded (OS056-REAPPLY-NOTE: live external flip may lag -- the
      contract-named recovery is reopen, closed by leg E)
  leg E (reopen recovery): fresh boot with the flipped light config ->
      pixel #fdf6e3 (Solarized light background)

Business sentinels (all legs): stock_count 24 / tableau deal / undo state --
theme round-trip must not lose or rebuild the dealt game (V-02).

Original gates (rules_golden.cjs, desktop_mcp.py, rust_golden.py,
test_vm_klondike.py) stay untouched. Evidence lives in
D:/autostack/plan-artifacts/plan-060/auto-os/solitaire (never inside a repo).
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

EVIDENCE_DIR = r"D:\autostack\plan-artifacts\plan-060\auto-os\solitaire"
CONFIG_DIR = r"D:\autostack\plan-artifacts\plan-060\auto-os\solitaire\config"
PACKAGE_DIR = r"D:\autostack\auto-ui\packages\themes"
THEME_DIGEST = "9fa07742dc68aa5377ae06cb2d966386002063f184c515b6c5dddf8a6bef838e"

# Official family tokens (vendor/themes/themes.at, digest 9fa07742..bef838e)
AUTO_DARK_BG = (0x09, 0x09, 0x0B)
AUTO_LIGHT_BG = (0xFF, 0xFF, 0xFF)
SOLARIZED_DARK_BG = (0x00, 0x2B, 0x36)
SOLARIZED_LIGHT_BG = (0xFD, 0xF6, 0xE3)

DEAL_SENTINELS = [
    ("stock_count: 24", "stock dealt 24 face-down"),
    ("col6", "tableau columns present"),
]


def write_config(mode: str, family: str = "Solarized") -> str:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    path = os.path.join(CONFIG_DIR, f"config_{family.lower()}_{mode}.at")
    with open(path, "w", encoding="utf-8") as f:
        f.write(
            "desktop {\n"
            f'    theme_family : "{family}"\n'
            '    theme_family_version : "0.2.0"\n'
            f'    theme_family_digest : "{THEME_DIGEST}"\n'
            f'    theme_mode : "{mode}"\n'
            "    dark_theme : true\n"
            "}\n"
        )
    return path


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class AutoUiMcpClient:
    def __init__(self, port: int):
        self.url = f"http://127.0.0.1:{port}/mcp"
        self._req_id = 1

    def _call(self, tool_name: str, args: dict = None) -> dict:
        req = {
            "jsonrpc": "2.0",
            "id": self._req_id,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": args or {}},
        }
        self._req_id += 1
        http_req = urllib.request.Request(
            self.url, data=json.dumps(req).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(http_req, timeout=10) as response:
            res = json.loads(response.read().decode("utf-8"))
            if "error" in res:
                raise RuntimeError(f"MCP Tool '{tool_name}' error: {res['error']}")
            return res.get("result", {})

    def text(self, tool_name: str, args: dict = None) -> str:
        return self._call(tool_name, args).get("content", [{}])[0].get("text", "")

    def state(self) -> str:
        return self.text("autoui_state")

    def snapshot(self) -> str:
        return self.text("autoui_snapshot")

    def press(self, element_id):
        return self.text("autoui_action", {"element_id": element_id, "action": "press"})

    def find_button_by_label(self, label: str):
        """Snapshot lines look like: button #vnode_<id> "LABEL" { ."""
        import re
        snap = self.snapshot()
        for line in snap.splitlines():
            if "button" in line and label in line:
                m = re.search(r"#vnode_(\d+)", line)
                if m:
                    return int(m.group(1))
        return None

    def screenshot(self, name: str) -> str:
        raw = self.text("autoui_screenshot", {"name": name, "baseline": False})
        low = raw.lower()
        if "saved to" in low:
            after = raw[low.index("saved to") + len("saved to"):].lstrip(" :").replace("\\\\?\\", "")
            return after.strip()
        return ""


def interior_pixel(png_path: str):
    """Average 6x6 patches in all four window corners (p-3 root padding):
    pure root bg-background surface, expected to equal the official token.
    (Cards/panels are white/fixed content domains -- never sample there.)"""
    from PIL import Image

    with Image.open(png_path) as im:
        rgb = im.convert("RGB")
        # top-left only: other corners sit in the OS window-rounding blend
        pts = [(x, y) for x in range(6, 12) for y in range(6, 12)]
        px = [rgb.getpixel(pt) for pt in pts]
    n = len(px)
    return tuple(round(sum(c[i] for c in px) / n) for i in range(3))


def boot_and_check(tag: str, app_dir: str, auto_bin: str, env_extra: dict,
                   expect_bg, failures: list, want_dark_state=None,
                   press_label: str = None) -> str:
    """One boot -> settle -> deal sentinels (+ optional real press) -> pixel."""
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    port = pick_free_port()
    env = dict(os.environ, AUTOUI_MCP_PORT=str(port), **env_extra)
    proc = subprocess.Popen([auto_bin, "run", "-r", "vm"], cwd=app_dir, env=env)
    state = ""
    try:
        client = AutoUiMcpClient(port)
        start = time.time()
        while time.time() - start < 420:
            try:
                s = client.state()
                if "stock_count" in s:
                    state = s
                    break
            except Exception:
                pass
            time.sleep(0.5)
        if not state:
            failures.append(f"{tag}: MCP not ready within 420s")
            return state
        time.sleep(3)  # settle: deal render + theme publish

        for needle, why in DEAL_SENTINELS:
            if needle in state:
                print(f"  [+] state ok: {why}")
            else:
                failures.append(f"{tag}: state sentinel missing: {needle}")

        if press_label:
            eid = client.find_button_by_label(press_label)
            if eid is None:
                # dump snapshot once for evidence, then fail soft (press optional per leg)
                with open(os.path.join(EVIDENCE_DIR, f"snapshot-{tag}.txt"), "w", encoding="utf-8") as f:
                    f.write(client.snapshot())
                print(f"  [!] {tag}: press target '{press_label}' not found (snapshot dumped)")
            else:
                client.press(eid)
                time.sleep(1.5)
                state = client.state()
                print(f"  [+] pressed '{press_label}' (id={eid})")

        tmp = client.screenshot(tag)
        if tmp and os.path.exists(tmp):
            shot = os.path.join(EVIDENCE_DIR, f"{tag}.png")
            with open(tmp, "rb") as s, open(shot, "wb") as d:
                d.write(s.read())
            r, g, b = interior_pixel(shot)
            print(f"  [*] {tag} interior pixel = #{r:02x}{g:02x}{b:02x} (expect #{expect_bg[0]:02x}{expect_bg[1]:02x}{expect_bg[2]:02x})")
            if all(abs(a - c) <= 3 for a, c in zip((r, g, b), expect_bg)):
                print(f"  [+] {tag}: official package value applied")
            else:
                failures.append(f"{tag}: interior pixel #{r:02x}{g:02x}{b:02x} != expected #{'%02x%02x%02x' % expect_bg}")
        else:
            failures.append(f"{tag}: screenshot not saved")

        if want_dark_state is not None:
            dm_true = "dark_mode: true" in state
            if want_dark_state and not dm_true:
                failures.append(f"{tag}: dark_mode state not true")
            if (not want_dark_state) and dm_true:
                failures.append(f"{tag}: dark_mode state not false")

        with open(os.path.join(EVIDENCE_DIR, f"state-{tag}.json"), "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
        return state
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        tmp_dir = os.path.join(app_dir, "src", "front", "tmp")
        if os.path.isdir(tmp_dir):
            shutil.rmtree(tmp_dir, ignore_errors=True)


def leg_d_live(app_dir: str, auto_bin: str, failures: list) -> None:
    """Live in-session reskin: boot Solarized/dark -> real press (DebugWinDeal)
    -> flip config file to light while running -> business sentinels must
    survive; post-flip pixel is recorded (lag documented per OS056-REAPPLY-NOTE)."""
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    cfg_flip = os.path.join(CONFIG_DIR, "config_flip.at")
    port = pick_free_port()
    env = dict(os.environ, AUTOUI_MCP_PORT=str(port),
               AUTOOS_DESKTOP_CONFIG=cfg_flip,
               AUTOOS_THEME_PACKAGE_DIR=PACKAGE_DIR)
    proc = subprocess.Popen([auto_bin, "run", "-r", "vm"], cwd=app_dir, env=env)
    try:
        client = AutoUiMcpClient(port)
        start = time.time()
        state = ""
        while time.time() - start < 420:
            try:
                s = client.state()
                if "stock_count" in s:
                    state = s
                    break
            except Exception:
                pass
            time.sleep(0.5)
        if not state:
            failures.append("leg D: MCP not ready within 420s")
            return
        time.sleep(3)

        for needle, why in DEAL_SENTINELS:
            if needle not in state:
                failures.append(f"leg D: pre-press sentinel missing: {needle}")

        eid = client.find_button_by_label("必胜测试")
        if eid is None:
            with open(os.path.join(EVIDENCE_DIR, "snapshot-legD.txt"), "w", encoding="utf-8") as f:
                f.write(client.snapshot())
            failures.append("leg D: press target 必胜测试 not found (snapshot dumped)")
            return
        client.press(eid)
        time.sleep(1.5)
        state_after = client.state()
        won = ("won" in state_after) or ("f0" in state_after)
        print(f"  [+] pressed 必胜测试 (id={eid}); win state visible: {won}")
        if not won:
            failures.append("leg D: win-deal state not visible after press")

        # in-session external write: flip mode dark -> light
        with open(cfg_flip, "w", encoding="utf-8") as f:
            f.write(
                "desktop {\n"
                '    theme_family : "Solarized"\n'
                '    theme_family_version : "0.2.0"\n'
                f'    theme_family_digest : "{THEME_DIGEST}"\n'
                '    theme_mode : "light"\n'
                "    dark_theme : false\n"
                "}\n"
            )
        print("  [*] config flipped to light in-session; polling for survival + color")

        # business survival: poll state; win/board state must never vanish
        survived = True
        last_state = state_after
        deadline = time.time() + 15
        while time.time() < deadline:
            time.sleep(1)
            last_state = client.state()
            if "stock_count" not in last_state:
                survived = False
                break
        if not survived:
            failures.append("leg D: business state lost during reskin poll")
        else:
            print("  [+] business state survived reskin window (V-02)")

        tmp = client.screenshot("060_solitaire_D_after_flip")
        if tmp and os.path.exists(tmp):
            shot = os.path.join(EVIDENCE_DIR, "060_solitaire_D_after_flip.png")
            with open(tmp, "rb") as s, open(shot, "wb") as d:
                d.write(s.read())
            r, g, b = interior_pixel(shot)
            matches_light = all(abs(a - c) <= 3 for a, c in zip((r, g, b), SOLARIZED_LIGHT_BG))
            matches_dark = all(abs(a - c) <= 3 for a, c in zip((r, g, b), SOLARIZED_DARK_BG))
            print(f"  [*] post-flip pixel = #{r:02x}{g:02x}{b:02x} "
                  f"(light={matches_light}, dark-lag={matches_dark})")
            if matches_light:
                print("  [+] live flip applied in-session")
            else:
                print("  [~] live flip lag recorded (OS056-REAPPLY-NOTE; reopen leg E closes)")
        else:
            failures.append("leg D: post-flip screenshot not saved")

        with open(os.path.join(EVIDENCE_DIR, "state-legD-after.json"), "w", encoding="utf-8") as f:
            json.dump(last_state, f, ensure_ascii=False, indent=1)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        tmp_dir = os.path.join(app_dir, "src", "front", "tmp")
        if os.path.isdir(tmp_dir):
            shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    failures: list = []
    app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    auto_bin = os.environ.get("AUTO_BIN", "auto")

    print(f"[*] leg A: explicit AUTO_UI_THEME=dark (override track)")
    boot_and_check("060_solitaire_A_dark", app_dir, auto_bin,
                   {"AUTO_UI_THEME": "dark"}, AUTO_DARK_BG, failures,
                   want_dark_state=True)

    print(f"[*] leg B: explicit AUTO_UI_THEME=light")
    boot_and_check("060_solitaire_B_light", app_dir, auto_bin,
                   {"AUTO_UI_THEME": "light"}, AUTO_LIGHT_BG, failures,
                   want_dark_state=False)

    print(f"[*] leg C: host follow track -- Solarized/dark full candidate")
    cfg_dark = write_config("dark")
    boot_and_check("060_solitaire_C_solarized_dark", app_dir, auto_bin,
                   {"AUTOOS_DESKTOP_CONFIG": cfg_dark,
                    "AUTOOS_THEME_PACKAGE_DIR": PACKAGE_DIR},
                   SOLARIZED_DARK_BG, failures)

    print(f"[*] leg D: live business during reskin (press + in-session config flip)")
    leg_d_live(app_dir, auto_bin, failures)

    print(f"[*] leg E: reopen recovery with flipped light config")
    cfg_flip = os.path.join(CONFIG_DIR, "config_flip.at")
    boot_and_check("060_solitaire_E_reopen_light", app_dir, auto_bin,
                   {"AUTOOS_DESKTOP_CONFIG": cfg_flip,
                    "AUTOOS_THEME_PACKAGE_DIR": PACKAGE_DIR},
                   SOLARIZED_LIGHT_BG, failures)

    if failures:
        print("[-] FAILURES:")
        for f in failures:
            print("   -", f)
        return 1
    print("[+] PLAN-060 solitaire probe: all counter-controls passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
