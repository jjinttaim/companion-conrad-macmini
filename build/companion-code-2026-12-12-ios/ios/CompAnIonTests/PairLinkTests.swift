import XCTest
@testable import CompAnIon

final class PairLinkTests: XCTestCase {
    func testParsesServerLink() throws {
        // phone.pair_link 이 만드는 모양 그대로
        let link = try XCTUnwrap(PairLink.parse("companion://pair?v=1&c=EFNLD394NV9K&a=192.168.8.2:8443,100.64.0.7:8443&n=CompAnIon"))
        XCTAssertEqual(link.code, "EFNLD394NV9K")
        XCTAssertEqual(link.addresses, ["192.168.8.2:8443", "100.64.0.7:8443"])
        XCTAssertEqual(link.name, "CompAnIon")
    }

    func testRejectsOtherLinks() {
        XCTAssertNil(PairLink.parse("https://example.com/?c=ABCDEFGH&a=1.2.3.4"))
        XCTAssertNil(PairLink.parse("companion://pair?v=2&c=EFNLD394NV9K&a=1.2.3.4:8443"))
        XCTAssertNil(PairLink.parse("companion://pair?v=1&c=SHORT&a=1.2.3.4:8443"))
        XCTAssertNil(PairLink.parse("companion://pair?v=1&c=EFNLD394NV9K&a=evil.com/x"))
        XCTAssertNil(PairLink.parse("companion://pair?v=1&c=EFNLD394NV9K"))
    }

    func testAddressNormalization() {
        XCTAssertEqual(PairLink.address("192.168.1.37"), "192.168.1.37:8443")
        XCTAssertEqual(PairLink.address(" https://192.168.1.37:9443/ "), "192.168.1.37:9443")
        XCTAssertEqual(PairLink.address("macmini.local"), "macmini.local:8443")
        XCTAssertNil(PairLink.address("1.2.3.4:99999"))
        XCTAssertNil(PairLink.address("1.2.3.4:80:1"))
        XCTAssertNil(PairLink.address("a b"))
        XCTAssertNil(PairLink.address(""))
    }
}
