// 맥미니의 앱 창구와 말하는 길. 진짜(RemoteGateway, HTTPS)와 데모(DemoGateway, 이 폰 안의 흉내) 두 가지가 있습니다.
// 둘 다 같은 일만 합니다: 보기와 행정에게 말하기. 감사 설정, 판사 칩 명령, 되살리기는 이 목록에 없습니다.

import Foundation

enum GateError: Error, Equatable {
    case notPaired                       // 맥미니가 이 폰의 열쇠를 모름 (코드가 바뀌었거나 연결을 끊음)
    case certificateChanged              // 맥미니의 인증서가 연결할 때와 다름 → 아무것도 보내지 않음
    case unreachable                     // 어느 주소에도 닿지 않음
    case wrongCode                       // 연결 코드가 틀림 (또는 중간에 다른 기계가 끼어 있음)
    case tooManyTries(Int)               // 너무 많이 틀림. n 초 뒤에
    case serverProofMismatch             // 맥미니가 돌려준 서명이 맞지 않음 → 연결을 저장하지 않음
    case notCompanion                    // 그 주소에 있는 것이 CompAnIon 이 아님
    case server(String, Int)             // 서버가 거절 (코드, HTTP 상태)
    case badResponse

    var messageKey: String {
        switch self {
        case .notPaired: return "err_not_paired"
        case .certificateChanged: return "err_cert_changed"
        case .unreachable: return "err_unreachable"
        case .wrongCode: return "su_pair_wrong"
        case .tooManyTries: return "su_pair_many"
        case .serverProofMismatch: return "err_server_proof"
        case .notCompanion: return "err_not_companion"
        case .server(let code, _): return "err_" + code
        case .badResponse: return "err_generic"
        }
    }

    var message: String {
        switch self {
        case .tooManyTries(let n): return L10n.t("su_pair_many", ["n": String(n)])
        case .server(let code, _): return L10n.t(or: "err_" + code, L10n.t("err_generic"))
        default: return L10n.t(messageKey)
        }
    }
}

protocol Gateway: AnyObject, Sendable {
    var isDemo: Bool { get }
    var addressLabel: String { get }
    func hello() async throws -> Hello
    func state() async throws -> StateDoc
    func history(before: Double?, limit: Int, via: String, query: String) async throws -> Page<TalkItem>
    func log(before: Double?, limit: Int, branch: String, device: String, important: Bool) async throws -> Page<LogItem>
    func stats(range: String, device: String) async throws -> Stats
    func lines() async throws -> [String: LineEntry]
    func say(_ text: String, voice: Bool) async throws
    /// 맥미니가 읽은 대답 소리 (WAV). 대답 번호만 보내므로 아무 글이나 읽게 할 수는 없음
    func speech(reply n: Int, style: String) async throws -> Data
    /// 목소리 고르기용 정해진 인사말을 그 목소리로
    func speechSample(lang: String, style: String) async throws -> Data
    /// 실시간 줄. 끊기면 오류로 끝납니다 (다시 잇는 것은 부르는 쪽)
    func events() -> AsyncThrowingStream<ServerEvent, Error>
    func unpair() async
}
