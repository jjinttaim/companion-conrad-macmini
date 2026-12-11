// 데모 모드로 앱을 열어 화면을 찍습니다 (영어, 한국어, 첫 설정). CI 가 사진을 꺼내 저장소의 ios-ci-output 가지에 둡니다.
// 앱 심사용 화면 사진을 만들 때도 같은 시험을 씁니다.

import XCTest

final class ScreenshotTests: XCTestCase {
    override func setUp() {
        continueAfterFailure = true
    }

    private func shot(_ app: XCUIApplication, _ name: String) {
        let a = XCTAttachment(screenshot: app.screenshot())
        a.name = name
        a.lifetime = .keepAlways
        add(a)
    }

    private static let tabOrder = ["home", "talk", "records", "stats", "settings"]

    /// 아래 탭 막대의 단추. iOS 기본 탭 막대라 이름(언어마다 다름) 대신 순서로 찾습니다.
    private func tabButton(_ app: XCUIApplication, _ id: String, timeout: TimeInterval = 10) -> XCUIElement {
        let bar = app.tabBars.firstMatch
        _ = bar.waitForExistence(timeout: timeout)
        if bar.exists, let i = Self.tabOrder.firstIndex(of: id) { return bar.buttons.element(boundBy: i) }
        return app.buttons["tab-" + id]
    }

    private func tab(_ app: XCUIApplication, _ id: String) {
        let b = tabButton(app, id, timeout: 5)
        XCTAssertTrue(b.waitForExistence(timeout: 5), "tab \(id)")
        b.tap()
        sleep(1)
    }

    private func tour(_ lang: String) {
        let app = XCUIApplication()
        app.launchArguments = ["-uiDemo", lang]
        app.launch()
        XCTAssertTrue(tabButton(app, "home").waitForExistence(timeout: 10))
        sleep(3)
        shot(app, "\(lang)-01-overview")
        app.swipeUp()
        sleep(1)
        shot(app, "\(lang)-02-circuit")
        app.swipeUp()
        sleep(1)
        shot(app, "\(lang)-03-devices")

        tab(app, "talk")
        shot(app, "\(lang)-04-talk")
        let chip = app.buttons["sug_1"]
        if chip.waitForExistence(timeout: 5) {
            chip.tap()
            // 처음 말할 때는 "내 말이 클라우드 AI 로 갈 수 있다"는 동의 창이 먼저 뜬다 (App Review 5.1.2(i))
            let allow = app.buttons["ai-consent-allow"]
            XCTAssertTrue(allow.waitForExistence(timeout: 5), "consent sheet")
            shot(app, "\(lang)-04b-consent")
            allow.tap()
            sleep(3)
            shot(app, "\(lang)-05-talk-reply")
        } else {
            XCTFail("suggestion chip missing")
        }

        tab(app, "records")
        sleep(1)
        shot(app, "\(lang)-06-history")
        let logSeg = app.buttons["records-1"]
        if logSeg.waitForExistence(timeout: 3) {
            logSeg.tap()
            sleep(1)
            shot(app, "\(lang)-07-events")
        }

        tab(app, "stats")
        sleep(2)
        shot(app, "\(lang)-08-stats")
        app.swipeUp()
        sleep(1)
        shot(app, "\(lang)-09-stats-more")
        app.swipeUp()
        app.swipeUp()
        sleep(1)
        shot(app, "\(lang)-10-stats-end")

        tab(app, "settings")
        shot(app, "\(lang)-11-settings")
        app.terminate()

        // 듣는 화면 (마이크 없이 흉내)
        let voice = XCUIApplication()
        voice.launchArguments = ["-uiDemo", lang, "-uiVoice"]
        voice.launch()
        let talk = tabButton(voice, "talk")
        XCTAssertTrue(talk.waitForExistence(timeout: 10))
        talk.tap()
        sleep(2)
        shot(voice, "\(lang)-12-listening")
        voice.terminate()
    }

    func testTourEnglish() { tour("en") }
    func testTourKorean() { tour("ko") }

    func testFirstSetup() {
        let app = XCUIApplication()
        app.launchArguments = ["-uiDemo", "ko", "-uiSetup"]
        app.launch()
        let next = app.buttons["setup-next"]
        XCTAssertTrue(next.waitForExistence(timeout: 10))
        sleep(1)
        shot(app, "setup-1-language")
        next.tap()
        sleep(1)
        shot(app, "setup-2-name")
        app.buttons["setup-next"].tap()
        sleep(1)
        shot(app, "setup-3-connect")
        let typeSeg = app.buttons["connect-1"]
        if typeSeg.waitForExistence(timeout: 3) {
            typeSeg.tap()
            sleep(1)
            shot(app, "setup-4-connect-type")
        }
        let demo = app.buttons["setup-demo"]
        XCTAssertTrue(demo.waitForExistence(timeout: 3))
        demo.tap()
        sleep(1)
        shot(app, "setup-5-connected-demo")
        app.buttons["setup-next"].tap()
        sleep(1)
        shot(app, "setup-6-rights")
        app.buttons["setup-start"].tap()
        XCTAssertTrue(tabButton(app, "home").waitForExistence(timeout: 10))
        sleep(2)
        shot(app, "setup-7-home")
    }
}
