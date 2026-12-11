// 기록: 명령 기록(무엇을 어디서 말했는지)과 사건 기록(판사 칩, 감사, 행정이 한 일).
// 이 앱이 보여 주는 것은 맥미니의 앱 창구가 적어 둔 사본입니다. 증거가 되는 서명 기록은 판사 칩과 허브에 있습니다.

import SwiftUI

struct RecordsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        VStack(spacing: 0) {
            HStack {
                Text(L10n.t("g_records")).font(Theme.sans(22, .semibold, relativeTo: .title2)).foregroundStyle(Theme.ink)
                Spacer()
                LinkIndicator()
            }
            .padding(.horizontal, 18)
            .padding(.top, 14)
            Segmented(items: [(RecordsPage.history, L10n.t("p_history")), (RecordsPage.log, L10n.t("p_log"))],
                      selection: $model.recordsPage, id: "records")
                .padding(.horizontal, 18)
                .padding(.vertical, 12)
            if !model.isConnected {
                NoConnection()
                Spacer()
            } else if model.recordsPage == .history {
                HistoryList()
            } else {
                EventList()
            }
        }
    }
}

// ---------------------------------------------------------------------- 명령 기록

struct HistoryList: View {
    @Environment(AppModel.self) private var model
    @State private var items: [TalkItem] = []
    @State private var more = false
    @State private var via = ""
    @State private var search = ""
    @State private var loading = false
    @State private var failed: String?

    private let vias = ["", "phone", "voice", "screen", "app", "terminal"]

    var body: some View {
        VStack(spacing: 0) {
            VStack(spacing: 10) {
                HStack(spacing: 8) {
                    Image(systemName: "magnifyingglass").font(.system(size: 13)).foregroundStyle(Theme.muted)
                    TextField(L10n.t("hist_search"), text: $search)
                        .font(Theme.sans(15, relativeTo: .body))
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .submitLabel(.search)
                        .onSubmit { Task { await load(reset: true) } }
                    if !search.isEmpty {
                        Button { search = ""; Task { await load(reset: true) } } label: {
                            Image(systemName: "xmark").font(.system(size: 12, weight: .semibold)).foregroundStyle(Theme.muted)
                        }
                        .accessibilityLabel(L10n.t("clear"))
                    }
                }
                .padding(.horizontal, 12).padding(.vertical, 9)
                .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.line, lineWidth: 1))
                ScrollView(.horizontal) {
                    HStack(spacing: 8) {
                        ForEach(vias, id: \.self) { v in
                            Chip(text: v.isEmpty ? L10n.t("via_all") : Icons.viaLabel(v), icon: v.isEmpty ? nil : Icons.via(v), on: via == v) {
                                via = v
                                Task { await load(reset: true) }
                            }
                        }
                    }
                }
                .scrollIndicators(.hidden)
            }
            .padding(.horizontal, 18)
            .padding(.bottom, 8)
            Rule()
            List {
                if let failed {
                    Text(failed).font(Theme.sans(14, relativeTo: .body)).foregroundStyle(Theme.block).plainRow()
                }
                if items.isEmpty && !loading && failed == nil {
                    Text(search.isEmpty && via.isEmpty ? L10n.t("hist_empty") : L10n.t("hist_none_found"))
                        .font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.muted).plainRow()
                }
                ForEach(Array(shown.enumerated()), id: \.element.id) { i, item in
                    if i == 0 || !Calendar.current.isDate(Date(timeIntervalSince1970: shown[i - 1].ts), inSameDayAs: Date(timeIntervalSince1970: item.ts)) {
                        DayDivider(ts: item.ts).plainRow()
                    }
                    TalkRow(item: item, compact: true).plainRow()
                }
                if more {
                    Button(L10n.t("load_more")) { Task { await load(reset: false) } }
                        .buttonStyle(LineButtonStyle())
                        .plainRow()
                }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .refreshable { await load(reset: true) }
        }
        .task { await load(reset: true) }
        .onChange(of: model.talk.last?.id) { _, _ in
            // 새 말이 오면 맨 위(최신)에 더함
            guard let last = model.talk.last, !last.local, !items.contains(where: { $0.id == last.id }) else { return }
            if via.isEmpty || (last.kind == "said" && last.via == via) { items.insert(last, at: 0) }
        }
    }

    /// 서버는 최신 것부터 줌. 화면은 위에서 아래로 최신 → 예전
    private var shown: [TalkItem] { items }

    private func load(reset: Bool) async {
        loading = true
        defer { loading = false }
        let before = reset ? nil : items.last?.ts
        do {
            let page = try await model.history(before: before, via: via, query: search.trimmingCharacters(in: .whitespaces))
            failed = nil
            if reset { items = page.items } else { items += page.items.filter { p in !items.contains { $0.id == p.id } } }
            more = page.more
        } catch {
            failed = (error as? GateError)?.message ?? L10n.t("err_generic")
        }
    }
}

// ---------------------------------------------------------------------- 사건 기록

struct EventList: View {
    @Environment(AppModel.self) private var model
    @State private var items: [LogItem] = []
    @State private var more = false
    @State private var important = false
    @State private var branch = ""
    @State private var device = ""
    @State private var selected: LogItem?
    @State private var failed: String?

    var body: some View {
        VStack(spacing: 0) {
            ScrollView(.horizontal) {
                HStack(spacing: 8) {
                    Chip(text: L10n.t("log_important"), icon: "exclamationmark", on: important) {
                        important.toggle(); reload()
                    }
                    ForEach(["", "exec", "audit", "judge"], id: \.self) { b in
                        Chip(text: b.isEmpty ? L10n.t("log_all") : L10n.t(b), on: branch == b, color: b.isEmpty ? Theme.ink : Theme.color(of: b)) {
                            branch = b; reload()
                        }
                    }
                    Menu {
                        Button(L10n.t("log_device")) { device = ""; reload() }
                        ForEach(model.devices) { d in
                            Button(d.label) { device = d.name; reload() }
                        }
                    } label: {
                        HStack(spacing: 5) {
                            Image(systemName: "line.3.horizontal.decrease").font(.system(size: 11, weight: .semibold))
                            Text(device.isEmpty ? L10n.t("log_device") : model.label(of: device)).lineLimit(1)
                        }
                        .font(Theme.sans(13, .medium, relativeTo: .subheadline))
                        .foregroundStyle(device.isEmpty ? Theme.ink : .black)
                        .padding(.horizontal, 10).padding(.vertical, 6)
                        .background(device.isEmpty ? Color.clear : Theme.ink)
                        .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(device.isEmpty ? Theme.line : Theme.ink, lineWidth: 1))
                    }
                }
                .padding(.horizontal, 18)
            }
            .scrollIndicators(.hidden)
            .padding(.bottom, 8)
            Rule()
            List {
                if let failed {
                    Text(failed).font(Theme.sans(14, relativeTo: .body)).foregroundStyle(Theme.block).plainRow()
                }
                if items.isEmpty && failed == nil {
                    Text(L10n.t("log_empty")).font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.muted).plainRow()
                }
                ForEach(Array(items.enumerated()), id: \.element.id) { i, item in
                    if i == 0 || !Calendar.current.isDate(Date(timeIntervalSince1970: items[i - 1].ts), inSameDayAs: Date(timeIntervalSince1970: item.ts)) {
                        DayDivider(ts: item.ts).plainRow()
                    }
                    Button { selected = item } label: { LogRow(item: item) }
                        .buttonStyle(.plain)
                        .plainRow()
                        .accessibilityHint(L10n.t("log_detail"))
                }
                if more {
                    Button(L10n.t("load_more")) { Task { await load(reset: false) } }
                        .buttonStyle(LineButtonStyle())
                        .plainRow()
                }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .refreshable { await load(reset: true) }
        }
        .task { await load(reset: true) }
        .onChange(of: model.recentLog.first?.id) { _, _ in
            guard let first = model.recentLog.first, !items.contains(where: { $0.id == first.id }) else { return }
            if (branch.isEmpty || first.branch == branch) && (device.isEmpty || first.device == device) && (!important || first.isImportant) {
                items.insert(first, at: 0)
            }
        }
        .sheet(item: $selected) { item in
            LogDetail(item: item)
                .presentationDetents([.medium, .large])
                .presentationBackground(Theme.surface)
        }
    }

    private func reload() { Task { await load(reset: true) } }

    private func load(reset: Bool) async {
        let before = reset ? nil : items.last?.ts
        do {
            let page = try await model.log(before: before, branch: branch, device: device, important: important)
            failed = nil
            if reset { items = page.items } else { items += page.items.filter { p in !items.contains { $0.id == p.id } } }
            more = page.more
        } catch {
            failed = (error as? GateError)?.message ?? L10n.t("err_generic")
        }
    }
}

struct LogDetail: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let item: LogItem

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                HStack {
                    PowerTag(power: item.isCut ? "block" : item.branch)
                    Spacer()
                    Button { dismiss() } label: {
                        Image(systemName: "xmark").font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.ink)
                            .frame(width: 32, height: 32)
                    }
                    .accessibilityLabel(L10n.t("close"))
                }
                Text(model.lineFor(code: item.code, device: item.device, health: item.health, brain: item.brain))
                    .font(Theme.sans(20, .medium, relativeTo: .title3))
                    .foregroundStyle(item.isCut ? Theme.block : Theme.ink)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.vertical, 12)
                Rule()
                field("f_time", Fmt.dateTime(item.ts))
                field("f_code", item.code, mono: true)
                field("f_branch", L10n.t(or: item.branch, item.branch))
                if let d = item.device, !d.isEmpty { field("f_device", model.label(of: d)) }
                if let v = item.verdict { field("f_verdict", L10n.t(or: "vd_" + v, v)) }
                if let s = item.score { field("f_score", Fmt.num(s, digits: 2), mono: true) }
                if let t = item.threshold { field("f_threshold", Fmt.num(t, digits: 2), mono: true) }
                if let a = item.auditor { field("f_auditor", L10n.t(or: "auditor_" + a, a)) }
                if let r = item.result, !r.isEmpty { field("f_result", r, mono: true) }
                if let r = item.reason, !r.isEmpty { field("f_reason", r) }
                if let ok = item.ok { field("f_ok", L10n.t(ok ? "yes" : "no")) }
                InfoText(text: L10n.t("evidence_note")).padding(.top, 16)
            }
            .padding(20)
        }
    }

    private func field(_ key: String, _ value: String, mono: Bool = false) -> some View {
        VStack(spacing: 0) {
            HStack(alignment: .firstTextBaseline) {
                Text(L10n.t(key)).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.muted)
                    .frame(width: 110, alignment: .leading)
                Text(value).font(mono ? Theme.mono(13) : Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.ink)
                    .textSelection(.enabled)
                Spacer(minLength: 0)
            }
            .padding(.vertical, 10)
            Rule()
        }
        .accessibilityElement(children: .combine)
    }
}

extension View {
    /// 목록의 줄을 검은 바탕, 선 없음, 같은 여백으로
    func plainRow() -> some View {
        self.listRowBackground(Theme.surface)
            .listRowSeparator(.hidden)
            .listRowInsets(EdgeInsets(top: 7, leading: 18, bottom: 7, trailing: 18))
    }
}
