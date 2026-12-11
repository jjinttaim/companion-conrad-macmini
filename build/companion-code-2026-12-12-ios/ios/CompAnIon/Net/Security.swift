// 맥미니와의 연결을 지키는 세 가지 (서버 쪽 설명은 pi/companion/appgate/phone.py):
//
// 1. 인증서 고정: 맥미니는 공개 인증 기관이 아니라 스스로 서명한 인증서를 씁니다. 그래서 운영체제의 기본 확인 대신
//    "처음 연결할 때 확인한 그 인증서 하나"만 믿습니다. 값(SHA-256)이 다르면 아무것도 보내지 않습니다.
// 2. 코드로 묶은 첫 연결: 처음 연결할 때 폰이 본 인증서 값을 연결 코드로 서명해 보냅니다. 중간에 다른 인증서를 내민
//    기계가 있으면 값이 달라 맥미니가 받지 않고, 그 기계는 코드를 몰라서 맞는 서명을 만들 수 없습니다.
//    맥미니도 코드로 서명한 값을 돌려주고, 그것까지 맞아야 연결을 저장합니다.
// 3. 세션 열쇠는 iOS 키체인에 (이 기기에서만, 처음 잠금 해제 뒤에 읽을 수 있게).

import CryptoKit
import Foundation
import Security

enum PairProof {
    static let label = "companion-pair-v1"

    /// 사람이 친 코드에서 띄어쓰기와 줄표를 빼고 대문자로 (서버의 pairing.normalize 와 같음)
    static func normalize(_ code: String) -> String {
        String(code.uppercased().unicodeScalars.filter { $0.isASCII && CharacterSet.alphanumerics.contains($0) }.map(Character.init))
    }

    static func proof(code: String, fingerprint: String, nonce: String, side: String) -> String {
        let key = SymmetricKey(data: Data(normalize(code).utf8))
        let msg = Data("\(label)|\(side)|\(fingerprint.lowercased())|\(nonce)".utf8)
        let mac = HMAC<SHA256>.authenticationCode(for: msg, using: key)
        return Data(mac).hex
    }

    /// 16바이트 무작위 값을 base64url 로 (22자)
    static func newNonce() -> String {
        var bytes = [UInt8](repeating: 0, count: 16)
        let ok = SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes)
        if ok != errSecSuccess { bytes = (0..<16).map { _ in UInt8.random(in: 0...255) } }
        return Data(bytes).base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }

    /// 같은 길이의 두 문자열을 시간 차이 없이 비교
    static func same(_ a: String, _ b: String) -> Bool {
        let x = Array(a.utf8), y = Array(b.utf8)
        guard x.count == y.count else { return false }
        var diff: UInt8 = 0
        for i in 0..<x.count { diff |= x[i] ^ y[i] }
        return diff == 0
    }
}

extension Data {
    var hex: String { map { String(format: "%02x", $0) }.joined() }
}

/// 서버 인증서를 직접 확인하는 URLSession 대리자.
/// expected 가 없으면(처음 연결) 본 값을 적어 두기만 하고, 있으면 그 값과 같은 서버에만 연결합니다.
/// 세션 단위와 작업 단위 두 곳 모두에서 받습니다. 실시간 줄(bytes(for:))은 작업 단위 대리자로만 물어보는 일이
/// 있어서, 한쪽만 두면 시스템 기본 확인으로 넘어가 자체 서명 인증서를 거절합니다(-1202).
final class PinningDelegate: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    private let lock = NSLock()
    private var _expected: String?
    private var _lastSeen: String?
    private var _mismatch = false

    init(expected: String?) {
        _expected = expected?.lowercased()
    }

    var expected: String? {
        get { lock.lock(); defer { lock.unlock() }; return _expected }
        set { lock.lock(); _expected = newValue?.lowercased(); lock.unlock() }
    }

    var lastSeen: String? { lock.lock(); defer { lock.unlock() }; return _lastSeen }

    /// 고정한 값과 다른 인증서를 만난 적이 있는가
    var sawMismatch: Bool { lock.lock(); defer { lock.unlock() }; return _mismatch }

    func resetMismatch() { lock.lock(); _mismatch = false; lock.unlock() }

    static func fingerprint(of trust: SecTrust) -> String? {
        guard let chain = SecTrustCopyCertificateChain(trust) as? [SecCertificate], let leaf = chain.first else {
            return nil
        }
        let der = SecCertificateCopyData(leaf) as Data
        return Data(SHA256.hash(data: der)).hex
    }

    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping @Sendable (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        answer(challenge, completionHandler)
    }

    func urlSession(_ session: URLSession, task: URLSessionTask, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping @Sendable (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        answer(challenge, completionHandler)
    }

    private func answer(_ challenge: URLAuthenticationChallenge,
                        _ completionHandler: @escaping @Sendable (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
              let trust = challenge.protectionSpace.serverTrust else {
            completionHandler(.performDefaultHandling, nil)
            return
        }
        guard let seen = PinningDelegate.fingerprint(of: trust) else {
            completionHandler(.cancelAuthenticationChallenge, nil)
            return
        }
        lock.lock()
        _lastSeen = seen
        let expected = _expected
        if let expected, expected != seen { _mismatch = true }
        lock.unlock()
        if let expected, expected != seen {
            completionHandler(.cancelAuthenticationChallenge, nil)
            return
        }
        completionHandler(.useCredential, URLCredential(trust: trust))
    }
}

/// 세션 열쇠 보관 (키체인)
enum Keychain {
    private static let service = "CompAnIon.gateway"

    static func set(_ value: String, account: String) {
        delete(account: account)
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
            kSecValueData as String: Data(value.utf8),
        ]
        SecItemAdd(query as CFDictionary, nil)
    }

    static func get(account: String) -> String? {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne,
        ]
        var out: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &out) == errSecSuccess, let data = out as? Data else {
            return nil
        }
        return String(data: data, encoding: .utf8)
    }

    static func delete(account: String) {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
        ]
        SecItemDelete(query as CFDictionary)
    }
}
