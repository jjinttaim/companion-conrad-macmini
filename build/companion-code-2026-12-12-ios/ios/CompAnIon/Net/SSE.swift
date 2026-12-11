// Server-Sent Events 읽기. 맥미니의 /api/events 는 바뀐 것이 생길 때마다 "event: 이름\ndata: JSON\n\n" 을 보냅니다.
// URLSession 의 줄 단위 읽기(lines)는 빈 줄을 건너뛰어서 사건의 경계를 잃기 때문에, 바이트를 직접 나눕니다.

import Foundation

struct SSEParser {
    private var line: [UInt8] = []
    private var event = ""
    private var data = ""
    private var hasData = false

    /// 바이트 하나를 넣습니다. 사건 하나가 끝났으면 (이름, 자료) 를 돌려줍니다.
    mutating func feed(_ byte: UInt8) -> (name: String, data: String)? {
        if byte == 0x0D { return nil }                 // \r 은 버림 (\r\n 도 \n 으로)
        guard byte == 0x0A else {
            line.append(byte)
            return nil
        }
        let text = String(decoding: line, as: UTF8.self)
        line.removeAll(keepingCapacity: true)
        if text.isEmpty {
            defer { event = ""; data = ""; hasData = false }
            guard hasData else { return nil }
            return (event.isEmpty ? "message" : event, data)
        }
        if text.hasPrefix(":") { return nil }           // 설명 줄 (keep-alive)
        let field: Substring
        var value: Substring
        if let colon = text.firstIndex(of: ":") {
            field = text[text.startIndex..<colon]
            value = text[text.index(after: colon)...]
            if value.hasPrefix(" ") { value = value.dropFirst() }
        } else {
            field = Substring(text)
            value = ""
        }
        switch field {
        case "event": event = String(value)
        case "data":
            data = hasData ? data + "\n" + String(value) : String(value)
            hasData = true
        default: break                                   // id, retry 는 쓰지 않음
        }
        return nil
    }

    /// 문자열 전체를 넣고 나온 사건들을 돌려줍니다 (시험용).
    mutating func feed(_ text: String) -> [(name: String, data: String)] {
        var out: [(name: String, data: String)] = []
        for b in text.utf8 {
            if let ev = feed(b) { out.append(ev) }
        }
        return out
    }
}
