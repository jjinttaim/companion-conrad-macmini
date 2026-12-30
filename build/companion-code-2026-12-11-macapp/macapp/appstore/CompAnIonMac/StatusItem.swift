// 메뉴 막대(상단바)의 상태: 네모 셋 = 행정(초록), 감사(보라), 판사 칩(흰색, 밝은 막대에서는 검정).
// 채운 네모 = 정상, 빈 네모 = 멈춤 또는 연결 안 됨. 끊긴 기기가 있으면 빨간 네모가 하나 더 붙습니다.
// 내용은 화면(app.js)이 보내 준 그대로이고, 앱이 따로 묻지 않습니다.

import AppKit

@MainActor
final class StatusItem {
    struct Row { let text: String; let color: String; let on: Bool }

    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let open: Selector
    private weak var target: AnyObject?
    private var live = false, exec = false, audit = false, judge = false, demo = false
    private var cut = 0
    private var rows: [Row] = []
    private var map: NSImage?
    private var watch: NSKeyValueObservation?

    init(target: AnyObject, open: Selector) {
        self.target = target
        self.open = open
        item.autosaveName = "CompAnIonStatus"
        // 밝은/어두운 메뉴 막대가 바뀌면 다시 그림
        watch = item.button?.observe(\.effectiveAppearance) { [weak self] _, _ in
            DispatchQueue.main.async { MainActor.assumeIsolated { self?.draw() } }
        }
        offline()
    }

    func offline() {
        live = false; rows = []; map = nil; cut = 0
        draw(); buildMenu()
    }

    /// 화면이 보낸 {kind: "status", live, exec, audit, judge, cut, rows: [{t, c, on}], map, map_w, map_h}
    func update(_ d: [String: Any], demo isDemo: Bool) {
        func flag(_ k: String) -> Bool { (d[k] as? NSNumber)?.boolValue ?? false }
        live = flag("live"); exec = flag("exec"); audit = flag("audit"); judge = flag("judge"); demo = isDemo
        cut = (d["cut"] as? NSNumber)?.intValue ?? 0
        rows = (d["rows"] as? [[String: Any]] ?? []).prefix(12).compactMap { r in
            guard let t = r["t"] as? String, !t.isEmpty else { return nil }
            return Row(text: String(t.prefix(120)), color: r["c"] as? String ?? "", on: (r["on"] as? NSNumber)?.boolValue ?? false)
        }
        map = StatusItem.picture(d)
        draw(); buildMenu()
    }

    /// 구조도: data:image/png;base64,… 300 KB 까지, 크기는 점 단위 40~400 x 20~300
    private static func picture(_ d: [String: Any]) -> NSImage? {
        let pre = "data:image/png;base64,"
        guard let s = d["map"] as? String, s.hasPrefix(pre), s.utf8.count < 300_000,
              let w = (d["map_w"] as? NSNumber)?.doubleValue, let h = (d["map_h"] as? NSNumber)?.doubleValue,
              (40...400).contains(w), (20...300).contains(h),
              let data = Data(base64Encoded: String(s.dropFirst(pre.count))), let img = NSImage(data: data) else { return nil }
        img.size = NSSize(width: w, height: h)
        return img
    }

    private static let green = NSColor(srgbRed: 0x2c / 255, green: 1, blue: 5 / 255, alpha: 1)
    private static let violet = NSColor(srgbRed: 0xbf / 255, green: 0, blue: 1, alpha: 1)
    private static let red = NSColor(srgbRed: 1, green: 0x4d / 255, blue: 0x4d / 255, alpha: 1)

    private func draw() {
        guard let button = item.button else { return }
        let dark = button.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua, .vibrantLight, .vibrantDark]).map { $0 == .darkAqua || $0 == .vibrantDark } ?? true
        let ink = dark ? NSColor(white: 0.95, alpha: 1) : NSColor(white: 0.08, alpha: 1)
        let off = dark ? NSColor(white: 1, alpha: 0.45) : NSColor(white: 0, alpha: 0.45)
        let rim: NSColor? = dark ? nil : NSColor(white: 0, alpha: 0.55)
        let cells: [(NSColor, Bool)] = [(StatusItem.green, live && exec), (StatusItem.violet, live && audit), (ink, live && judge)]
        let showCut = live && cut > 0
        let img = NSImage(size: NSSize(width: showCut ? 40 : 28, height: 18), flipped: false) { _ in
            func square(_ x: Double, _ fill: NSColor?, _ edge: NSColor) {
                let r = NSRect(x: x + 0.5, y: 5.5, width: 7, height: 7)
                if let fill { fill.setFill(); r.fill() }
                edge.setStroke(); NSBezierPath(rect: r).stroke()
            }
            for (i, c) in cells.enumerated() { square(1 + Double(i) * 9, c.1 ? c.0 : nil, c.1 ? (rim ?? c.0) : off) }
            if showCut { square(31, StatusItem.red, StatusItem.red) }
            return true
        }
        button.image = img
        let say = rows.first?.text ?? Shell.text("CompAnIon, not connected", "CompAnIon, 연결 안 됨")
        button.toolTip = say
        button.setAccessibilityLabel(say)
    }

    /// 메뉴 줄 앞의 작은 네모: 켜졌으면 채움, 아니면 테두리만. 메뉴는 늘 어두운 모양이라 판사는 흰색
    private static func swatch(_ row: Row) -> NSImage {
        let color: NSColor = ["exec": green, "audit": violet, "judge": NSColor(white: 0.95, alpha: 1), "block": red][row.color] ?? NSColor(white: 1, alpha: 0.45)
        return NSImage(size: NSSize(width: 12, height: 12), flipped: false) { _ in
            let r = NSRect(x: 1.5, y: 1.5, width: 9, height: 9)
            if row.on { color.setFill(); r.fill() } else { NSColor(white: 1, alpha: 0.45).setStroke(); NSBezierPath(rect: r).stroke() }
            return true
        }
    }

    private func buildMenu() {
        let menu = NSMenu()
        menu.autoenablesItems = false
        menu.appearance = NSAppearance(named: .darkAqua)     // 앱 창과 같은 어두운 메뉴 (삼권의 색이 잘 보이게)
        func note(_ s: String) { let i = NSMenuItem(title: s, action: nil, keyEquivalent: ""); i.isEnabled = false; menu.addItem(i) }
        if !live || rows.isEmpty {
            note(Shell.text("Not connected to CompAnIon", "CompAnIon 에 연결되지 않음"))
        } else {
            if demo { note(Shell.text("Demo home, simulated", "데모 집 (흉내 낸 것)")) }
            if let map {
                let box = NSView(frame: NSRect(x: 0, y: 0, width: map.size.width + 28, height: map.size.height + 12))
                let view = NSImageView(image: map)
                view.frame = NSRect(x: 14, y: 6, width: map.size.width, height: map.size.height)
                view.setAccessibilityElement(false)          // 같은 내용이 아래 줄 글로 있음
                box.addSubview(view)
                let i = NSMenuItem(); i.view = box
                menu.addItem(i)
                menu.addItem(.separator())
            }
            for row in rows {
                let i = NSMenuItem(title: row.text, action: open, keyEquivalent: "")
                i.target = target
                i.image = StatusItem.swatch(row)
                menu.addItem(i)
            }
        }
        menu.addItem(.separator())
        let show = NSMenuItem(title: Shell.text("Open CompAnIon", "CompAnIon 열기"), action: open, keyEquivalent: "")
        show.target = target
        menu.addItem(show)
        menu.addItem(NSMenuItem(title: Shell.text("Quit CompAnIon", "CompAnIon 종료"), action: #selector(NSApplication.terminate(_:)), keyEquivalent: ""))
        item.menu = menu
    }
}
