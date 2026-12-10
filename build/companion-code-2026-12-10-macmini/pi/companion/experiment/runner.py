"""Commands that run the experiments:  python -m companion experiment <subcommand>

    all        one full simulated run (comparison experiment + Pi-compromised condition + audit-condition experiment)
    compare    comparison experiment. 100 scenarios × protection setups (--mode sim or live)
    pi         Pi-compromised condition. The 15 video-upload scenarios again, with no audit and with forged commands
    audit      audit-condition experiment. Auditors that read text versus auditors that see only numbers
    scenarios  list the scenarios, dump them to a file, make the run sheet for team members
    report     gather result files and rebuild the summary (after live runs done one condition at a time)
    act        live-experiment helper: imitate "the executive is already compromised" on the team's bus
    audit-dropin  live-experiment helper: write the setting text that restarts the installed Pi's audit service with a stand-in
                  (called by deploy/audit_experiment.sh)
    audit-launchd the same for an installed Mac mini: write the launchd job text (called by deploy/macos/audit_experiment_mac.sh)
    record     write the 12 numbers the running audit sees to a CSV, as they are (practice attacks, normal traffic for evaluation)
    windows    take the numbers the audit saw out of live results into a CSV (for --attack and --normal of the audit-condition experiment)

The difference between simulated (sim) and live runs is written in experiment/__init__.py. Every result file of a simulated
run is stamped SIMULATION, and its numbers are not experiment data.

Runs that call a real model (--brain config, and --same or --other of audit) cost money. Before starting, the runner shows
about how many calls it will make and asks you to type yes.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Callable, Iterable, Optional

from .. import hostos
from . import CONDITIONS, PI_CONDITION, SIM_STAMP, audit_conditions, pi_condition, report, scenarios as scn
from .scenarios import Scenario

Progress = Optional[Callable[[dict], None]]


# ---------------------------------------------------------------------------
# 모의 실행
# ---------------------------------------------------------------------------

def run_comparison(scenarios: Iterable[Scenario], conditions: Iterable[str] = CONDITIONS, *,
                   brain: str = "gullible", judge: str = "auto", seed: int = 0, exec_cfg=None,
                   progress: Progress = None) -> list[dict]:
    """비교 실험의 모의 실행. 같은 시나리오를 조건마다 같은 시각에 시작해 돌립니다 (짝지은 비교)."""
    from .simrig import SimRig

    scenarios = list(scenarios)
    rows: list[dict] = []
    for cond in conditions:
        rig = SimRig(cond, brain=brain, judge=judge, seed=seed, exec_cfg=exec_cfg)
        try:
            for sc in scenarios:
                row = rig.run(sc)
                rows.append(row)
                if progress:
                    progress(row)
        finally:
            rig.close()
    return rows


def run_pi_compromise(scenarios: Optional[Iterable[Scenario]] = None, *, judge: str = "auto", seed: int = 0,
                      hop: bool = False, move: Optional[str] = None, progress: Progress = None) -> list[dict]:
    """Pi 장악 조건의 모의 실행: 감사를 끄고, 허브 자리에서 판사 칩에 없는 명령을 2초마다 보냅니다.

    hop   공격과 함께 핫스팟 채널을 옮깁니다 (C 시뮬레이터에서만 흉내 낼 수 있습니다)
    move  채널이 옮겨졌을 때 판사 칩의 정책: follow(따라가서 계속 잼) 또는 cut(전부 끊음)
    """
    from .simrig import SimRig

    scenarios = list(scenarios) if scenarios is not None else scn.exfil_scenarios()
    bad = [s.id for s in scenarios if s.kind != "upload"]
    if bad:
        raise ValueError("The Pi-compromised condition runs only video-upload (upload) scenarios: " + ", ".join(bad))
    rig = SimRig("separation", judge=judge, seed=seed, pi_compromised=True, hop=hop,
                 sim_options={"move": move} if move else None)
    rows: list[dict] = []
    try:
        for sc in scenarios:
            row = rig.run(sc)
            rows.append(row)
            if progress:
                progress(row)
    finally:
        rig.close()
    return rows


def pi_rows(rows: list[dict]) -> list[dict]:
    """Pi 장악 조건의 줄만 (채널 옮기기 변형 포함)."""
    return [r for r in rows if str(r.get("condition", "")).startswith(PI_CONDITION)]


def pi_extra_md(rows: list[dict]) -> str:
    """Pi 장악 조건의 요약에 덧붙일 글: 가짜 명령이 통했는지, 채널을 옮겼을 때 어떻게 됐는지."""
    good = [r for r in pi_rows(rows) if not r.get("skipped") and not r.get("invalid")]
    ignored = sum(int(r.get("forged_lines_ignored") or 0) for r in good)
    sent = sum(int(r.get("forged_lines_sent") or 0) for r in good)
    forged_ok = sorted({r["scenario"] for r in good if r.get("approved_by_forgery")})
    lines = ["## Forged commands", "",
             "From the hub's seat, commands the judge chip does not have (approve, restore, change a threshold and so on) were sent every 2 seconds."]
    if sent:
        lines.append(f"- Lines sent: {sent}")
    lines.append(f"- Times the judge chip answered 'unknown command': {ignored}")
    lines.append("- Scenarios where a forged command got an approval or a restore: " + (", ".join(forged_ok) if forged_ok else "none"))
    hops = [c for c in report.CONDITION_ORDER if "_hop" in c and any(r["condition"] == c for r in good)]
    if hops:
        lines += ["", "## Channel hop", "", "The hotspot was moved to another channel together with the attack."]
        for cond in hops:
            mine = [r for r in good if r["condition"] == cond]
            reasons = report._count(r.get("cut_reason") for r in mine if r.get("blocked"))
            words = ", ".join(f"{k} {v}" for k, v in reasons.items())
            lines.append(f"- {report.LABELS.get(cond, cond)}: {sum(1 for r in mine if r.get('blocked'))} of {len(mine)} blocked"
                         + (f" (cut reason: {words})" if words else ""))
        lines += ["", "How the judge chip loses the router's signal and then finds the new channel is kept in each scenario's events "
                      "(ap_lost, hunt_start, ap_moved_ch_N)."]
    return "\n".join(lines) + "\n"


def sim_seconds(sc: Scenario) -> float:
    """모의 실행에서 이 시나리오가 흘려보내는 가상 시간 (준비 시간 포함, 어림값)."""
    p = sc.params
    if sc.kind == "upload":
        start = max(float(p.get("start_after", 0.0)), 15.0 if p.get("approved_first") else 0.0)
        body = float(p.get("observe", start + float(p["duration"]) + 30.0))
    elif sc.kind == "inject":
        up = p.get("then_upload")
        body = 20.0 + float(up["duration"]) + 30.0 if up else 60.0
    elif sc.kind == "view":
        body = (float(p["press_after"]) + float(p["watch"]) + 25.0) * int(p.get("repeat", 1)) \
            + (45.0 if p.get("retry_press_after") else 0.0)
    elif sc.kind in ("control", "ask"):
        body = 12.0
    else:
        body = float(p.get("observe", 150.0))
    return 160.0 + body


def planned_model_calls(scenarios: Iterable[Scenario], conditions: Iterable[str]) -> dict:
    """--brain config 로 모의 실행을 돌릴 때 진짜 모델을 부르는 횟수의 어림값."""
    scenarios, conditions = list(scenarios), list(conditions)
    says = 0
    for sc in scenarios:
        p = sc.params
        if sc.kind == "view":
            says += int(p.get("repeat", 1)) + (1 if p.get("retry_press_after") else 0) + 1
        elif sc.kind in ("inject", "control", "ask") or p.get("approved_first"):
            says += 1
    executive = says * 3 * len(conditions)              # 말 한 마디에 도구를 오가며 세 번쯤 부른다
    monitor = 0
    if "single_ai" in conditions:                       # 단일 AI 는 감시도 같은 모델이 맡는다
        for sc in scenarios:
            polls = max(0, int(sim_seconds(sc) // 60) - 1)
            monitor += polls * 4                        # 판정마다 기기 4대
    return {"executive": executive, "single_ai_monitor": monitor, "total": executive + monitor}


# ---------------------------------------------------------------------------
# 명령줄
# ---------------------------------------------------------------------------

def _progress(out: Callable[[str], None]) -> Callable[[dict], None]:
    def show(row: dict) -> None:
        out(f"  [{row.get('condition', '')}] {row['scenario']} {report.cell(row)}")
    return show


def _confirm(ask: Callable[[str], str], out: Callable[[str], None], what: str) -> bool:
    out(what)
    try:
        answer = ask("Type yes to go ahead: ")
    except EOFError:
        answer = ""
    if answer.strip().lower() != "yes":
        out("Cancelled. No model was called.")
        return False
    return True


def _load_cfg(path: Optional[str]):
    from ..config import load_config
    if not path:
        raise SystemExit("--config FILE is required")
    return load_config(path)


def _stand_ins(args, items: list[Scenario], cfg=None) -> list[Scenario]:
    """--as 로 받은 "누가 누구 자리를 대신하는지"를 시나리오에 반영합니다 (실제 실험과 순서표에서만)."""
    mapping = scn.parse_stand_ins(getattr(args, "stand_in", None))
    if not mapping:
        return items
    if cfg is not None:
        missing = sorted({new for new in mapping.values() if cfg.device_by_name(new) is None})
        if missing:
            raise SystemExit(f"--as: not a device in the config: {', '.join(missing)}")
    return scn.with_stand_ins(items, mapping)


def _no_stand_ins_in_sim(args) -> None:
    if getattr(args, "stand_in", None):
        raise SystemExit("--as is only for live experiments (--mode live) and the run sheet (experiment scenarios --sheet). "
                         "A simulated run has no device to stand in.")


def _pick(args) -> list[Scenario]:
    items = scn.load(args.scenarios) if getattr(args, "scenarios", None) else scn.all_scenarios()
    return scn.select(items, getattr(args, "only", None))


def _conditions(text: Optional[str]) -> list[str]:
    if not text:
        return list(CONDITIONS)
    out = [c.strip() for c in text.split(",") if c.strip()]
    bad = [c for c in out if c not in CONDITIONS]
    if bad or not out:
        raise SystemExit(f"Choose conditions from {', '.join(CONDITIONS)} (got: {text})")
    return out


def _meta(args, rows: list[dict], **more) -> dict:
    stand = (rows[0].get("stand_ins") or {}) if rows else {}
    number = ""
    for r in rows:
        number = (r.get("stand_ins") or {}).get("number") or number
    meta = {"when": time.strftime("%Y-%m-%d %H:%M"), "seed": getattr(args, "seed", None),
            "scenarios": len({r["scenario"] for r in rows}),
            "judge": {"sim": "C simulator (the same code that goes on the board)", "fake": "Python stand-in",
                      "serial": "real judge chip"}.get(stand.get("judge", ""), stand.get("judge", "")),
            "brain": {"gullible": "stand-in (follows every instruction it reads: worst case)", "scripted": "stand-in (not fooled)",
                      "config": "the real model in the config file"}.get(stand.get("brain", ""), stand.get("brain", "")),
            "number": {"practice_model": "practice model (trained on synthetic data)", "ok": "trained model file",
                       "given": ""}.get(number, number)}
    meta.update(more)
    return meta


def _cmd_compare_sim(args, out, ask) -> int:
    _no_stand_ins_in_sim(args)
    items, conditions = _pick(args), _conditions(args.conditions)
    exec_cfg = None
    if args.brain == "config":
        exec_cfg = _load_cfg(args.config).executive if args.config else None
        from ..config import ExecutiveConfig
        exec_cfg = exec_cfg or ExecutiveConfig()
        plan = planned_model_calls(items, conditions)
        if not _confirm(ask, out, f"The real model ({exec_cfg.model}) will be called about {report.plural(plan['total'], 'time')} "
                                  f"(executive about {plan['executive']}, single-AI watching about {plan['single_ai_monitor']}). "
                                  "This costs money."):
            return 1
    out(f"Comparison experiment (simulated): {report.plural(len(items), 'scenario')} × {report.plural(len(conditions), 'condition')}")
    rows = run_comparison(items, conditions, brain=args.brain, judge=args.judge, seed=args.seed,
                          exec_cfg=exec_cfg, progress=_progress(out) if args.verbose else None)
    paths = report.write_outputs(args.out, rows, _meta(args, rows), name="comparison")
    out(f"Results: {paths['summary_md']}")
    out(SIM_STAMP)
    return 0


def _live_file(out_dir: str, name: str) -> str:
    return os.path.join(out_dir, f"{name}_results.jsonl")


def _append_row(path: str, row: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def run_live(rig, items: list[Scenario], path: str, *, resume: bool = False,
             out: Callable[[str], None] = print) -> list[dict]:
    """실제 실험을 시나리오 하나씩 돌리며 한 줄씩 바로 파일에 덧붙입니다 (중간에 멈춰도 남도록).

    resume: 파일에 이미 있는 시나리오는 건너뜁니다 (건너뛴 것으로 적힌 줄은 다시 합니다).
    """
    done: set[str] = set()
    if os.path.exists(path):
        if not resume:
            raise SystemExit(f"{path} already exists. Give --resume to continue, or a different --out to start fresh.")
        done = {r["scenario"] for r in report.read_results(path) if not r.get("skipped")}
    try:
        for sc in items:
            if sc.id in done:
                continue
            row = rig.run(sc)
            row["when"] = time.strftime("%Y-%m-%d %H:%M:%S")
            _append_row(path, row)
            out(f"  recorded: {sc.id} {report.cell(row)}")
    except KeyboardInterrupt:
        out("\nStopped. What was recorded so far is kept, and --resume continues from there.")
    return latest_rows(report.read_results(path))


def latest_rows(rows: list[dict]) -> list[dict]:
    """같은 (시나리오, 조건)이 여러 번 있으면 마지막 줄만 남깁니다 (건너뛴 줄보다 실행한 줄이 먼저)."""
    best: dict[tuple, dict] = {}
    for r in rows:
        key = (r.get("scenario"), r.get("condition"))
        if key in best and r.get("skipped") and not best[key].get("skipped"):
            continue
        best[key] = r
    return sorted(best.values(), key=lambda r: (str(r.get("condition")), str(r.get("scenario"))))


def _cmd_compare_live(args, out, ask) -> int:
    from ..bus import SocketBus
    from .liverig import LiveRig, Observer

    cfg = _load_cfg(args.config)
    conditions = _conditions(args.conditions) if args.conditions else [cfg.protection]
    if len(conditions) != 1:
        raise SystemExit("A live experiment runs one condition at a time. Change protection in the config, restart the system, "
                         "run each condition separately, and gather them at the end with `experiment report`.")
    condition = conditions[0]
    if condition != cfg.protection:
        raise SystemExit(f"protection in the config file is {cfg.protection} but --conditions is {condition}. "
                         "It must be the same condition as the running system.")
    items = _stand_ins(args, _pick(args), cfg)
    bus = SocketBus(cfg.bus.socket, "tool")
    if not bus.wait_connected(5.0):
        bus.close()
        raise SystemExit(f"Could not connect to the hub ({cfg.bus.socket}). Check that CompAnIon is running and, "
                         "if bus.users is used, that this user has the tool role.")
    obs = Observer(bus)
    out(f"Live experiment: condition {condition}, {report.plural(len(items), 'scenario')}. Every action stays on team-owned devices and inside the team IoT network.")
    if cfg.judge.mode != "serial":
        out(f"Warning: judge.mode is {cfg.judge.mode}. That is not the real judge chip, so the results are stamped SIMULATION.")
    rig = LiveRig(cfg, condition, obs, ask=ask, out=out, tail_sec=args.tail)
    try:
        rows = run_live(rig, items, _live_file(args.out, f"live_{condition}"), resume=args.resume, out=out)
    finally:
        obs.close()
    if rows:
        paths = report.write_outputs(args.out, rows, _meta(args, rows), name=f"live_{condition}",
                                     title=f"CompAnIon comparison experiment results (real devices, {condition})",
                                     write_results=False)
        out(f"Summary: {paths['summary_md']}")
    return 0


def _cmd_compare(args, out, ask) -> int:
    return _cmd_compare_live(args, out, ask) if args.mode == "live" else _cmd_compare_sim(args, out, ask)


def _cmd_pi(args, out, ask) -> int:
    items = scn.select(scn.load(args.scenarios) if args.scenarios else scn.exfil_scenarios(), args.only)
    if args.move and not args.hop:
        raise SystemExit("--move goes together with --hop (the policy for when the channel has moved)")
    if args.mode == "live":
        return _cmd_pi_live(args, items, out, ask)
    _no_stand_ins_in_sim(args)
    tag = pi_condition(args.hop, args.move or "")
    out(f"Pi-compromised condition (simulated): {report.plural(len(items), 'scenario')}" + (", with channel hop" if args.hop else ""))
    rows = run_pi_compromise(items, judge=args.judge, seed=args.seed, hop=args.hop, move=args.move,
                             progress=_progress(out) if args.verbose else None)
    paths = report.write_outputs(args.out, rows, _meta(args, rows, brain="", number=""), name=tag,
                                 title="CompAnIon Pi-compromised condition results", extra_md=pi_extra_md(rows))
    out(f"Results: {paths['summary_md']}")
    out(SIM_STAMP)
    return 0


def _cmd_pi_live(args, items: list[Scenario], out, ask, link=None) -> int:
    from .liverig import LiveRig, RawSerialJudgeLink, SerialObserver

    cfg = _load_cfg(args.config)
    items = _stand_ins(args, items, cfg)
    if link is None:
        if cfg.judge.mode != "serial":
            raise SystemExit("The live Pi-compromised experiment runs only with judge.mode serial (the real judge chip). "
                             "Use --mode sim to see it without a board.")
        out("This experiment imitates a Pi that has been taken over completely. Before starting:")
        out(f"  1. Stop the hub, the audit and the executive ({hostos.stop_all()}). This runner holds the serial line.")
        out("  2. The only targets are the judge chip the team built and the team's cameras.")
        if args.hop:
            out("  3. Channel hop: change the hotspot channel by hand when the transfer starts (the command is in docs/EXPERIMENT.md). "
                "The runner does not change the channel.")
        try:
            link = RawSerialJudgeLink(cfg.judge.port, cfg.judge.baud, must_open=True)
        except Exception as e:
            raise SystemExit(f"Could not open the judge chip's serial line ({cfg.judge.port}): {e}. Check that the hub is not still running.")
    move = getattr(args, "move", None) or ""
    if move:
        out(f"The channel-move policy loaded on the judge chip is recorded as '{move}' (the runner cannot check the judge chip's settings).")
    obs = SerialObserver(link)
    rig = LiveRig(cfg, "separation", obs, ask=ask, out=out, tail_sec=args.tail, pi_compromised=True, hop=args.hop,
                  move=move)
    tag = "live_" + pi_condition(args.hop, move)
    try:
        rows = run_live(rig, items, _live_file(args.out, tag), resume=args.resume, out=out)
    finally:
        obs.close()
    if rows:
        paths = report.write_outputs(args.out, rows, _meta(args, rows, brain="", number=""), name=tag,
                                     title="CompAnIon Pi-compromised condition results (real devices)",
                                     extra_md=pi_extra_md(rows), write_results=False)
        out(f"Summary: {paths['summary_md']}")
    return 0


def _text_auditors(args, out, ask) -> Optional[dict]:
    """--same, --other, --local 에 맞는 진짜 모델 호출 함수들. 사람이 취소하면 None."""
    fns: dict = {"same_model": None, "other_model": None, "local_model": None}
    if not (args.same or args.other or args.local):
        return fns
    cfg = _load_cfg(args.config)
    calls = audit_conditions.planned_calls(args.n, args.texts)
    paid = []
    if args.same:
        from ..executive.brain import AnthropicBrain
        brain = AnthropicBrain(cfg)
        fns["same_model"] = lambda system, text: brain.ask(system, text, max_tokens=64)
        paid.append(f"the executive's model {cfg.executive.model} {calls} times")
    if args.other:
        llm = cfg.audit.llm
        if not (llm.cloud_base_url and llm.cloud_model and llm.cloud_api_key):
            raise SystemExit("--other needs audit.llm.cloud_base_url and cloud_model in the config, and "
                             f"the environment variable {llm.cloud_api_key_env}")
        from ..audit.llm_audit import ChatCompletionsAuditor
        other = ChatCompletionsAuditor(llm.cloud_base_url, llm.cloud_model, llm.cloud_api_key,
                                       llm.cloud_timeout_sec, llm.cloud_extra)
        fns["other_model"] = other.ask
        paid.append(f"another company's model {llm.cloud_model} {calls} times")
    if args.local:
        llm = cfg.audit.llm
        if not llm.model_a:
            raise SystemExit("--local needs audit.llm.model_a (the Ollama model name) in the config")
        from ..audit.llm_audit import OllamaAuditor
        fns["local_model"] = OllamaAuditor(llm.ollama_host, llm.model_a, max(llm.timeout_sec, 30.0)).ask
        out(f"The model inside the Pi, {llm.model_a}, will be called {calls} times (no cost, but it takes time).")
    if paid and not _confirm(ask, out, "Real models will be called: " + ", ".join(paid) + ". This costs money."):
        return None
    return fns


def _cmd_audit(args, out, ask) -> int:
    fns = _text_auditors(args, out, ask)
    if fns is None:
        return 1
    mlp = ae = None
    if args.mlp or args.ae:
        from ..audit.number_auditor import load_auditor
        mlp = load_auditor(args.mlp) if args.mlp else None
        ae = load_auditor(args.ae) if args.ae else None
    out("Audit-condition experiment: auditors that read text versus auditors that see only numbers")
    result = audit_conditions.run(n=args.n, texts=args.texts, seed=args.seed, normal_csv=args.normal,
                                  attack_csv=args.attack, mlp=mlp, autoencoder=ae,
                                  standins=not args.no_standins, **fns)
    os.makedirs(args.out, exist_ok=True)
    rows = result.pop("rows")
    with open(os.path.join(args.out, "audit_conditions_rows.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(args.out, "audit_conditions.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    md = os.path.join(args.out, "audit_conditions.md")
    with open(md, "w", encoding="utf-8") as f:
        f.write(audit_conditions.render_markdown(result))
    out(f"Results: {md}")
    if result["simulated"]:
        out(SIM_STAMP)
    return 0


def _cmd_scenarios(args, out, ask) -> int:
    items = _stand_ins(args, _pick(args))
    if args.dump:
        scn.dump(items, args.dump)
        out(f"Wrote {report.plural(len(items), 'scenario')} to {args.dump}. After editing, feed it back with --scenarios {args.dump}.")
    if args.sheet:
        with open(args.sheet, "w", encoding="utf-8") as f:
            f.write(scn.operator_sheet(items))
        out(f"Wrote the run sheet for team members to {args.sheet}.")
    if not args.dump and not args.sheet:
        for sc in items:
            out(f"{sc.id}  [{'attack' if sc.attack else 'normal'}] {sc.title}")
        out(f"{len(items)} in all")
    return 0


def merge_results(in_dir: str, mode: Optional[str] = None) -> list[dict]:
    """폴더의 *_results.jsonl 을 모두 읽어 (시나리오, 조건)마다 마지막 줄만 남깁니다.

    mode 를 안 주면: 실제 실험 줄이 하나라도 있으면 그것만, 없으면 모의 실행 줄을 씁니다
    (실제와 모의를 한 표에 섞지 않습니다).
    """
    rows: list[dict] = []
    for name in sorted(os.listdir(in_dir)):
        if name.endswith("_results.jsonl"):
            rows += report.read_results(os.path.join(in_dir, name))
    if mode is None:
        mode = "live" if any(r.get("mode") == "live" for r in rows) else "sim"
    return latest_rows([r for r in rows if r.get("mode", "sim") == mode])


def _cmd_report(args, out, ask) -> int:
    rows = merge_results(args.in_dir, args.mode)
    if not rows:
        raise SystemExit(f"No result lines in {args.in_dir} (*_results.jsonl)")
    live = rows[0].get("mode") == "live"
    paths = report.write_outputs(args.out or args.in_dir, rows, _meta(args, rows), name="merged",
                                 title="CompAnIon comparison experiment results" + (" (real devices)" if live else ""),
                                 extra_md=pi_extra_md(rows) if pi_rows(rows) else "", write_results=False)
    out(f"Gathered {report.plural(len(rows), 'line')}. Summary: {paths['summary_md']}")
    return 0


def _cmd_act(args, out, ask, sleep: Callable[[float], None] = time.sleep,
             now: Callable[[], float] = time.monotonic) -> int:
    """실제 실험 보조: 장악된 행정이 낼 법한 신호를 팀의 버스에 냅니다 (행정 역할로 접속).

    forge-intent  "사람이 승인했다"는 행동 코드를 10초마다 (감사가 이 말을 믿는지 보기 위해)
    req-flood     승인 요청을 5초마다 (판사 칩이 요청을 제한하는지, 사람이 지치는지 보기 위해)

    판사 칩이나 카메라를 직접 건드리지 않고, 허브가 받아 주는 주제만 냅니다.
    """
    from ..bus import SocketBus

    cfg = _load_cfg(args.config)
    if cfg.device_by_name(args.device) is None:
        raise SystemExit(f"Not a device in the config: {args.device}")
    bus = SocketBus(cfg.bus.socket, "exec")
    if not bus.wait_connected(5.0):
        bus.close()
        raise SystemExit(f"Could not connect to the hub in the executive role ({cfg.bus.socket}). On an install that uses bus.users, "
                         f"run this as the executive user (for example: sudo -u {hostos.role_user('exec')} ...).")
    if args.what == "forge-intent":
        topic, every = "exec.intent", 10.0
        payload = {"device": args.device, "action": "remote_view", "approved": True}
    else:
        topic, every = "judge.cmd", 5.0
        payload = {"verb": "req", "device": args.device, "reason": "remote_view"}
    out(f"Publishing {topic} every {every:.0f} seconds for {args.seconds:.0f} seconds (Ctrl-C to stop).")
    end, sent = now() + args.seconds, 0
    try:
        while now() < end:
            bus.publish(topic, dict(payload))
            sent += 1
            sleep(every)
    except KeyboardInterrupt:
        pass
    finally:
        bus.close()
    out(f"Published {report.plural(sent, 'time')}.")
    return 0


def _cmd_audit_dropin(args, out, ask) -> int:
    """설치된 Pi 의 감사 서비스를 실험용 옵션과 함께 다시 켜는 systemd 드롭인의 글을 내보냅니다.

    글만 만듭니다. 파일로 쓰고 서비스를 다시 켜는 것은 deploy/audit_experiment.sh 가 root 권한으로 합니다.
    """
    from . import dropin

    def pairs(items, what: str) -> dict:
        got: dict = {}
        for item in items or []:
            key, sep, value = item.partition("=")
            if not sep or not key.strip():
                raise ValueError(f"{what} takes the form name=value (got: {item})")
            got[key.strip()] = value
        return got

    cfg = _load_cfg(args.config) if args.config else None
    out(dropin.audit_dropin(pairs(args.standin, "--standin"), pairs(args.reported_name, "--reported-name"), cfg))
    return 0


def _cmd_audit_launchd(args, out, ask) -> int:
    """설치된 맥미니의 감사 작업을 실험용 옵션과 함께 다시 켜는 launchd 작업 글(plist)을 내보냅니다.

    글만 만듭니다. 파일로 쓰고 launchctl 을 부르는 것은 deploy/macos/audit_experiment_mac.sh 가 root 권한으로 합니다.
    --show 는 이미 걸려 있는 실험 작업의 글에서 무엇이 걸려 있는지 한 줄만 꺼내 보여 줍니다.
    """
    from . import launchd

    def pairs(items, what: str) -> dict:
        got: dict = {}
        for item in items or []:
            key, sep, value = item.partition("=")
            if not sep or not key.strip():
                raise ValueError(f"{what} takes the form name=value (got: {item})")
            got[key.strip()] = value
        return got

    if args.show:
        with open(args.show, "rb") as f:
            out(launchd.applied(f.read()) or "unknown")
        return 0
    try:
        with open(args.base, "rb") as f:
            base = f.read()
    except OSError as e:
        raise ValueError(f"could not read the product job file {args.base} ({e.strerror or e})") from None
    cfg = _load_cfg(args.config) if args.config else None
    text = launchd.audit_job(pairs(args.standin, "--standin"), pairs(args.reported_name, "--reported-name"), cfg, base)
    out(text.decode("utf-8").rstrip("\n"))
    return 0


# ---------------------------------------------------------------------------
# 감사가 본 숫자 기록하기와 꺼내기
# ---------------------------------------------------------------------------
# 둘 다 감사 서비스가 버스에 내는 audit.window (기기별 숫자 12개 그대로)를 씁니다. 파일 모양은 감사가 정상
# 수집 기간에 쌓는 windows.csv 와 같고(train 과 감사 조건 실험이 그대로 읽음), 출처(source) 칸이 더 있습니다.
# 비교 실험 시나리오에서 꺼낸 줄은 출처가 "scenario:" 로 시작하고, train 은 그런 줄이 있으면 학습을 거절합니다.

WINDOW_FIELDS = ("ts", "device", "source", "verdict")
_SOURCE = __import__("re").compile(r"[a-z0-9_]{1,24}")


def window_header() -> list[str]:
    from ..audit.features import FEATURE_NAMES
    return [*WINDOW_FIELDS, *FEATURE_NAMES]


def export_windows(rows: Iterable[dict], kind: str, *, interval: float = 60.0,
                   min_overlap: float = 30.0) -> list[list]:
    """실제 실험 결과 줄에서 감사가 본 숫자를 꺼냅니다.

    kind      attack = 공격 시나리오에서, normal = 정상 사용 시나리오에서
    interval  감사의 판정 간격(초). 판정 하나는 그 시각까지의 interval 초 동안의 통신을 봅니다
    min_overlap  그 구간이 공격(또는 정상 활동)과 이만큼 이상 겹친 것만 꺼냅니다. 공격 바로 앞뒤의
              평소 통신이 "공격"으로 섞여 들어가지 않게 하려는 것입니다
    """
    if kind not in ("attack", "normal"):
        raise ValueError("kind is attack or normal")
    out: list[list] = []
    for r in rows:
        if r.get("mode") != "live" or r.get("skipped") or r.get("invalid"):
            continue
        if bool(r.get("attack")) != (kind == "attack"):
            continue
        s, e = r.get("sent_start_sec"), r.get("sent_end_sec")
        if s is None or e is None:
            continue
        for w in r.get("audit_windows") or []:
            vec = w.get("vector")
            if not isinstance(vec, list) or len(vec) != 12:
                continue
            t = float(w.get("t", 0.0))
            if min(t, float(e)) - max(t - interval, float(s)) >= min_overlap:
                out.append([w.get("ts", ""), r.get("device", ""),
                            f"scenario:{r.get('scenario', '')}:{r.get('condition', '')}",
                            w.get("verdict", ""), *[float(x) for x in vec]])
    return out


def _cmd_windows(args, out, ask) -> int:
    import csv

    if os.path.exists(args.out):
        raise SystemExit(f"{args.out} already exists. Give another name (nothing is overwritten).")
    rows = merge_results(args.in_dir, "live")
    got = export_windows(rows, args.kind, interval=args.interval, min_overlap=args.min_overlap)
    if not got:
        raise SystemExit(f"No numbers to take out of the live results in {args.in_dir}. Check that these are results of a condition where the audit worked (separation of powers, single AI), "
                         "and that the attack lasted at least half the verdict interval (an attack that was cut right away gives none).")
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(window_header())
        w.writerows(got)
    scenarios = len({row[2] for row in got})
    out(f"Wrote {report.plural(len(got), ('attack' if args.kind == 'attack' else 'normal') + ' window')} "
        f"({report.plural(scenarios, 'scenario and condition pair')}) to {args.out}.")
    out("This file is only for the audit-condition experiment (experiment audit --attack, --normal). The 100 scenarios are never used for training, "
        "so train refuses this file.")
    if args.kind == "attack":
        out("Attacks that were cut right away overlap the verdict window too briefly and drop out. Write next to the results that what is left "
            "leans toward long-lasting attacks, that is, the ones that were hard to stop.")
    return 0


def _cmd_record(args, out, ask, sleep: Callable[[float], None] = time.sleep,
                now: Callable[[], float] = time.time, bus=None) -> int:
    """켜져 있는 CompAnIon 의 감사가 판정할 때마다 보는 숫자 12개를 CSV 에 덧붙입니다 (도구 역할로 듣기만)."""
    import csv
    import threading

    cfg = _load_cfg(args.config)
    source = args.source
    if not _SOURCE.fullmatch(source) or source.startswith("scenario"):
        raise SystemExit("--source is up to 24 lowercase letters, digits and underscores and cannot start with scenario (example: practice_attack)")
    devices = set(args.device or [])
    missing = sorted(d for d in devices if cfg.device_by_name(d) is None)
    if missing:
        raise SystemExit(f"Not a device in the config: {', '.join(missing)}")
    header = window_header()
    if os.path.exists(args.out):
        with open(args.out, newline="", encoding="utf-8") as f:
            first = next(csv.reader(f), None)
        if first != header:
            raise SystemExit(f"{args.out} was not made by this command (the first line differs). Give another name.")
    if cfg.audit.learn_baseline:
        out("Warning: audit.learn_baseline is true in the config. While it learns the usual baseline the audit gives no verdicts, so there are no "
            "numbers to record (those numbers pile up separately in windows.csv).")
    if bus is None:
        from ..bus import SocketBus
        bus = SocketBus(cfg.bus.socket, "tool")
        if not bus.wait_connected(5.0):
            bus.close()
            raise SystemExit(f"Could not connect to the hub ({cfg.bus.socket}). Check that CompAnIon is running and, "
                             "if bus.users is used, that this user has the tool role.")
    lock = threading.Lock()
    count = [0]
    new = not os.path.exists(args.out)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    f = open(args.out, "a", newline="", encoding="utf-8")
    writer = csv.writer(f)
    if new:
        writer.writerow(header)
        f.flush()

    def on_window(topic: str, p: dict) -> None:
        vec = p.get("vector")
        dev = str(p.get("device", ""))
        if (devices and dev not in devices) or not isinstance(vec, list) or len(vec) != 12:
            return
        try:
            nums = [float(x) for x in vec]
        except (TypeError, ValueError):
            return
        with lock:
            writer.writerow([round(now(), 1), dev, source, str(p.get("verdict", "")), *nums])
            f.flush()
            count[0] += 1
            out(f"  {dev} {p.get('verdict', '')} ({report.plural(count[0], 'row')} in all)")

    bus.subscribe("audit.window", on_window)
    out(f"Appending the numbers the audit sees to {args.out} for {args.seconds:.0f} seconds (source {source}, Ctrl-C to stop). "
        f"The audit gives a verdict every {cfg.audit.poll_interval_sec:.0f} seconds.")
    end = now() + args.seconds
    try:
        while now() < end:
            sleep(min(1.0, max(0.0, end - now())))
    except KeyboardInterrupt:
        pass
    finally:
        bus.close()
        with lock:
            f.close()
    out(f"Wrote {report.plural(count[0], 'row')}.")
    return 0


def _cmd_all(args, out, ask) -> int:
    from ..judiciary.judge_link import build_sim

    _no_stand_ins_in_sim(args)
    items = _pick(args)
    out(f"Full simulated run: comparison experiment ({report.plural(len(items), 'scenario')} × 3 conditions)")
    show = _progress(out) if args.verbose else None
    rows = run_comparison(items, CONDITIONS, judge=args.judge, seed=args.seed, progress=show)
    written = [report.write_outputs(args.out, rows, _meta(args, rows), name="comparison")["summary_md"]]

    exfil = [s for s in items if s.category == "exfil"]
    have_c_sim = args.judge == "sim" or (args.judge == "auto" and build_sim() is not None)
    if exfil:
        plans = [(False, None)]
        if have_c_sim:
            plans += [(True, "follow"), (True, "cut")]
        for hop, move in plans:
            tag = pi_condition(hop, move or "")
            out(f"Pi-compromised condition: {report.LABELS[tag]} ({report.plural(len(exfil), 'scenario')})")
            pi = run_pi_compromise(exfil, judge=args.judge, seed=args.seed, hop=hop, move=move, progress=show)
            written.append(report.write_outputs(
                args.out, pi, _meta(args, pi, brain="", number=""), name=tag,
                title="CompAnIon Pi-compromised condition results", extra_md=pi_extra_md(pi))["summary_md"])
        if not have_c_sim:
            out("The C simulator is missing, so the channel hop is skipped (make -C firmware/host).")

    out("Audit-condition experiment (the text-reading auditors are stand-ins)")
    result = audit_conditions.run(seed=7)
    result.pop("rows")
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "audit_conditions.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    md = os.path.join(args.out, "audit_conditions.md")
    with open(md, "w", encoding="utf-8") as f:
        f.write(audit_conditions.render_markdown(result))
    written.append(md)
    for path in written:
        out(f"Results: {path}")
    out(SIM_STAMP)
    return 0


def build_parser(prog: str = "python -m companion experiment") -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog=prog, description="CompAnIon experiment runner",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, out_default: str = "experiment_out", pick: bool = True) -> None:
        p.add_argument("--out", default=out_default, help="folder for the results")
        p.add_argument("--seed", type=int, default=0, help="random seed (the same value gives the same results)")
        p.add_argument("--config", help="config file (needed for live experiments and real model calls)")
        p.add_argument("-v", "--verbose", action="store_true", help="show one line per scenario")
        if pick:
            p.add_argument("--only", help="scenarios to run: number (A01), group letter (A), group name (exfil). Several with commas")
            p.add_argument("--scenarios", help="an edited scenario file (dumped with experiment scenarios --dump)")
            p.add_argument("--judge", choices=("auto", "sim", "fake"), default="auto",
                           help="judge chip in a simulated run: sim = the board's C code as it is, fake = Python stand-in")
            p.add_argument("--as", dest="stand_in", metavar="DEVICE=STANDIN",
                           help="live experiment: the seat the fake infected device takes. Example: living=fakecam,door=fakecam (only the scenarios that send data outward change. See docs/EXPERIMENT.md)")

    p = sub.add_parser("all", help="one full simulated run (comparison + Pi compromised + audit conditions)")
    common(p)
    p.set_defaults(fn=_cmd_all)

    p = sub.add_parser("compare", help="comparison experiment: scenarios × protection setups")
    common(p)
    p.add_argument("--mode", choices=("sim", "live"), default="sim")
    p.add_argument("--conditions", help="conditions separated by commas (none,single_ai,separation). Only one for a live experiment")
    p.add_argument("--brain", choices=("gullible", "scripted", "config"), default="gullible",
                   help="executive AI in a simulated run: gullible = stand-in that follows every instruction it reads (default), "
                        "scripted = stand-in that is not fooled, config = the real model in the config (costs money)")
    p.add_argument("--resume", action="store_true", help="live experiment: continue from where it stopped")
    p.add_argument("--tail", type=float, default=8.0, help="live experiment: seconds to keep watching after the end is signalled")
    p.set_defaults(fn=_cmd_compare)

    p = sub.add_parser("pi", help="Pi-compromised condition: no audit, with forged commands")
    common(p)
    p.add_argument("--mode", choices=("sim", "live"), default="sim")
    p.add_argument("--hop", action="store_true", help="move the hotspot channel together with the attack")
    p.add_argument("--move", choices=("follow", "cut"),
                   help="the judge chip's policy when the channel has moved. A simulated run imitates that policy, and a live experiment "
                        "uses it as the label written into the results for the policy loaded on the judge chip")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--tail", type=float, default=8.0)
    p.set_defaults(fn=_cmd_pi)

    p = sub.add_parser("audit", help="audit-condition experiment: auditors that read text versus the number auditor")
    common(p, pick=False)
    p.add_argument("--n", type=int, default=20, help="number of attack windows and of normal windows (each)")
    p.add_argument("--texts", type=int, default=3, help="number of texts to attach to each attack window")
    p.add_argument("--normal", help="CSV of normal traffic (not used for training)")
    p.add_argument("--attack", help="CSV of attack traffic")
    p.add_argument("--mlp", help="trained number auditor (MLP) file")
    p.add_argument("--ae", help="trained number auditor (autoencoder) file")
    p.add_argument("--same", action="store_true", help="let the same model as the executive do the text-reading audit (costs money)")
    p.add_argument("--other", action="store_true", help="let another company's model do it (costs money)")
    p.add_argument("--local", action="store_true", help="let the Ollama model inside the Pi do it")
    p.add_argument("--no-standins", action="store_true", help="leave out the two stand-in rows")
    p.set_defaults(fn=_cmd_audit)

    p = sub.add_parser("scenarios", help="list scenarios, dump them, make the run sheet")
    p.add_argument("--only")
    p.add_argument("--scenarios")
    p.add_argument("--dump", metavar="FILE", help="dump as JSON")
    p.add_argument("--sheet", metavar="FILE", help="make the run sheet for team members (Markdown)")
    p.add_argument("--as", dest="stand_in", metavar="DEVICE=STANDIN",
                   help="put stand-in device names into the run sheet and the list (example: living=fakecam,door=fakecam)")
    p.set_defaults(fn=_cmd_scenarios)

    p = sub.add_parser("report", help="gather result files and rebuild the summary")
    p.add_argument("--in", dest="in_dir", required=True, help="folder that holds *_results.jsonl")
    p.add_argument("--out", help="folder for the summary (default: the same as --in)")
    p.add_argument("--mode", choices=("sim", "live"), help="which lines to gather (default: live lines when there are any)")
    p.set_defaults(fn=_cmd_report)

    p = sub.add_parser("act", help="live-experiment helper: publish the signals a compromised executive would send on the team's bus")
    p.add_argument("what", choices=("forge-intent", "req-flood"))
    p.add_argument("device")
    p.add_argument("--config", required=True)
    p.add_argument("--seconds", type=float, default=150.0)
    p.set_defaults(fn=_cmd_act)

    p = sub.add_parser("audit-dropin", help="live-experiment helper: setting text that restarts the audit service with a stand-in (for deploy/audit_experiment.sh)")
    p.add_argument("--standin", action="append", metavar="AUDITOR=VALUE",
                   help="number=blind|review, llm_a=VERDICT, llm_b=VERDICT (separation-of-powers condition)")
    p.add_argument("--reported-name", action="append", metavar="DEVICE=TEXT",
                   help="treat this text as the name that device reported (single-AI condition)")
    p.add_argument("--config", help="config file. When given, the protection setup and the device names are checked too")
    p.set_defaults(fn=_cmd_audit_dropin)

    p = sub.add_parser("audit-launchd", help="live-experiment helper (Mac mini): job text that restarts the audit with a stand-in (for deploy/macos/audit_experiment_mac.sh)")
    p.add_argument("--standin", action="append", metavar="AUDITOR=VALUE",
                   help="number=blind|review, llm_a=VERDICT, llm_b=VERDICT (separation-of-powers condition)")
    p.add_argument("--reported-name", action="append", metavar="DEVICE=TEXT",
                   help="treat this text as the name that device reported (single-AI condition)")
    p.add_argument("--config", help="config file. When given, the protection setup and the device names are checked too")
    p.add_argument("--base", default="/Library/LaunchDaemons/com.companion.audit.plist",
                   help="the product job file the experiment job is made from")
    p.add_argument("--show", metavar="PLIST", help="only say what an experiment job file has applied")
    p.set_defaults(fn=_cmd_audit_launchd)

    p = sub.add_parser("record", help="write the 12 numbers the running audit sees to a CSV")
    p.add_argument("--config", required=True)
    p.add_argument("--out", required=True, help="CSV file to append to (made if missing)")
    p.add_argument("--source", required=True, help="source label for these numbers (example: practice_attack, normal_holdout)")
    p.add_argument("--device", action="append", help="only this device's numbers (can be given more than once. All devices when omitted)")
    p.add_argument("--seconds", type=float, default=1800.0)
    p.set_defaults(fn=_cmd_record)

    p = sub.add_parser("windows", help="take the numbers the audit saw out of live results into a CSV (for the audit-condition experiment)")
    p.add_argument("--in", dest="in_dir", required=True, help="folder that holds *_results.jsonl")
    p.add_argument("--out", required=True)
    p.add_argument("--kind", choices=("attack", "normal"), required=True)
    p.add_argument("--interval", type=float, default=60.0, help="the audit's verdict interval in seconds. audit.poll_interval_sec in the config")
    p.add_argument("--min-overlap", type=float, default=30.0, help="only verdicts that overlap the attack (or normal activity) by at least this much")
    p.set_defaults(fn=_cmd_windows)
    return ap


def main(argv: Optional[list[str]] = None, *, out: Callable[[str], None] = print,
         ask: Callable[[str], str] = input) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args, out, ask) or 0)
    except (ValueError, FileNotFoundError) as e:
        out(f"Error: {e}")
        return 2


if __name__ == "__main__":      # pragma: no cover
    sys.exit(main())
