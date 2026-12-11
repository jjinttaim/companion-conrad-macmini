// 디자인 시스템 (맥 앱의 app.css 와 같은 값).
//
// - 바탕은 검정(Noir). 색은 권력을 뜻합니다: 행정 = 네온 그린, 감사 = 일렉트릭 퍼플, 판사 = 흰색(편이 없음).
// - 상태색은 빨강 하나(차단). 정상은 무채색, 주의는 테두리. 항상 아이콘과 낱말을 같이 씁니다.
// - 말풍선, 둥근 카드, 글로우, 그라데이션, 중간점은 쓰지 않습니다. 모서리는 2, 6, 12 만.
// - 글꼴은 IBM Plex Sans / Mono, 한국어는 IBM Plex Sans KR (앱 안에 들어 있음, OFL).

import SwiftUI

enum Theme {
    // 색 (app.css 의 --surface, --raised, --line ...)
    static let surface = Color(hex: 0x000000)
    static let raised = Color(hex: 0x2D2D2D)
    static let line = Color(hex: 0x4A4A4A)
    static let lineSoft = Color(hex: 0x2D2D2D)
    static let ink = Color(hex: 0xF2F2F2)
    static let muted = Color(hex: 0xA6A6A6)
    static let faint = Color(hex: 0x6E6E6E)
    static let exec = Color(hex: 0x2CFF05)
    static let execSoft = Color(hex: 0x0F2E0A)
    static let audit = Color(hex: 0xBF00FF)
    static let auditSoft = Color(hex: 0x2A0838)
    static let auditInk = Color(hex: 0xD966FF)
    static let judge = Color(hex: 0xF2F2F2)
    static let judgeSoft = Color(hex: 0x2D2D2D)
    static let block = Color(hex: 0xFF4D4D)
    static let blockSoft = Color(hex: 0x3A1212)

    // 모서리 (2, 6, 12 만)
    static let r2: CGFloat = 2
    static let r6: CGFloat = 6
    static let r12: CGFloat = 12

    static func color(of power: String) -> Color {
        switch power {
        case "exec": return exec
        case "audit": return audit
        case "judge": return judge
        case "block": return block
        default: return muted
        }
    }

    static func soft(of power: String) -> Color {
        switch power {
        case "exec": return execSoft
        case "audit": return auditSoft
        case "judge": return judgeSoft
        case "block": return blockSoft
        default: return raised
        }
    }

    /// 색 위에 얹는 글자색 (꽉 찬 칸 위)
    static func onFill(of power: String) -> Color {
        switch power {
        case "exec", "judge": return .black
        default: return .white
        }
    }

    // ------------------------------------------------------------------ 글꼴
    enum Weight { case regular, medium, semibold, bold }

    static func sans(_ size: CGFloat, _ weight: Weight = .regular, relativeTo style: Font.TextStyle = .body) -> Font {
        let korean = L10n.lang == "ko"
        let name: String
        switch (weight, korean) {
        case (.regular, false): name = "IBMPlexSans"
        case (.medium, false): name = "IBMPlexSans-Medm"
        case (.semibold, false): name = "IBMPlexSans-SmBld"
        case (.bold, false): name = "IBMPlexSans-Bold"
        case (.regular, true): name = "IBMPlexSansKR"
        case (.medium, true): name = "IBMPlexSansKR-Medm"
        case (.semibold, true), (.bold, true): name = "IBMPlexSansKR-Bold"
        }
        return .custom(name, size: size, relativeTo: style)
    }

    static func mono(_ size: CGFloat, _ weight: Weight = .regular, relativeTo style: Font.TextStyle = .caption) -> Font {
        .custom(weight == .regular ? "IBMPlexMono" : "IBMPlexMono-Medm", size: size, relativeTo: style)
    }
}

extension Color {
    init(hex: UInt32, alpha: Double = 1) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xFF) / 255,
                  green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255,
                  opacity: alpha)
    }
}

/// 가는 가로선 (카드 대신 선으로 나눕니다)
struct Rule: View {
    var color: Color = Theme.lineSoft
    var body: some View {
        Rectangle().fill(color).frame(height: 1)
    }
}

/// 띠 머리: 작은 네모 + 제목 (+ 오른쪽 덧붙임)
struct BandHeader<Trailing: View>: View {
    let title: String
    var square: Color = Theme.ink
    @ViewBuilder var trailing: () -> Trailing

    var body: some View {
        HStack(spacing: 8) {
            Rectangle().stroke(square, lineWidth: 1.5).frame(width: 9, height: 9)
            Text(title).font(Theme.sans(15, .semibold, relativeTo: .headline)).foregroundStyle(Theme.ink)
            Spacer(minLength: 8)
            trailing()
        }
        .padding(.top, 22)
        .padding(.bottom, 10)
        .accessibilityAddTraits(.isHeader)
    }
}

extension BandHeader where Trailing == EmptyView {
    init(title: String, square: Color = Theme.ink) {
        self.init(title: title, square: square) { EmptyView() }
    }
}

/// 각진 라벨 칸 (알약 모양 대신). fill 이면 꽉 찬 색, 아니면 테두리만.
struct Badge: View {
    let text: String
    var icon: String? = nil
    var color: Color = Theme.muted
    var fill: Bool = false
    var textColor: Color? = nil

    var body: some View {
        HStack(spacing: 5) {
            if let icon { Image(systemName: icon).font(.system(size: 10, weight: .semibold)) }
            Text(text).font(Theme.sans(12, .medium, relativeTo: .caption)).lineLimit(1)
        }
        .padding(.horizontal, 7)
        .padding(.vertical, 3)
        .foregroundStyle(fill ? (textColor ?? .black) : (textColor ?? color))
        .background(fill ? color : Color.clear)
        .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(color, lineWidth: 1))
        .clipShape(RoundedRectangle(cornerRadius: Theme.r2))
    }
}

/// 점선 테두리 표: 흉내 낸 자료
struct SimulationStamp: View {
    var body: some View {
        Text(L10n.t("simulation"))
            .font(Theme.sans(11, .medium, relativeTo: .caption2))
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, 6).padding(.vertical, 2)
            .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.ink, style: StrokeStyle(lineWidth: 1, dash: [3, 2])))
            .accessibilityLabel(L10n.t("simulation_note"))
    }
}

/// 주된 단추 (네온 그린 바탕, 검은 글자)
struct PrimaryButtonStyle: ButtonStyle {
    var color: Color = Theme.exec
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Theme.sans(16, .semibold, relativeTo: .headline))
            .foregroundStyle(Theme.onFill(of: color == Theme.exec ? "exec" : "judge"))
            .padding(.vertical, 13)
            .frame(maxWidth: .infinity)
            .background(color.opacity(configuration.isPressed ? 0.75 : 1))
            .clipShape(RoundedRectangle(cornerRadius: Theme.r2))
            .scaleEffect(configuration.isPressed ? 0.985 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

/// 테두리만 있는 단추
struct LineButtonStyle: ButtonStyle {
    var color: Color = Theme.ink
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Theme.sans(15, .medium, relativeTo: .body))
            .foregroundStyle(color)
            .padding(.vertical, 11)
            .padding(.horizontal, 14)
            .frame(maxWidth: .infinity)
            .background(configuration.isPressed ? Theme.raised : Color.clear)
            .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(color.opacity(0.8), lineWidth: 1))
    }
}

/// 사용자가 '동작 줄이기'를 켰으면 애니메이션을 끕니다
extension Animation {
    static func companion(_ reduce: Bool, _ base: Animation = .spring(response: 0.45, dampingFraction: 0.85)) -> Animation? {
        reduce ? nil : base
    }
}
