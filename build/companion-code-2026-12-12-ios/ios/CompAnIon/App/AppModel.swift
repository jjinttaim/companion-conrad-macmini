// 앱 전체의 상태 한 곳.
//
// - 설정(언어, 이름, 목소리)은 이 폰의 UserDefaults 에만. 이름은 맥미니로 보내지 않습니다.
// - 연결(주소, 인증서 값)은 UserDefaults, 세션 열쇠는 키체인.
// - 맥미니의 실시간 줄(SSE)을 받아 화면이 쓰는 값으로 옮깁니다. 끊기면 1, 2, 4 ... 20초 간격으로 다시 잇습니다.
// - 이 앱이 맥미니로 보내는 것은 "행정에게 하는 말" 하나뿐입니다.

import Foundation
import Observation
import SwiftUI
import UIKit

enum Tab: String, CaseIterable, Identifiable {
    case home, talk, records, stats, settings
    var id: String { rawValue }
}

enum RecordsPage: String, Hashable {
    case history, log
}

enum LinkState: Equatable {
    case idle                 // 아직 연결 없음
    case connecting
    case live
    case reconnecting
    case stopped(GateError)   // 다시 연결해야 함 (열쇠가 없어졌거나 인증서가 바뀜)
}

/// 회로 그림 위를 지나가는 빛 한 번
struct Pulse: Identifiable {
    let id = UUID()
    let path: String
    let color: String
    let start: Date
}

/// QR 이나 링크로 받은 연결 정보 (companion://pair?v=1&c=코드&a=주소:포트,주소:포트&n=이름)
/// 동의 전에 보내려던 말 (text 가 nil 이면 마이크를 누른 것)
struct PendingSay: Identifiable {
    let id = UUID()
    let text: String?
    let voice: Bool
}

struct PairLink: Equatable, Identifiable {
    var code: String
    var addresses: [String]
    var name: String
    var id: String { code + "|" + addresses.joined(separator: ",") }

    static let defaultPort = 8443

    static func parse(_ text: String) -> PairLink? {
        guard let c = URLComponents(string: text.trimmingCharacters(in: .whitespacesAndNewlines)),
              c.scheme?.lowercased() == "companion", c.host?.lowercased() == "pair" else { return nil }
        var q: [String: String] = [:]
        for item in c.queryItems ?? [] { q[item.name] = item.value ?? "" }
        guard q["v"] == "1", let code = q["c"], PairProof.normalize(code).count >= 8, let a = q["a"] else { return nil }
        let addresses = a.split(separator: ",").compactMap { address(String($0)) }
        guard !addresses.isEmpty else { return nil }
        let name = (q["n"] ?? "").trimmingCharacters(in: .whitespaces)
        return PairLink(code: code, addresses: addresses, name: name.isEmpty ? "CompAnIon" : String(name.prefix(40)))
    }

    /// 사람이 친 주소를 "호스트:포트" 로. 포트가 없으면 8443. 이상한 글자가 있으면 nil.
    static func address(_ raw: String) -> String? {
        var s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        for prefix in ["https://", "http://"] where s.lowercased().hasPrefix(prefix) { s = String(s.dropFirst(prefix.count)) }
        while s.hasSuffix("/") { s.removeLast() }
        guard !s.isEmpty, s.count <= 255 else { return nil }
        let allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-:")
        guard s.unicodeScalars.allSatisfy({ allowed.contains($0) }) else { return nil }
        let parts = s.split(separator: ":", omittingEmptySubsequences: false)
        switch parts.count {
        case 1: return "\(s):\(defaultPort)"
        case 2:
            guard !parts[0].isEmpty, let port = Int(parts[1]), (1...65535).contains(port) else { return nil }
            return "\(parts[0]):\(port)"
        default: return nil
        }
    }
}

@Observable @MainActor
final class AppModel {
    static let shared = AppModel()

    private enum K {
        static let lang = "lang", name = "name", onboarded = "onboarded", speak = "speakReplies",
                   onDevice = "onDeviceSpeech", demo = "demo", gate = "gate", token = "session",
                   aiConsent = "aiConsent", hubVoice = "hubVoice", voiceStyle = "voiceStyle"
    }

    // ------------------------------------------------------------------ 설정
    var lang: String {
        didSet {
            L10n.lang = lang
            defaults.set(lang, forKey: K.lang)
            if demo { useDemo() }            // 데모의 기기 이름과 대사는 언어를 따라감
        }
    }
    var name: String { didSet { defaults.set(name, forKey: K.name) } }
    var onboarded: Bool { didSet { defaults.set(onboarded, forKey: K.onboarded) } }
    var speakReplies: Bool { didSet { defaults.set(speakReplies, forKey: K.speak) } }
    var onDeviceSpeech: Bool { didSet { defaults.set(onDeviceSpeech, forKey: K.onDevice) } }
    /// 대답을 맥미니가 만든 목소리(Supertonic 3)로 읽을지. 맥미니에 모델이 없으면 켜져 있어도 아이폰 목소리로 읽음
    var hubVoice: Bool { didSet { defaults.set(hubVoice, forKey: K.hubVoice) } }
    /// 맥미니 목소리 중 고른 것 (F1..F5, M1..M5)
    var voiceStyle: String { didSet { defaults.set(voiceStyle, forKey: K.voiceStyle) } }
    /// 내 말이 맥미니의 행정 AI 를 거쳐 그곳에 연결된 클라우드 AI 로 갈 수 있다는 것에 동의했는지 (App Review 5.1.2(i)).
    /// 끄면 보기는 되고 말하기만 멈춤
    var aiConsent: Bool { didSet { defaults.set(aiConsent, forKey: K.aiConsent) } }
    /// 동의 전에 말하려 하면 이 값이 생기고, 동의 창이 뜸
    var consentAsk: PendingSay?
    private(set) var demo: Bool { didSet { defaults.set(demo, forKey: K.demo) } }
    private(set) var gate: PairedGate?

    var tab: Tab = .home
    var recordsPage: RecordsPage = .history
    /// 첫 설정을 어느 단계부터 보여 줄지 (연결을 끊은 뒤에는 '연결' 단계부터)
    var setupStart = 0
    /// QR 이나 링크로 막 받은 연결 정보 (화면이 확인 창을 띄움)
    var incomingLink: PairLink?

    // ------------------------------------------------------------------ 맥미니에서 온 지금 상태
    private(set) var link: LinkState = .idle
    private(set) var config: GateConfig?
    private(set) var snap: Snapshot?
    private(set) var details: [String: AuditDetail] = [:]
    private(set) var health: HealthCodes?
    private(set) var healthNow: HealthNow?
    private(set) var live: [LiveSample] = []
    private(set) var viewOpen: [String] = []
    private(set) var talk: [TalkItem] = []
    private(set) var talkMore = false
    private(set) var recentLog: [LogItem] = []
    private(set) var version: String?
    private(set) var ai: AIInfo?
    /// 맥미니의 대답 목소리 상태 (모델이 있는지)
    private(set) var speech: SpeechInfo?
    private(set) var simulation = false
    private(set) var lines: [String: LineEntry] = [:]
    private(set) var pulses: [Pulse] = []
    /// 행정이 생각하는 중 (말을 보내고 대답을 기다림)
    private(set) var thinking = false
    /// 마지막으로 보낸 말이 실패한 까닭
    var sendError: String?
    /// 새 대답이 올 때마다 1 씩 (화면의 진동, 소리)
    private(set) var replyCount = 0
    /// 새로 끊긴 기기가 생길 때마다 1 씩
    private(set) var cutCount = 0

    @ObservationIgnored let voice = VoiceInput()
    @ObservationIgnored let speaker = Speaker()
    @ObservationIgnored private let defaults = UserDefaults.standard
    @ObservationIgnored private(set) var gateway: (any Gateway)?
    @ObservationIgnored private var streamTask: Task<Void, Never>?
    @ObservationIgnored private var thinkingTask: Task<Void, Never>?
    @ObservationIgnored private var replyWaiters: [UUID: CheckedContinuation<String?, Never>] = [:]
    @ObservationIgnored private var speakNextReply = false
    @ObservationIgnored private var active = true

    private init() {
        let d = UserDefaults.standard
        let args = ProcessInfo.processInfo.arguments
        // 화면 찍기 시험용: -uiDemo en|ko 로 켜면 저장된 설정을 무시하고 데모로 바로 시작
        if let i = args.firstIndex(of: "-uiDemo"), i + 1 < args.count {
            lang = args[i + 1] == "ko" ? "ko" : "en"
            name = args[i + 1] == "ko" ? "지우" : "Alex"  // 스토어 화면에 실제 사람 이름이 나오지 않게 흔한 예시 이름
            onboarded = !args.contains("-uiSetup")
            speakReplies = false
            onDeviceSpeech = true
            hubVoice = true
            voiceStyle = "F1"
            aiConsent = args.contains("-uiConsent")
            demo = !args.contains("-uiSetup")
            gate = nil
        } else {
            let systemKo = (Locale.preferredLanguages.first ?? "en").lowercased().hasPrefix("ko")
            lang = d.string(forKey: K.lang) ?? (systemKo ? "ko" : "en")
            name = d.string(forKey: K.name) ?? ""
            onboarded = d.bool(forKey: K.onboarded)
            speakReplies = d.object(forKey: K.speak) as? Bool ?? true
            onDeviceSpeech = d.object(forKey: K.onDevice) as? Bool ?? true
            hubVoice = d.object(forKey: K.hubVoice) as? Bool ?? true
            voiceStyle = d.string(forKey: K.voiceStyle) ?? "F1"
            aiConsent = d.bool(forKey: K.aiConsent)
            demo = d.bool(forKey: K.demo)
            if let data = d.data(forKey: K.gate) { gate = try? JSONDecoder().decode(PairedGate.self, from: data) }
        }
        L10n.lang = lang
        // -uiDemo ko -uiTab talk 처럼 처음 열 탭 (시뮬레이터에서 화면만 찍을 때, 예: iPhone Duo 안쪽 화면)
        if args.contains("-uiDemo"), let j = args.firstIndex(of: "-uiTab"), j + 1 < args.count,
           let t = Tab(rawValue: args[j + 1]) { tab = t }
        if demo {
            gateway = DemoGateway()
        } else if let gate, let token = Keychain.get(account: K.token) {
            gateway = RemoteGateway(gate: gate, token: token)
        }
        if gateway != nil { connect() }
    }

    // ------------------------------------------------------------------ 연결
    var isConnected: Bool { gateway != nil }
    var gateName: String { demo ? L10n.t("demo_name") : (gate?.name ?? "CompAnIon") }
    var addressLabel: String { gateway?.addressLabel ?? "" }

    func connect() {
        streamTask?.cancel()
        guard let gw = gateway else { link = .idle; return }
        link = .connecting
        streamTask = Task { [weak self] in
            var delay: Double = 1
            while !Task.isCancelled {
                do {
                    let hello = try await gw.hello()
                    guard let self else { return }
                    self.version = hello.version
                    self.simulation = hello.simulation ?? false
                    if self.lines.isEmpty, let l = try? await gw.lines() { self.lines = l }
                    let doc = try await gw.state()
                    self.apply(doc)
                    await self.reloadTalk()
                    await self.reloadRecentLog()
                    self.link = .live
                    delay = 1
                    for try await event in gw.events() {
                        self.apply(event)
                    }
                    if Task.isCancelled { return }
                    self.link = .reconnecting
                } catch let e as GateError where e == .notPaired || e == .certificateChanged {
                    self?.link = .stopped(e)
                    return
                } catch {
                    if Task.isCancelled { return }
                    self?.link = .reconnecting
                }
                try? await Task.sleep(nanoseconds: UInt64(delay * 1_000_000_000))
                delay = min(delay * 2, 20)
            }
        }
    }

    func disconnectStream() {
        streamTask?.cancel()
        streamTask = nil
    }

    func scenePhaseChanged(active: Bool) {
        self.active = active
        if active {
            if gateway != nil && streamTask == nil { connect() }
        } else {
            // 뒤로 가면 실시간 줄을 닫음 (배터리). 돌아오면 처음 상태를 다시 받음
            disconnectStream()
            if voice.isListening { voice.cancel() }
        }
    }

    /// 연결 코드로 처음 연결. 성공하면 바로 실시간 줄을 엶.
    func pair(_ link: PairLink) async throws {
        let (gate, token) = try await RemoteGateway.pair(addresses: link.addresses, code: link.code,
                                                         deviceName: UIDevice.current.model, gateName: link.name)
        Keychain.set(token, account: K.token)
        if let data = try? JSONEncoder().encode(gate) { defaults.set(data, forKey: K.gate) }
        self.gate = gate
        demo = false
        reset()
        gateway = RemoteGateway(gate: gate, token: token)
        connect()
    }

    func useDemo() {
        demo = true
        reset()
        gateway = DemoGateway()
        connect()
    }

    /// 이 폰의 연결을 지웁니다 (맥미니에도 알림). 데모면 데모만 끕니다.
    func forget() async {
        disconnectStream()
        if let gw = gateway, !gw.isDemo { await gw.unpair() }
        Keychain.delete(account: K.token)
        defaults.removeObject(forKey: K.gate)
        gate = nil
        demo = false
        gateway = nil
        reset()
        link = .idle
        setupStart = 2
        onboarded = false
        tab = .home
    }

    private func reset() {
        disconnectStream()
        config = nil; snap = nil; details = [:]; health = nil; healthNow = nil
        live = []; viewOpen = []; talk = []; talkMore = false; recentLog = []
        version = nil; simulation = false; lines = [:]; pulses = []; thinking = false; sendError = nil
    }

    func handle(url: URL) {
        guard let l = PairLink.parse(url.absoluteString) else { return }
        incomingLink = l
    }

    // ------------------------------------------------------------------ 받은 것 반영
    private func apply(_ doc: StateDoc) {
        if let c = doc.config { config = c }
        if let s = doc.state { setSnapshot(s) }
        details = doc.details ?? [:]
        health = doc.health
        healthNow = doc.healthNow
        ai = doc.ai
        speech = demo ? nil : doc.speech
        live = doc.live ?? []
    }

    private func setSnapshot(_ s: Snapshot) {
        let before = Set((snap?.devices ?? []).filter { $0.judgeState == "cut" }.map(\.name))
        let after = Set((s.devices ?? []).filter { $0.judgeState == "cut" }.map(\.name))
        let firstLook = snap == nil
        snap = s
        if !firstLook && !after.subtracting(before).isEmpty { cutCount += 1 }
    }

    private func apply(_ event: ServerEvent) {
        switch event {
        case .config(let c): config = c
        case .state(let s): setSnapshot(s)
        case .detail(let d): details[d.device] = d
        case .health(let h): health = h
        case .ai(let a): ai = a
        case .view(let open): viewOpen = open
        case .live(let sample):
            live.append(sample)
            if live.count > 120 { live.removeFirst(live.count - 120) }
            pulse("judge-audit", "judge")
        case .talk(let item): received(item)
        case .log(let item):
            if !recentLog.contains(where: { $0.id == item.id }) {
                recentLog.insert(item, at: 0)
                if recentLog.count > 30 { recentLog.removeLast(recentLog.count - 30) }
            }
            pulses(for: item)
        case .resync:
            Task { [weak self] in
                guard let self, let gw = self.gateway, let doc = try? await gw.state() else { return }
                self.apply(doc)
            }
        case .other: break
        }
    }

    private func received(_ item: TalkItem) {
        if talk.contains(where: { !$0.local && $0.n != nil && $0.n == item.n }) { return }
        switch item.kind {
        case "said":
            pulse("you-exec", "exec")
            if let i = talk.firstIndex(where: { $0.local && $0.kind == "said" && $0.text == item.text }) {
                talk[i] = item
                return
            }
        case "action":
            if let d = item.device, !d.isEmpty { pulse("exec-" + d, "exec") }
            pulse("exec-audit", "exec")
        case "reply":
            thinking = false
            thinkingTask?.cancel()
            replyCount += 1
            if let text = item.text, !text.isEmpty {
                for (_, waiter) in replyWaiters { waiter.resume(returning: text) }
                replyWaiters.removeAll()
                if speakNextReply && speakReplies { readAloud(item, text: text) }
            }
            speakNextReply = false
        default: break
        }
        talk.append(item)
        if talk.count > 300 { talk.removeFirst(talk.count - 300) }
    }

    private func pulses(for item: LogItem) {
        let dev = item.device ?? ""
        switch (item.branch, item.kind) {
        case ("audit", "verdict"):
            pulse("judge-audit", "judge")
            if item.verdict == "review" || item.verdict == "high_risk" { pulse("audit-judge", "audit") }
        case ("judge", _):
            if item.code == "restored_by_button" || item.code == "approved_by_button" { pulse("button-judge", "judge") }
            if !dev.isEmpty { pulse("judge-" + dev, item.isCut ? "block" : "judge") }
        case ("exec", _):
            if !dev.isEmpty { pulse("exec-" + dev, "exec") }
        default: break
        }
    }

    func pulse(_ path: String, _ color: String) {
        let now = Date()
        pulses.removeAll { now.timeIntervalSince($0.start) > 2 }
        if pulses.count < 24 { pulses.append(Pulse(path: path, color: color, start: now)) }
    }

    private func reloadTalk() async {
        guard let gw = gateway, let page = try? await gw.history(before: nil, limit: 40, via: "", query: "") else { return }
        let pending = talk.filter { $0.local }
        talk = page.items.reversed() + pending
        talkMore = page.more
    }

    func loadOlderTalk() async {
        guard let gw = gateway, talkMore, let first = talk.first(where: { !$0.local }) else { return }
        guard let page = try? await gw.history(before: first.ts, limit: 40, via: "", query: "") else { return }
        let known = Set(talk.map(\.id))
        talk.insert(contentsOf: page.items.reversed().filter { !known.contains($0.id) }, at: 0)
        talkMore = page.more
    }

    private func reloadRecentLog() async {
        guard let gw = gateway, let page = try? await gw.log(before: nil, limit: 12, branch: "", device: "", important: false) else { return }
        recentLog = page.items
    }

    // ------------------------------------------------------------------ 말하기
    /// 행정에게 말을 보냅니다. 실패하면 사람이 읽을 까닭을 돌려줍니다.
    @discardableResult
    func say(_ raw: String, voice: Bool) async -> String? {
        let text = raw.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        guard !text.isEmpty else { return L10n.t("err_empty") }
        guard let gw = gateway else { return L10n.t("err_not_paired") }
        guard aiConsent else {
            consentAsk = PendingSay(text: text, voice: voice)
            return nil
        }
        sendError = nil
        let local = TalkItem(ts: Date().timeIntervalSince1970, kind: "said", text: String(text.prefix(500)),
                             via: voice ? "voice" : "phone", mood: nil, action: nil, device: nil, n: nil, local: true)
        talk.append(local)
        thinking = true
        speakNextReply = voice
        pulse("you-exec", "exec")
        thinkingTask?.cancel()
        thinkingTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 30_000_000_000)
            if !Task.isCancelled { self?.thinking = false }
        }
        do {
            try await gw.say(local.text ?? text, voice: voice)
            return nil
        } catch {
            talk.removeAll { $0.id == local.id }
            thinking = false
            speakNextReply = false
            let message = (error as? GateError)?.message ?? L10n.t("err_hub_unreachable")
            sendError = message
            return message
        }
    }

    // ------------------------------------------------------------------ 대답 읽기
    /// 맥미니 목소리를 쓸 수 있는지 (켜 두었고, 맥미니에 모델이 있고, 데모가 아님)
    var usesHubVoice: Bool { hubVoice && !demo && (speech?.ready ?? false) }

    /// 대답 읽기: 맥미니 목소리로 받고, 못 받으면 아이폰 목소리로
    private func readAloud(_ item: TalkItem, text: String) {
        guard usesHubVoice, let n = item.n, let gw = gateway else {
            speaker.speak(text, lang: lang)
            return
        }
        let style = voiceStyle
        speaker.play(lang: lang, fallback: text) { try await gw.speech(reply: n, style: style) }
    }

    /// 설정 화면의 "들어 보기"
    func previewVoice(hub: Bool) {
        let sample = L10n.t("pr_voice_sample")
        guard hub, usesHubVoice, let gw = gateway else {
            speaker.speak(sample, lang: lang)
            return
        }
        let style = voiceStyle, language = lang
        speaker.play(lang: lang, fallback: sample) { try await gw.speechSample(lang: language, style: style) }
    }

    /// 마이크: 듣고, 다 들으면 목소리로 한 말로 보냄. 기기 이름을 힌트로 주면 더 잘 알아들음.
    func startVoice() {
        guard aiConsent else {
            consentAsk = PendingSay(text: nil, voice: true)
            return
        }
        speaker.stop()
        sendError = nil
        let hints = devices.map(\.label) + ["sug_1", "sug_2", "sug_3"].map { L10n.t($0) }
        Task {
            await voice.start(lang: lang, onDeviceOnly: onDeviceSpeech, hints: hints) { [weak self] text in
                Task { await self?.say(text, voice: true) }
            }
        }
    }

    /// 동의 창의 "허용": 기다리던 말을 보내거나 듣기를 시작
    func allowAI() {
        aiConsent = true
        guard let p = consentAsk else { return }
        consentAsk = nil
        if let t = p.text {
            Task { _ = await say(t, voice: p.voice) }
        } else if p.voice {
            startVoice()
        }
    }

    func declineAI() { consentAsk = nil }

    /// 동의 창에 쓸 "지금 연결된 클라우드 AI" 이름. 모르면 nil
    var cloudAIName: String? {
        switch ai?.via ?? "" {
        case "openrouter": return "OpenRouter"
        case "chatgpt": return "ChatGPT"
        case "anthropic": return "Anthropic"
        default: return nil
        }
    }

    /// Siri 와 단축어용: 말을 보내고 대답을 기다립니다 (기본 15초).
    func sayAndWait(_ text: String, timeout: Double = 15) async -> String {
        if gateway == nil { return L10n.t("intent_not_connected") }
        if !aiConsent { return L10n.t("intent_need_consent") }
        if link != .live { connect() }
        // 실시간 줄이 열릴 때까지 잠깐 기다림 (앱이 막 깨어난 경우)
        for _ in 0..<40 where link != .live { try? await Task.sleep(nanoseconds: 100_000_000) }
        if let failure = await say(text, voice: false) { return failure }
        let id = UUID()
        let reply: String? = await withCheckedContinuation { cont in
            replyWaiters[id] = cont
            Task { [weak self] in
                try? await Task.sleep(nanoseconds: UInt64(timeout * 1_000_000_000))
                if let c = self?.replyWaiters.removeValue(forKey: id) { c.resume(returning: nil) }
            }
        }
        return reply ?? L10n.t("intent_no_reply")
    }

    // ------------------------------------------------------------------ 기록, 그래프 (화면이 직접 부름)
    func history(before: Double?, via: String, query: String) async throws -> Page<TalkItem> {
        guard let gw = gateway else { throw GateError.notPaired }
        return try await gw.history(before: before, limit: 60, via: via, query: query)
    }

    func log(before: Double?, branch: String, device: String, important: Bool) async throws -> Page<LogItem> {
        guard let gw = gateway else { throw GateError.notPaired }
        return try await gw.log(before: before, limit: 60, branch: branch, device: device, important: important)
    }

    func stats(range: String, device: String) async throws -> Stats {
        guard let gw = gateway else { throw GateError.notPaired }
        return try await gw.stats(range: range, device: device)
    }

    // ------------------------------------------------------------------ 화면이 쓰는 값
    var devices: [DeviceInfo] {
        if let d = config?.devices, !d.isEmpty { return d }
        return (snap?.devices ?? []).map {
            DeviceInfo(name: $0.name, label: $0.label ?? $0.name, kind: $0.kind ?? "other", canCut: $0.canCut ?? false,
                       threshBps: $0.threshBps ?? 0)
        }
    }

    func label(of name: String?) -> String {
        guard let name, !name.isEmpty else { return "" }
        return devices.first { $0.name == name }?.label ?? snap?.devices?.first { $0.name == name }?.label ?? name
    }

    func state(of name: String) -> DeviceState? { snap?.devices?.first { $0.name == name } }

    var mode: String { snap?.mode ?? "calm" }
    var cutDevices: [DeviceState] { (snap?.devices ?? []).filter { $0.judgeState == "cut" } }
    var pendingDevice: String? { snap?.pending?.device }
    var typingAllowed: Bool { config?.input ?? true }

    /// 맥 앱의 headlineNow 와 같은 규칙: 차단 > 버튼 기다림 > 주의 > 행정의 마지막 말
    var headline: (text: String, source: String) {
        guard let st = snap else { return ("", "") }
        let devs = st.devices ?? []
        switch st.mode {
        case "blocked":
            let d = devs.last { $0.judgeState == "cut" }
            let code = (d?.lastEvent ?? "").hasPrefix("cut_") ? d!.lastEvent! : "cut_by_pi_request"
            return (lineFor(code: code, device: d?.name), "block")
        case "asking":
            if let p = st.pending?.device { return (lineFor(code: "approval_requested", device: p), "judge") }
        case "alert":
            if let a = devs.first(where: { !($0.alert ?? "").isEmpty }) { return (lineFor(code: a.alert!, device: a.name), "judge") }
            let flagged = devs.filter { ($0.verdict ?? "normal") != "normal" }
            if let j = flagged.first(where: { $0.verdict == "high_risk" }) ?? flagged.first {
                let code = j.verdict == "high_risk" ? ((j.canCut ?? false) ? "audit_high_risk" : "audit_high_risk_no_relay") : "audit_review"
                return (lineFor(code: code, device: j.name), "audit")
            }
            if let w = st.warnings?.first {
                return (lineFor(code: (st.warnings ?? []).contains("judge_offline") ? "judge_offline" : w, device: nil), "hub")
            }
        default: break
        }
        if let text = st.headline?.text, !text.isEmpty { return (text, st.headline?.source ?? "exec") }
        return (L10n.t("nothing_to_report"), "")
    }

    /// 사건 기록 한 줄을 문장으로 (AI 연결 사건의 길, 까닭, 모델까지)
    func lineFor(_ item: LogItem) -> String {
        lineFor(code: item.code, device: item.device, health: item.health, brain: item.brain,
                via: item.via, why: item.why, aiModel: item.model)
    }

    /// 사건 코드를 사람이 읽을 문장으로 (맥 앱의 lineFor 와 같음)
    func lineFor(code raw: String, device: String?, health: String? = nil, brain: String? = nil,
                 via: String? = nil, why: String? = nil, aiModel: String? = nil) -> String {
        let code = AppModel.normalize(code: raw, known: lines.isEmpty ? AppModel.bundledLines : lines)
        let label = self.label(of: device)
        let dev = label.isEmpty ? (lang == "ko" ? "기기" : "A device") : label
        if let l = lines[code] ?? AppModel.bundledLines[code] {
            var s = lang == "ko" ? L10n.josa(l.ko, dev) : l.en
            s = s.replacingOccurrences(of: "{dev}", with: dev)
            return s
        }
        let vars = ["dev": label.isEmpty ? (lang == "ko" ? "기기" : "the device") : label, "code": raw,
                    "health": health.map { L10n.t(or: "health_" + $0, $0) } ?? "",
                    "brain": brain.map { L10n.t(or: "brain_" + $0, $0) } ?? "",
                    "why": why.map { L10n.t(or: "ai_why_" + $0, L10n.t(or: "ai_why_error", $0)) } ?? "",
                    "via": via.map { L10n.t(or: "pr_ai_via_" + $0, $0) } ?? "",
                    "model": aiModel ?? ""]
        if L10n.raw("c_" + raw) != nil { return L10n.t("c_" + raw, vars) }
        return raw.replacingOccurrences(of: "_", with: " ")
    }

    /// 맥 앱의 normCode 와 같음: 비슷한 코드 여럿을 대사표의 한 열쇠로
    nonisolated static func normalize(code: String, known: [String: LineEntry] = bundledLines) -> String {
        for p in ["ap_moved", "device_on_foreign_ap", "following_ch"] where code.hasPrefix(p) {
            return p == "following_ch" ? "ap_moved" : p
        }
        if code.hasPrefix("cut_") && known[code] == nil { return "cut_by_pi_request" }
        if code.hasPrefix("would_cut_") { return "would_cut_unapproved_upload" }
        if code.hasPrefix("alert_") { return "alert_unapproved_upload" }
        return code
    }

    /// 앱에 들어 있는 대사표 (맥미니가 주기 전에도 문장을 만들 수 있게)
    nonisolated static let bundledLines: [String: LineEntry] = {
        guard let url = Bundle.main.url(forResource: "lines", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let table = try? JSONDecoder().decode([String: LineEntry].self, from: data) else { return [:] }
        return table
    }()

    func moodOf(code: String) -> String {
        let code = AppModel.normalize(code: code)
        return (lines[code] ?? AppModel.bundledLines[code])?.mood ?? ""
    }

    /// 얼굴 표정: 듣는 중 > 말하는 중 > 집 상태
    var faceMood: FaceMood {
        if voice.isListening { return .listening }
        if speaker.isSpeaking { return .speaking }
        if thinking { return .thinking }
        switch mode {
        case "blocked": return .blocked
        case "asking": return .asking
        case "alert": return .alert
        default: return .calm
        }
    }

    var greeting: String {
        name.trimmingCharacters(in: .whitespaces).isEmpty ? L10n.t("su_hello_anon") : L10n.t("su_hello", ["name": name])
    }
}
