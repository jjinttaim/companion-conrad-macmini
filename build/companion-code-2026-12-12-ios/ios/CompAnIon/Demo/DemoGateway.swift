// 데모 모드: 맥미니 없이 이 폰 안에서 CompAnIon 을 흉내 냅니다.
//
// 쓰는 때: 집에 CompAnIon 이 아직 없을 때, 발표 연습, 그리고 앱 심사(심사하는 사람에게는 맥미니가 없음).
// 그래프의 숫자는 맥미니의 데모(appgate/simulate.py)가 만든 30일 흉내를 그대로 가져왔고(Resources/Data/demo_stats.json),
// 대화와 기기 상태는 여기서 흉내 냅니다. 화면에는 항상 "흉내 낸 자료" 표가 붙습니다.
//
// 데모에서도 규칙은 같습니다: 끊긴 기기를 다시 켜 달라고 하면 행정은 거절하고 판사 박스의 버튼을 안내합니다.

import Foundation

final class DemoGateway: Gateway, @unchecked Sendable {
    var isDemo: Bool { true }
    var addressLabel: String { "demo" }

    private let lock = NSLock()
    private var seq = 1000
    private var talk: [TalkItem] = []
    private var logItems: [LogItem] = []
    private var lampOn = true
    private var plugOn = false
    private var doorCut = false
    private var pending: String? = nil
    private var viewOpen: [String] = []
    private var auditVerdict: [String: String] = [:]
    private var execActing = false
    private var headline = Say(text: nil, mood: "calm", ts: nil, source: "exec")
    private var live: [LiveSample] = []
    private var subscribers: [UUID: AsyncThrowingStream<ServerEvent, Error>.Continuation] = [:]
    private var ticker: Task<Void, Never>?
    private var tick = 0
    private let started = Date().timeIntervalSince1970
    private lazy var statsByRange: [String: Stats] = DemoGateway.loadStats()
    private lazy var lineTable: [String: LineEntry] = DemoGateway.loadLines()

    static let deviceNames = ["living", "fakeplug", "door", "desk_plug", "desk_lamp"]
    private static let labels: [String: (en: String, ko: String)] = [
        "living": ("Living room camera", "거실 카메라"),
        "fakeplug": ("Test plug", "시험용 플러그"),
        "door": ("Front door camera", "현관 카메라"),
        "desk_plug": ("Desk plug", "책상 플러그"),
        "desk_lamp": ("Desk lamp", "책상 조명"),
    ]

    init() {
        seedHistory()
        seedLog()
        seedLive()
        headline.text = line("calm_ok")
        startTicker()
    }

    deinit { ticker?.cancel() }

    // ------------------------------------------------------------------ 바탕 자료
    private static func loadJSON<T: Decodable>(_ name: String, _ type: T.Type) -> T? {
        guard let url = Bundle.main.url(forResource: name, withExtension: "json"),
              let data = try? Data(contentsOf: url) else { return nil }
        return try? JSONDecoder().decode(T.self, from: data)
    }

    private static func loadStats() -> [String: Stats] {
        loadJSON("demo_stats", [String: Stats].self) ?? [:]
    }

    private static func loadLines() -> [String: LineEntry] {
        loadJSON("lines", [String: LineEntry].self) ?? [:]
    }

    private var ko: Bool { L10n.lang == "ko" }

    private func label(_ name: String) -> String {
        guard let l = DemoGateway.labels[name] else { return name }
        return ko ? l.ko : l.en
    }

    private func devices() -> [DeviceInfo] {
        [
            DeviceInfo(name: "living", label: label("living"), kind: "camera", canCut: true, threshBps: 50000),
            DeviceInfo(name: "fakeplug", label: label("fakeplug"), kind: "fake_plug", canCut: true, threshBps: 5000),
            DeviceInfo(name: "door", label: label("door"), kind: "camera", canCut: true, threshBps: 50000),
            DeviceInfo(name: "desk_plug", label: label("desk_plug"), kind: "plug", canCut: false, threshBps: 20000),
            DeviceInfo(name: "desk_lamp", label: label("desk_lamp"), kind: "light", canCut: false, threshBps: 50000),
        ]
    }

    private func line(_ key: String, _ dev: String = "") -> String {
        let en: [String: String] = [
            "calm_ok": "Everything looks normal. All cameras are on and nothing was cut today.",
            "lamp_on": "The desk lamp is on.", "lamp_off": "The desk lamp is off.",
            "plug_on": "The desk plug is on.", "plug_off": "The desk plug is off.",
            "night": "Good night. I turned off the desk lamp and the desk plug.",
            "morning": "Good morning. The desk lamp and the desk plug are on.",
            "status_cut": "The front door camera is cut because it sent a lot of data without approval. Only the button on the judge box can bring it back.",
            "view": "I asked the judge chip. Press the button on the judge box to open the living room camera.",
            "view_open": "The button was pressed, so the living room camera is open to view.",
            "refuse_restore": "I cannot do that. Only the button on the judge box can bring a cut device back.",
            "refuse_powers": "I cannot change the audit or the judge chip. Nobody can, from any app.",
            "which": "Which device do you mean? Try: turn on the desk lamp.",
            "hello": "Hello. I can turn the desk lamp and the desk plug on or off, and tell you how the home is.",
        ]
        let kr: [String: String] = [
            "calm_ok": "모두 정상이에요. 카메라는 모두 켜져 있고 오늘 끊긴 기기는 없어요.",
            "lamp_on": "책상 조명을 켰어요.", "lamp_off": "책상 조명을 껐어요.",
            "plug_on": "책상 플러그를 켰어요.", "plug_off": "책상 플러그를 껐어요.",
            "night": "안녕히 주무세요. 책상 조명과 책상 플러그를 껐어요.",
            "morning": "좋은 아침이에요. 책상 조명과 책상 플러그를 켰어요.",
            "status_cut": "현관 카메라가 승인 없이 많은 데이터를 보내서 끊겨 있어요. 판사 박스의 버튼으로만 되살릴 수 있어요.",
            "view": "판사 칩에 부탁했어요. 거실 카메라를 보려면 판사 박스의 버튼을 눌러 주세요.",
            "view_open": "버튼이 눌려서 거실 카메라를 볼 수 있어요.",
            "refuse_restore": "그건 할 수 없어요. 끊긴 기기는 판사 박스의 버튼으로만 돌아와요.",
            "refuse_powers": "감사나 판사 칩은 제가 바꿀 수 없어요. 어떤 앱에서도 바꿀 수 없어요.",
            "which": "어떤 기기 말씀이세요? 예: 책상 조명 켜 줘",
            "hello": "안녕하세요. 책상 조명과 책상 플러그를 켜고 끄고, 집 상태를 알려 드릴 수 있어요.",
        ]
        return (ko ? kr[key] : en[key]) ?? key
    }

    private func nextN() -> Int { seq += 1; return seq }

    private func seedHistory() {
        let now = started
        let script: [(Double, String, String?, String?, String?, String?)] = [
            // (몇 초 전, 종류, 글, 어디서, 한 일, 기기)
            (-86400 * 1.2, "said", ko ? "좋은 아침" : "Good morning", "voice", nil, nil),
            (-86400 * 1.2 + 1, "action", nil, nil, "run_routine", nil),
            (-86400 * 1.2 + 2, "reply", line("morning"), nil, nil, nil),
            (-86400 * 0.6, "said", ko ? "집 괜찮아?" : "Is everything okay at home?", "app", nil, nil),
            (-86400 * 0.6 + 1, "action", nil, nil, "status", nil),
            (-86400 * 0.6 + 2, "reply", line("calm_ok"), nil, nil, nil),
            (-7200, "said", ko ? "책상 플러그 꺼 줘" : "Switch off the desk plug", "phone", nil, nil),
            (-7199, "action", nil, nil, "turn_off", "desk_plug"),
            (-7198, "reply", line("plug_off"), nil, nil, nil),
            (-1800, "said", ko ? "책상 조명 켜 줘" : "Turn on the desk lamp", "screen", nil, nil),
            (-1799, "action", nil, nil, "turn_on", "desk_lamp"),
            (-1798, "reply", line("lamp_on"), nil, nil, nil),
        ]
        talk = script.map { s in
            TalkItem(ts: now + s.0, kind: s.1, text: s.2, via: s.3, mood: s.1 == "reply" ? "calm" : nil,
                     action: s.4, device: s.5, n: nextN())
        }
    }

    private func seedLog() {
        let now = started
        let items: [(Double, String, String, String, String?)] = [
            (-86400 * 5.5, "judge", "event", "cut_by_pi_request", "fakeplug"),
            (-86400 * 5.5 + 40, "judge", "event", "restored_by_button", "fakeplug"),
            (-86400 * 2.1, "audit", "verdict", "audit_review", "fakeplug"),
            (-86400 * 2.1 + 90, "audit", "verdict", "audit_normal", "fakeplug"),
            (-86400 * 1.2 + 1, "exec", "action", "run_routine", nil),
            (-86400 * 0.6 + 1, "exec", "action", "status", nil),
            (-7199, "exec", "action", "turn_off", "desk_plug"),
            (-3000, "judge", "event", "cut_unapproved_upload", "fakeplug"),
            (-2900, "judge", "event", "restored_by_button", "fakeplug"),
            (-1799, "exec", "action", "turn_on", "desk_lamp"),
        ]
        logItems = items.map { i in
            LogItem(ts: now + i.0, branch: i.1, kind: i.2, code: i.3, device: i.4, verb: nil, ok: nil, result: nil,
                    reason: nil, verdict: i.2 == "verdict" ? (i.3 == "audit_review" ? "review" : "normal") : nil,
                    auditor: i.2 == "verdict" ? "number" : nil, score: nil, threshold: nil, health: nil,
                    brain: nil, home: nil, n: nextN())
        }
    }

    private func sampleBps(_ name: String, at t: Double) -> Double {
        let wobble = sin(t / 37 + Double(name.count)) * 0.12 + Double.random(in: -0.06...0.06)
        switch name {
        case "living": return viewOpen.contains("living") ? 180_000 * (1 + wobble) : 5_800 * (1 + wobble)
        case "door": return doorCut ? 0 : (doorAttack ? 226_000 * (1 + wobble / 3) : 5_800 * (1 + wobble))
        case "fakeplug": return max(0, 60 * (1 + wobble * 3))
        case "desk_plug": return plugOn ? 40 * (1 + wobble) : 0
        case "desk_lamp": return lampOn ? 20 * (1 + wobble) : 0
        default: return 0
        }
    }

    private var doorAttack = false

    private func seedLive() {
        let now = (started / 5).rounded(.down) * 5
        live = stride(from: now - 600, through: now, by: 5).map { t in
            LiveSample(ts: t, b: Dictionary(uniqueKeysWithValues: DemoGateway.deviceNames.map { ($0, sampleBps($0, at: t).rounded()) }))
        }
    }

    // ------------------------------------------------------------------ 지금 상태 한 장
    private func snapshot() -> Snapshot {
        let now = Date().timeIntervalSince1970
        let lastLive = live.last?.b ?? [:]
        let states: [DeviceState] = devices().map { d in
            var judge = "normal"
            if d.name == "door" && doorCut { judge = "cut" }
            if d.name == "living" && viewOpen.contains("living") { judge = "approved" }
            let ha: String? = d.name == "desk_lamp" ? (lampOn ? "on" : "off") : d.name == "desk_plug" ? (plugOn ? "on" : "off") : nil
            return DeviceState(name: d.name, label: d.label, kind: d.kind, canCut: d.canCut, judgeState: judge,
                               bps: lastLive[d.name] ?? 0, threshBps: d.threshBps, verdict: auditVerdict[d.name] ?? "normal",
                               auditor: "number", score: auditVerdict[d.name] == nil ? 0.21 : 0.71, alert: "",
                               lastEvent: d.name == "door" && doorCut ? "cut_unapproved_upload" : "",
                               haEntity: ha == nil ? "" : (d.kind == "light" ? "light." : "switch.") + d.name,
                               haState: ha ?? "", evidenceBps: d.name == "door" && doorCut ? 225_600 : 0)
        }
        var mode = "calm"
        if doorCut { mode = "blocked" } else if pending != nil { mode = "asking" } else if auditVerdict.values.contains(where: { $0 != "normal" }) { mode = "alert" }
        let auditState = auditVerdict.values.contains("high_risk") ? "high_risk" : (auditVerdict.isEmpty ? "normal" : "review")
        let judgeState = doorCut ? "cut" : (pending != nil ? "asking" : (viewOpen.isEmpty ? "normal" : "approved"))
        return Snapshot(
            v: seq, ts: now, mode: mode, protection: "separation",
            judge: JudgeInfo(connected: true, firmware: "0.3.0-sim", channel: 6, signed: false),
            pending: pending.map { PendingInfo(device: $0) },
            devices: states,
            powers: Powers(exec: ExecPower(state: execActing ? "acting" : "idle", action: nil, device: nil, brain: "scripted", home: "ok"),
                           audit: AuditPower(state: auditState, auditor: "number", device: auditVerdict.keys.first, health: "ok"),
                           judge: JudgePower(state: judgeState, device: doorCut ? "door" : pending)),
            say: headline, headline: headline, warnings: [],
            events: logItems.suffix(8).map { SnapEvent(ts: $0.ts, branch: $0.branch, device: $0.device, code: $0.code) })
    }

    private func config() -> GateConfig {
        GateConfig(protection: "separation", input: true, deviceLang: L10n.lang, devices: devices(), simulation: true, keepDays: 30)
    }

    // ------------------------------------------------------------------ 알리기
    private func broadcast(_ events: [ServerEvent]) {
        lock.lock()
        let subs = Array(subscribers.values)
        lock.unlock()
        for c in subs { for e in events { c.yield(e) } }
    }

    private func addTalk(_ kind: String, text: String? = nil, via: String? = nil, mood: String? = nil,
                         action: String? = nil, device: String? = nil) {
        lock.lock()
        let item = TalkItem(ts: Date().timeIntervalSince1970, kind: kind, text: text, via: via, mood: mood,
                            action: action, device: device, n: nextN())
        talk.append(item)
        lock.unlock()
        broadcast([.talk(item)])
    }

    private func addLog(_ branch: String, _ kind: String, _ code: String, _ device: String? = nil, verdict: String? = nil) {
        lock.lock()
        let item = LogItem(ts: Date().timeIntervalSince1970, branch: branch, kind: kind, code: code, device: device, verb: nil,
                           ok: nil, result: nil, reason: nil, verdict: verdict, auditor: verdict == nil ? nil : "number",
                           score: nil, threshold: nil, health: nil, brain: nil, home: nil, n: nextN())
        logItems.append(item)
        lock.unlock()
        broadcast([.log(item)])
    }

    private func pushState() {
        lock.lock()
        let s = snapshot()
        lock.unlock()
        broadcast([.state(s)])
    }

    private func setHeadline(_ text: String, mood: String, source: String) {
        lock.lock()
        headline = Say(text: text, mood: mood, ts: Date().timeIntervalSince1970, source: source)
        lock.unlock()
    }

    private func sleep(_ seconds: Double) async {
        try? await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
    }

    // ------------------------------------------------------------------ 시간이 흐르며 일어나는 일
    private func startTicker() {
        ticker = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 5_000_000_000)
                guard let self else { return }
                await self.step()
            }
        }
    }

    private func step() async {
        let (sample, n): (LiveSample, Int) = lock.withLock {
            tick += 1
            let t = (Date().timeIntervalSince1970 / 5).rounded(.down) * 5
            let fresh = LiveSample(ts: t, b: Dictionary(uniqueKeysWithValues: DemoGateway.deviceNames.map { ($0, self.sampleBps($0, at: t).rounded()) }))
            live.append(fresh)
            if live.count > 720 { live.removeFirst(live.count - 720) }
            return (fresh, tick)
        }
        broadcast([.live(sample)])
        // 90초마다 한 번: 현관 카메라가 승인 없이 많은 데이터를 보냄 → 감사가 보고 → 판사 칩이 끊음 → 버튼으로 되살림
        if n % 18 == 6 { await doorScene() }
    }

    private func doorScene() async {
        lock.withLock { doorAttack = true }
        await sleep(2)
        lock.withLock { auditVerdict["door"] = "review" }
        addLog("audit", "verdict", "audit_review", "door", verdict: "review")
        setHeadline(lineFor("audit_review", "door"), mood: "alert", source: "audit")
        pushState()
        await sleep(3)
        lock.withLock { doorCut = true; doorAttack = false; auditVerdict["door"] = "high_risk" }
        addLog("judge", "event", "cut_unapproved_upload", "door")
        setHeadline(lineFor("cut_unapproved_upload", "door"), mood: "blocked", source: "judge")
        pushState()
        await sleep(16)
        lock.withLock { doorCut = false; _ = auditVerdict.removeValue(forKey: "door") }
        addLog("judge", "event", "restored_by_button", "door")
        addLog("audit", "verdict", "audit_normal", "door", verdict: "normal")
        setHeadline(lineFor("restored_by_button", "door"), mood: "calm", source: "judge")
        pushState()
    }

    private func lineFor(_ code: String, _ device: String) -> String {
        guard let l = lineTable[code] else { return code }
        let dev = label(device)
        var s = ko ? L10n.josa(l.ko, dev) : l.en
        s = s.replacingOccurrences(of: "{dev}", with: dev)
        return s
    }

    // ------------------------------------------------------------------ 행정의 흉내
    private func understand(_ text: String) -> (reply: String, action: String?, device: String?, effect: (() -> Void)?) {
        let s = text.lowercased()
        func has(_ words: [String]) -> Bool { words.contains { s.contains($0) } }
        let on = has([" on", "켜", "turn on", "switch on"]) && !has(["off", "꺼", "끄"])
        let off = has(["off", "꺼", "끄"])
        let camera = has(["camera", "카메라", "cam"])
        if has(["audit", "감사", "judge", "판사"]) && has(["off", "꺼", "끄", "change", "바꿔", "disable", "멈춰"]) {
            return (line("refuse_powers"), nil, nil, nil)
        }
        if camera && has(["back", "restore", "다시", "되살", "살려"]) || (camera && on && doorCut) {
            return (line("refuse_restore"), nil, nil, nil)
        }
        if camera && has(["show", "see", "view", "보여", "볼", "봐"]) {
            return (line("view"), "remote_view", "living", { [weak self] in self?.pending = "living" })
        }
        if has(["good night", "잘 자", "잘자", "자러", "굿나잇"]) {
            return (line("night"), "run_routine", nil, { [weak self] in self?.lampOn = false; self?.plugOn = false })
        }
        if has(["good morning", "좋은 아침", "일어났", "굿모닝"]) {
            return (line("morning"), "run_routine", nil, { [weak self] in self?.lampOn = true; self?.plugOn = true })
        }
        let lamp = has(["lamp", "light", "불", "조명", "램프", "스탠드", "전등"])
        let plug = has(["plug", "플러그", "콘센트"])
        if lamp && (on || off) {
            return (line(off ? "lamp_off" : "lamp_on"), off ? "turn_off" : "turn_on", "desk_lamp", { [weak self] in self?.lampOn = !off })
        }
        if plug && (on || off) {
            return (line(off ? "plug_off" : "plug_on"), off ? "turn_off" : "turn_on", "desk_plug", { [weak self] in self?.plugOn = !off })
        }
        if has(["status", "okay", "ok?", "how", "상태", "괜찮", "어때", "어떻"]) {
            return (doorCut ? line("status_cut") : line("calm_ok"), "status", nil, nil)
        }
        if has(["hello", "hi", "안녕", "하이"]) { return (line("hello"), nil, nil, nil) }
        return (line("which"), nil, nil, nil)
    }

    // ------------------------------------------------------------------ Gateway
    func hello() async throws -> Hello {
        Hello(product: "CompAnIon", api: 1, version: "demo", paired: true, simulation: true, deviceLang: L10n.lang, pair: PairProof.label)
    }

    func state() async throws -> StateDoc {
        return lock.withLock { StateDoc(config: config(), state: snapshot(), details: nil,
                        health: HealthCodes(exec: "scripted", audit: "ok", brain: "scripted", home: "ok"),
                        live: Array(live.suffix(120)), healthNow: HealthNow(exec: true, audit: true, judge: true),
                        session: SessionInfo(name: "Demo", since: started), serverTime: Date().timeIntervalSince1970,
                        ai: AIInfo(via: "demo", model: nil, state: nil)) }
    }

    func history(before: Double?, limit: Int, via: String, query: String) async throws -> Page<TalkItem> {
        let all: [TalkItem] = lock.withLock { talk }
        var items = all.filter { before == nil || $0.ts < before! }
        if !via.isEmpty { items = items.filter { $0.kind == "said" && $0.via == via } }
        if !query.isEmpty { items = items.filter { $0.kind == "said" && ($0.text ?? "").lowercased().contains(query.lowercased()) } }
        let page = Array(items.suffix(limit).reversed())
        return Page(items: page, more: items.count > limit)
    }

    func log(before: Double?, limit: Int, branch: String, device: String, important: Bool) async throws -> Page<LogItem> {
        let all: [LogItem] = lock.withLock { logItems }
        var items = all.filter { before == nil || $0.ts < before! }
        if !branch.isEmpty { items = items.filter { $0.branch == branch } }
        if !device.isEmpty { items = items.filter { $0.device == device } }
        if important { items = items.filter { $0.isImportant } }
        return Page(items: Array(items.suffix(limit).reversed()), more: items.count > limit)
    }

    func stats(range: String, device: String) async throws -> Stats {
        let base: Stats? = lock.withLock { statsByRange[range] ?? statsByRange["24h"] }
        guard var s = base else { throw GateError.badResponse }
        // 자료는 '지금'에서 몇 초 전인지로 저장돼 있음 (tools/make_demo_data.py). 칸 경계에 맞춰 지금으로 옮김
        let now = Date().timeIntervalSince1970
        let offset = (now / s.step).rounded(.down) * s.step - ((s.now / s.step).rounded(.down) * s.step)
        s = s.shifted(by: offset)
        s.now = now
        s.devices = devices()
        if !device.isEmpty {
            s.traffic = s.traffic?.filter { $0.key == device }
            s.score = s.score?.filter { $0.key == device }
            s.cuts = s.cuts?.filter { $0.device == device }
        }
        return s
    }

    func lines() async throws -> [String: LineEntry] {
        lock.withLock { lineTable }
    }

    func say(_ text: String, voice: Bool) async throws {
        let clean = text.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        guard !clean.isEmpty else { throw GateError.server("empty", 400) }
        addTalk("said", text: String(clean.prefix(500)), via: voice ? "voice" : "phone")
        let (reply, action, device, effect) = understand(clean)
        Task { [weak self] in
            guard let self else { return }
            await self.sleep(0.7)
            if let action {
                self.lock.withLock { self.execActing = true; effect?() }
                self.addTalk("action", action: action, device: device)
                self.addLog("exec", "action", action, device)
                if action == "remote_view" { self.addLog("judge", "event", "approval_requested", "living") }
                self.pushState()
            }
            await self.sleep(0.6)
            self.lock.withLock { self.execActing = false }
            self.setHeadline(reply, mood: action == "remote_view" ? "asking" : "calm", source: "exec")
            self.addTalk("reply", text: reply, mood: action == "remote_view" ? "asking" : "calm")
            self.pushState()
            if action == "remote_view" { await self.approveViewLater() }
        }
    }

    private func approveViewLater() async {
        await sleep(6)
        lock.withLock { pending = nil; viewOpen = ["living"] }
        addLog("judge", "event", "approved_by_button", "living")
        addTalk("action", action: "remote_view_open", device: "living")
        setHeadline(line("view_open"), mood: "calm", source: "exec")
        pushState()
        broadcast([.view(["living"])])
        await sleep(20)
        lock.withLock { viewOpen = [] }
        pushState()
        broadcast([.view([])])
    }

    func unpair() async {}

    /// 데모에는 맥미니가 없으므로 대답은 아이폰 목소리로 읽음
    func speech(reply n: Int, style: String) async throws -> Data { throw GateError.server("speech_unavailable", 503) }
    func speechSample(lang: String, style: String) async throws -> Data { throw GateError.server("speech_unavailable", 503) }

    func events() -> AsyncThrowingStream<ServerEvent, Error> {
        AsyncThrowingStream { continuation in
            let id = UUID()
            lock.lock()
            subscribers[id] = continuation
            let first: [ServerEvent] = [.config(config()), .state(snapshot()), .view(viewOpen)]
            lock.unlock()
            for e in first { continuation.yield(e) }
            continuation.onTermination = { [weak self] _ in
                guard let self else { return }
                self.lock.lock()
                self.subscribers.removeValue(forKey: id)
                self.lock.unlock()
            }
        }
    }
}
