// 글자표: 영어와 한국어. 맥 앱의 i18n.js 를 그대로 옮긴 strings.json (ios/tools/make_strings.mjs) 에서 읽습니다.
// 언어는 시스템 언어와 따로, 앱의 첫 실행 화면에서 고릅니다 (맥 앱과 같은 방식).
// {dev} 같은 자리는 값으로 채우고, 한국어의 {이/가} {을/를} {은/는} 은 이름의 받침에 맞춰 고릅니다.

import Foundation

enum L10n {
    /// 지금 언어 ("en" 또는 "ko"). AppModel 이 설정에서 바꿉니다.
    static var lang: String = "en"

    private static let table: [String: [String: Any]] = {
        guard let url = Bundle.main.url(forResource: "strings", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: [String: Any]] else {
            return [:]
        }
        return obj
    }()

    static var hasTable: Bool { !table.isEmpty }

    static func raw(_ key: String) -> Any? {
        if let v = table[lang]?[key] { return v }
        return table["en"]?[key]
    }

    /// 낱말 하나. 표에 없으면 열쇠를 그대로 (빠진 낱말이 눈에 띄게).
    static func t(_ key: String, _ vars: [String: String] = [:]) -> String {
        guard var s = raw(key) as? String else { return key }
        if !vars.isEmpty {
            if lang == "ko", let dev = vars["dev"] { s = josa(s, dev) }
            for (k, v) in vars { s = s.replacingOccurrences(of: "{\(k)}", with: v) }
        }
        return s
    }

    /// 표에 있으면 그 낱말, 없으면 fallback
    static func t(or key: String, _ fallback: String) -> String {
        (raw(key) as? String) ?? fallback
    }

    static func list(_ key: String) -> [String] {
        (raw(key) as? [String]) ?? []
    }

    static var locale: Locale { Locale(identifier: lang == "ko" ? "ko_KR" : "en_US") }

    // ------------------------------------------------------------------ 한국어 조사
    static func hasBatchim(_ word: String) -> Bool {
        guard let last = word.unicodeScalars.last else { return false }
        let v = last.value
        if v >= 0xAC00 && v <= 0xD7A3 { return (v - 0xAC00) % 28 != 0 }
        let ch = Character(last).lowercased()
        return "lmnr".contains(ch) || "136780".contains(ch)
    }

    static func josa(_ text: String, _ label: String) -> String {
        let b = hasBatchim(label)
        var s = text
        for pair in ["이/가", "을/를", "은/는"] {
            let parts = pair.split(separator: "/").map(String.init)
            s = s.replacingOccurrences(of: "{\(pair)}", with: b ? parts[0] : parts[1])
        }
        return s
    }
}

// ---------------------------------------------------------------------- 숫자와 시간

enum Fmt {
    static func num(_ v: Double, digits: Int = 0) -> String {
        let f = NumberFormatter()
        f.locale = L10n.locale
        f.numberStyle = .decimal
        f.minimumFractionDigits = digits
        f.maximumFractionDigits = digits
        return f.string(from: NSNumber(value: v)) ?? String(v)
    }

    static func bps(_ v: Double?) -> String {
        guard let v else { return "-" }
        if v < 1000 { return num(v) + " " + L10n.t("b_per_s") }
        if v < 1e6 { return num(v / 1000, digits: v < 10000 ? 1 : 0) + " " + L10n.t("kb_per_s") }
        return num(v / 1e6, digits: 1) + " " + L10n.t("mb_per_s")
    }

    static func bpsShort(_ v: Double) -> String {
        if v < 1000 { return String(Int(v.rounded())) }
        if v < 1e6 {
            let k = v / 1000
            return (k < 10 && v.truncatingRemainder(dividingBy: 1000) != 0 ? String(format: "%.1f", k) : String(Int(k.rounded()))) + "k"
        }
        return String(format: "%.1f", v / 1e6).replacingOccurrences(of: ".0", with: "") + "M"
    }

    private static func formatter(_ template: String) -> DateFormatter {
        let f = DateFormatter()
        f.locale = L10n.locale
        f.setLocalizedDateFormatFromTemplate(template)
        return f
    }

    static func time(_ ts: Double, seconds: Bool = false) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_GB")
        f.dateFormat = seconds ? "HH:mm:ss" : "HH:mm"
        return f.string(from: Date(timeIntervalSince1970: ts))
    }

    static func day(_ ts: Double) -> String {
        let d = Date(timeIntervalSince1970: ts)
        let cal = Calendar.current
        if cal.isDateInToday(d) { return L10n.t("today") }
        if cal.isDateInYesterday(d) { return L10n.t("yesterday") }
        return formatter("EEE MMM d").string(from: d)
    }

    static func dateTime(_ ts: Double) -> String {
        formatter("MMM d HH:mm:ss").string(from: Date(timeIntervalSince1970: ts))
    }

    static func ago(_ ts: Double, now: Double = Date().timeIntervalSince1970) -> String {
        let s = max(0, now - ts)
        if s < 10 { return L10n.t("just_now") }
        if s < 60 { return L10n.t("ago_s", ["n": String(Int(s))]) }
        if s < 3600 { return L10n.t("ago_m", ["n": String(Int(s / 60))]) }
        if s < 86400 { return L10n.t("ago_h", ["n": String(Int(s / 3600))]) }
        return L10n.t("ago_d", ["n": String(Int(s / 86400))])
    }
}
