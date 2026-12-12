// 행정의 대답을 소리 내어 읽기. 목소리로 말했을 때만 대답을 읽습니다 (설정에서 끌 수 있음).
//
// 1. 맥미니 목소리 (play): 맥미니가 Supertonic 3 로 만든 소리(WAV)를 받아 틉니다. 폰은 대답 번호만 보냅니다.
//    못 받으면(모델 없음, 시간 초과, 연결 끊김) 바로 2 로 읽습니다.
// 2. 아이폰 목소리 (speak, AVSpeechSynthesizer): 손쉬운 사용 설정의 목소리를 따르지 않고
//    (prefersAssistiveTechnologySettings = false), 이 기기에 받아 둔 그 언어 목소리 중 가장 좋은 것을 고릅니다.
//    프리미엄 > 향상됨 > 기본. 더 좋은 목소리는 설정 > 손쉬운 사용 > 읽기 및 말하기 > 음성 에서 받습니다.
//    Siri 목소리는 Apple 이 앱에 열어 주지 않아 쓸 수 없습니다.
// 오디오 세션은 AudioLine 이 듣기와 같은 범주로 켜고 끕니다 (범주를 바꾸지 않음).

import AVFoundation
import Observation

@Observable @MainActor
final class Speaker {
    private(set) var isSpeaking = false
    /// 지금 고른 아이폰 목소리 (설정 화면에 보임)
    private(set) var voiceName = ""
    private(set) var voiceQuality: AVSpeechSynthesisVoiceQuality = .default
    /// 마지막 대답을 무엇으로 읽었는지: "hub" (맥미니 목소리), "phone" (아이폰 목소리)
    private(set) var lastSource = ""

    @ObservationIgnored private let synth = AVSpeechSynthesizer()
    @ObservationIgnored private let relay = SpeechRelay()
    @ObservationIgnored private let playerRelay = PlayerRelay()
    @ObservationIgnored private var player: AVAudioPlayer?
    @ObservationIgnored private var chosen: [String: String] = [:]   // 언어 → 목소리 identifier
    @ObservationIgnored private var holding = false
    /// 소리를 받거나 세션을 켜는 중이라 아직 소리가 나지 않음 (이때 온 '끝남' 알림은 무시)
    @ObservationIgnored private var pending = false
    /// 읽기를 시작할 때마다 1 씩. 늦게 끝난 앞의 일이 새 읽기를 덮지 않게
    @ObservationIgnored private var generation = 0

    init() {
        synth.delegate = relay
        relay.onEnd = { [weak self] in
            Task { @MainActor in self?.ended() }
        }
        playerRelay.onEnd = { [weak self] in
            Task { @MainActor in self?.ended() }
        }
    }

    /// 목소리 목록은 메인 스레드 밖에서 읽고, 고른 것을 기억함.
    /// fresh: 설정 화면을 열 때마다 다시 고름 (그사이 새 목소리를 받았을 수 있음)
    func prepare(lang: String, fresh: Bool = false) async {
        let code = Speaker.code(lang)
        if fresh || chosen[code] == nil {
            let id = await Task.detached(priority: .utility) { Speaker.bestVoiceID(for: code) }.value
            chosen[code] = id ?? ""
        }
        show(voiceFor(code))
    }

    /// 아이폰 목소리로 읽기
    func speak(_ text: String, lang: String) {
        let mine = begin()
        Task { await speakNow(text, lang: lang, mine) }
    }

    /// 맥미니 목소리로 읽기. fetch 가 실패하면 fallback 글을 아이폰 목소리로
    func play(lang: String, fallback: String, fetch: @escaping @Sendable () async throws -> Data) {
        let mine = begin()
        Task {
            do {
                let data = try await fetch()
                guard mine == generation else { return }
                let p = try AVAudioPlayer(data: data)
                await hold()
                guard mine == generation else { return dropIfIdle() }
                p.delegate = playerRelay
                p.prepareToPlay()
                guard p.play() else { throw GateError.badResponse }
                player = p
                pending = false
                lastSource = "hub"
            } catch {
                guard mine == generation, !fallback.isEmpty else {
                    if mine == generation { finish() }
                    return
                }
                await speakNow(fallback, lang: lang, mine)
            }
        }
    }

    func stop() {
        generation += 1
        silence()
        finish()
    }

    // ------------------------------------------------------------------ 안쪽
    private func begin() -> Int {
        silence()
        generation += 1
        isSpeaking = true
        pending = true
        return generation
    }

    private func silence() {
        if synth.isSpeaking { synth.stopSpeaking(at: .immediate) }
        player?.stop()
        player = nil
    }

    private func speakNow(_ text: String, lang: String, _ mine: Int) async {
        let clean = Speaker.speakable(text)
        guard !clean.isEmpty else { return finish() }
        let code = Speaker.code(lang)
        if chosen[code] == nil { await prepare(lang: lang) }
        let u = AVSpeechUtterance(string: clean)
        u.voice = voiceFor(code)
        u.rate = AVSpeechUtteranceDefaultSpeechRate
        u.pitchMultiplier = 1.0
        u.prefersAssistiveTechnologySettings = false
        await hold()
        guard mine == generation else { return dropIfIdle() }
        pending = false
        lastSource = "phone"
        synth.speak(u)
    }

    private func hold() async {
        guard !holding else { return }
        do {
            try await AudioLine.shared.acquire(.speak)
            holding = true
        } catch {
            // 세션을 못 켜도 기본 세션으로 소리를 내 봄
        }
    }

    /// 앞의 일이 늦게 세션을 잡았는데 그사이 멈췄으면 놓음 (새 읽기가 진행 중이면 그쪽이 놓음)
    private func dropIfIdle() {
        if !isSpeaking { letGo() }
    }

    private func finish() {
        pending = false
        isSpeaking = false
        letGo()
    }

    /// 읽기가 끝났거나 멈춤. 다음 것을 준비하는 중이면 그대로 둠
    private func ended() {
        guard !pending, !synth.isSpeaking, player?.isPlaying != true else { return }
        player = nil
        finish()
    }

    private func letGo() {
        guard holding else { return }
        holding = false
        AudioLine.shared.release(.speak)
    }

    private func voiceFor(_ code: String) -> AVSpeechSynthesisVoice? {
        if let id = chosen[code], !id.isEmpty, let v = AVSpeechSynthesisVoice(identifier: id) { return v }
        return AVSpeechSynthesisVoice(language: code)
    }

    private func show(_ v: AVSpeechSynthesisVoice?) {
        voiceName = v?.name ?? ""
        voiceQuality = v?.quality ?? .default
    }

    // ------------------------------------------------------------------ 고르기 (어느 스레드에서나)
    nonisolated static func code(_ lang: String) -> String { lang == "ko" ? "ko-KR" : "en-US" }

    /// 그 언어의 받아 둔 목소리 중 가장 좋은 것. 장난감 목소리와 개인 목소리는 뺌
    nonisolated static func bestVoiceID(for code: String) -> String? {
        let all = AVSpeechSynthesisVoice.speechVoices().filter { $0.language == code }
        let picks = all.map { VoiceChoice(id: $0.identifier, name: $0.name, rank: rank($0.quality),
                                          novelty: $0.voiceTraits.contains(.isNoveltyVoice),
                                          personal: $0.voiceTraits.contains(.isPersonalVoice)) }
        return pick(picks)?.id
    }

    struct VoiceChoice: Equatable, Sendable {
        var id: String
        var name: String
        var rank: Int
        var novelty = false
        var personal = false
    }

    /// 등급이 높은 것, 같으면 이름순 (매번 같은 목소리가 되도록)
    nonisolated static func pick(_ voices: [VoiceChoice]) -> VoiceChoice? {
        voices.filter { !$0.novelty && !$0.personal }
            .sorted { $0.rank != $1.rank ? $0.rank > $1.rank : $0.name < $1.name }
            .first
    }

    nonisolated static func rank(_ q: AVSpeechSynthesisVoiceQuality) -> Int {
        switch q {
        case .premium: return 3
        case .enhanced: return 2
        default: return 1
        }
    }

    /// 읽기 좋게: 마크다운 기호, 주소, 겹친 빈칸을 뺌
    nonisolated static func speakable(_ text: String) -> String {
        var s = text
        s = s.replacingOccurrences(of: #"https?://\S+"#, with: "", options: .regularExpression)
        s = s.replacingOccurrences(of: #"[*_`#>|~]+"#, with: " ", options: .regularExpression)
        s = s.replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
        return s.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

/// AVAudioPlayer 의 알림을 받는 작은 대리자 (맥미니 목소리)
final class PlayerRelay: NSObject, AVAudioPlayerDelegate, @unchecked Sendable {
    var onEnd: (@Sendable () -> Void)?

    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) { onEnd?() }
    func audioPlayerDecodeErrorDidOccur(_ player: AVAudioPlayer, error: Error?) { onEnd?() }
}

/// AVSpeechSynthesizer 의 알림을 받는 작은 대리자 (화면 상태와 따로)
final class SpeechRelay: NSObject, AVSpeechSynthesizerDelegate, @unchecked Sendable {
    var onEnd: (@Sendable () -> Void)?

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) { onEnd?() }
    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) { onEnd?() }
}
