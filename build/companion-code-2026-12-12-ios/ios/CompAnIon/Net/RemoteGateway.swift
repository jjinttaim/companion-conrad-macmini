// 맥미니의 iPhone 창구(HTTPS, 기본 포트 8443)와 말합니다.
// 주소는 여러 개일 수 있습니다 (예: 집 와이파이에서 닿는 공유기 주소, 원격으로 쓰는 Tailscale 주소).
// 앞에서부터 시도하고, 닿은 주소를 기억해 다음에 먼저 씁니다. 인증서 값이 다르면 그 주소에는 아무것도 보내지 않습니다.

import Foundation

final class RemoteGateway: Gateway, @unchecked Sendable {
    let gate: PairedGate
    private let token: String
    private let pinning: PinningDelegate
    private let session: URLSession
    private let streamSession: URLSession
    private let slowSession: URLSession            // 대답 목소리: 맥미니가 소리를 만드는 동안 기다림
    private let lock = NSLock()
    private var preferred = 0

    var isDemo: Bool { false }
    var addressLabel: String {
        lock.lock(); defer { lock.unlock() }
        return gate.addresses.indices.contains(preferred) ? gate.addresses[preferred] : (gate.addresses.first ?? "")
    }

    init(gate: PairedGate, token: String) {
        self.gate = gate
        self.token = token
        pinning = PinningDelegate(expected: gate.fingerprint)
        session = URLSession(configuration: RemoteGateway.configuration(timeout: 8), delegate: pinning, delegateQueue: nil)
        let stream = RemoteGateway.configuration(timeout: 45)      // 서버가 15초마다 keep-alive 를 보냄
        stream.timeoutIntervalForResource = 7 * 24 * 3600
        streamSession = URLSession(configuration: stream, delegate: pinning, delegateQueue: nil)
        slowSession = URLSession(configuration: RemoteGateway.configuration(timeout: 25), delegate: pinning, delegateQueue: nil)
    }

    deinit {
        session.invalidateAndCancel()
        streamSession.invalidateAndCancel()
        slowSession.invalidateAndCancel()
    }

    static func configuration(timeout: TimeInterval) -> URLSessionConfiguration {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = timeout
        c.waitsForConnectivity = false
        c.httpCookieAcceptPolicy = .never
        c.httpShouldSetCookies = false
        c.urlCredentialStorage = nil          // 인증서 판단을 저장해 두지 않음 (매번 고정 값과 비교)
        c.urlCache = nil
        c.requestCachePolicy = .reloadIgnoringLocalCacheData
        return c
    }

    private func order() -> [Int] {
        lock.lock(); defer { lock.unlock() }
        var idx = Array(gate.addresses.indices)
        if idx.contains(preferred) { idx.removeAll { $0 == preferred }; idx.insert(preferred, at: 0) }
        return idx
    }

    private func setPreferred(_ i: Int) { lock.lock(); preferred = i; lock.unlock() }

    private func request(_ address: String, _ path: String, method: String, body: [String: Any]?) throws -> URLRequest {
        guard let url = URL(string: "https://\(address)\(path)") else { throw GateError.unreachable }
        var req = URLRequest(url: url)
        req.httpMethod = method
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        req.setValue("1", forHTTPHeaderField: "X-Companion-App")
        if let body {
            req.httpBody = try JSONSerialization.data(withJSONObject: body)
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        return req
    }

    static func httpError(_ status: Int, _ data: Data) -> GateError {
        struct E: Decodable { var code: String?; var retry_after: Int? }
        let e = try? JSONDecoder().decode(E.self, from: data)
        switch status {
        case 401: return .notPaired
        case 429 where e?.code == "too_many_tries": return .tooManyTries(e?.retry_after ?? 60)
        default: return .server(e?.code ?? "http_\(status)", status)
        }
    }

    private func send(_ path: String, method: String = "GET", body: [String: Any]? = nil,
                      slow: Bool = false) async throws -> Data {
        let session = slow ? slowSession : self.session
        var mismatch = false
        for i in order() {
            let req = try request(gate.addresses[i], path, method: method, body: body)
            pinning.resetMismatch()
            do {
                let (data, resp) = try await session.data(for: req)
                guard let http = resp as? HTTPURLResponse else { throw GateError.badResponse }
                setPreferred(i)
                if http.statusCode == 200 { return data }
                throw RemoteGateway.httpError(http.statusCode, data)
            } catch let e as GateError {
                throw e
            } catch {
                if pinning.sawMismatch { mismatch = true }
                continue
            }
        }
        throw mismatch ? GateError.certificateChanged : GateError.unreachable
    }

    private func get<T: Decodable>(_ type: T.Type, _ path: String) async throws -> T {
        let data = try await send(path)
        do { return try JSONDecoder().decode(T.self, from: data) } catch { throw GateError.badResponse }
    }

    private static func q(_ s: String) -> String {
        s.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed.subtracting(CharacterSet(charactersIn: "&=+"))) ?? ""
    }

    // ------------------------------------------------------------------ Gateway
    func hello() async throws -> Hello { try await get(Hello.self, "/api/hello") }
    func state() async throws -> StateDoc { try await get(StateDoc.self, "/api/state") }

    func history(before: Double?, limit: Int, via: String, query: String) async throws -> Page<TalkItem> {
        var path = "/api/history?limit=\(limit)"
        if let before { path += "&before=\(before)" }
        if !via.isEmpty { path += "&via=\(RemoteGateway.q(via))" }
        if !query.isEmpty { path += "&q=\(RemoteGateway.q(String(query.prefix(80))))" }
        return try await get(Page<TalkItem>.self, path)
    }

    func log(before: Double?, limit: Int, branch: String, device: String, important: Bool) async throws -> Page<LogItem> {
        var path = "/api/log?limit=\(limit)"
        if let before { path += "&before=\(before)" }
        if !branch.isEmpty { path += "&branch=\(RemoteGateway.q(branch))" }
        if !device.isEmpty { path += "&device=\(RemoteGateway.q(device))" }
        if important { path += "&important=1" }
        return try await get(Page<LogItem>.self, path)
    }

    func stats(range: String, device: String) async throws -> Stats {
        var path = "/api/stats?range=\(RemoteGateway.q(range))"
        if !device.isEmpty { path += "&device=\(RemoteGateway.q(device))" }
        return try await get(Stats.self, path)
    }

    func lines() async throws -> [String: LineEntry] { try await get([String: LineEntry].self, "/api/lines") }

    func say(_ text: String, voice: Bool) async throws {
        _ = try await send("/api/say", method: "POST", body: ["text": text, "how": voice ? "voice" : "text"])
    }

    func unpair() async {
        _ = try? await send("/api/unpair", method: "POST", body: [:])
    }

    func speech(reply n: Int, style: String) async throws -> Data {
        try RemoteGateway.wav(await send("/api/speech?n=\(n)&style=\(RemoteGateway.q(style))", slow: true))
    }

    func speechSample(lang: String, style: String) async throws -> Data {
        try RemoteGateway.wav(await send("/api/speech?sample=1&lang=\(RemoteGateway.q(lang))&style=\(RemoteGateway.q(style))",
                                         slow: true))
    }

    /// WAV 인지 (RIFF....WAVE) 만 보고 넘김. 다르면 아이폰 목소리로 읽게 오류
    static func wav(_ data: Data) throws -> Data {
        guard data.count > 44, data.prefix(4) == Data("RIFF".utf8), data.subdata(in: 8..<12) == Data("WAVE".utf8)
        else { throw GateError.badResponse }
        return data
    }

    func events() -> AsyncThrowingStream<ServerEvent, Error> {
        AsyncThrowingStream { continuation in
            let task = Task { [weak self] in
                guard let self else { continuation.finish(); return }
                var failure: Error = GateError.unreachable
                for i in self.order() {
                    do {
                        var req = try self.request(self.gate.addresses[i], "/api/events", method: "GET", body: nil)
                        req.setValue("text/event-stream", forHTTPHeaderField: "Accept")
                        self.pinning.resetMismatch()
                        let (bytes, resp) = try await self.streamSession.bytes(for: req, delegate: self.pinning)
                        guard let http = resp as? HTTPURLResponse else { throw GateError.badResponse }
                        guard http.statusCode == 200 else { throw RemoteGateway.httpError(http.statusCode, Data()) }
                        self.setPreferred(i)
                        var parser = SSEParser()
                        for try await byte in bytes {
                            if let ev = parser.feed(byte) {
                                continuation.yield(ServerEvent.decode(name: ev.name, data: Data(ev.data.utf8)))
                            }
                        }
                        failure = GateError.unreachable          // 서버가 줄을 닫음
                        break
                    } catch let e as GateError {
                        failure = e
                        if e == .notPaired { break }
                    } catch {
                        if Task.isCancelled { break }
                        #if DEBUG
                        print("CompAnIon events \(self.gate.addresses[i]): \(error)")
                        #endif
                        failure = self.pinning.sawMismatch ? GateError.certificateChanged : GateError.unreachable
                    }
                }
                continuation.finish(throwing: failure)
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    // ------------------------------------------------------------------ 처음 연결
    /// 연결 코드로 처음 연결합니다 (설명은 Security.swift). 성공하면 (저장할 연결, 세션 열쇠).
    static func pair(addresses: [String], code: String, deviceName: String, gateName: String) async throws -> (PairedGate, String) {
        let pin = PinningDelegate(expected: nil)
        let session = URLSession(configuration: configuration(timeout: 6), delegate: pin, delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        var lastError: GateError = .unreachable
        for (i, address) in addresses.enumerated() {
            pin.expected = nil
            guard let helloURL = URL(string: "https://\(address)/api/hello"),
                  let pairURL = URL(string: "https://\(address)/api/pair") else { continue }
            do {
                let (data, resp) = try await session.data(from: helloURL)
                guard (resp as? HTTPURLResponse)?.statusCode == 200,
                      let hello = try? JSONDecoder().decode(Hello.self, from: data),
                      hello.product == "CompAnIon", hello.pair == PairProof.label,
                      let fingerprint = pin.lastSeen else {
                    lastError = .notCompanion
                    continue
                }
                pin.expected = fingerprint                      // 이제부터 이 인증서에만
                let nonce = PairProof.newNonce()
                var req = URLRequest(url: pairURL)
                req.httpMethod = "POST"
                req.setValue("application/json", forHTTPHeaderField: "Content-Type")
                req.setValue("1", forHTTPHeaderField: "X-Companion-App")
                req.httpBody = try JSONSerialization.data(withJSONObject: [
                    "nonce": nonce,
                    "proof": PairProof.proof(code: code, fingerprint: fingerprint, nonce: nonce, side: "client"),
                    "name": deviceName,
                ])
                let (pdata, presp) = try await session.data(for: req)
                let status = (presp as? HTTPURLResponse)?.statusCode ?? 0
                struct R: Decodable { var ok: Bool?; var token: String?; var server_proof: String?; var code: String?; var retry_after: Int? }
                let r = try? JSONDecoder().decode(R.self, from: pdata)
                if status == 429 { throw GateError.tooManyTries(r?.retry_after ?? 60) }
                if status == 403 { throw r?.code == "wrong_code" ? GateError.wrongCode : GateError.server(r?.code ?? "refused", 403) }
                guard status == 200, let token = r?.token, let serverProof = r?.server_proof else { throw GateError.badResponse }
                let expected = PairProof.proof(code: code, fingerprint: fingerprint, nonce: nonce, side: "server")
                guard PairProof.same(serverProof.lowercased(), expected) else { throw GateError.serverProofMismatch }
                var ordered = addresses
                ordered.remove(at: i)
                ordered.insert(address, at: 0)
                return (PairedGate(addresses: ordered, fingerprint: fingerprint, name: gateName, pairedAt: Date()), token)
            } catch let e as GateError {
                throw e
            } catch {
                lastError = .unreachable
                continue
            }
        }
        throw lastError
    }
}
