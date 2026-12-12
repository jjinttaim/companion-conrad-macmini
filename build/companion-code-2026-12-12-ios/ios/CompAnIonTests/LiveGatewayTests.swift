// 진짜 맥미니 창구와 끝에서 끝까지: 첫 연결 → 상태 → 말하기 → 실시간 줄 → 연결 끊기.
// CI 에서는 맥에서 `python -m companion demo --no-key --phone` 을 띄우고, 시뮬레이터가 127.0.0.1 로 닿습니다.
// 주소와 코드는 환경 변수로 받습니다 (xcodebuild 에 TEST_RUNNER_COMPANION_LIVE_ADDR, TEST_RUNNER_COMPANION_LIVE_CODE).
// 값이 없으면 건너뜁니다.

import XCTest
@testable import CompAnIon

final class LiveGatewayTests: XCTestCase {
    private var addr: String? { ProcessInfo.processInfo.environment["COMPANION_LIVE_ADDR"] }
    private var code: String? { ProcessInfo.processInfo.environment["COMPANION_LIVE_CODE"] }

    func testPairTalkAndUnpair() async throws {
        guard let addr, let code, !addr.isEmpty, !code.isEmpty else {
            throw XCTSkip("no live CompAnIon (set COMPANION_LIVE_ADDR and COMPANION_LIVE_CODE)")
        }
        // 틀린 코드는 거절
        do {
            _ = try await whenReachable(for: 90) {
                try await RemoteGateway.pair(addresses: [addr], code: "WRONGCODE123", deviceName: "test", gateName: "test")
            }
            XCTFail("wrong code was accepted")
        } catch let e as GateError {
            XCTAssertEqual(e, .wrongCode)
        }
        let (gate, token) = try await whenReachable(for: 60) {
            try await RemoteGateway.pair(addresses: [addr], code: code, deviceName: "iPhone test", gateName: "CI")
        }
        XCTAssertEqual(gate.fingerprint.count, 64)
        let gw = RemoteGateway(gate: gate, token: token)
        let hello = try await gw.hello()
        XCTAssertTrue(hello.paired)
        let doc = try await gw.state()
        XCTAssertFalse(doc.config?.devices?.isEmpty ?? true)

        // 실시간 줄이 열려 첫 사건(현재 상태)이 온 뒤에 말합니다. 먼저 말하면 줄이 열리기 전에 지나가 버립니다.
        var events = gw.events().makeAsyncIterator()
        let first = try await events.next()
        XCTAssertNotNil(first)
        try await gw.say("turn on the desk lamp", voice: true)
        var sawSaid = false, sawReply = false
        var replyN: Int?
        let deadline = Date().addingTimeInterval(20)
        while let e = try await events.next() {
            if case .talk(let t) = e {
                if t.kind == "said" && t.text == "turn on the desk lamp" { sawSaid = true; XCTAssertEqual(t.via, "voice") }
                if t.kind == "reply" && sawSaid { sawReply = true; replyN = t.n; break }
            }
            if Date() > deadline { break }
        }
        XCTAssertTrue(sawSaid)
        XCTAssertTrue(sawReply)

        // 대답 목소리: CI 가 모델을 받아 두었으면(COMPANION_LIVE_VOICE=1) 맥미니가 읽은 WAV, 아니면 503 으로 알려 줌
        let voiceExpected = ProcessInfo.processInfo.environment["COMPANION_LIVE_VOICE"] == "1"
        XCTAssertEqual(doc.speech?.ready, voiceExpected)
        let n = try XCTUnwrap(replyN)
        if voiceExpected {
            do {
                // 맥미니는 대답이 나오자마자 미리 읽기 시작하고, 폰의 요청이 끊겨도 끝까지 읽어 기억해 둡니다.
                // 시뮬레이터와 함께 도는 CI 맥에서는 느릴 수 있어 다시 물어봄 (앱은 이때 아이폰 목소리로 넘어감)
                let started = Date()
                let wav = try await retrying(for: 180) { try await gw.speech(reply: n, style: "F1") }
                XCTAssertGreaterThan(wav.count, 44_100)             // 16비트 44.1 kHz 로 0.5초 넘게
                print("hub voice: reply in \(Date().timeIntervalSince(started)) s")
                let sample = try await retrying(for: 180) { try await gw.speechSample(lang: "ko", style: "M1") }
                XCTAssertEqual(sample.prefix(4), Data("RIFF".utf8))
                let attachment = XCTAttachment(data: sample, uniformTypeIdentifier: "com.microsoft.waveform-audio")
                attachment.name = "voice-sample-ko-M1.wav"
                attachment.lifetime = .keepAlways
                add(attachment)
                print("hub voice: reply and sample in \(Date().timeIntervalSince(started)) s")
            } catch {
                XCTFail("hub voice: \(error)")
            }
        } else {
            do {
                _ = try await gw.speech(reply: n, style: "F1")
                XCTFail("speech without a model")
            } catch let e as GateError {
                XCTAssertEqual(e, .server("speech_unavailable", 503))
            }
        }

        let page = try await gw.history(before: nil, limit: 10, via: "voice", query: "desk lamp")
        XCTAssertTrue(page.items.contains { $0.text == "turn on the desk lamp" })

        // 다른 인증서 값으로 고정하면 아무것도 보내지 않음
        var wrong = gate
        wrong.fingerprint = String(repeating: "0", count: 64)
        let bad = RemoteGateway(gate: wrong, token: token)
        do {
            _ = try await bad.hello()
            XCTFail("a different certificate was accepted")
        } catch let e as GateError {
            XCTAssertEqual(e, .certificateChanged)
        }

        await gw.unpair()
        do {
            _ = try await gw.state()
            XCTFail("still paired after unpair")
        } catch let e as GateError {
            XCTAssertEqual(e, .notPaired)
        }
    }

    /// 창구에 닿지 않을 때만 다시 부름. 다른 오류(틀린 코드 등)는 바로 던짐.
    /// CI 맥은 3코어에서 시뮬레이터, xcodebuild 와 함께 돌아 맥미니 창구가 몇 초씩 대답하지 못할 때가 있음
    /// (12/12 ea628d5: /api/hello 가 6초씩 두 번 시간 초과, 같은 코드의 데모를 리눅스에서 한 바퀴 내내 물으면 13 ms 안에 대답).
    private func whenReachable<T>(for seconds: TimeInterval, _ call: () async throws -> T) async throws -> T {
        let started = Date()
        let until = started.addingTimeInterval(seconds)
        while true {
            do {
                let value = try await call()
                let waited = Date().timeIntervalSince(started)
                if waited > 10 { print("live hub: answered after \(Int(waited)) s") }
                return value
            } catch GateError.unreachable where Date() < until {
                print("live hub: not answering yet, trying again")
                try await Task.sleep(nanoseconds: 2_000_000_000)
            }
        }
    }

    /// 될 때까지 다시 부름 (seconds 가 지나면 마지막 오류를 그대로 던짐)
    private func retrying<T>(for seconds: TimeInterval, _ call: () async throws -> T) async throws -> T {
        let until = Date().addingTimeInterval(seconds)
        while true {
            do {
                return try await call()
            } catch {
                if Date() > until { throw error }
                print("hub voice: not yet (\(error)), asking again")
                try await Task.sleep(nanoseconds: 2_000_000_000)
            }
        }
    }
}
