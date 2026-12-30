// CompAnIon 맥 앱, App Store 판의 시작점.
//
// 화면은 앱 창구(pi/companion/appgate/static)의 것을 그대로 쓰고, 이 껍데기는 창, 메뉴, 상단바, 주소 기억만 맡습니다.
// dmg 판(macapp/src/main.c)과 다른 점: 샌드박스 안에서 돌고, 스스로 지우기와 설치 디스크 꺼내기가 없고,
// 허브가 없어도 데모 집을 둘러볼 수 있습니다. 판사 칩, 감사, 버스에는 직접 닿지 않습니다 (둘 다 같음).

import AppKit

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
