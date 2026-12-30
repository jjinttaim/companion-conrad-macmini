// 앱 안에 든 화면을 웹 보기에 건네줍니다: companion-app://app/…
//
//   /start      첫 화면 (web/start.html)
//   /demo       데모 집 = 창구의 화면(static/index.html)에 데모 스크립트 둘을 먼저 불러오게 한 것
//   /static/…   창구의 화면 파일 그대로 (pi/companion/appgate/static)
//   /web/…      이 판에만 있는 파일 (appstore/web)
//
// 모두 앱 꾸러미 안의 파일입니다. 바깥에서 코드를 내려받지 않습니다.

import Foundation
import WebKit

final class AppScheme: NSObject, WKURLSchemeHandler {
    static let name = "companion-app"
    static let demo = URL(string: "companion-app://app/demo")!

    static func start(server: URL? = nil, reason: String = "") -> URL {
        var c = URLComponents(string: "companion-app://app/start")!
        var q: [URLQueryItem] = []
        if let server { q.append(URLQueryItem(name: "server", value: server.absoluteString)) }
        if !reason.isEmpty { q.append(URLQueryItem(name: "reason", value: reason)) }
        if !q.isEmpty { c.queryItems = q }
        return c.url!
    }

    private static let types = ["html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8",
                                "woff2": "font/woff2", "svg": "image/svg+xml", "png": "image/png", "txt": "text/plain; charset=utf-8"]

    private static func file(_ folder: String, _ name: String) -> Data? {
        let parts = name.split(separator: "/", omittingEmptySubsequences: false)
        guard !parts.isEmpty, parts.allSatisfy({ !$0.isEmpty && !$0.hasPrefix(".") }), let root = Bundle.main.resourceURL else { return nil }
        return try? Data(contentsOf: root.appendingPathComponent(folder).appendingPathComponent(name))
    }

    static func demoPage() -> Data? {
        let mark = "<script src=\"/static/i18n.js\"></script>"
        guard let data = file("static", "index.html"), let page = String(data: data, encoding: .utf8), page.contains(mark) else { return nil }
        let tags = "<script>window.__companionDemoVersion = \"\(Shell.version)\";</script>\n"
            + "<script src=\"/web/demo_lines.js\"></script>\n<script src=\"/web/demo.js\"></script>\n"
        return page.replacingOccurrences(of: mark, with: tags + mark).data(using: .utf8)
    }

    static func load(_ path: String) -> (data: Data, type: String)? {
        let data: Data?, ext: String
        switch path {
        case "/start": (data, ext) = (file("web", "start.html"), "html")
        case "/demo": (data, ext) = (demoPage(), "html")
        default:
            ext = (path as NSString).pathExtension.lowercased()
            if path.hasPrefix("/static/") { data = file("static", String(path.dropFirst(8))) }
            else if path.hasPrefix("/web/") { data = file("web", String(path.dropFirst(5))) }
            else { data = nil }
        }
        guard let data, let type = types[ext] else { return nil }
        return (data, type)
    }

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url else { task.didFailWithError(URLError(.badURL)); return }
        let found = AppScheme.load(url.path)
        let body = found?.data ?? Data()
        let head = ["Content-Type": found?.type ?? "text/plain", "Content-Length": String(body.count), "Cache-Control": "no-store"]
        guard let reply = HTTPURLResponse(url: url, statusCode: found == nil ? 404 : 200, httpVersion: "HTTP/1.1", headerFields: head) else {
            task.didFailWithError(URLError(.cannotDecodeContentData))
            return
        }
        task.didReceive(reply)
        task.didReceive(body)
        task.didFinish()
    }

    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}        // 한 번에 다 건네므로 멈출 것이 없음
}
