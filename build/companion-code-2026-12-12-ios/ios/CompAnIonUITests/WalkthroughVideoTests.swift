// 시뮬레이터에서 앱을 쓰는 모습을 영상으로 찍을 때 쓰는 천천히 둘러보기 (한국어, 데모 모드).
// CI 의 영상 단계에서만 돌립니다: 그 단계가 xcrun simctl io recordVideo 로 화면을 찍는 동안 이 시험이 앱을 움직입니다.
// 보통 시험에서는 건너뜁니다 (TEST_RUNNER_COMPANION_VIDEO=1 일 때만).

import XCTest

final class WalkthroughVideoTests: XCTestCase {
    private static let tabOrder = ["home", "talk", "records", "stats", "settings"]

    private func tabButton(_ app: XCUIApplication, _ id: String) -> XCUIElement {
        let bar = app.tabBars.firstMatch
        _ = bar.waitForExistence(timeout: 15)
        if bar.exists, let i = Self.tabOrder.firstIndex(of: id) { return bar.buttons.element(boundBy: i) }
        return app.buttons["tab-" + id]
    }

    private func pause(_ seconds: Double) {
        Thread.sleep(forTimeInterval: seconds)
    }

    private func go(_ app: XCUIApplication, _ id: String, wait: Double) {
        let b = tabButton(app, id)
        if b.waitForExistence(timeout: 5) { b.tap() }
        pause(wait)
    }

    private func scroll(_ app: XCUIApplication, times: Int, wait: Double = 2.5) {
        for _ in 0..<times {
            app.swipeUp(velocity: .slow)
            pause(wait)
        }
    }

    func testWalkthroughKorean() throws {
        guard ProcessInfo.processInfo.environment["COMPANION_VIDEO"] == "1" else {
            throw XCTSkip("only while recording the walkthrough video (TEST_RUNNER_COMPANION_VIDEO=1)")
        }
        let app = XCUIApplication()
        app.launchArguments = ["-uiDemo", "ko"]
        app.launch()
        XCTAssertTrue(tabButton(app, "home").waitForExistence(timeout: 20))
        pause(4)

        // 개요: 세 권력, 권력 회로, 기기
        scroll(app, times: 2)
        app.swipeDown(velocity: .fast)
        app.swipeDown(velocity: .fast)
        pause(1.5)

        // 대화: 처음 말하면 AI 동의 창 → 허용 → 행정이 조명을 켬
        go(app, "talk", wait: 2)
        let chip = app.buttons["sug_1"]
        if chip.waitForExistence(timeout: 5) {
            chip.tap()
            let allow = app.buttons["ai-consent-allow"]
            if allow.waitForExistence(timeout: 5) {
                pause(3.5)
                allow.tap()
            }
            pause(4)
        }
        let chip2 = app.buttons["sug_2"]
        if chip2.waitForExistence(timeout: 2) {
            chip2.tap()
            pause(4)
        }

        // 기록: 명령 기록 → 사건 로그
        go(app, "records", wait: 3)
        let logSeg = app.buttons["records-1"]
        if logSeg.waitForExistence(timeout: 3) {
            logSeg.tap()
            pause(3)
        }

        // 통계: 24시간 → 7일, 아래로
        go(app, "stats", wait: 3)
        let week = app.buttons["7일"]
        if week.waitForExistence(timeout: 2) {
            week.tap()
            pause(2.5)
        }
        scroll(app, times: 2)

        // 설정
        go(app, "settings", wait: 3)
        scroll(app, times: 1)

        // 아래 유리 막대: 탭 사이를 빠르게 오가기
        go(app, "home", wait: 1.5)
        go(app, "talk", wait: 1.2)
        go(app, "records", wait: 1.2)
        go(app, "stats", wait: 1.2)
        go(app, "settings", wait: 1.2)
        go(app, "home", wait: 4)
        app.terminate()

        // 말로 하기: 듣는 화면 (CI 에는 마이크가 없어 흉내)
        let voice = XCUIApplication()
        voice.launchArguments = ["-uiDemo", "ko", "-uiVoice"]
        voice.launch()
        go(voice, "talk", wait: 6)
        voice.terminate()
    }
}
