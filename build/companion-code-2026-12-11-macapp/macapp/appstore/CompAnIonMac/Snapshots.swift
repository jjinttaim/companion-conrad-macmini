// 확인용 (DEBUG 빌드에만 들어감). CI 의 맥에서 앱을 진짜로 띄워 화면을 찍고, 진짜 허브에 붙어 봅니다.
//
//   COMPANION_SHOTS=/tmp/companion-shots   그림을 넣을 폴더. 있으면 데모 집을 훑으며 en, ko 로 찍고 끝냄
//   COMPANION_HUB=http://…:18090/          있으면 이 허브에 붙어 봄. COMPANION_CODE 는 연결 코드
//
// 그림은 1440x900 점을 2880x1800 픽셀로 (App Store 의 맥 스크린샷 크기).

#if DEBUG
import AppKit
import WebKit

@MainActor
enum Snapshots {
    private static let env = ProcessInfo.processInfo.environment

    static func run(_ app: AppDelegate) -> Bool {
        guard let dir = env["COMPANION_SHOTS"] else { return false }
        app.window.setFrameAutosaveName("")
        app.window.setContentSize(NSSize(width: 1440, height: 900))
        app.web.setFrameSize(NSSize(width: 1440, height: 900))
        Task { @MainActor in
            var bad = 0
            if let hub = env["COMPANION_HUB"].flatMap(Shell.serverURL) { bad += await joinHub(app, hub, dir) }
            else { bad += await demo(app, dir) }
            print(bad == 0 ? "SHOTS_DONE ok" : "SHOTS_DONE \(bad) problems")
            fflush(stdout)
            exit(bad == 0 ? 0 : 1)
        }
        return true
    }

    private static func sleep(_ s: Double) async { try? await Task.sleep(nanoseconds: UInt64(s * 1e9)) }

    @discardableResult
    private static func js(_ app: AppDelegate, _ code: String) async -> Any? {
        do { return try await app.web.callAsyncJavaScript(code, arguments: [:], in: nil, contentWorld: .page) }
        catch { print("JS_ERROR", error.localizedDescription, (error as NSError).userInfo["WKJavaScriptExceptionMessage"] ?? "", "in", code.prefix(80)); return nil }
    }

    /// 조건이 참이 될 때까지 (0.25초마다)
    private static func until(_ app: AppDelegate, _ what: String, _ cond: String, _ limit: Double = 15) async -> Int {
        let end = Date().addingTimeInterval(limit)
        while Date() < end {
            if await js(app, "return !!(\(cond))") as? Bool == true { print("ok  ", what); return 0 }
            await sleep(0.25)
        }
        print("FAIL", what, "url:", app.web.url?.absoluteString ?? "-")
        return 1
    }

    private static func shot(_ app: AppDelegate, _ dir: String, _ name: String) async -> Int {
        let c = WKSnapshotConfiguration()
        c.rect = CGRect(x: 0, y: 0, width: 1440, height: 900)
        c.snapshotWidth = NSNumber(value: 2880 / Double(app.window.backingScaleFactor))
        do {
            let img = try await app.web.takeSnapshot(configuration: c)
            guard let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil),
                  let ctx = CGContext(data: nil, width: 2880, height: 1800, bitsPerComponent: 8, bytesPerRow: 0,
                                      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { print("FAIL shot", name); return 1 }
            ctx.interpolationQuality = .high
            ctx.draw(cg, in: CGRect(x: 0, y: 0, width: 2880, height: 1800))
            let rep = NSBitmapImageRep(cgImage: ctx.makeImage()!)
            try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: dir).appendingPathComponent(name + ".png"))
            print("shot", name, "from", cg.width, "x", cg.height)
            return 0
        } catch { print("FAIL shot", name, error); return 1 }
    }

    private static func go(_ app: AppDelegate, _ page: String) async { await js(app, "location.hash = '#/\(page)'; return 1"); await sleep(1.2) }

    private static func demo(_ app: AppDelegate, _ dir: String) async -> Int {
        var bad = 0
        app.open(.none, remember: false)
        bad += await until(app, "first screen opens", "document.getElementById('demo') && document.getElementById('demo').textContent")
        for lang in ["en", "ko"] {
            let prefs = #"{lang: "\#(lang)", name: "", size: "m", motion: "full", clock: "24", start: "overview", side: "open", done: true, aiConsent: false}"#
            await js(app, "localStorage.setItem('companion.app.prefs.v1', JSON.stringify(\(prefs))); return 1")
            app.open(.none, remember: false)
            await sleep(1.5)
            bad += await shot(app, dir, "\(lang)-start")
            app.open(.demo, remember: false)
            bad += await until(app, "\(lang) demo home opens", "window.__companionDemo && !document.getElementById('app').hidden && document.querySelector('#circuit svg')")
            await js(app, "__companionDemo.hold(); return 1")
            await sleep(3)
            bad += await shot(app, dir, "\(lang)-overview")
            await go(app, "talk")
            let ask = lang == "ko" ? ["책상 플러그 켜 줘", "지금 상태 알려 줘", "카메라 다시 켜 줘"] : ["Turn on the desk plug", "What is the status?", "Turn the camera back on"]
            await js(app, "document.getElementById('talk-in').value = '\(ask[0])'; document.getElementById('talk-send').click(); return 1")
            await sleep(0.8)
            bad += await until(app, "\(lang) consent is asked first", "document.querySelector('.dialog.consent')", 3)
            bad += await shot(app, dir, "\(lang)-consent")
            await js(app, "document.getElementById('consent-allow').click(); return 1")
            await sleep(2.5)
            for a in ask.dropFirst() {
                await js(app, "document.getElementById('talk-in').value = '\(a)'; document.getElementById('talk-send').click(); return 1")
                await sleep(2)
            }
            await sleep(1)
            bad += await shot(app, dir, "\(lang)-talk")
            for page in ["stats", "log", "history", "prefs", "rights"] {
                await go(app, page)
                bad += await shot(app, dir, "\(lang)-\(page)")
            }
            await go(app, "overview")
            await js(app, "await __companionDemo.alert(); return 1")
            await sleep(2)
            bad += await shot(app, dir, "\(lang)-alert")
            await js(app, "__companionDemo.cut(); return 1")
            await sleep(3.5)
            bad += await until(app, "\(lang) judge chip cuts the camera", "__companion.S.state.mode === 'blocked'", 3)
            bad += await shot(app, dir, "\(lang)-cut")
        }
        return bad
    }

    /// 진짜 허브: 화면이 뜨는가, 연결 코드로 붙는가, 말이 가고 대답이 오는가, 실시간 줄이 이어지는가
    private static func joinHub(_ app: AppDelegate, _ hub: URL, _ dir: String) async -> Int {
        let tag = env["COMPANION_TAG"] ?? "hub"
        app.open(.hub(hub), remember: false)
        var bad = await until(app, "\(tag): hub page opens at \(hub.absoluteString)", "location.host && document.getElementById('setup')", 20)
        if bad > 0 { _ = await shot(app, dir, "\(tag)-failed"); return bad }
        if let code = env["COMPANION_CODE"], !code.isEmpty {
            let r = await js(app, """
                const r = await fetch('/api/pair', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Companion-App': '1'}, body: JSON.stringify({code: '\(code)', name: 'CI Mac'})});
                return r.status
                """)
            print("pair status", r ?? "nil")
        }
        await js(app, "localStorage.setItem('companion.app.prefs.v1', JSON.stringify({lang: 'en', done: true, aiConsent: true})); location.reload(); return 1")
        await sleep(1)
        bad += await until(app, "\(tag): paired and live", "!document.getElementById('app').hidden && __companion.S.connected")
        await go(app, "talk")
        await js(app, "window.__n = document.querySelectorAll('.turn.reply').length; document.getElementById('talk-in').value = 'Turn on the desk lamp'; document.getElementById('talk-send').click(); return 1")
        bad += await until(app, "\(tag): the executive answers", "document.querySelectorAll('.turn.reply').length > window.__n")
        bad += await shot(app, dir, "\(tag)-talk")
        await go(app, "prefs")
        bad += await until(app, "\(tag): store app hides self-removal", "!/Remove from this Mac|Remove CompAnIon/.test(document.getElementById('pg-prefs').textContent) && /Privacy/.test(document.getElementById('pg-prefs').textContent)", 3)
        bad += await shot(app, dir, "\(tag)-prefs")
        return bad
    }
}
#endif
