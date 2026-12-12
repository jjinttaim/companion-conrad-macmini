// 목소리 받아 적기 (Apple Speech).
//
// - 기본값은 "이 기기 안에서만 알아듣기"(requiresOnDeviceRecognition). 목소리가 Apple 서버로 가지 않습니다.
//   기기가 그 언어를 기기 안에서 알아듣지 못하면, 설정에서 끈 경우에만 Apple 서버 인식을 씁니다.
// - 말이 끝나고 1.4초 조용하면 저절로 멈추고 보냅니다. 버튼을 다시 눌러도 멈춥니다.
// - 녹음된 소리는 저장하지 않습니다. 받아 적은 글만 행정에게 갑니다 (맥미니에도 글만 감).
// - 오디오 세션과 마이크 엔진은 AudioLine 이 메인 스레드 밖에서 다룹니다. 엔진은 들을 때마다 새로 만듭니다
//   (같은 엔진을 다시 쓰면 대답을 읽은 뒤 두 번째 듣기부터 소리가 안 들어왔음).

import AVFoundation
import Observation
import Speech

@Observable @MainActor
final class VoiceInput {
    enum Problem: String, Equatable {
        case micDenied = "voice_mic_denied"
        case speechDenied = "voice_speech_denied"
        case unavailable = "voice_unavailable"
        case onDeviceMissing = "voice_on_device_missing"
        case failed = "voice_failed"
    }

    private(set) var isListening = false
    private(set) var partial = ""
    /// 최근 소리 크기 (0...1), 화면의 막대용
    private(set) var levels: [Float] = Array(repeating: 0, count: 32)
    private(set) var problem: Problem?

    @ObservationIgnored private var starting = false
    @ObservationIgnored private var request: SFSpeechAudioBufferRecognitionRequest?
    @ObservationIgnored private var task: SFSpeechRecognitionTask?
    @ObservationIgnored private var watch: Task<Void, Never>?
    @ObservationIgnored private var started = Date()
    @ObservationIgnored private var lastHeard = Date()
    @ObservationIgnored private var onDone: ((String) -> Void)?
    @ObservationIgnored private var finishing = false

    static let silenceToStop: TimeInterval = 1.4
    static let nothingHeardLimit: TimeInterval = 8
    static let longest: TimeInterval = 30

    var level: Float { levels.last ?? 0 }

    /// 듣기 시작. 다 들으면 onDone(받아 적은 글)을 부릅니다.
    func start(lang: String, onDeviceOnly: Bool, hints: [String], onDone: @escaping (String) -> Void) async {
        guard !isListening, !starting else { return }
        starting = true
        defer { starting = false }
        problem = nil
        partial = ""
        guard await AVAudioApplication.requestRecordPermission() else { problem = .micDenied; return }
        guard await VoiceInput.speechPermission() == .authorized else { problem = .speechDenied; return }
        guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: lang == "ko" ? "ko-KR" : "en-US")),
              recognizer.isAvailable else { problem = .unavailable; return }
        if onDeviceOnly && !recognizer.supportsOnDeviceRecognition { problem = .onDeviceMissing; return }

        let req = SFSpeechAudioBufferRecognitionRequest()
        req.shouldReportPartialResults = true
        req.taskHint = .dictation
        req.addsPunctuation = false
        req.contextualStrings = Array(hints.prefix(50))
        if onDeviceOnly { req.requiresOnDeviceRecognition = true }

        do {
            try await AudioLine.shared.startMic(
                tap: VoiceInput.makeTap(request: req) { [weak self] level in
                    Task { @MainActor in self?.heard(level) }
                },
                onBreak: VoiceInput.makeBreak { [weak self] in
                    Task { @MainActor in self?.audioBroke() }
                })
        } catch {
            problem = (error as? AudioLine.Failure) == .noInput ? .unavailable : .failed
            return
        }
        request = req
        self.onDone = onDone
        finishing = false
        started = Date()
        lastHeard = Date()
        levels = Array(repeating: 0, count: levels.count)
        isListening = true
        task = recognizer.recognitionTask(with: req, resultHandler: VoiceInput.makeHandler { [weak self] text, final, failed in
            Task { @MainActor in self?.result(text, final: final, failed: failed) }
        })
        watch = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 200_000_000)
                self?.checkSilence()
            }
        }
    }

    /// 지금까지 들은 것으로 끝내고 보냄
    func stop() {
        guard isListening, !finishing else { return }
        finishing = true
        stopAudio()
        request?.endAudio()
        // 마지막 결과(isFinal)를 잠깐 기다림. 안 오면 지금까지의 글로
        Task { [weak self] in
            try? await Task.sleep(nanoseconds: 900_000_000)
            self?.finish()
        }
    }

    /// 보내지 않고 그만둠
    func cancel() {
        guard isListening else { return }
        onDone = nil
        finishing = true
        stopAudio()
        request?.endAudio()
        task?.cancel()
        cleanup()
    }

    #if DEBUG
    /// 화면 찍기 시험용: 마이크 없이 듣는 중인 모습만
    func pretend(_ text: String) {
        isListening = true
        partial = text
        levels = (0..<levels.count).map { i in Float(0.25 + 0.6 * abs(sin(Double(i) * 0.55))) }
    }
    #endif

    // ------------------------------------------------------------------ 안쪽
    private func heard(_ level: Float) {
        guard isListening else { return }
        levels.removeFirst()
        levels.append(level)
        if level > 0.3 { lastHeard = Date() }
    }

    private func result(_ text: String?, final: Bool, failed: Bool) {
        guard isListening else { return }
        if let text, !text.isEmpty, text != partial {
            partial = text
            lastHeard = Date()
        }
        if final { finish(); return }
        if failed {
            // 아무 말도 못 들었을 때도 오류로 옴 (no speech detected). 그때는 조용히 닫음
            if partial.isEmpty { cancel() } else { finish() }
        }
    }

    /// 듣는 중에 소리 장치가 바뀜 (이어폰을 빼거나 전화가 옴 등): 지금까지 들은 것으로 끝냄
    private func audioBroke() {
        guard isListening, !finishing else { return }
        if partial.isEmpty { cancel() } else { stop() }
    }

    private func checkSilence() {
        guard isListening, !finishing else { return }
        let now = Date()
        if !partial.isEmpty && now.timeIntervalSince(lastHeard) > VoiceInput.silenceToStop { stop() }
        else if partial.isEmpty && now.timeIntervalSince(started) > VoiceInput.nothingHeardLimit { cancel() }
        else if now.timeIntervalSince(started) > VoiceInput.longest { stop() }
    }

    private func finish() {
        guard isListening else { return }
        let text = partial.trimmingCharacters(in: .whitespacesAndNewlines)
        let done = onDone
        onDone = nil
        task?.finish()
        cleanup()
        if !text.isEmpty { done?(text) }
    }

    private func stopAudio() {
        AudioLine.shared.stopMic()
    }

    private func cleanup() {
        // 인식기가 먼저 끝낸 경우(isFinal, 오류)에도 마이크와 세션을 꼭 놓음. 여러 번 불러도 됨
        stopAudio()
        watch?.cancel()
        watch = nil
        task = nil
        request = nil
        isListening = false
        levels = Array(repeating: 0, count: levels.count)
    }

    // 소리 처리는 오디오 스레드에서 돕니다. 화면 상태(MainActor)와 섞이지 않게 따로 만든 클로저를 넘깁니다.
    nonisolated private static func makeTap(request: SFSpeechAudioBufferRecognitionRequest,
                                            sink: @escaping @Sendable (Float) -> Void) -> AVAudioNodeTapBlock {
        return { buffer, _ in
            request.append(buffer)
            guard let data = buffer.floatChannelData?[0] else { return }
            let n = Int(buffer.frameLength)
            guard n > 0 else { return }
            var sum: Float = 0
            for i in 0..<n { sum += data[i] * data[i] }
            let rms = (sum / Float(n)).squareRoot()
            let db = 20 * log10(max(rms, 0.000_001))
            sink(max(0, min(1, (db + 55) / 45)))
        }
    }

    nonisolated private static func makeBreak(_ sink: @escaping @Sendable () -> Void) -> @Sendable () -> Void {
        return { sink() }
    }

    nonisolated private static func makeHandler(_ sink: @escaping @Sendable (String?, Bool, Bool) -> Void)
        -> (SFSpeechRecognitionResult?, Error?) -> Void {
        return { result, error in
            sink(result?.bestTranscription.formattedString, result?.isFinal ?? false, error != nil)
        }
    }

    nonisolated static func speechPermission() async -> SFSpeechRecognizerAuthorizationStatus {
        let now = SFSpeechRecognizer.authorizationStatus()
        if now != .notDetermined { return now }
        return await withCheckedContinuation { cont in
            SFSpeechRecognizer.requestAuthorization { status in cont.resume(returning: status) }
        }
    }
}
