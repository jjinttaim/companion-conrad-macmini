// 맥미니의 앱 창구(pi/companion/appgate)가 주는 자료의 모양. 맥 앱과 같은 /api 를 씁니다.
// 서버가 나중에 항목을 더해도 깨지지 않게, 거의 모든 칸을 선택(optional)으로 둡니다.

import Foundation

struct Hello: Decodable {
    var product: String
    var api: Int?
    var version: String?
    var paired: Bool
    var simulation: Bool?
    var deviceLang: String?
    var pair: String?

    enum CodingKeys: String, CodingKey {
        case product, api, version, paired, simulation, pair
        case deviceLang = "device_lang"
    }
}

struct DeviceInfo: Codable, Identifiable, Hashable {
    var name: String
    var label: String
    var kind: String
    var canCut: Bool
    var threshBps: Double

    var id: String { name }

    enum CodingKeys: String, CodingKey {
        case name, label, kind
        case canCut = "can_cut"
        case threshBps = "thresh_bps"
    }
}

struct GateConfig: Codable {
    var protection: String?
    var input: Bool?
    var deviceLang: String?
    var devices: [DeviceInfo]?
    var simulation: Bool?
    var keepDays: Int?

    enum CodingKeys: String, CodingKey {
        case protection, input, devices, simulation
        case deviceLang = "device_lang"
        case keepDays = "keep_days"
    }
}

struct JudgeInfo: Codable {
    var connected: Bool?
    var firmware: String?
    var channel: Int?
    var signed: Bool?
}

struct PendingInfo: Codable {
    var device: String?
}

struct DeviceState: Codable, Identifiable {
    var name: String
    var label: String?
    var kind: String?
    var canCut: Bool?
    var judgeState: String?
    var bps: Double?
    var threshBps: Double?
    var verdict: String?
    var auditor: String?
    var score: Double?
    var alert: String?
    var lastEvent: String?
    var haEntity: String?
    var haState: String?
    var evidenceBps: Double?

    var id: String { name }

    enum CodingKeys: String, CodingKey {
        case name, label, kind, bps, verdict, auditor, score, alert
        case canCut = "can_cut"
        case judgeState = "judge_state"
        case threshBps = "thresh_bps"
        case lastEvent = "last_event"
        case haEntity = "ha_entity"
        case haState = "ha_state"
        case evidenceBps = "evidence_bps"
    }
}

struct ExecPower: Codable { var state: String?; var action: String?; var device: String?; var brain: String?; var home: String? }
struct AuditPower: Codable { var state: String?; var auditor: String?; var device: String?; var health: String? }
struct JudgePower: Codable { var state: String?; var device: String? }
struct Powers: Codable { var exec: ExecPower?; var audit: AuditPower?; var judge: JudgePower? }

struct Say: Codable {
    var text: String?
    var mood: String?
    var ts: Double?
    var source: String?
}

struct SnapEvent: Codable, Identifiable {
    var ts: Double
    var branch: String
    var device: String?
    var code: String
    var id: String { "\(ts)-\(code)-\(device ?? "")" }
}

struct Snapshot: Codable {
    var v: Int?
    var ts: Double?
    var mode: String?
    var protection: String?
    var judge: JudgeInfo?
    var pending: PendingInfo?
    var devices: [DeviceState]?
    var powers: Powers?
    var say: Say?
    var headline: Say?
    var warnings: [String]?
    var events: [SnapEvent]?
}

struct HealthCodes: Codable {
    var exec: String?
    var audit: String?
    var brain: String?
    var home: String?
}

struct HealthNow: Codable {
    var exec: Bool
    var audit: Bool
    var judge: Bool
}

struct SessionInfo: Codable {
    var name: String?
    var since: Double?
}

struct LiveSample: Codable {
    var ts: Double
    var b: [String: Double]
}

struct AuditDetail: Codable {
    var device: String
    var verdict: String?
    var auditor: String?
    var score: Double?
    var threshold: Double?
    var action: String?
    var latencyMs: Double?
    var numbers: [String: Double]?
    var ts: Double?

    enum CodingKeys: String, CodingKey {
        case device, verdict, auditor, score, threshold, action, numbers, ts
        case latencyMs = "latency_ms"
    }
}

/// 맥미니의 대답 목소리 (Supertonic 3). ready 면 대답을 맥미니가 읽은 소리(WAV)로 받을 수 있음
struct SpeechInfo: Decodable, Equatable {
    var ready: Bool
    var state: String?
    var engine: String?
    var styles: [String]?
    var style: String?
}

struct StateDoc: Decodable {
    var config: GateConfig?
    var state: Snapshot?
    var details: [String: AuditDetail]?
    var health: HealthCodes?
    var live: [LiveSample]?
    var healthNow: HealthNow?
    var session: SessionInfo?
    var serverTime: Double?
    var ai: AIInfo?
    var speech: SpeechInfo?

    enum CodingKeys: String, CodingKey {
        case config, state, details, health, live, session, ai, speech
        case healthNow = "health_now"
        case serverTime = "server_time"
    }
}

/// 대화 기록 한 줄: 사람의 말(said), 캐릭터의 대답(reply), 행정이 한 일(action)
struct TalkItem: Codable, Identifiable, Equatable {
    var ts: Double
    var kind: String
    var text: String?
    var via: String?
    var mood: String?
    var action: String?
    var device: String?
    var n: Int?
    /// 서버가 아직 받았다고 알려 주지 않은, 이 폰에서 방금 보낸 말
    var local: Bool = false

    var id: String { local ? "local-\(ts)" : (n.map { "n\($0)" } ?? "\(ts)-\(kind)") }

    enum CodingKeys: String, CodingKey { case ts, kind, text, via, mood, action, device, n }
}

/// 사건 기록 한 줄
struct LogItem: Codable, Identifiable, Equatable {
    var ts: Double
    var branch: String
    var kind: String
    var code: String
    var device: String?
    var verb: String?
    var ok: Bool?
    var result: String?
    var reason: String?
    var verdict: String?
    var auditor: String?
    var score: Double?
    var threshold: Double?
    var health: String?
    var brain: String?
    var home: String?
    var n: Int?
    var via: String?          // AI 연결 사건: openrouter, chatgpt 등
    var why: String?          // AI 연결 실패 까닭
    var model: String?        // 행정이 모델을 바꿨을 때 새 모델 id

    var id: String { n.map { "n\($0)" } ?? "\(ts)-\(code)-\(device ?? "")" }

    var isCut: Bool { kind == "event" && code.hasPrefix("cut_") && code != "cut_not_possible_no_relay" }

    static let importantCodes: Set<String> = [
        "approval_requested", "approved_by_button", "restored_by_button", "judge_offline",
        "relay_fault_still_transmitting", "judge_pubkey_changed", "judge_log_signature_problem",
        "audit_review", "audit_high_risk", "audit_high_risk_no_relay",
    ]

    var isImportant: Bool {
        isCut || LogItem.importantCodes.contains(code) || kind == "notice" || (kind == "cmd" && verb == "cut")
    }
}

struct Page<T: Decodable>: Decodable {
    var items: [T]
    var more: Bool
}

struct Traffic: Codable {
    var peak: [Double?]
    var avg: [Double?]
}

struct CutMark: Codable, Identifiable {
    var ts: Double
    var device: String
    var code: String
    var id: String { "\(ts)-\(device)" }
}

struct Latency: Codable {
    var bins: [Double]
    var counts: [Double]
}

/// 그래프용 숫자 (/api/stats). 비어 있는 칸(null)은 '모름'이라 0 으로 채우지 않습니다.
struct Stats: Codable {
    var range: String
    var step: Double
    var start: Double
    var end: Double
    var now: Double
    var t: [Double]
    var simulation: Bool?
    var devices: [DeviceInfo]?
    var traffic: [String: Traffic]?
    var score: [String: [Double?]]?
    var auditThreshold: [String: Double?]?
    var counts: [String: [Double?]]?
    var totals: [String: Double]?
    var prevTotals: [String: Double]?
    var health: [String: [Double?]]?
    var uptime: [String: Double?]?
    var latency: Latency?
    var auditors: [String: [Double]]?
    var heat: [[Double]]?
    var cuts: [CutMark]?

    enum CodingKeys: String, CodingKey {
        case range, step, start, end, now, t, simulation, devices, traffic, score, counts, totals, health, uptime,
             latency, auditors, heat, cuts
        case auditThreshold = "audit_threshold"
        case prevTotals = "prev_totals"
    }

    /// 시각을 모두 offset 만큼 옮긴 사본 (데모 자료를 '지금'에 맞출 때)
    func shifted(by offset: Double) -> Stats {
        var s = self
        s.t = t.map { $0 + offset }
        s.start += offset
        s.end += offset
        s.now += offset
        s.cuts = cuts?.map { CutMark(ts: $0.ts + offset, device: $0.device, code: $0.code) }
        return s
    }
}

struct LineEntry: Codable {
    var mood: String
    var en: String
    var ko: String
}

/// 실시간 줄(Server-Sent Events)로 오는 것
/// 행정이 지금 어떤 AI 로 생각하는지 (보기만. AI 연결과 키는 맥 앱과 맥미니의 일)
struct AIInfo: Decodable, Equatable {
    var via: String?                 // openrouter, chatgpt, anthropic, stand_in, demo
    var model: String?
    var state: String?               // connected, failed, forgotten ...
}

enum ServerEvent {
    case config(GateConfig)
    case ai(AIInfo)
    case state(Snapshot)
    case detail(AuditDetail)
    case health(HealthCodes)
    case view([String])
    case talk(TalkItem)
    case log(LogItem)
    case live(LiveSample)
    case resync
    case other(String)

    static func decode(name: String, data: Data) -> ServerEvent {
        let d = JSONDecoder()
        switch name {
        case "config": if let v = try? d.decode(GateConfig.self, from: data) { return .config(v) }
        case "state": if let v = try? d.decode(Snapshot.self, from: data) { return .state(v) }
        case "detail": if let v = try? d.decode(AuditDetail.self, from: data) { return .detail(v) }
        case "health": if let v = try? d.decode(HealthCodes.self, from: data) { return .health(v) }
        case "view":
            struct V: Decodable { var open: [String]? }
            if let v = try? d.decode(V.self, from: data) { return .view(v.open ?? []) }
        case "talk": if let v = try? d.decode(TalkItem.self, from: data) { return .talk(v) }
        case "log": if let v = try? d.decode(LogItem.self, from: data) { return .log(v) }
        case "live": if let v = try? d.decode(LiveSample.self, from: data) { return .live(v) }
        case "ai": if let v = try? d.decode(AIInfo.self, from: data) { return .ai(v) }
        case "resync": return .resync
        default: break
        }
        return .other(name)
    }
}

/// 연결해 둔 CompAnIon (키체인 밖에 두는 부분. 세션 열쇠는 키체인에)
struct PairedGate: Codable, Equatable {
    var addresses: [String]          // "192.168.1.37:8443" 처럼 주소:포트. 앞의 것부터 시도
    var fingerprint: String          // 맥미니 인증서의 SHA-256 (소문자 16진수). 이 값이 다르면 말하지 않음
    var name: String                 // 사람이 알아볼 이름 (QR 의 n)
    var pairedAt: Date
}
