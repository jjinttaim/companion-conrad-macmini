// 앱 전체가 함께 쓰는 값: 언어, 판 번호, 창구 주소, 밖으로 열어도 되는 주소.

import Foundation

enum Shell {
    static let korean = Bundle.main.preferredLocalizations.first == "ko"
    static func text(_ en: String, _ ko: String) -> String { korean ? ko : en }

    static let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.0"

    static let website = "https://companion-conrad.vercel.app/"
    static let guide = "https://github.com/jjinttaim/companion-conrad-macmini"
    static let privacy = "https://github.com/jjinttaim/companion-conrad-macmini/blob/ios-app/build/companion-code-2026-12-12-ios/ios/AppStore/privacy-policy.md"

    /// 화면이 열어 달라고 할 수 있는 바깥 주소: AI 로그인 두 곳과 이 프로젝트의 페이지. 나머지는 열지 않음
    private static let outside = ["https://openrouter.ai/", "https://auth.openai.com/", website, guide]

    static func outsideURL(_ text: String) -> URL? {
        guard text.count <= 4000, outside.contains(where: { text.hasPrefix($0) }),
              text.unicodeScalars.allSatisfy({ $0.value > 0x20 && $0.value != 0x7f && $0 != "\"" && $0 != "\\" }) else { return nil }
        return URL(string: text)
    }

    /// 창구 주소: http(s):// 로 시작하고 주소에 쓰이는 글자만
    static func serverURL(_ text: String) -> URL? {
        guard text.range(of: #"^https?://[A-Za-z0-9.:/_\-\[\]%]{3,190}$"#, options: .regularExpression) != nil,
              let url = URL(string: text), let host = url.host, !host.isEmpty else { return nil }
        return url
    }

    static func sameOrigin(_ a: URL, _ b: URL) -> Bool {
        func port(_ u: URL) -> Int { u.port ?? (u.scheme?.lowercased() == "https" ? 443 : 80) }
        return a.scheme?.lowercased() == b.scheme?.lowercased() && a.host?.lowercased() == b.host?.lowercased() && port(a) == port(b)
    }
}

/// 무엇을 열어 두었나. 아무것도 고르지 않았으면 첫 화면
enum Home: Equatable {
    case none, demo, hub(URL)

    private static let store = UserDefaults.standard

    static func load() -> Home {
        switch store.string(forKey: "home") {
        case "demo": return .demo
        case "hub": return lastServer.map { .hub($0) } ?? .none
        default: return .none
        }
    }

    static var lastServer: URL? { store.string(forKey: "server").flatMap(Shell.serverURL) }

    func save() {
        switch self {
        case .none: Home.store.removeObject(forKey: "home")
        case .demo: Home.store.set("demo", forKey: "home")
        case .hub(let url):
            Home.store.set("hub", forKey: "home")
            Home.store.set(url.absoluteString, forKey: "server")
        }
    }
}
