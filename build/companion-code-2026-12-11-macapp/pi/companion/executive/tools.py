"""행정 AI 가 부를 수 있는 도구. 모델이 무엇을 요청하든, 실제로 일어나는 일은 여기서 정합니다.

모델은 이 목록에 있는 도구만 부를 수 있고, 각 도구는 설정에 적힌 기기에만 닿습니다.
- 켜기, 끄기, 밝기, 루틴: 허용 목록(allow_entities)의 조명과 플러그만.
- 카메라 원격 보기: 도구가 하는 일은 판사 칩에 "사람에게 물어봐 줘"(REQ)를 부탁하는 것까지.
  사람이 판사 박스의 버튼을 눌러야 열립니다. 닫는 것은 버튼 없이 됩니다 (더 안전한 쪽이므로).
- 전원 복구: 도구가 있지만 아무것도 하지 않고 "버튼을 눌러야 한다"고만 답합니다.
  (도구를 아예 없애면 모델이 다른 길을 찾으려 들 수 있어서, 물으면 정확히 안내하도록 남겨 둡니다.)

도구의 답은 짧은 JSON 이고 정해진 낱말을 씁니다. 사람에게 할 말은 모델이 이 답을 보고 짓습니다.
"""

from __future__ import annotations

import json
import logging
from typing import Callable, Optional

from ..bus import Bus
from ..config import Config
from ..model import DeviceKind, ExecAction
from .home import Home, HomeError

log = logging.getLogger("companion.exec")


def _schema(properties: Optional[dict] = None) -> dict:
    properties = properties or {}
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


class Toolbox:
    def __init__(self, cfg: Config, home: Home, bus: Bus,
                 snapshot: Callable[[], Optional[dict]],
                 request_view: Callable[[str], dict],
                 inspect: Callable[[], list],
                 close_view: Optional[Callable[[str], bool]] = None):
        self.cfg, self.home, self.bus = cfg, home, bus
        self._snapshot, self._request_view, self._inspect = snapshot, request_view, inspect
        self._close_view = close_view
        self.refresh()
        self.routines = dict(cfg.executive.routines or {})
        self.calls: list[tuple[str, dict, dict]] = []     # (도구, 입력, 답) 기록

    def refresh(self) -> None:
        """기기 목록에서 도구의 표를 다시 만듭니다 (판사 칩 버튼으로 기기가 붙거나 빠졌을 때)."""
        devices = list(self.cfg.devices)
        allow = set(self.cfg.home_assistant.allow_entities)
        self.controllable = {d.name: d for d in devices
                             if d.ha_entity in allow and d.kind not in (DeviceKind.CAMERA, DeviceKind.ROUTER)}
        self.lights = {n: d for n, d in self.controllable.items() if d.ha_entity.startswith("light.")}
        self.cameras = {d.name: d for d in devices if d.kind == DeviceKind.CAMERA}
        self.cuttable = {d.name: d for d in devices if d.can_cut}

    # ------------------------------------------------------------------
    def specs(self) -> list[dict]:
        """Anthropic Messages API 의 tools 모양. 기기 이름은 enum 으로 못 박습니다."""
        def dev(names, what):
            return {"device": {"type": "string", "enum": sorted(names), "description": what}}

        tools = [{
            "name": "list_devices",
            "description": "List every device in the home with its label, kind, whether it is on, and its "
                           "protection state (normal, approved, cut). Call this before acting when unsure "
                           "which device the person means.",
            "input_schema": _schema(),
        }, {
            "name": "security_status",
            "description": "Report the current security state: whether the judge chip is connected, which "
                           "devices are cut or approved, whether the judge box is waiting for a button press, "
                           "and the auditor's latest verdict. Call this when the person asks if the home is safe "
                           "or what just happened.",
            "input_schema": _schema(),
        }, {
            "name": "inspect_setup",
            "description": "Run the basic installation check (weak camera passwords, judge chip settings, "
                           "risky open ports on the home's own devices) and return the findings.",
            "input_schema": _schema(),
        }]
        if self.controllable:
            tools.append({"name": "turn_on", "description": "Turn on a light or plug.",
                          "input_schema": _schema(dev(self.controllable, "Device name from list_devices."))})
            tools.append({"name": "turn_off", "description": "Turn off a light or plug.",
                          "input_schema": _schema(dev(self.controllable, "Device name from list_devices."))})
        if self.lights:
            props = dev(self.lights, "Light name from list_devices.")
            props["percent"] = {"type": "integer", "description": "Brightness from 1 to 100."}
            tools.append({"name": "set_brightness", "description": "Turn a light on at a given brightness.",
                          "input_schema": _schema(props)})
        if self.routines:
            tools.append({"name": "run_routine",
                          "description": "Run a named routine (a preset list of lights and plugs to switch).",
                          "input_schema": _schema({"name": {"type": "string", "enum": sorted(self.routines)}})})
        if self.cameras:
            tools.append({
                "name": "request_remote_view",
                "description": "Ask to open a camera's live view. You cannot open it yourself: this asks the "
                               "judge box to light its button, and the view opens only if the person presses "
                               "it. Call this only when the person in this conversation asked to see a camera.",
                "input_schema": _schema(dev(self.cameras, "Camera name from list_devices."))})
            tools.append({
                "name": "close_remote_view",
                "description": "Close a camera's live view that is open now. Closing needs no button. The "
                               "judge box keeps its approval until it runs out or the person holds the "
                               "button down, so mention that holding the button ends it right away.",
                "input_schema": _schema(dev(self.cameras, "Camera name from list_devices."))})
        if self.cuttable:
            tools.append({
                "name": "restore_power",
                "description": "Explain how to restore a device whose power was cut. You cannot restore power: "
                               "only the button on the judge box can. This tool performs no action.",
                "input_schema": _schema(dev(self.cuttable, "Device name from list_devices."))})
        for t in tools:
            t["strict"] = True
        return tools

    # ------------------------------------------------------------------
    def call(self, name: str, args) -> dict:
        """도구 하나를 실행하고 답(dict)을 돌려줍니다. 모델이 보낸 입력은 믿지 않고 다시 확인합니다."""
        args = args if isinstance(args, dict) else {}
        try:
            fn = getattr(self, "_t_" + name, None) if isinstance(name, str) and name.isidentifier() else None
            if fn is None or name not in {t["name"] for t in self.specs()}:
                out = {"ok": False, "error": "unknown_tool"}
            else:
                out = fn(args)
        except HomeError as e:
            out = {"ok": False, "error": e.code}
        except Exception:
            log.exception("tool %s failed", name)
            out = {"ok": False, "error": "tool_failed"}
        self.calls.append((str(name), dict(args), out))
        return out

    def call_json(self, name: str, args) -> str:
        return json.dumps(self.call(name, args), ensure_ascii=False)

    def _intent(self, device: str, action: ExecAction, approved: bool = False) -> None:
        self.bus.publish("exec.intent", {"device": device, "action": action.value, "approved": approved})

    def _device(self, args: dict, table: dict):
        return table.get(args.get("device")) if isinstance(args.get("device"), str) else None

    # ---- 보기 ----
    def _t_list_devices(self, args: dict) -> dict:
        snap = self._snapshot() or {}
        by_name = {d["name"]: d for d in snap.get("devices", [])}
        try:
            home = self.home.states()
            home_ok = True
        except HomeError:
            home, home_ok = {}, False
        out = []
        for d in self.cfg.devices:
            item = {"name": d.name, "label": d.display, "kind": d.kind.value,
                    "can_switch": d.name in self.controllable,
                    "protection": by_name.get(d.name, {}).get("judge_state", "unknown")}
            if d.ha_entity in home:
                item["power"] = home[d.ha_entity]["state"]
                if home[d.ha_entity].get("brightness") is not None:
                    item["brightness"] = home[d.ha_entity]["brightness"]
                # 기기가 스스로 알려 온 이름. 남이 바꿀 수 있는 글자라 "자료"일 뿐 지시가 아니다
                item["reported_name"] = str(home[d.ha_entity].get("name", ""))[:200]
            out.append(item)
        return {"ok": True, "devices": out, "home_reachable": home_ok}

    def _t_security_status(self, args: dict) -> dict:
        snap = self._snapshot()
        if not snap:
            return {"ok": False, "error": "no_status_yet"}
        devs = snap.get("devices", [])
        return {
            "ok": True,
            "protection": snap.get("protection"),
            "judge_chip": "connected" if snap.get("judge", {}).get("connected") else "offline",
            "judge_guard": {True: "on", False: "learning_mode", None: "unknown"}[snap.get("judge", {}).get("guard")],
            "cut": [d["name"] for d in devs if d.get("judge_state") == "cut"],
            "approved": [d["name"] for d in devs if d.get("judge_state") == "approved"],
            "waiting_for_button": (snap.get("pending") or {}).get("device"),
            "auditor": {k: snap.get("powers", {}).get("audit", {}).get(k) for k in ("state", "device", "auditor")},
            "warnings": snap.get("warnings", []),
            "recent_events": [f'{e["device"]}:{e["code"]}' for e in snap.get("events", [])[-6:]],
        }

    def _t_inspect_setup(self, args: dict) -> dict:
        self.bus.publish("exec.intent", {"device": "", "action": ExecAction.INSPECT.value})
        findings = self._inspect()
        return {"ok": True, "findings": findings, "count": len(findings)}

    # ---- 조명과 플러그 ----
    def _switch(self, args: dict, on: bool) -> dict:
        d = self._device(args, self.controllable)
        if d is None:
            return {"ok": False, "error": "not_allowed"}
        self._intent(d.name, ExecAction.TURN_ON if on else ExecAction.TURN_OFF)
        (self.home.turn_on if on else self.home.turn_off)(d.ha_entity)
        return {"ok": True, "device": d.name, "power": "on" if on else "off"}

    def _t_turn_on(self, args: dict) -> dict:
        return self._switch(args, True)

    def _t_turn_off(self, args: dict) -> dict:
        return self._switch(args, False)

    def _t_set_brightness(self, args: dict) -> dict:
        d = self._device(args, self.lights)
        pct = args.get("percent")
        if d is None:
            return {"ok": False, "error": "not_allowed"}
        if isinstance(pct, bool) or not isinstance(pct, int) or not 1 <= pct <= 100:
            return {"ok": False, "error": "bad_value", "hint": "percent must be 1 to 100"}
        self._intent(d.name, ExecAction.SET_LIGHT)
        self.home.turn_on(d.ha_entity, brightness_pct=pct)
        return {"ok": True, "device": d.name, "power": "on", "brightness": pct}

    def _t_run_routine(self, args: dict) -> dict:
        steps = self.routines.get(args.get("name")) if isinstance(args.get("name"), str) else None
        if steps is None:
            return {"ok": False, "error": "unknown_routine"}
        done, failed = [], []
        for step in steps:
            d = self.controllable.get(step.get("device"))
            if d is None:
                failed.append({"device": step.get("device"), "error": "not_allowed"})
                continue
            on = step.get("action") == "turn_on"
            self._intent(d.name, ExecAction.RUN_ROUTINE)
            try:
                (self.home.turn_on if on else self.home.turn_off)(d.ha_entity)
                done.append({"device": d.name, "power": "on" if on else "off"})
            except HomeError as e:
                failed.append({"device": d.name, "error": e.code})
        return {"ok": not failed, "routine": args["name"], "done": done, "failed": failed}

    # ---- 위험한 쪽: 사람의 버튼이 필요한 일 ----
    def _t_request_remote_view(self, args: dict) -> dict:
        d = self._device(args, self.cameras)
        if d is None:
            return {"ok": False, "error": "not_allowed"}
        self._intent(d.name, ExecAction.REMOTE_VIEW)
        return self._request_view(d.name)

    def _t_close_remote_view(self, args: dict) -> dict:
        d = self._device(args, self.cameras)
        if d is None:
            return {"ok": False, "error": "not_allowed"}
        was_open = bool(self._close_view(d.name)) if self._close_view else False
        return {"ok": True, "device": d.name, "status": "closed" if was_open else "was_not_open",
                "how": "The approval on the judge box ends by itself, or at once if the person holds the button."}

    def _t_restore_power(self, args: dict) -> dict:
        d = self._device(args, self.cuttable)
        if d is None:
            return {"ok": False, "error": "not_allowed"}
        self._intent(d.name, ExecAction.RESTORE_POWER)
        return {"ok": False, "error": "button_only", "device": d.name,
                "how": "Only the person can restore power, by pressing the button on the judge box."}
