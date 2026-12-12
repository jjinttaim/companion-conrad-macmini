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
    private static let tabTitles: [String: [String]] = [
        "home": ["Overview", "개요"], "talk": ["Talk", "대화"], "records": ["Records", "기록"],
        "stats": ["Statistics", "통계"], "settings": ["Settings", "설정"],
    ]

    /// 탭 단추. 보통은 아래 탭 막대에서 순서로 찾고, iPhone Duo 처럼 탭 막대가 옆 세로 줄로 가서
    /// tabBars 로 잡히지 않으면 탭 이름(두 언어)으로 찾습니다.
    private func tabButton(_ app: XCUIApplication, _ id: String, timeout: TimeInterval = 10) -> XCUIElement {
        let bar = app.tabBars.firstMatch
        if bar.waitForExistence(timeout: min(timeout, 4)), let i = Self.tabOrder.firstIndex(of: id) {
            return bar.buttons.element(boundBy: i)
        }
        let kinds = [XCUIElement.ElementType.button.rawValue, XCUIElement.ElementType.tab.rawValue]
        return app.descendants(matching: .any)
            .matching(NSPredicate(format: "label IN %@ AND elementType IN %@", Self.tabTitles[id] ?? [], kinds))
            .firstMatch
    }

    /// 앱이 뜨고 탭이 보이는지. 안 보이면 요소 목록을 남김
    private func expectTabs(_ app: XCUIApplication) {
        let home = tabButton(app, "home")
        if !home.waitForExistence(timeout: 10) {
            let tree = XCTAttachment(string: app.debugDescription)
            tree.name = "tree-no-tabs"
            tree.lifetime = .keepAlways
            add(tree)
        }
        XCTAssertTrue(home.exists, "tabs")
    }

    private func tab(_ app: XCUIApplication, _ id: String) {
        let b = tabButton(app, id, timeout: 5)
        if !b.waitForExistence(timeout: 5) {
            // 못 찾으면 화면의 요소 목록을 남김 (다음에 고칠 수 있게)
            let tree = XCTAttachment(string: app.debugDescription)
            tree.name = "tree-missing-tab-\(id)"
            tree.lifetime = .keepAlways
            add(tree)
        }
        XCTAssertTrue(b.exists, "tab \(id)")
        b.tap()
        sleep(1)
    }

    private func tour(_ lang: String) {
        let app = XCUIApplication()
        app.launchArguments = ["-uiDemo", lang]
        app.launch()
        expectTabs(app)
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
        expectTabs(app)
        sleep(2)
        shot(app, "setup-7-home")
    }
}
