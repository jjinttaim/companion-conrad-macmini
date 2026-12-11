// CompAnIon iPhone 앱의 시작점.
//
// 이 앱이 할 수 있는 일은 두 가지뿐입니다: 집의 상태를 보기, 행정 AI 에게 말하기(목소리 또는 글).
// 감사 설정을 바꾸거나 판사 칩에 명령하거나 끊긴 기기를 되살리는 길은 앱에도, 맥미니의 창구에도 없습니다.
// 끊긴 기기는 판사 박스의 실물 버튼으로만 돌아옵니다.

import SwiftUI

@main
struct CompAnIonApp: App {
    @State private var model = AppModel.shared
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .preferredColorScheme(.dark)
                .onOpenURL { url in model.handle(url: url) }
                .onChange(of: scenePhase) { _, phase in
                    model.scenePhaseChanged(active: phase == .active)
                }
        }
    }
}
