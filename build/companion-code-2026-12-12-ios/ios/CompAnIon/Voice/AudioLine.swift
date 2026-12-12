// 소리 장치(오디오 세션과 마이크)를 한 곳에서만 다룹니다.
//
// 예전에는 듣기는 .playAndRecord, 대답 읽기는 .playback 으로 범주를 바꿨습니다.
// 그러면 첫 번째 듣기 → 대답 읽기 뒤에 소리 장치가 다시 설정되면서, 두 번째 듣기부터 마이크 소리가
// 들어오지 않았습니다 ("Abandoning I/O cycle because reconfig pending"). 그래서
// - 듣기와 읽기 모두 같은 범주(.playAndRecord, 스피커로)를 씁니다. 범주는 세션이 꺼져 있을 때만 정합니다.
// - 마이크 엔진(AVAudioEngine)은 들을 때마다 새로 만들고, 다 들으면 버립니다.
// - 세션 켜기/끄기와 엔진 시작/정지는 모두 이 큐(메인 스레드 밖)에서 차례로 합니다. 화면이 멈추지 않습니다.
// - 듣기와 읽기 중 하나라도 쓰고 있으면 세션을 끄지 않습니다 (읽기가 끝난 알림이 늦게 와도 듣기를 끊지 않음).

import AVFoundation

final class AudioLine: @unchecked Sendable {
    static let shared = AudioLine()

    enum User: Hashable, Sendable { case listen, speak }
    enum Failure: Error { case noInput }

    // 아래 변수들은 queue 안에서만 읽고 씁니다.
    private let queue = DispatchQueue(label: "companion.audio-line", qos: .userInitiated)
    private var users = Set<User>()
    private var engine: AVAudioEngine?
    private var engineWatch: NSObjectProtocol?

    static let category: AVAudioSession.Category = .playAndRecord
    static let mode: AVAudioSession.Mode = .default
    static let options: AVAudioSession.CategoryOptions = [.defaultToSpeaker, .duckOthers, .allowBluetoothA2DP]

    // ------------------------------------------------------------------ 세션
    /// 세션을 씀 (처음 쓰는 쪽이 켬)
    func acquire(_ user: User) async throws {
        try await run { try self.acquireNow(user) }
    }

    /// 다 씀 (마지막으로 쓰던 쪽이 끔)
    func release(_ user: User) {
        queue.async { self.releaseNow(user) }
    }

    // ------------------------------------------------------------------ 마이크
    /// 새 엔진으로 마이크를 켬. tap 은 오디오 스레드에서 불립니다. 소리 장치가 바뀌면 onBreak.
    func startMic(tap: @escaping AVAudioNodeTapBlock, onBreak: @escaping @Sendable () -> Void) async throws {
        try await run {
            try self.acquireNow(.listen)
            do {
                self.stopMicNow()
                let engine = AVAudioEngine()
                self.engine = engine
                let input = engine.inputNode
                let format = input.outputFormat(forBus: 0)
                guard format.sampleRate > 0, format.channelCount > 0 else { throw Failure.noInput }
                input.installTap(onBus: 0, bufferSize: 1024, format: format, block: tap)
                engine.prepare()
                try engine.start()
                self.engineWatch = NotificationCenter.default.addObserver(
                    forName: .AVAudioEngineConfigurationChange, object: engine, queue: nil) { _ in onBreak() }
            } catch {
                self.stopMicNow()
                self.releaseNow(.listen)
                throw error
            }
        }
    }

    /// 마이크를 끄고 엔진을 버림
    func stopMic() {
        queue.async {
            self.stopMicNow()
            self.releaseNow(.listen)
        }
    }

    /// 시험용: 앞의 일이 다 끝날 때까지 기다림
    func settle() async {
        await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in queue.async { c.resume() } }
    }

    // ------------------------------------------------------------------ 안쪽 (queue 에서만)
    private func acquireNow(_ user: User) throws {
        if users.isEmpty {
            let s = AVAudioSession.sharedInstance()
            if s.category != Self.category || s.mode != Self.mode || s.categoryOptions != Self.options {
                try s.setCategory(Self.category, mode: Self.mode, options: Self.options)
            }
            try s.setActive(true)
        }
        users.insert(user)
    }

    private func releaseNow(_ user: User) {
        guard users.remove(user) != nil, users.isEmpty else { return }
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    private func stopMicNow() {
        if let w = engineWatch {
            NotificationCenter.default.removeObserver(w)
            engineWatch = nil
        }
        guard let e = engine else { return }
        if e.isRunning { e.stop() }
        e.inputNode.removeTap(onBus: 0)
        engine = nil
    }

    private func run(_ work: @escaping () throws -> Void) async throws {
        try await withCheckedThrowingContinuation { (c: CheckedContinuation<Void, Error>) in
            queue.async {
                do {
                    try work()
                    c.resume()
                } catch {
                    c.resume(throwing: error)
                }
            }
        }
    }
}
