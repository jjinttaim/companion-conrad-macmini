// 여러 화면이 함께 쓰는 작은 조각들.

import SwiftUI

enum Icons {
    static func kind(_ kind: String?) -> String {
        switch kind ?? "" {
        case "camera": return "video"
        case "plug": return "powerplug"
        case "light": return "lightbulb"
        case "sensor": return "dot.radiowaves.left.and.right"
        case "fake_plug": return "bolt"
        default: return "square.dashed"
        }
    }

    static func via(_ via: String?) -> String {
        switch via ?? "" {
        case "screen": return "cube.transparent"
        case "app": return "laptopcomputer"
        case "terminal": return "terminal"
        case "voice": return "mic"
        case "phone": return "iphone"
        default: return "person"
        }
    }

    static func viaLabel(_ via: String?) -> String {
        guard let via, !via.isEmpty else { return L10n.t("via_other") }
        return L10n.t(or: "via_" + via, L10n.t("via_other"))
    }
}

/// 권력 색 네모 + 이름 (누가 했는지)
struct PowerTag: View {
    let power: String
    var body: some View {
        HStack(spacing: 5) {
            Rectangle().fill(Theme.color(of: power)).frame(width: 7, height: 7)
            Text(L10n.t(or: power, power)).font(Theme.sans(12, .medium, relativeTo: .caption)).foregroundStyle(Theme.muted)
        }
    }
}

/// 판사 칩이 보는 기기 상태
struct JudgeStateBadge: View {
    let state: String?
    var body: some View {
        switch state ?? "normal" {
        case "cut": Badge(text: L10n.t("js_cut"), icon: "bolt.slash", color: Theme.block, fill: true, textColor: .white)
        case "approved": Badge(text: L10n.t("js_approved"), icon: "checkmark", color: Theme.judge)
        case "offline": Badge(text: L10n.t("js_offline"), icon: "wifi.slash", color: Theme.faint)
        default: Badge(text: L10n.t("js_normal"), color: Theme.faint)
        }
    }
}

struct VerdictBadge: View {
    let verdict: String?
    var body: some View {
        switch verdict ?? "normal" {
        case "high_risk": Badge(text: L10n.t("vd_high_risk"), icon: "exclamationmark.triangle", color: Theme.audit, fill: true, textColor: .white)
        case "review": Badge(text: L10n.t("vd_review"), icon: "eye", color: Theme.auditInk)
        default: Badge(text: L10n.t("vd_normal"), color: Theme.faint)
        }
    }
}

/// 실시간 연결 표시: 초록 네모(실시간) 또는 테두리(다시 잇는 중)
struct LinkIndicator: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduce
    @State private var on = false

    var body: some View {
        let live = model.link == .live
        HStack(spacing: 6) {
            Rectangle()
                .fill(live ? Theme.exec : Color.clear)
                .overlay(Rectangle().stroke(live ? Theme.exec : Theme.muted, lineWidth: 1))
                .frame(width: 7, height: 7)
                .opacity(live || reduce ? 1 : (on ? 1 : 0.25))
            Text(live ? L10n.t("sb_connected") : (model.link == .idle ? L10n.t("link_none") : L10n.t("sb_reconnecting")))
                .font(Theme.sans(12, .medium, relativeTo: .caption))
                .foregroundStyle(live ? Theme.ink : Theme.muted)
        }
        .onAppear { withAnimation(.easeInOut(duration: 0.8).repeatForever()) { on = true } }
        .accessibilityElement(children: .combine)
    }
}

/// 작은 실시간 그래프 (지난 10분). 점선은 차단선.
struct Sparkline: View {
    let values: [Double]
    var limit: Double = 0
    var color: Color = Theme.judge
    var cut = false

    var body: some View {
        Canvas { gc, size in
            guard values.count > 1 else { return }
            let top = max(values.max() ?? 0, limit * 1.15, 1)
            let w = size.width, h = size.height
            func y(_ v: Double) -> CGFloat { h - CGFloat(v / top) * (h - 2) - 1 }
            if limit > 0 {
                var ref = Path()
                ref.move(to: CGPoint(x: 0, y: y(limit)))
                ref.addLine(to: CGPoint(x: w, y: y(limit)))
                gc.stroke(ref, with: .color(Theme.faint), style: StrokeStyle(lineWidth: 1, dash: [3, 3]))
            }
            var p = Path()
            for (i, v) in values.enumerated() {
                let pt = CGPoint(x: w * CGFloat(i) / CGFloat(values.count - 1), y: y(v))
                if i == 0 { p.move(to: pt) } else { p.addLine(to: pt) }
            }
            var area = p
            area.addLine(to: CGPoint(x: w, y: h))
            area.addLine(to: CGPoint(x: 0, y: h))
            area.closeSubpath()
            gc.fill(area, with: .color((cut ? Theme.block : color).opacity(0.12)))
            gc.stroke(p, with: .color(cut ? Theme.block : color), lineWidth: 1.3)
        }
        .accessibilityHidden(true)
    }
}

/// 두세 개 중 하나 고르기 (각진 칸)
struct Segmented<T: Hashable>: View {
    let items: [(T, String)]
    @Binding var selection: T
    var id = "seg"

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Array(items.enumerated()), id: \.offset) { i, item in
                let on = item.0 == selection
                Button {
                    withAnimation(.easeOut(duration: 0.18)) { selection = item.0 }
                } label: {
                    Text(item.1)
                        .font(Theme.sans(13, on ? .semibold : .medium, relativeTo: .subheadline))
                        .foregroundStyle(on ? Color.black : Theme.ink)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 8)
                        .background(on ? Theme.ink : Color.clear)
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(on ? .isSelected : [])
                .accessibilityIdentifier("\(id)-\(i)")
                if i < items.count - 1 && !on && items[i + 1].0 != selection {
                    Rectangle().fill(Theme.line).frame(width: 1, height: 18)
                }
            }
        }
        .padding(2)
        .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.line, lineWidth: 1))
    }
}

/// 고를 수 있는 작은 칸 (필터, 예시 문장)
struct Chip: View {
    let text: String
    var icon: String? = nil
    var on = false
    var color: Color = Theme.ink
    var action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 5) {
                if let icon { Image(systemName: icon).font(.system(size: 11, weight: .semibold)) }
                Text(text).font(Theme.sans(13, .medium, relativeTo: .subheadline)).lineLimit(1)
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .foregroundStyle(on ? Color.black : color)
            .background(on ? color : Color.clear)
            .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(on ? color : Theme.line, lineWidth: 1))
            .clipShape(RoundedRectangle(cornerRadius: Theme.r2))
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

/// 띠 아래 작은 설명
struct InfoText: View {
    let text: String
    var body: some View {
        Text(text)
            .font(Theme.sans(13, relativeTo: .footnote))
            .foregroundStyle(Theme.muted)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// 위에 뜨는 알림 띠 (차단, 버튼 기다림, 연결 끊김)
struct Banner: View {
    let text: String
    var icon: String
    var power: String

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: icon).font(.system(size: 15, weight: .semibold))
                .foregroundStyle(power == "block" ? Color.white : Theme.color(of: power))
                .padding(.top, 1)
            Text(text)
                .font(Theme.sans(14, .medium, relativeTo: .subheadline))
                .foregroundStyle(power == "block" ? Color.white : Theme.ink)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(12)
        .background(power == "block" ? Theme.blockSoft : Theme.surface)
        .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.color(of: power), lineWidth: 1))
        .clipShape(RoundedRectangle(cornerRadius: Theme.r2))
        .accessibilityElement(children: .combine)
    }
}

/// 대화 한 줄 (말풍선 없이: 왼쪽 세로줄과 아이콘으로 누가 말했는지)
struct TalkRow: View {
    @Environment(AppModel.self) private var model
    let item: TalkItem
    var compact = false

    var body: some View {
        switch item.kind {
        case "said":
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: Icons.via(item.via))
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(Theme.muted)
                    .frame(width: 18, height: 20)
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 8) {
                        Text(L10n.t("you")).font(Theme.sans(12, .semibold, relativeTo: .caption)).foregroundStyle(Theme.muted)
                        Text(Icons.viaLabel(item.via)).font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(Theme.faint)
                        Spacer(minLength: 4)
                        Text(Fmt.time(item.ts)).font(Theme.mono(11)).foregroundStyle(Theme.faint)
                    }
                    Text(item.text ?? "")
                        .font(Theme.sans(compact ? 15 : 17, .medium, relativeTo: .body))
                        .foregroundStyle(Theme.ink)
                        .opacity(item.local ? 0.6 : 1)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .accessibilityElement(children: .combine)
        case "action":
            if let name = item.device, let d = model.devices.first(where: { $0.name == name }) {
                // 행정이 기기에 한 일을 그림으로: 기기 그림, 이름, 켜짐/꺼짐
                DeviceActionCard(label: d.label, kind: d.kind, action: item.action ?? "",
                                 animate: Date().timeIntervalSince1970 - item.ts < 10)
                    .padding(.leading, 28)
            } else {
                HStack(spacing: 8) {
                    Image(systemName: "arrow.turn.down.right").font(.system(size: 11, weight: .semibold))
                    Text(actionText).font(Theme.mono(12, .medium)).lineLimit(2)
                    Spacer(minLength: 0)
                }
                .foregroundStyle(Theme.exec)
                .padding(.leading, 28)
                .accessibilityElement(children: .combine)
            }
        default:
            HStack(alignment: .top, spacing: 10) {
                Rectangle().fill(Theme.exec).frame(width: 2)
                    .padding(.leading, 8).padding(.trailing, 8)
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 6) {
                        FaceView(mood: FaceMood(rawValue: item.mood ?? "") ?? .calm, still: true)
                            .frame(width: 18, height: 18)
                        Text(L10n.t("companion")).font(Theme.sans(12, .semibold, relativeTo: .caption)).foregroundStyle(Theme.exec)
                        Spacer(minLength: 4)
                        Text(Fmt.time(item.ts)).font(Theme.mono(11)).foregroundStyle(Theme.faint)
                    }
                    Text(item.text ?? "")
                        .font(Theme.sans(compact ? 15 : 17, relativeTo: .body))
                        .foregroundStyle(Theme.ink)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .fixedSize(horizontal: false, vertical: true)
            .accessibilityElement(children: .combine)
        }
    }

    private var actionText: String {
        let what = L10n.t(or: "act_" + (item.action ?? "none"), item.action ?? "")
        if let d = item.device, !d.isEmpty { return L10n.t("did_dev", ["what": what, "dev": model.label(of: d)]) }
        return L10n.t("did", ["what": what])
    }
}

/// 대화 안의 기기 카드. 켤 때는 그림 칸이 초록으로 차오르고, 끌 때는 꺼짐 (방금 온 것만 움직임)
struct DeviceActionCard: View {
    let label: String
    let kind: String
    let action: String
    var animate = false
    @Environment(\.accessibilityReduceMotion) private var reduce
    @State private var lit: Bool? = nil

    private var power: String? {
        switch action {
        case "turn_on", "set_light": return "on"
        case "turn_off": return "off"
        default: return nil
        }
    }
    private var filled: Bool { lit ?? (power == "on") }

    var body: some View {
        HStack(spacing: 12) {
            ZStack {
                RoundedRectangle(cornerRadius: Theme.r6).fill(filled ? Theme.exec : Theme.raised)
                Image(systemName: Icons.kind(kind) + (filled && kind == "light" ? ".fill" : ""))
                    .font(.system(size: 18, weight: .medium))
                    .foregroundStyle(filled ? Color.black : Theme.muted)
            }
            .frame(width: 40, height: 40)
            VStack(alignment: .leading, spacing: 2) {
                Text(label).font(Theme.sans(15, .semibold, relativeTo: .body)).foregroundStyle(Theme.ink).lineLimit(1)
                Text(L10n.t(or: "kind_" + kind, kind)).font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(Theme.muted)
            }
            Spacer(minLength: 8)
            switch power ?? "" {
            case "on": Badge(text: L10n.t("on"), icon: "power", color: Theme.exec, fill: true)
            case "off": Badge(text: L10n.t("off"), icon: "power", color: Theme.muted)
            default: Badge(text: L10n.t(or: "act_" + action, action), icon: "bolt.fill", color: Theme.exec)
            }
        }
        .padding(8)
        .padding(.trailing, 4)
        .frame(maxWidth: 380, alignment: .leading)
        .overlay(RoundedRectangle(cornerRadius: Theme.r6).stroke(power == "on" ? Theme.exec : Theme.line, lineWidth: 1))
        .accessibilityElement(children: .combine)
        .onAppear {
            guard animate, !reduce, let power else { return }
            lit = power == "off"                      // 끄기 전 / 켜기 전 모습에서
            withAnimation(.easeOut(duration: 0.5).delay(0.15)) { lit = power == "on" }
        }
    }
}

/// 사건 기록 한 줄
struct LogRow: View {
    @Environment(AppModel.self) private var model
    let item: LogItem
    var showDay = false

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            Rectangle().fill(item.isCut ? Theme.block : Theme.color(of: item.branch)).frame(width: 7, height: 7).padding(.top, 7)
            VStack(alignment: .leading, spacing: 3) {
                Text(model.lineFor(item))
                    .font(Theme.sans(15, item.isImportant ? .medium : .regular, relativeTo: .body))
                    .foregroundStyle(item.isCut ? Theme.block : Theme.ink)
                    .fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 8) {
                    Text(showDay ? Fmt.day(item.ts) + "  " + Fmt.time(item.ts, seconds: true) : Fmt.time(item.ts, seconds: true))
                        .font(Theme.mono(11)).foregroundStyle(Theme.faint)
                    Text(L10n.t(or: item.branch, item.branch)).font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(Theme.muted)
                    if item.isImportant {
                        Image(systemName: "exclamationmark").font(.system(size: 10, weight: .bold)).foregroundStyle(Theme.muted)
                            .accessibilityLabel(L10n.t("log_important"))
                    }
                }
            }
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

/// 숫자가 바뀔 때 굴러가는 큰 숫자
struct CountText: View {
    let value: Double
    var digits = 0
    var color: Color = Theme.ink
    var size: CGFloat = 30

    var body: some View {
        Text(Fmt.num(value, digits: digits))
            .font(Theme.sans(size, .semibold, relativeTo: .title))
            .foregroundStyle(color)
            .contentTransition(.numericText(value: value))
            .monospacedDigit()
    }
}

/// 맥미니와 아직 연결이 없을 때 (또는 끊겼을 때) 각 화면에 보이는 자리
struct NoConnection: View {
    @Environment(AppModel.self) private var model
    var body: some View {
        VStack(spacing: 14) {
            FaceView(mood: .calm).frame(width: 56)
            Text(model.link == .idle ? L10n.t("link_none") : L10n.t("offline_banner"))
                .font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.muted).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 60)
    }
}
