// 대답 목소리: 폰 안 목소리 고르기, 읽기 좋은 글, 맥미니 목소리(WAV) 받기, 상태 문서의 speech.

import AVFoundation
import XCTest
@testable import CompAnIon

final class SpeakerTests: XCTestCase {
    private typealias V = Speaker.VoiceChoice

    func testPickPrefersBetterQualityThenName() {
        let voices = [V(id: "a", name: "Yuna", rank: 1),
                      V(id: "b", name: "Sora", rank: 2),
                      V(id: "c", name: "Minsu", rank: 3),
                      V(id: "d", name: "Jian", rank: 3)]
        XCTAssertEqual(Speaker.pick(voices)?.id, "d")
        XCTAssertEqual(Speaker.pick(Array(voices.prefix(2)))?.id, "b")
        XCTAssertNil(Speaker.pick([]))
    }

    func testPickSkipsNoveltyAndPersonalVoices() {
        let voices = [V(id: "toy", name: "Bells", rank: 3, novelty: true),
                      V(id: "me", name: "Mine", rank: 3, personal: true),
                      V(id: "ok", name: "Yuna", rank: 1)]
        XCTAssertEqual(Speaker.pick(voices)?.id, "ok")
        XCTAssertNil(Speaker.pick(Array(voices.prefix(2))))
    }

    func testRank() {
        XCTAssertEqual(Speaker.rank(.premium), 3)
        XCTAssertEqual(Speaker.rank(.enhanced), 2)
        XCTAssertEqual(Speaker.rank(.default), 1)
        XCTAssertEqual(Speaker.code("ko"), "ko-KR")
        XCTAssertEqual(Speaker.code("en"), "en-US")
    }

    func testSpeakableDropsMarkupAndLinks() {
        let s = Speaker.speakable("**거실 불**을 켰어요.\n\n자세한 건 https://example.com/x 에서 `log` 확인")
        XCTAssertEqual(s, "거실 불 을 켰어요. 자세한 건 에서 log 확인")
        XCTAssertEqual(Speaker.speakable("   "), "")
    }

    func testWavAcceptsOnlyRiffWave() throws {
        var good = Data("RIFF".utf8) + Data(repeating: 0, count: 4) + Data("WAVE".utf8)
        good += Data(repeating: 0, count: 40)
        XCTAssertEqual(try RemoteGateway.wav(good), good)
        XCTAssertThrowsError(try RemoteGateway.wav(Data("{\"error\":\"x\"}".utf8)))
        XCTAssertThrowsError(try RemoteGateway.wav(Data("RIFF".utf8) + Data(repeating: 0, count: 60)))
    }

    func testStateSpeechDecodes() throws {
        let json = #"{"speech": {"ready": true, "state": "ready", "engine": "Supertonic 3", "styles": ["F1", "M1"], "style": "F1"}}"#
        let doc = try JSONDecoder().decode(StateDoc.self, from: Data(json.utf8))
        XCTAssertEqual(doc.speech?.ready, true)
        XCTAssertEqual(doc.speech?.styles, ["F1", "M1"])
        let old = try JSONDecoder().decode(StateDoc.self, from: Data(#"{"ai": {"via": "stand_in"}}"#.utf8))
        XCTAssertNil(old.speech)
        let off = try JSONDecoder().decode(StateDoc.self, from: Data(#"{"speech": {"ready": false, "state": "missing"}}"#.utf8))
        XCTAssertEqual(off.speech?.state, "missing")
        XCTAssertNil(off.speech?.styles)
    }

    func testVoiceWordsExistInBothLanguages() {
        for key in ["pr_hub_voice", "pr_hub_voice_info", "pr_hub_voice_missing", "pr_voice_try", "pr_voice_sample",
                    "pr_phone_voice", "pr_phone_voice_get", "pr_voice_q_premium"] {
            XCTAssertNotEqual(L10n.t(key), key, key)
        }
    }

    /// 데모(심사용)에는 맥미니 목소리가 없으니 폰 목소리로 넘어가야 함
    func testDemoHasNoHubVoice() async {
        let gw = DemoGateway()
        do {
            _ = try await gw.speechSample(lang: "ko", style: "F1")
            XCTFail("demo should not have a hub voice")
        } catch GateError.server(let code, let status) {
            XCTAssertEqual(code, "speech_unavailable")
            XCTAssertEqual(status, 503)
        } catch {
            XCTFail("\(error)")
        }
    }
}
