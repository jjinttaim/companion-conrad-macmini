import XCTest
@testable import CompAnIon

final class SSEParserTests: XCTestCase {
    func testEventsCommentsAndCRLF() {
        var p = SSEParser()
        let text = "retry: 2000\n\n: keep-alive\n\nevent: talk\r\ndata: {\"ts\":1,\"kind\":\"said\",\"text\":\"hi\",\"n\":3}\r\n\r\nevent: live\ndata: {\"ts\":5,\"b\":{\"door\":12}}\n\n"
        let events = p.feed(text)
        XCTAssertEqual(events.map { $0.name }, ["talk", "live"])
        guard case .talk(let item) = ServerEvent.decode(name: events[0].name, data: Data(events[0].data.utf8)) else {
            return XCTFail("not a talk event")
        }
        XCTAssertEqual(item.text, "hi")
        XCTAssertEqual(item.n, 3)
        guard case .live(let s) = ServerEvent.decode(name: events[1].name, data: Data(events[1].data.utf8)) else {
            return XCTFail("not a live event")
        }
        XCTAssertEqual(s.b["door"], 12)
    }

    func testEventSplitAcrossChunks() {
        var p = SSEParser()
        XCTAssertTrue(p.feed("event: sta").isEmpty)
        XCTAssertTrue(p.feed("te\ndata: {\"mode\":").isEmpty)
        let out = p.feed("\"calm\"}\n\n")
        XCTAssertEqual(out.count, 1)
        XCTAssertEqual(out.first?.name, "state")
    }

    func testCapturedStreamFromDemo() throws {
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "events", withExtension: "txt"))
        let text = try String(contentsOf: url, encoding: .utf8)
        var p = SSEParser()
        let events = p.feed(text).map { ServerEvent.decode(name: $0.name, data: Data($0.data.utf8)) }
        var names = Set<String>()
        for e in events {
            switch e {
            case .config: names.insert("config")
            case .state: names.insert("state")
            case .talk: names.insert("talk")
            case .live: names.insert("live")
            case .log: names.insert("log")
            case .health: names.insert("health")
            case .view: names.insert("view")
            default: break
            }
        }
        XCTAssertTrue(names.isSuperset(of: ["config", "state", "live", "health", "view"]), "\(names)")
    }
}
