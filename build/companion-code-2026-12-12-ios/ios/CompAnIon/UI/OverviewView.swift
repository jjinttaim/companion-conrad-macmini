// 개요: 지금 집이 어떤지 한눈에. 얼굴과 홀로그램의 문장, 세 권력, 회로, 기기, 최근 사건.

import SwiftUI

struct OverviewView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduce
    @Environment(\.wideLayout) private var wide

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                header
                if model.snap == nil {
                    NoConnection()
                } else if wide {
                    // 넓은 화면(iPhone Duo 안쪽): 왼쪽은 지금 상황, 오른쪽은 회로와 기기
                    HStack(alignment: .top, spacing: 32) {
                        VStack(alignment: .leading, spacing: 0) {
                            banners
                            nowBand
                            powersBand
                            recentBand
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        VStack(alignment: .leading, spacing: 0) {
                            circuitBand
                            devicesBand
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                } else {
                    banners
                    nowBand
                    powersBand
                    circuitBand
                    devicesBand
                    recentBand
                }
            }
            .padding(.horizontal, 18)
            .padding(.bottom, 30)
        }
        .scrollIndicators(.hidden)
        .refreshable { model.connect() }
    }

    @ViewBuilder
    private var circuitBand: some View {
        BandHeader(title: L10n.t("circuit_title"))
        CircuitView()
        InfoText(text: L10n.t("circuit_info_phone")).padding(.top, 8)
    }

    // ------------------------------------------------------------------ 머리
    private var header: some View {
        HStack(spacing: 14) {
            FaceView(mood: model.faceMood, level: model.voice.level).frame(width: 54, height: 54)
            VStack(alignment: .leading, spacing: 4) {
                Text(model.greeting).font(Theme.sans(22, .semibold, relativeTo: .title2)).foregroundStyle(Theme.ink)
                HStack(spacing: 10) {
                    LinkIndicator()
                    Text(model.gateName).font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(Theme.faint).lineLimit(1)
                    if model.simulation || model.demo { SimulationStamp() }
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.top, 14)
    }

    @ViewBuilder
    private var banners: some View {
        VStack(spacing: 8) {
            ForEach(model.cutDevices) { d in
                Banner(text: L10n.t("cut_banner", ["dev": model.label(of: d.name)]), icon: "bolt.slash", power: "block")
            }
            if let p = model.pendingDevice {
                Banner(text: L10n.t("pending_banner", ["dev": model.label(of: p)]), icon: "hand.tap", power: "judge")
            }
        }
        .padding(.top, model.cutDevices.isEmpty && model.pendingDevice == nil ? 0 : 16)
        .animation(.companion(reduce), value: model.cutDevices.count)
    }

    // ------------------------------------------------------------------ 지금
    private var nowBand: some View {
        let h = model.headline
        let mode = model.mode
        return VStack(alignment: .leading, spacing: 12) {
            BandHeader(title: L10n.t("now_title")) {
                Badge(text: L10n.t("mode_" + mode), icon: modeIcon(mode), color: mode == "blocked" ? Theme.block : (mode == "calm" ? Theme.muted : Theme.ink),
                      fill: mode == "blocked", textColor: mode == "blocked" ? .white : nil)
            }
            HStack(alignment: .top, spacing: 12) {
                Rectangle().fill(h.source.isEmpty ? Theme.line : Theme.color(of: h.source)).frame(width: 3)
                Text(h.text)
                    .font(Theme.sans(20, .medium, relativeTo: .title3))
                    .foregroundStyle(Theme.ink)
                    .fixedSize(horizontal: false, vertical: true)
                    .contentTransition(.opacity)
                    .animation(.companion(reduce, .easeInOut(duration: 0.35)), value: h.text)
                    .accessibilityAddTraits(.updatesFrequently)
            }
            .fixedSize(horizontal: false, vertical: true)
            if let ts = model.snap?.headline?.ts, h.source == "exec" {
                TimelineView(.periodic(from: .now, by: 30)) { _ in
                    Text(Fmt.ago(ts)).font(Theme.mono(11)).foregroundStyle(Theme.faint)
                }
            }
        }
    }

    private func modeIcon(_ mode: String) -> String {
        switch mode {
        case "blocked": return "bolt.slash"
        case "asking": return "hand.tap"
        case "alert": return "eye"
        default: return "checkmark"
        }
    }

    // ------------------------------------------------------------------ 세 권력
    private var powersBand: some View {
        let p = model.snap?.powers
        let hn = model.healthNow
        return VStack(alignment: .leading, spacing: 0) {
            BandHeader(title: L10n.t("powers_title"))
            powerRow("exec", state: L10n.t(or: "st_exec_" + (p?.exec?.state ?? "idle"), ""), who: L10n.t("exec_who"),
                     note: execNote(p?.exec), ok: hn?.exec ?? true)
            Rule()
            powerRow("audit", state: L10n.t(or: "st_audit_" + (p?.audit?.state ?? "normal"), ""), who: L10n.t("audit_who"),
                     note: auditNote(p?.audit), ok: hn?.audit ?? true)
            Rule()
            powerRow("judge", state: L10n.t(or: "st_judge_" + (p?.judge?.state ?? "normal"), ""), who: L10n.t("judge_who"),
                     note: judgeNote, ok: hn?.judge ?? true)
        }
    }

    private func execNote(_ e: ExecPower?) -> String {
        var parts: [String] = []
        if let b = e?.brain, !b.isEmpty { parts.append(L10n.t(or: "brain_" + b, b)) }
        if let h = e?.home, !h.isEmpty { parts.append(L10n.t(or: "home_" + h, h)) }
        return parts.joined(separator: ", ")
    }

    private func auditNote(_ a: AuditPower?) -> String {
        var parts: [String] = []
        if let who = a?.auditor, !who.isEmpty { parts.append(L10n.t(or: "auditor_" + who, who)) }
        if let h = a?.health, !h.isEmpty, h != "ok" { parts.append(L10n.t(or: "health_" + h, h)) }
        return parts.joined(separator: ", ")
    }

    private var judgeNote: String {
        guard let j = model.snap?.judge else { return "" }
        if j.connected == false { return L10n.t("st_judge_offline") }
        var parts: [String] = []
        if let fw = j.firmware { parts.append("v" + fw) }
        if let ch = j.channel { parts.append(L10n.t("wifi_channel", ["n": String(ch)])) }
        return parts.joined(separator: ", ")
    }

    private func powerRow(_ power: String, state: String, who: String, note: String, ok: Bool) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Rectangle().fill(Theme.color(of: power)).frame(width: 10, height: 10).padding(.top, 5)
            VStack(alignment: .leading, spacing: 3) {
                HStack {
                    Text(L10n.t(power)).font(Theme.sans(16, .semibold, relativeTo: .headline)).foregroundStyle(Theme.ink)
                    Spacer()
                    Text(state).font(Theme.sans(14, .medium, relativeTo: .subheadline))
                        .foregroundStyle(state == L10n.t("st_exec_idle") || state == L10n.t("st_audit_normal") || state == L10n.t("st_judge_normal")
                                         ? Theme.muted : Theme.color(of: power == "judge" ? "judge" : power))
                }
                Text(who).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.muted)
                if !note.isEmpty || !ok {
                    HStack(spacing: 6) {
                        if !ok {
                            Image(systemName: "exclamationmark.triangle").font(.system(size: 10, weight: .semibold))
                            Text(L10n.t("health_down"))
                        }
                        Text(note)
                    }
                    .font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(ok ? Theme.faint : Theme.block)
                }
            }
        }
        .padding(.vertical, 12)
        .accessibilityElement(children: .combine)
    }

    // ------------------------------------------------------------------ 기기
    private var devicesBand: some View {
        VStack(alignment: .leading, spacing: 0) {
            BandHeader(title: L10n.t("devices_title"))
            InfoText(text: L10n.t("devices_info")).padding(.bottom, 6)
            ForEach(model.devices) { d in
                DeviceRow(device: d)
                Rule()
            }
        }
    }

    // ------------------------------------------------------------------ 최근 사건
    private var recentBand: some View {
        VStack(alignment: .leading, spacing: 0) {
            BandHeader(title: L10n.t("recent_title")) {
                Button {
                    model.recordsPage = .log
                    model.tab = .records
                } label: {
                    HStack(spacing: 4) {
                        Text(L10n.t("see_all"))
                        Image(systemName: "chevron.right").font(.system(size: 10, weight: .semibold))
                    }
                    .font(Theme.sans(13, .medium, relativeTo: .subheadline))
                    .foregroundStyle(Theme.ink)
                }
            }
            if model.recentLog.isEmpty {
                InfoText(text: L10n.t("log_empty"))
            }
            ForEach(model.recentLog.prefix(6)) { item in
                LogRow(item: item, showDay: true).padding(.vertical, 9)
                    .transition(.move(edge: .top).combined(with: .opacity))
            }
        }
        .animation(.companion(reduce), value: model.recentLog.first?.id)
    }
}

/// 기기 한 줄: 이름, 지난 10분 송신량, 지금 값, 판사 칩과 감사의 판단, 집의 켜짐/꺼짐
struct DeviceRow: View {
    @Environment(AppModel.self) private var model
    let device: DeviceInfo

    var body: some View {
        let st = model.state(of: device.name)
        let cut = st?.judgeState == "cut"
        let values = model.live.map { $0.b[device.name] ?? 0 }
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 10) {
                Image(systemName: cut ? "bolt.slash" : Icons.kind(device.kind))
                    .font(.system(size: 15, weight: .medium))
                    .foregroundStyle(cut ? Theme.block : Theme.ink)
                    .frame(width: 22)
                VStack(alignment: .leading, spacing: 2) {
                    Text(device.label).font(Theme.sans(15, .semibold, relativeTo: .body)).foregroundStyle(Theme.ink)
                    Text(L10n.t("kind_" + device.kind) + "   " + (device.canCut ? L10n.t("can_cut") : L10n.t("cannot_cut")))
                        .font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(Theme.faint)
                }
                Spacer(minLength: 6)
                if let ha = st?.haState, !ha.isEmpty {
                    Badge(text: L10n.t(or: ha, ha), icon: ha == "on" ? "power" : nil, color: ha == "on" ? Theme.exec : Theme.faint)
                        .accessibilityLabel(L10n.t("col_home") + " " + L10n.t(or: ha, ha))
                }
            }
            HStack(spacing: 12) {
                Sparkline(values: values, limit: device.threshBps, cut: cut)
                    .frame(height: 30)
                VStack(alignment: .trailing, spacing: 2) {
                    Text(Fmt.bps(st?.bps)).font(Theme.mono(12, .medium)).foregroundStyle(cut ? Theme.block : Theme.ink)
                    Text(L10n.t("col_cutline") + " " + Fmt.bps(device.threshBps)).font(Theme.mono(10)).foregroundStyle(Theme.faint)
                }
                .frame(width: 104, alignment: .trailing)
            }
            HStack(spacing: 6) {
                JudgeStateBadge(state: st?.judgeState)
                VerdictBadge(verdict: st?.verdict)
                if let last = st?.lastEvent, !last.isEmpty, cut {
                    Text(model.lineFor(code: last, device: device.name)).font(Theme.sans(12, relativeTo: .caption))
                        .foregroundStyle(Theme.block).lineLimit(2)
                }
            }
        }
        .padding(.vertical, 12)
        .accessibilityElement(children: .combine)
    }
}
