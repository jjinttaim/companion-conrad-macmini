// 맥미니 데모(python -m companion demo --phone)에서 받아 둔 응답을 앱의 모델이 읽는지.

import XCTest
@testable import CompAnIon

final class ModelDecodingTests: XCTestCase {
    private func fixture(_ name: String) throws -> Data {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: name, withExtension: "json"), name)
        return try Data(contentsOf: url)
    }

    func testHello() throws {
        let h = try JSONDecoder().decode(Hello.self, from: fixture("hello"))
        XCTAssertEqual(h.product, "CompAnIon")
        XCTAssertEqual(h.pair, PairProof.label)
    }

    func testState() throws {
        let doc = try JSONDecoder().decode(StateDoc.self, from: fixture("state"))
        XCTAssertEqual(doc.config?.devices?.count, 5)
        XCTAssertEqual(doc.state?.devices?.first?.name, "living")
        XCTAssertNotNil(doc.state?.powers?.exec)
        XCTAssertNotNil(doc.healthNow)
        XCTAssertEqual(doc.state?.devices?.first { $0.name == "desk_plug" }?.haEntity, "switch.desk_plug")
    }

    func testHistoryAndLog() throws {
        let h = try JSONDecoder().decode(Page<TalkItem>.self, from: fixture("history"))
        XCTAssertFalse(h.items.isEmpty)
        XCTAssertTrue(h.items.contains { $0.kind == "said" })
        let l = try JSONDecoder().decode(Page<LogItem>.self, from: fixture("log"))
        XCTAssertFalse(l.items.isEmpty)
        XCTAssertTrue(l.items.contains { $0.isCut })
    }

    func testStats() throws {
        let s = try JSONDecoder().decode(Stats.self, from: fixture("stats_24h"))
        XCTAssertEqual(s.range, "24h")
        XCTAssertEqual(s.t.count, s.counts?["cut"]?.count)
        XCTAssertEqual(s.heat?.count, 7)
        let moved = s.shifted(by: 100)
        XCTAssertEqual(moved.t.first, (s.t.first ?? 0) + 100)
    }

    func testBundledDemoStatsDecode() throws {
        let url = try XCTUnwrap(Bundle.main.url(forResource: "demo_stats", withExtension: "json"))
        let all = try JSONDecoder().decode([String: Stats].self, from: Data(contentsOf: url))
        XCTAssertEqual(Set(all.keys), ["1h", "24h", "7d", "30d"])
    }

    func testLines() throws {
        let l = try JSONDecoder().decode([String: LineEntry].self, from: fixture("lines"))
        XCTAssertNotNil(l["cut_unapproved_upload"])
    }
}
