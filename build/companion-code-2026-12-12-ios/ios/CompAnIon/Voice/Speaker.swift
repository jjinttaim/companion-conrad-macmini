// 행정의 대답을 소리 내어 읽기 (AVSpeechSynthesizer, 기기 안에서).
// 목소리로 말했을 때만 대답을 읽습니다 (설정에서 끌 수 있음). 글로 친 말의 대답은 읽지 않습니다.

import AVFoundation
import Observation

@Observable @MainActor
final class Speaker {
    private(set) var isSpeaking = false

    @ObservationIgnored private let synth = AVSpeechSynthesizer()
    @ObservationIgnored private let relay = SpeechRelay()

    init() {
        synth.delegate = relay
        relay.onEnd = { [weak self] in
            Task { @MainActor in self?.ended() }
        }
    }

    func speak(_ text: String, lang: String) {
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
        try? session.setActive(true)
        let u = AVSpeechUtterance(string: text)
        u.voice = AVSpeechSynthesisVoice(language: lang == "ko" ? "ko-KR" : "en-US")
        u.rate = AVSpeechUtteranceDefaultSpeechRate
        u.prefersAssistiveTechnologySettings = true
        if synth.isSpeaking { synth.stopSpeaking(at: .immediate) }
        synth.speak(u)
        isSpeaking = true
    }

    func stop() {
        if synth.isSpeaking { synth.stopSpeaking(at: .immediate) }
        isSpeaking = false
    }

    private func ended() {
        guard !synth.isSpeaking else { return }
        isSpeaking = false
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }
}

/// AVSpeechSynthesizer 의 알림을 받는 작은 대리자 (화면 상태와 따로)
final class SpeechRelay: NSObject, AVSpeechSynthesizerDelegate, @unchecked Sendable {
    var onEnd: (@Sendable () -> Void)?

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) { onEnd?() }
    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) { onEnd?() }
}
