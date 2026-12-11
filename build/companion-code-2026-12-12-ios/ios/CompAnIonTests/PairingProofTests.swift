// 첫 연결 서명이 맥미니(pi/companion/appgate/phone.py)와 똑같이 계산되는지.
// 같은 값이 pi/tests/test_phone_gateway.py 의 KNOWN_VECTOR 에도 있습니다. 한쪽을 바꾸면 둘 다 바꿔야 합니다.

import XCTest
@testable import CompAnIon

final class PairingProofTests: XCTestCase {
    let code = "K7QF-3MZD-P2XW"
    let fingerprint = String(repeating: "3f", count: 32)
    let nonce = "AAAAAAAAAAAAAAAAAAAAAA"

    func testKnownVectorMatchesServer() {
        XCTAssertEqual(PairProof.proof(code: code, fingerprint: fingerprint, nonce: nonce, side: "client"),
                       "bf88dfc7fb2de0d7ec0041cfaf8b899d36db4601a7f10ae1fecabd2d48549ef4")
        XCTAssertEqual(PairProof.proof(code: code, fingerprint: fingerprint, nonce: nonce, side: "server"),
                       "e83fea1e8455518c4f0e00141d2c1ec4e60551b5c3846bc666dfb167f57513e8")
    }

    func testCodeIsNormalized() {
        XCTAssertEqual(PairProof.normalize(" k7qf 3mzd-p2xw "), "K7QF3MZDP2XW")
        XCTAssertEqual(PairProof.proof(code: "k7qf3mzdp2xw", fingerprint: fingerprint.uppercased(), nonce: nonce, side: "client"),
                       PairProof.proof(code: code, fingerprint: fingerprint, nonce: nonce, side: "client"))
    }

    func testDifferentCertificateGivesDifferentProof() {
        let other = String(repeating: "40", count: 32)
        XCTAssertNotEqual(PairProof.proof(code: code, fingerprint: other, nonce: nonce, side: "client"),
                          PairProof.proof(code: code, fingerprint: fingerprint, nonce: nonce, side: "client"))
    }

    func testNonceShape() {
        var seen = Set<String>()
        for _ in 0..<50 {
            let n = PairProof.newNonce()
            XCTAssertEqual(n.count, 22)
            XCTAssertNil(n.range(of: "[^A-Za-z0-9_-]", options: .regularExpression))
            seen.insert(n)
        }
        XCTAssertEqual(seen.count, 50)
    }

    func testConstantTimeCompare() {
        XCTAssertTrue(PairProof.same("abc", "abc"))
        XCTAssertFalse(PairProof.same("abc", "abd"))
        XCTAssertFalse(PairProof.same("abc", "abcd"))
    }

    func testShortFingerprint() {
        XCTAssertEqual(SettingsView.shortFingerprint("3f3f3f3fabcdef0123456789"), "3F3F 3F3F ABCD EF01")
    }
}
