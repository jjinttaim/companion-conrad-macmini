// 권력 회로: 누가 누구에게 무엇을 보내는지 선으로 그리고, 일이 일어날 때마다 빛이 선을 따라 지나갑니다.
// 맥 앱의 회로를 폰 세로 화면에 맞춰 다시 놓았습니다.
//
//  [나] ─ 글, 말 ─> [행정] ──────────> 기기들
//                    │ 할 일의 코드만
//                  [감사]
//            숫자 ↑    ↓ 차단 부탁
//  [버튼] ───────> [판사 칩] ─────────> 기기들 (전원)

import SwiftUI

struct CircuitView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduce

    struct Box { var rect: CGRect }
    struct Cable { var id: String; var p0, c1, c2, p3: CGPoint; var color: String; var dashed = false }

    var body: some View {
        let devs = model.devices
        let height = max(330, CGFloat(devs.count) * 54 + 30)
        GeometryReader { geo in
            let L = layout(width: geo.size.width, height: height, devs: devs)
            ZStack(alignment: .topLeading) {
                TimelineView(.animation(minimumInterval: 1.0 / 30, paused: reduce || model.pulses.isEmpty)) { ctx in
                    Canvas { gc, _ in
                        for c in L.cables {
                            var p = Path()
                            p.move(to: c.p0)
                            p.addCurve(to: c.p3, control1: c.c1, control2: c.c2)
                            let color = Theme.color(of: c.color)
                            gc.stroke(p, with: .color(color.opacity(c.dashed ? 0.9 : 0.38)),
                                      style: StrokeStyle(lineWidth: c.dashed ? 1.5 : 1.2, dash: c.dashed ? [4, 4] : []))
                        }
                        guard !reduce else { return }
                        let now = ctx.date
                        for pulse in model.pulses {
                            guard let c = L.cables.first(where: { $0.id == pulse.path }) else { continue }
                            let k = now.timeIntervalSince(pulse.start) / 0.9
                            guard k >= 0, k <= 1 else { continue }
                            let color = Theme.color(of: pulse.color)
                            for tail in 0..<4 {
                                let t = max(0, k - Double(tail) * 0.035)
                                let pt = CircuitView.bezier(c, t)
                                let r = 3.6 - CGFloat(tail) * 0.7
                                gc.fill(Path(ellipseIn: CGRect(x: pt.x - r, y: pt.y - r, width: r * 2, height: r * 2)),
                                        with: .color(color.opacity(1 - Double(tail) * 0.25)))
                            }
                        }
                    }
                }
                labels(L)
                node(L.you, title: L10n.t("you"), sub: L10n.t("circuit_you_sub"), icon: "person", power: "none")
                node(L.exec, title: L10n.t("exec"), sub: L10n.t(or: "st_exec_" + (model.snap?.powers?.exec?.state ?? "idle"), ""),
                     icon: nil, power: "exec")
                node(L.audit, title: L10n.t("audit"), sub: L10n.t(or: "st_audit_" + (model.snap?.powers?.audit?.state ?? "normal"), ""),
                     icon: nil, power: "audit")
                node(L.judge, title: L10n.t("judge"), sub: L10n.t(or: "st_judge_" + (model.snap?.powers?.judge?.state ?? "normal"), ""),
                     icon: nil, power: "judge")
                node(L.button, title: L10n.t("button"), sub: model.pendingDevice != nil ? L10n.t("st_judge_asking") : L10n.t("circuit_button_sub"),
                     icon: "button.programmable", power: model.pendingDevice != nil ? "judge" : "none")
                ForEach(devs) { d in
                    if let r = L.devices[d.name] { deviceNode(d, r) }
                }
            }
        }
        .frame(height: height)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(L10n.t("circuit_title"))
        .accessibilityValue(accessibilitySummary)
    }

    private var accessibilitySummary: String {
        let p = model.snap?.powers
        return [
            L10n.t("exec") + ": " + L10n.t(or: "st_exec_" + (p?.exec?.state ?? "idle"), ""),
            L10n.t("audit") + ": " + L10n.t(or: "st_audit_" + (p?.audit?.state ?? "normal"), ""),
            L10n.t("judge") + ": " + L10n.t(or: "st_judge_" + (p?.judge?.state ?? "normal"), ""),
        ].joined(separator: ", ")
    }

    // ------------------------------------------------------------------ 자리 잡기
    struct Layout {
        var you, exec, audit, judge, button: CGRect
        var devices: [String: CGRect]
        var cables: [Cable]
    }

    private func layout(width W: CGFloat, height H: CGFloat, devs: [DeviceInfo]) -> Layout {
        let leftW = W * 0.27, midX = W * 0.32, midW = W * 0.31, devX = W * 0.70, devW = W * 0.30
        let nodeH: CGFloat = 54
        let you = CGRect(x: 0, y: 8, width: leftW, height: nodeH)
        let exec = CGRect(x: midX, y: 8, width: midW, height: nodeH)
        let audit = CGRect(x: midX, y: H / 2 - nodeH / 2, width: midW, height: nodeH)
        let judge = CGRect(x: midX, y: H - nodeH - 8, width: midW, height: nodeH)
        let button = CGRect(x: 0, y: H - nodeH - 8, width: leftW, height: nodeH)
        var devRects: [String: CGRect] = [:]
        let dh: CGFloat = 50
        let gap = devs.count > 1 ? (H - 16 - dh * CGFloat(devs.count)) / CGFloat(devs.count - 1) : 0
        for (i, d) in devs.enumerated() {
            devRects[d.name] = CGRect(x: devX, y: 8 + CGFloat(i) * (dh + gap), width: devW, height: dh)
        }
        func straight(_ id: String, _ a: CGPoint, _ b: CGPoint, _ color: String) -> Cable {
            let dx = (b.x - a.x) * 0.5
            return Cable(id: id, p0: a, c1: CGPoint(x: a.x + dx, y: a.y), c2: CGPoint(x: b.x - dx, y: b.y), p3: b, color: color)
        }
        func vertical(_ id: String, _ a: CGPoint, _ b: CGPoint, _ color: String) -> Cable {
            let dy = (b.y - a.y) * 0.4
            return Cable(id: id, p0: a, c1: CGPoint(x: a.x, y: a.y + dy), c2: CGPoint(x: b.x, y: b.y - dy), p3: b, color: color)
        }
        var cables: [Cable] = [
            straight("you-exec", CGPoint(x: you.maxX, y: you.midY), CGPoint(x: exec.minX, y: exec.midY), "exec"),
            vertical("exec-audit", CGPoint(x: exec.minX + exec.width * 0.5, y: exec.maxY), CGPoint(x: audit.minX + audit.width * 0.5, y: audit.minY), "exec"),
            vertical("judge-audit", CGPoint(x: judge.minX + judge.width * 0.3, y: judge.minY), CGPoint(x: audit.minX + audit.width * 0.3, y: audit.maxY), "judge"),
            vertical("audit-judge", CGPoint(x: audit.minX + audit.width * 0.7, y: audit.maxY), CGPoint(x: judge.minX + judge.width * 0.7, y: judge.minY), "audit"),
            straight("button-judge", CGPoint(x: button.maxX, y: button.midY), CGPoint(x: judge.minX, y: judge.midY), "judge"),
        ]
        for d in devs {
            guard let r = devRects[d.name] else { continue }
            cables.append(straight("exec-" + d.name, CGPoint(x: exec.maxX, y: exec.midY), CGPoint(x: r.minX, y: r.midY - 7), "exec"))
            var j = straight("judge-" + d.name, CGPoint(x: judge.maxX, y: judge.midY), CGPoint(x: r.minX, y: r.midY + 7), "judge")
            if model.state(of: d.name)?.judgeState == "cut" { j.color = "block"; j.dashed = true }
            cables.append(j)
        }
        return Layout(you: you, exec: exec, audit: audit, judge: judge, button: button, devices: devRects, cables: cables)
    }

    static func bezier(_ c: Cable, _ t: Double) -> CGPoint {
        let u = 1 - t
        let a = u * u * u, b = 3 * u * u * t, d = 3 * u * t * t, e = t * t * t
        return CGPoint(x: a * c.p0.x + b * c.c1.x + d * c.c2.x + e * c.p3.x,
                       y: a * c.p0.y + b * c.c1.y + d * c.c2.y + e * c.p3.y)
    }

    // ------------------------------------------------------------------ 그리기 조각
    @ViewBuilder
    private func node(_ r: CGRect, title: String, sub: String, icon: String?, power: String) -> some View {
        let color = power == "none" ? Theme.line : Theme.color(of: power)
        let busy = (power == "exec" && model.snap?.powers?.exec?.state == "acting")
            || (power == "audit" && (model.snap?.powers?.audit?.state ?? "normal") != "normal")
            || (power == "judge" && ["cut", "asking"].contains(model.snap?.powers?.judge?.state ?? ""))
        VStack(alignment: .leading, spacing: 2) {
            HStack(spacing: 5) {
                if let icon {
                    Image(systemName: icon).font(.system(size: 11, weight: .semibold)).foregroundStyle(Theme.muted)
                } else {
                    Rectangle().fill(color).frame(width: 7, height: 7)
                }
                Text(title).font(Theme.sans(13, .semibold, relativeTo: .caption)).foregroundStyle(Theme.ink).lineLimit(1)
                    .minimumScaleFactor(0.75)
            }
            Text(sub).font(Theme.sans(11, relativeTo: .caption2)).foregroundStyle(busy ? color : Theme.muted).lineLimit(2)
                .minimumScaleFactor(0.8)
        }
        .padding(.horizontal, 7)
        .frame(width: r.width, height: r.height, alignment: .leading)
        .background(busy ? Theme.soft(of: power) : Theme.surface)
        .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(color, lineWidth: busy ? 1.5 : 1))
        .offset(x: r.minX, y: r.minY)
        .animation(.companion(reduce), value: busy)
    }

    @ViewBuilder
    private func deviceNode(_ d: DeviceInfo, _ r: CGRect) -> some View {
        let st = model.state(of: d.name)
        let cut = st?.judgeState == "cut"
        let open = model.viewOpen.contains(d.name) || st?.judgeState == "approved"
        HStack(spacing: 6) {
            Image(systemName: cut ? "bolt.slash" : Icons.kind(d.kind))
                .font(.system(size: 12, weight: .medium))
                .foregroundStyle(cut ? Theme.block : (open ? Theme.judge : Theme.muted))
                .frame(width: 16)
            VStack(alignment: .leading, spacing: 1) {
                // 한 줄에 들어가면 한 줄, 아니면 조금 작게 두 줄 (이름이 "..." 로 잘리지 않게)
                ViewThatFits(in: .horizontal) {
                    Text(d.label).font(Theme.sans(12, .medium, relativeTo: .caption)).lineLimit(1).fixedSize()
                    Text(d.label).font(Theme.sans(11, .medium, relativeTo: .caption2)).lineLimit(2)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .foregroundStyle(Theme.ink)
                Text(cut ? L10n.t("js_cut") : Fmt.bps(st?.bps)).font(Theme.mono(10)).foregroundStyle(cut ? Theme.block : Theme.faint)
                    .lineLimit(1)
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 6)
        .frame(width: r.width, height: r.height)
        .background(cut ? Theme.blockSoft : Theme.surface)
        .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(cut ? Theme.block : Theme.lineSoft, lineWidth: 1))
        .offset(x: r.minX, y: r.minY)
    }

    @ViewBuilder
    private func labels(_ L: Layout) -> some View {
        let small = Theme.sans(10, relativeTo: .caption2)
        Text(L10n.t("circuit_codes")).font(small).foregroundStyle(Theme.faint)
            .frame(width: L.exec.width * 0.5 - 4, alignment: .leading)
            .lineLimit(2).minimumScaleFactor(0.8)
            .offset(x: L.exec.minX + L.exec.width * 0.5 + 4, y: (L.exec.maxY + L.audit.minY) / 2 - 12)
        Text(L10n.t("circuit_numbers")).font(small).foregroundStyle(Theme.faint)
            .lineLimit(1).minimumScaleFactor(0.7)
            .frame(width: 48, alignment: .trailing)
            .offset(x: L.audit.minX + L.audit.width * 0.3 - 53, y: (L.audit.maxY + L.judge.minY) / 2 - 7)
        Text(L10n.t("circuit_cut_request")).font(small).foregroundStyle(Theme.faint)
            .offset(x: L.audit.minX + L.audit.width * 0.7 + 5, y: (L.audit.maxY + L.judge.minY) / 2 - 7)
    }
}
