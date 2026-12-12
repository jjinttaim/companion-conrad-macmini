// 넓은 화면 (iPhone Duo 의 안쪽 화면을 펼쳐 책처럼 든 때, 약 950 x 670 pt).
// 세로 잠금이 무시되어 앱이 넓게 펼쳐지므로, 폭이 700pt 를 넘으면
// - 개요는 두 단(왼쪽: 지금과 세 권력과 최근 사건, 오른쪽: 권력 회로와 기기)으로,
// - 통계의 숫자 칸은 한 줄에 넷으로,
// - 대화, 기록, 환경설정, 첫 설정은 읽기 좋은 폭으로 가운데에 놓습니다.
// 바깥 화면(약 380pt)과 펼쳐서 돌린 때(약 670pt), 보통 아이폰은 그대로입니다.

import SwiftUI

enum WideLayout {
    static let minWidth: CGFloat = 700
    static let column: CGFloat = 760
}

private struct WideLayoutKey: EnvironmentKey {
    static let defaultValue = false
}

extension EnvironmentValues {
    /// 이 화면이 넓은지 (폭 700pt 이상)
    var wideLayout: Bool {
        get { self[WideLayoutKey.self] }
        set { self[WideLayoutKey.self] = newValue }
    }
}

/// 자기 폭을 재서 넓은지 아래 화면들에 알려 줌. 접거나 펴서 폭이 바뀌면 다시 알림
struct MeasureWidth: ViewModifier {
    @State private var wide = false

    func body(content: Content) -> some View {
        content
            .environment(\.wideLayout, wide)
            .background {
                GeometryReader { g in
                    Color.clear
                        .onAppear { wide = g.size.width >= WideLayout.minWidth }
                        .onChange(of: g.size.width) { _, w in wide = w >= WideLayout.minWidth }
                }
            }
    }
}

/// 넓은 화면에서는 읽기 좋은 폭으로 가운데에 (좁으면 그대로)
struct ReadableColumn: ViewModifier {
    @Environment(\.wideLayout) private var wide
    var width: CGFloat = WideLayout.column

    func body(content: Content) -> some View {
        content
            .frame(maxWidth: wide ? width : .infinity)
            .frame(maxWidth: .infinity)
    }
}
