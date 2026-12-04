"""ACE acceptance tests for `auto-solitaire` (`D:/autostack/auto-solitaire`).

Exercises the real `auto-ui-tool --internal-vm-exec-ace` package lane:
- cold boot deal (`Init` -> `game_state == "playing"`, `moves == 0`, `skin_mode == "vector"`)
- gameplay dispatches (`ClickStock`, `Undo`, `SetSkinSvg`, `SetSkinVector`, `NewGame`)
- multi-instance state isolation and negative `AUTO_UI_ENGINE=vm` refusal
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ENTRY = REPO_ROOT / "src" / "front" / "app.at"
DEFAULT_TOOL = pathlib.Path(
    r"D:\autostack\plan-artifacts\plan-064\auto-os\build\debug\auto-ui-tool.exe"
)


def resolve_tool_bin() -> pathlib.Path:
    env_bin = os.environ.get("AUTO_UI_ACE_BIN") or os.environ.get("AUTO_UI_TOOL_BIN")
    if env_bin:
        p = pathlib.Path(env_bin)
        if not p.is_file():
            raise FileNotFoundError(f"AUTO_UI_TOOL_BIN not found: {p}")
        return p
    if DEFAULT_TOOL.is_file():
        return DEFAULT_TOOL
    raise FileNotFoundError(
        f"auto-ui-tool.exe not found at {DEFAULT_TOOL}; set AUTO_UI_TOOL_BIN"
    )


def package_states(ev: dict, instance: int = 0) -> dict:
    sessions = ev.get("sessions") or []
    if not sessions:
        raise AssertionError("evidence missing sessions")
    st = sessions[0].get("package_states") or sessions[0].get("states") or []
    if instance >= len(st):
        raise AssertionError(f"missing states[{instance}] (len={len(st)})")
    return dict(st[instance])


def dispatch_messages(ev: dict, instance: int = 0) -> list[str]:
    logs = ev.get("dispatch_log") or []
    return [
        entry.get("msg", "")
        for entry in logs
        if entry.get("instance") == instance
    ]


def run_ace_solitaire(
    *,
    script: str = "",
    hold_ms: int = 15000,
    min_frames: int = 4,
    tick_ms: int = 100,
    instances: int = 1,
    engine: str = "ace",
    expect_ok: bool = True,
) -> tuple[subprocess.CompletedProcess[str], dict | None]:
    tool = resolve_tool_bin()
    tmp_dir = pathlib.Path(tempfile.mkdtemp(prefix="auto-solitaire-ace-"))
    ev_path = tmp_dir / "evidence.json"
    try:
        env = os.environ.copy()
        env["AUTO_UI_ENGINE"] = engine
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = str(min_frames)
        env["AUTO_UI_TICK_INTERVAL_MS"] = str(tick_ms)
        env["AUTO_UI_INSTANCES"] = str(instances)
        if script:
            env["AUTO_UI_SCRIPT"] = script
        else:
            env.pop("AUTO_UI_SCRIPT", None)

        res = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(APP_ENTRY)],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if expect_ok and res.returncode != 0:
            raise AssertionError(
                f"auto-ui-tool failed (rc={res.returncode})\n"
                f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
            )
        ev = (
            json.loads(ev_path.read_text(encoding="utf-8"))
            if ev_path.is_file()
            else None
        )
        return res, ev
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


class AutoSolitaireAceAcceptanceTests(unittest.TestCase):
    def test_01_cold_boot_and_skin_switch(self) -> None:
        _, ev = run_ace_solitaire(
            script="1:send:0:SetSkinSvg",
            hold_ms=15000,
            min_frames=4,
            tick_ms=100,
        )
        self.assertIsNotNone(ev)
        msgs = dispatch_messages(ev, 0)
        self.assertIn("SetSkinSvg", msgs)
        s0 = package_states(ev, 0)
        self.assertEqual(s0.get("st_game_state"), "playing")
        self.assertEqual(s0.get("st_moves"), 0)
        self.assertEqual(s0.get("st_skin_mode"), "svg")
        self.assertEqual(s0.get("st_stock_count"), 24)

    def test_02_click_stock_undo_and_new_game(self) -> None:
        _, ev = run_ace_solitaire(
            script="1:send:0:ClickStock,2:send:0:ClickStock,3:send:0:Undo,4:send:0:NewGame",
            hold_ms=15000,
            min_frames=6,
            tick_ms=100,
        )
        self.assertIsNotNone(ev)
        msgs = dispatch_messages(ev, 0)
        self.assertIn("ClickStock", msgs)
        self.assertIn("Undo", msgs)
        self.assertIn("NewGame", msgs)
        s0 = package_states(ev, 0)
        self.assertEqual(s0.get("st_game_state"), "playing")
        self.assertEqual(s0.get("st_moves"), 0)
        self.assertEqual(s0.get("st_stock_count"), 24)
        self.assertEqual(s0.get("st_can_undo"), False)

    def test_03_multi_instance_isolation(self) -> None:
        _, ev = run_ace_solitaire(
            script="1:send:1:ClickStock,2:send:1:SetSkinSvg",
            hold_ms=15000,
            min_frames=5,
            tick_ms=100,
            instances=2,
        )
        self.assertIsNotNone(ev)
        s0 = package_states(ev, 0)
        s1 = package_states(ev, 1)
        self.assertEqual(s0.get("st_moves"), 0)
        self.assertEqual(s0.get("st_skin_mode"), "vector")
        self.assertEqual(s0.get("st_stock_count"), 24)
        self.assertGreaterEqual(s1.get("st_moves", 0), 1)
        self.assertEqual(s1.get("st_skin_mode"), "svg")
        self.assertEqual(s1.get("st_stock_count"), 23)
        self.assertEqual(s1.get("st_has_waste"), True)

    def test_04_vm_engine_refusal(self) -> None:
        res, _ = run_ace_solitaire(
            hold_ms=2000,
            min_frames=2,
            engine="vm",
            expect_ok=False,
        )
        self.assertNotEqual(res.returncode, 0)


if __name__ == "__main__":
    unittest.main()
