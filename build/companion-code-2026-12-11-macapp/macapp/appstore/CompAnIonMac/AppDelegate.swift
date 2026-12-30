import AppKit
import WebKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    private(set) var window: NSWindow!
    private(set) var web: WKWebView!
    private var status: StatusItem!
    private var home = Home.load()
    private var crashes: [Date] = []

    // ------------------------------------------------------------------ 시작
    func applicationDidFinishLaunching(_ note: Notification) {
        NSApp.mainMenu = makeMenu()
        status = StatusItem(target: self, open: #selector(showMain(_:)))

        let config = WKWebViewConfiguration()
        config.setURLSchemeHandler(AppScheme(), forURLScheme: AppScheme.name)
        config.applicationNameForUserAgent = "CompAnIonMac/\(Shell.version) (AppStore)"
        config.userContentController.add(self, name: "companion")

        let frame = NSRect(x: 0, y: 0, width: 1280, height: 820)
        web = WKWebView(frame: frame, configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.underPageBackgroundColor = .black
        #if DEBUG
        if #available(macOS 13.3, *) { web.isInspectable = true }
        #endif

        window = NSWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "CompAnIon"
        window.minSize = NSSize(width: 900, height: 600)
        window.backgroundColor = .black
        window.appearance = NSAppearance(named: .darkAqua)
        window.isReleasedWhenClosed = false                  // 닫아도 상단바에 남고, Dock 이나 메뉴로 다시 엶
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("CompAnIonMain")
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(web)
        NSApp.activate(ignoringOtherApps: true)

        #if DEBUG
        if Snapshots.run(self) { return }
        #endif
        open(home)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
    func applicationSupportsSecureRestorableState(_ app: NSApplication) -> Bool { true }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows visible: Bool) -> Bool {
        if !visible { showMain(nil) }
        return true
    }

    // ------------------------------------------------------------------ 무엇을 보여 줄까
    func open(_ next: Home, remember: Bool = true) {
        home = next
        if remember { next.save() }
        switch next {
        case .none: showStart()
        case .demo: web.load(URLRequest(url: AppScheme.demo))
        case .hub(let url): web.load(URLRequest(url: url, timeoutInterval: 15))
        }
    }

    /// 첫 화면. 저장해 둔 것은 그대로라서, 다시 켜면 마지막으로 연 집이 열림
    private func showStart(_ reason: String = "") {
        status.offline()
        web.load(URLRequest(url: AppScheme.start(server: Home.lastServer, reason: reason)))
    }

    @objc private func showMain(_ sender: Any?) {
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }
    @objc private func changeHome(_ sender: Any?) { showMain(nil); showStart("asked") }
    @objc private func goHome(_ sender: Any?) { showMain(nil); open(home) }
    @objc private func openDemo(_ sender: Any?) { showMain(nil); open(.demo) }
    @objc private func openWebsite(_ sender: Any?) { openOutside(Shell.website) }
    @objc private func openGuide(_ sender: Any?) { openOutside(Shell.guide) }
    @objc private func openPrivacy(_ sender: Any?) { openOutside(Shell.privacy) }

    private func openOutside(_ text: String) {
        if let url = Shell.outsideURL(text) { NSWorkspace.shared.open(url) }
    }

    // ------------------------------------------------------------------ 화면이 보내는 말
    // "__connect__" 첫 화면 열기, "__retry__" 다시 시도, "__demo__" 데모 집, "__privacy__" 방침, "__open__<주소>" 바깥 주소,
    // {kind: "status", …} 상단바, 그 밖의 글은 새 창구 주소 (첫 화면이 보낸 것만 받음)
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let from = message.frameInfo.request.url ?? web.url, trusted(from) else { return }
        let inside = from.scheme == AppScheme.name
        if let d = message.body as? [String: Any] {
            if d["kind"] as? String == "status" { status.update(d, demo: inside) }
            return
        }
        guard let s = message.body as? String else { return }
        switch s {
        case "__connect__": showStart("asked")
        case "__retry__": open(home)
        case "__demo__": open(.demo)
        case "__privacy__": openPrivacy(nil)
        case "__uninstall__": explainRemoval()
        default:
            if s.hasPrefix("__open__") { openOutside(String(s.dropFirst(8))) }
            else if inside {
                if let url = Shell.serverURL(s) { open(.hub(url)) } else { showStart("bad") }
            }
        }
    }

    private func trusted(_ url: URL) -> Bool {
        if url.scheme == AppScheme.name { return true }
        if case .hub(let server) = home { return Shell.sameOrigin(url, server) }
        return false
    }

    /// App Store 에서 받은 앱은 스스로 지우지 않음. 지우는 법만 알려 줌 (허브가 옛 화면을 줄 때만 불림)
    private func explainRemoval() {
        let a = NSAlert()
        a.messageText = Shell.text("To remove CompAnIon from this Mac", "이 맥에서 CompAnIon 을 지우려면")
        a.informativeText = Shell.text("Quit the app, then drag it from Applications to the Trash. Your CompAnIon at home is not affected.",
                                       "앱을 종료한 뒤 응용 프로그램 폴더에서 휴지통으로 옮기세요. 집의 CompAnIon 은 그대로예요.")
        a.beginSheetModal(for: window)
    }

    // ------------------------------------------------------------------ 웹 보기
    /// 앱 안의 화면과 저장한 창구만 이 창에서 엶
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard let url = action.request.url else { return .cancel }
        if trusted(url) || url.absoluteString == "about:blank" { return .allow }
        if action.navigationType == .linkActivated { openOutside(url.absoluteString) }
        return .cancel
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url { openOutside(url.absoluteString) }
        return nil
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        let e = error as NSError
        if e.code == NSURLErrorCancelled || (e.domain == "WebKitErrorDomain" && e.code == 102) { return }     // 다른 화면으로 옮긴 것
        #if DEBUG
        print("LOAD_FAILED", e.domain, e.code, e.localizedDescription)
        #endif
        if case .hub = home { showStart("unreachable") }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        crashes = crashes.filter { $0.timeIntervalSinceNow > -60 } + [Date()]
        if crashes.count <= 3 { open(home) } else { showStart("lost") }
    }

    // ------------------------------------------------------------------ 메뉴
    private func makeMenu() -> NSMenu {
        let t = Shell.text
        let bar = NSMenu()
        func menu(_ title: String, _ items: [NSMenuItem]) -> NSMenu {
            let m = NSMenu(title: title)
            items.forEach(m.addItem)
            let holder = NSMenuItem()
            holder.submenu = m
            bar.addItem(holder)
            return m
        }
        func item(_ title: String, _ action: Selector, _ key: String = "", _ mods: NSEvent.ModifierFlags = .command, mine: Bool = false) -> NSMenuItem {
            let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
            i.keyEquivalentModifierMask = mods
            if mine { i.target = self }
            return i
        }
        let services = NSMenuItem(title: t("Services", "서비스"), action: nil, keyEquivalent: "")
        services.submenu = NSMenu()
        NSApp.servicesMenu = services.submenu
        _ = menu("CompAnIon", [
            item(t("About CompAnIon", "CompAnIon 정보"), #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            .separator(),
            item(t("Choose a Home…", "집 고르기…"), #selector(changeHome(_:)), ",", mine: true),
            .separator(), services, .separator(),
            item(t("Hide CompAnIon", "CompAnIon 가리기"), #selector(NSApplication.hide(_:)), "h"),
            item(t("Hide Others", "기타 가리기"), #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            item(t("Show All", "모두 보기"), #selector(NSApplication.unhideAllApplications(_:))),
            .separator(),
            item(t("Quit CompAnIon", "CompAnIon 종료"), #selector(NSApplication.terminate(_:)), "q")])
        _ = menu(t("Edit", "편집"), [
            item(t("Undo", "실행 취소"), Selector(("undo:")), "z"),
            item(t("Redo", "실행 복귀"), Selector(("redo:")), "z", [.command, .shift]),
            .separator(),
            item(t("Cut", "오려두기"), #selector(NSText.cut(_:)), "x"),
            item(t("Copy", "복사하기"), #selector(NSText.copy(_:)), "c"),
            item(t("Paste", "붙여넣기"), #selector(NSText.paste(_:)), "v"),
            item(t("Select All", "전체 선택"), #selector(NSText.selectAll(_:)), "a")])
        _ = menu(t("View", "보기"), [
            item(t("Back to My Home", "내 집으로 돌아가기"), #selector(goHome(_:)), "0", mine: true),
            item(t("Open the Demo Home", "데모 집 열기"), #selector(openDemo(_:)), mine: true),
            item(t("Reload", "새로 고침"), #selector(WKWebView.reload(_:)), "r"),
            .separator(),
            item(t("Enter Full Screen", "전체 화면 시작"), #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control])])
        NSApp.windowsMenu = menu(t("Window", "윈도우"), [
            item(t("CompAnIon Window", "CompAnIon 창"), #selector(showMain(_:)), "1", mine: true),
            .separator(),
            item(t("Close", "닫기"), #selector(NSWindow.performClose(_:)), "w"),
            item(t("Minimize", "최소화"), #selector(NSWindow.performMiniaturize(_:)), "m"),
            item(t("Zoom", "확대/축소"), #selector(NSWindow.performZoom(_:)))])
        NSApp.helpMenu = menu(t("Help", "도움말"), [
            item(t("About CompAnIon on the Web", "웹사이트에서 CompAnIon 알아보기"), #selector(openWebsite(_:)), mine: true),
            item(t("Set Up the Mac mini", "맥미니에 설치하는 법"), #selector(openGuide(_:)), mine: true),
            item(t("Privacy Policy", "개인정보 처리방침"), #selector(openPrivacy(_:)), mine: true)])
        return bar
    }
}
