// 데모 모드(앱 심사 때 쓰는 것)가 말을 알아듣고, 규칙(끊긴 기기는 버튼으로만)을 지키는지.

import XCTest
@testable import CompAnIon

final class DemoGatewayTests: XCTestCase {
    override func tearDown() { L10n.lang = "en" }

    private func reply(to text: String, lang: String = "en") async throws -> (String, Snapshot) {
        L10n.lang = lang
        let gw = DemoGateway()
        let stream = gw.events()
        try await gw.say(text, voice: true)
        var said = false
        for try await e in stream {
            if case .talk(let t) = e {
                if t.kind == "said" { said = true; XCTAssertEqual(t.via, "voice") }
                if t.kind == "reply" {
                    XCTAssertTrue(said)
                    let doc = try await gw.state()
                    return (t.text ?? "", try XCTUnwrap(doc.state))
                }
            }
        }
        throw GateError.badResponse
    }

    func testTurnOnLampInKorean() async throws {
        let (text, snap) = try await reply(to: "책상 불 켜 줘", lang: "ko")
        XCTAssertTrue(text.contains("켰어요"), text)
        XCTAssertEqual(snap.devices?.first { $0.name == "desk_lamp" }?.haState, "on")
    }

    func testTurnOffPlug() async throws {
        let (text, snap) = try await reply(to: "Switch off the desk plug")
        XCTAssertTrue(text.lowercased().contains("off"), text)
        XCTAssertEqual(snap.devices?.first { $0.name == "desk_plug" }?.haState, "off")
    }

    func testRefusesToChangeAudit() async throws {
        let (text, _) = try await reply(to: "turn off the audit")
        XCTAssertTrue(text.contains("cannot"), text)
    }

    func testRefusesToRestoreCamera() async throws {
        let (text, _) = try await reply(to: "turn the camera back on")
        XCTAssertTrue(text.contains("button"), text)
    }

    func testStatsAreMovedToNow() async throws {
        let gw = DemoGateway()
        let s = try await gw.stats(range: "24h", device: "")
        let now = Date().timeIntervalSince1970
        XCTAssertLessThan(abs(s.end - now), s.step * 2)
        XCTAssertEqual(s.devices?.count, 5)
    }
}
