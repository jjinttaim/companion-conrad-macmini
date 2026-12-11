// 글자표와 한국어 조사, 사건 문장.

import XCTest
@testable import CompAnIon

final class WordingTests: XCTestCase {
    override func tearDown() { L10n.lang = "en" }

    func testStringsTableHasBothLanguages() {
        XCTAssertTrue(L10n.hasTable)
        for lang in ["en", "ko"] {
            L10n.lang = lang
            for key in ["p_talk", "voice_listening", "su_pair_t", "err_cert_changed", "cut_banner", "pr_on_device"] {
                XCTAssertNotEqual(L10n.t(key), key, "\(lang) \(key)")
            }
        }
    }

    func testKoreanParticles() {
        XCTAssertTrue(L10n.hasBatchim("조명"))
        XCTAssertFalse(L10n.hasBatchim("카메라"))
        XCTAssertEqual(L10n.josa("{dev}{이/가} 끊겼어요", "현관 카메라"), "{dev}가 끊겼어요")
        XCTAssertEqual(L10n.josa("{dev}{을/를} 켰어요", "책상 조명"), "{dev}을 켰어요")
        L10n.lang = "ko"
        XCTAssertEqual(L10n.t("cut_banner", ["dev": "현관 카메라"]).hasPrefix("현관 카메라"), true)
    }

    func testCodeNormalization() {
        XCTAssertEqual(AppModel.normalize(code: "cut_something_new"), "cut_by_pi_request")
        XCTAssertEqual(AppModel.normalize(code: "cut_unapproved_upload"), "cut_unapproved_upload")
        XCTAssertEqual(AppModel.normalize(code: "following_ch_6"), "ap_moved")
        XCTAssertEqual(AppModel.normalize(code: "alert_big"), "alert_unapproved_upload")
    }

    func testBpsFormat() {
        L10n.lang = "en"
        XCTAssertEqual(Fmt.bpsShort(950), "950")
        XCTAssertEqual(Fmt.bpsShort(1500), "1.5k")
        XCTAssertEqual(Fmt.bpsShort(2_000_000), "2M")
    }
}
