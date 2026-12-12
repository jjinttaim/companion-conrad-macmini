// CompAnIon 의 얼굴 (맥 앱의 t-face SVG 와 같은 모양, 64 × 64 칸).
// 눈 하나는 행정(초록), 하나는 감사(보라), 입은 판사(흰색). 차단되면 입이 빨강, 눈은 일자.
// 듣는 중에는 입이 목소리 크기를 따라 움직이고, 말하는 중에는 말하듯 움직입니다.

import SwiftUI

enum FaceMood: String {
    case calm, asking, alert, blocked, listening, speaking, thinking
}

struct FaceView: View {
    var mood: FaceMood
    var level: Float = 0
    /// 대화의 이름 옆 작은 얼굴처럼 여러 개가 함께 보일 때: 움직이지 않음 (깜빡임도 없음)
    var still = false
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 30, paused: reduce || still)) { ctx in
            Canvas { gc, size in
                draw(&gc, size, t: reduce || still ? 0 : ctx.date.timeIntervalSinceReferenceDate)
            }
        }
        .aspectRatio(1, contentMode: .fit)
        .accessibilityHidden(true)
    }

    private func draw(_ gc: inout GraphicsContext, _ size: CGSize, t: TimeInterval) {
        let s = min(size.width, size.height) / 64
        func r(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) -> CGRect { CGRect(x: x * s, y: y * s, width: w * s, height: h * s) }
        gc.fill(Path(roundedRect: r(4, 6, 56, 44), cornerRadius: 12 * s), with: .color(Theme.raised))
        gc.fill(Path(roundedRect: r(26, 53, 12, 5), cornerRadius: 2.5 * s), with: .color(Theme.raised))

        // 눈의 시선 (생각할 때 좌우로, 들을 때 살짝 위로)
        var lookX: CGFloat = 0, lookY: CGFloat = 0
        switch mood {
        case .thinking: lookX = CGFloat(sin(t * 2.2)) * 2.4; lookY = -0.8
        case .listening: lookY = -1.2
        default: break
        }
        // 깜빡임: 5.5초마다 0.16초
        let phase = t.truncatingRemainder(dividingBy: 5.5)
        let blink: CGFloat = (t > 0 && phase > 5.34) ? 0.14 : 1
        let eyeScale: CGFloat = mood == .alert ? 1.3 : 1

        if mood == .blocked {
            gc.fill(Path(roundedRect: r(17, 24.5, 12, 3), cornerRadius: 1.5 * s), with: .color(Theme.exec))
            gc.fill(Path(roundedRect: r(35, 24.5, 12, 3), cornerRadius: 1.5 * s), with: .color(Theme.audit))
        } else {
            for (cx, color) in [(CGFloat(23), Theme.exec), (CGFloat(41), Theme.audit)] {
                let rad = 5 * eyeScale
                let h = rad * 2 * blink
                let rect = r(cx + lookX - rad, 26 + lookY - h / 2, rad * 2, h)
                gc.fill(Path(ellipseIn: rect), with: .color(color))
            }
        }

        // 입 (판사)
        var w: CGFloat = 16, h: CGFloat = 5
        var color = Theme.judge
        switch mood {
        case .blocked: color = Theme.block
        case .asking: w = 16 * (1 + 0.22 * CGFloat((sin(t * .pi / 0.6) + 1) / 2))
        case .listening: h = 3 + CGFloat(level) * 9; w = 14
        case .speaking: h = 3 + CGFloat(abs(sin(t * 9.5)) * 0.7 + abs(sin(t * 3.1)) * 0.3) * 7
        case .thinking: w = 10
        default: break
        }
        gc.fill(Path(roundedRect: r(32 - w / 2, 38.5 - h / 2, w, h), cornerRadius: min(2.5, h / 2) * s), with: .color(color))
    }
}

#Preview {
    HStack {
        ForEach([FaceMood.calm, .asking, .alert, .blocked, .speaking], id: \.self) { m in
            FaceView(mood: m).frame(width: 64)
        }
    }
    .padding()
    .background(Color.black)
}
