// 통계: 판사 칩이 잰 송신량, 감사 점수, 보호 사건, 행정 활동, 명령 시각, 건강, 감사 응답 시간.
// 숫자는 맥미니의 앱 창구가 기록한 것(/api/stats)이고, 비어 있는 칸은 "모름"이라 0 으로 채우지 않습니다.

import Charts
import SwiftUI

struct StatsView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduce
    @State private var range = "24h"
    @State private var device = ""
    @State private var stats: Stats?
    @State private var failed: String?
    @State private var grown = false
    @Environment(\.wideLayout) private var wide

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                HStack {
                    Text(L10n.t("p_stats")).font(Theme.sans(22, .semibold, relativeTo: .title2)).foregroundStyle(Theme.ink)
                    Spacer()
                    LinkIndicator()
                }
                .padding(.top, 14)
                InfoText(text: L10n.t("sub_stats")).padding(.top, 4)
                Segmented(items: ["1h", "24h", "7d", "30d"].map { ($0, L10n.t("rng_" + $0)) }, selection: $range)
                    .padding(.top, 14)
                deviceMenu.padding(.top, 10)
                if !model.isConnected {
                    NoConnection()
                } else if let s = stats {
                    content(s)
                } else if let failed {
                    Text(failed).font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.block).padding(.top, 30)
                } else {
                    ProgressView().tint(Theme.ink).frame(maxWidth: .infinity).padding(.top, 60)
                }
            }
            .padding(.horizontal, 18)
            .padding(.bottom, 30)
        }
        .scrollIndicators(.hidden)
        .environment(\.locale, L10n.locale)
        .task(id: "\(range)|\(device)|\(model.isConnected)|\(model.demo)") { await load() }
        .refreshable { await load() }
    }

    private var deviceMenu: some View {
        Menu {
            Button(L10n.t("all_devices")) { device = "" }
            ForEach(model.devices) { d in Button(d.label) { device = d.name } }
        } label: {
            HStack(spacing: 6) {
                Image(systemName: device.isEmpty ? "square.grid.2x2" : Icons.kind(model.devices.first { $0.name == device }?.kind))
                    .font(.system(size: 12, weight: .medium))
                Text(device.isEmpty ? L10n.t("all_devices") : model.label(of: device))
                Image(systemName: "chevron.down").font(.system(size: 10, weight: .semibold))
            }
            .font(Theme.sans(14, .medium, relativeTo: .subheadline))
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, 12).padding(.vertical, 8)
            .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.line, lineWidth: 1))
        }
        .accessibilityLabel(L10n.t("f_device"))
    }

    private func load() async {
        guard model.isConnected else { return }
        do {
            let s = try await model.stats(range: range, device: device)
            failed = nil
            grown = false
            stats = s
            try? await Task.sleep(nanoseconds: 60_000_000)
            withAnimation(.companion(reduce, .easeOut(duration: 0.8))) { grown = true }
        } catch {
            failed = (error as? GateError)?.message ?? L10n.t("err_generic")
        }
    }

    // ------------------------------------------------------------------ 내용
    @ViewBuilder
    private func content(_ s: Stats) -> some View {
        if s.simulation == true || model.demo {
            HStack(spacing: 8) {
                SimulationStamp()
                Text(L10n.t("simulation_note")).font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.top, 14)
        }
        kpis(s)
        trafficBand(s)
        scoreBand(s)
        eventsBand(s)
        execBand(s)
        heatBand(s)
        whoBand(s)
        healthBand(s)
        latencyBand(s)
    }

    private var devs: [DeviceInfo] {
        let all = stats?.devices ?? model.devices
        return device.isEmpty ? all : all.filter { $0.name == device }
    }

    private func date(_ ts: Double) -> Date { Date(timeIntervalSince1970: ts) }

    private func xAxis(_ s: Stats) -> some AxisContent {
        let fmt: Date.FormatStyle
        if s.step >= 86400 {
            fmt = Date.FormatStyle().month(.defaultDigits).day()
        } else if s.step >= 3600 {
            fmt = Date.FormatStyle().weekday(.abbreviated).hour()
        } else {
            fmt = Date.FormatStyle().hour().minute()
        }
        return AxisMarks(values: ticks(s)) { _ in
            AxisGridLine(stroke: StrokeStyle(lineWidth: 0.5)).foregroundStyle(Theme.lineSoft)
            AxisValueLabel(format: fmt)
                .font(Theme.mono(9))
                .foregroundStyle(Theme.faint)
        }
    }

    /// 1시간은 15분, 24시간은 6시간, 7일은 2일, 30일은 7일마다. 이 폰의 시간대 기준. 양 끝 가까이는 빼서 글자가 잘리지 않게
    private func ticks(_ s: Stats) -> [Date] {
        let span: Double = s.end - s.start
        let every: Double = span <= 5400 ? 900 : (span <= 129_600 ? 21_600 : (span <= 691_200 ? 172_800 : 604_800))
        let tz: Double = Double(TimeZone.current.secondsFromGMT(for: Date(timeIntervalSince1970: s.start)))
        var t: Double = ((s.start + tz) / every).rounded(.up) * every - tz
        var out: [Date] = []
        while t <= s.end - span * 0.1 {
            if t >= s.start + span * 0.04 { out.append(Date(timeIntervalSince1970: t)) }
            t += every
        }
        return out
    }

    // ------------------------------------------------------------------ 숫자 칸
    private func kpis(_ s: Stats) -> some View {
        let tot = s.totals ?? [:], prev = s.prevTotals
        let up = s.uptime ?? [:]
        let ups = ["exec", "audit", "judge"].compactMap { up[$0] ?? nil }
        let upMin = ups.min() ?? 0
        func pct(_ v: Double??) -> String { (v ?? nil).map { Fmt.num($0, digits: 1) + "%" } ?? "-" }
        return LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 10), count: wide ? 4 : 2), spacing: 10) {
            kpi("kpi_cut", "block", tot["cut"] ?? 0, prev?["cut"])
            kpi("kpi_req", "judge", tot["req"] ?? 0, prev?["req"])
            kpi("kpi_flag", "audit", tot["flag"] ?? 0, prev?["flag"])
            kpi("kpi_cmd", "exec", tot["cmd"] ?? 0, prev?["cmd"])
            kpi("kpi_up", "none", upMin, nil, unit: "%",
                sub: L10n.t("up_of", ["e": pct(up["exec"]), "a": pct(up["audit"]), "j": pct(up["judge"])]))
        }
        .padding(.top, 16)
    }

    private func kpi(_ key: String, _ power: String, _ value: Double, _ prev: Double?, unit: String = "", sub: String = "") -> some View {
        let delta = prev.map { value - $0 }
        let dtext: String = delta.map { $0 == 0 ? L10n.t("kpi_same") : L10n.t("kpi_vs", ["d": ($0 > 0 ? "+" : "") + Fmt.num($0)]) } ?? ""
        return VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 6) {
                Rectangle().fill(power == "none" ? Theme.muted : Theme.color(of: power)).frame(width: 7, height: 7)
                Text(L10n.t(key)).font(Theme.sans(12, .medium, relativeTo: .caption)).foregroundStyle(Theme.muted).lineLimit(1)
            }
            HStack(alignment: .firstTextBaseline, spacing: 3) {
                CountText(value: grown ? value : 0, digits: unit == "%" ? 1 : 0,
                          color: power == "block" && value > 0 ? Theme.block : Theme.ink)
                if !unit.isEmpty { Text(unit).font(Theme.sans(14, relativeTo: .subheadline)).foregroundStyle(Theme.muted) }
            }
            if !dtext.isEmpty { Text(dtext).font(Theme.sans(11, relativeTo: .caption2)).foregroundStyle(Theme.faint) }
            if !sub.isEmpty { Text(sub).font(Theme.mono(9)).foregroundStyle(Theme.faint).lineLimit(2).minimumScaleFactor(0.8) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.lineSoft, lineWidth: 1))
        .accessibilityElement(children: .combine)
    }

    // ------------------------------------------------------------------ 송신량
    private struct Point: Identifiable {
        var id: String { "\(seg)-\(t.timeIntervalSince1970)-\(name)" }
        let t: Date
        let v: Double
        var seg = 0
        var name = ""
    }

    /// 비어 있는 칸에서 선을 끊기 위해 이어진 구간마다 번호를 붙임
    private func points(_ s: Stats, _ values: [Double?], name: String = "") -> [Point] {
        var out: [Point] = []
        var seg = 0
        for (i, v) in values.enumerated() where i < s.t.count {
            if let v { out.append(Point(t: date(s.t[i]), v: v * (grown ? 1 : 0), seg: seg, name: name)) } else { seg += 1 }
        }
        return out
    }

    private func trafficBand(_ s: Stats) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            BandHeader(title: L10n.t("s_traffic"), square: Theme.judge)
            InfoText(text: L10n.t("s_traffic_info"))
            ForEach(devs) { d in
                trafficRow(s, d)
                Rule()
            }
        }
    }

    /// 기기 하나의 송신량 줄. 한 식이 너무 커지면 컴파일러가 타입을 못 찾으므로 조각으로 나눔
    private func trafficRow(_ s: Stats, _ d: DeviceInfo) -> some View {
        let peak: [Double?] = s.traffic?[d.name]?.peak ?? []
        let pts: [Point] = points(s, peak)
        let cutTimes: [Stamp] = (s.cuts ?? []).filter { $0.device == d.name }.enumerated().map { Stamp(id: $0.offset, t: date($0.element.ts)) }
        let maxV: Double = peak.compactMap { $0 }.max() ?? 0
        let peakText: String = L10n.t("peak") + " " + Fmt.bps(maxV)
        return VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                Image(systemName: Icons.kind(d.kind)).font(.system(size: 11)).foregroundStyle(Theme.muted)
                Text(d.label).font(Theme.sans(14, .medium, relativeTo: .subheadline)).foregroundStyle(Theme.ink)
                Spacer()
                Text(peakText).font(Theme.mono(10)).foregroundStyle(Theme.faint)
            }
            if pts.isEmpty {
                Text(L10n.t("no_data")).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.faint).frame(height: 60)
            } else {
                trafficChart(s, d, pts, cutTimes, maxV)
                    .accessibilityLabel(L10n.t("s_traffic") + ": " + d.label)
                    .accessibilityValue(peakText + ", " + L10n.t("kpi_cut") + " " + String(cutTimes.count))
            }
        }
        .padding(.vertical, 12)
    }

    private struct Stamp: Identifiable {
        let id: Int
        let t: Date
    }

    private func trafficChart(_ s: Stats, _ d: DeviceInfo, _ pts: [Point], _ cutTimes: [Stamp], _ maxV: Double) -> some View {
        let lineText: String = d.canCut ? L10n.t("cut_line", ["v": Fmt.bps(d.threshBps)]) : L10n.t("alert_line", ["v": Fmt.bps(d.threshBps)])
        let top: Double = Swift.max(maxV, d.threshBps * 1.15, 1)
        let xDomain: ClosedRange<Date> = date(s.start)...date(s.end)
        return Chart {
            trafficMarks(pts)
            limitMark(d.threshBps, lineText)
            cutMarks(cutTimes)
        }
        .chartXScale(domain: xDomain)
        .chartYScale(domain: 0...top)
        .chartXAxis { xAxis(s) }
        .chartYAxis { bpsAxis() }
        .frame(height: 130)
    }

    @ChartContentBuilder
    private func trafficMarks(_ pts: [Point]) -> some ChartContent {
        ForEach(pts) { p in
            AreaMark(x: .value("t", p.t), y: .value("v", p.v), series: .value("seg", p.seg))
                .foregroundStyle(Theme.judge.opacity(0.10))
                .interpolationMethod(.monotone)
            LineMark(x: .value("t", p.t), y: .value("v", p.v), series: .value("seg", p.seg))
                .foregroundStyle(Theme.judge)
                .lineStyle(StrokeStyle(lineWidth: 1.4))
                .interpolationMethod(.monotone)
        }
    }

    @ChartContentBuilder
    private func limitMark(_ value: Double, _ text: String) -> some ChartContent {
        if value > 0 {
            RuleMark(y: .value("cut", value))
                .foregroundStyle(Theme.muted)
                .lineStyle(StrokeStyle(lineWidth: 1, dash: [4, 3]))
                .annotation(position: .top, alignment: .leading, spacing: 2) {
                    Text(text).font(Theme.mono(9)).foregroundStyle(Theme.faint)
                }
        }
    }

    @ChartContentBuilder
    private func cutMarks(_ stamps: [Stamp]) -> some ChartContent {
        ForEach(stamps) { c in
            RuleMark(x: .value("cut", c.t))
                .foregroundStyle(Theme.block)
                .lineStyle(StrokeStyle(lineWidth: 1.5))
                .annotation(position: .top, spacing: 0) {
                    Rectangle().fill(Theme.block).frame(width: 7, height: 7)
                }
        }
    }

    private func bpsAxis() -> some AxisContent {
        AxisMarks(position: .trailing, values: .automatic(desiredCount: 3)) { v in
            AxisGridLine(stroke: StrokeStyle(lineWidth: 0.5)).foregroundStyle(Theme.lineSoft)
            AxisValueLabel {
                if let x = v.as(Double.self) { Text(Fmt.bpsShort(x)).font(Theme.mono(9)).foregroundStyle(Theme.faint) }
            }
        }
    }

    // ------------------------------------------------------------------ 감사 점수
    private func scoreBand(_ s: Stats) -> some View {
        let scored: [DeviceInfo] = devs.filter { (s.score?[$0.name] ?? []).contains { $0 != nil } }
        return VStack(alignment: .leading, spacing: 0) {
            BandHeader(title: L10n.t("s_score"), square: Theme.audit)
            InfoText(text: L10n.t("s_score_info"))
            if scored.isEmpty {
                Text(L10n.t("no_data")).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.faint).padding(.top, 10)
            }
            ForEach(scored) { d in
                scoreRow(s, d)
            }
        }
    }

    private func scoreRow(_ s: Stats, _ d: DeviceInfo) -> some View {
        let pts: [Point] = points(s, s.score?[d.name] ?? [])
        let thr: Double = (s.auditThreshold?[d.name] ?? nil) ?? -1
        let thrText: String = thr >= 0 ? L10n.t("audit_line", ["v": Fmt.num(thr, digits: 2)]) : ""
        let xDomain: ClosedRange<Date> = date(s.start)...date(s.end)
        return VStack(alignment: .leading, spacing: 6) {
            Text(d.label).font(Theme.sans(14, .medium, relativeTo: .subheadline)).foregroundStyle(Theme.ink)
            Chart {
                scoreMarks(pts)
                flagMark(thr, thrText)
            }
            .chartXScale(domain: xDomain)
            .chartYScale(domain: 0...1)
            .chartXAxis { xAxis(s) }
            .chartYAxis { scoreAxis() }
            .frame(height: 110)
            .accessibilityLabel(L10n.t("s_score") + ": " + d.label)
        }
        .padding(.vertical, 12)
    }

    @ChartContentBuilder
    private func scoreMarks(_ pts: [Point]) -> some ChartContent {
        ForEach(pts) { p in
            LineMark(x: .value("t", p.t), y: .value("score", p.v), series: .value("seg", p.seg))
                .foregroundStyle(Theme.audit)
                .lineStyle(StrokeStyle(lineWidth: 1.5))
        }
    }

    @ChartContentBuilder
    private func flagMark(_ value: Double, _ text: String) -> some ChartContent {
        if value >= 0 {
            RuleMark(y: .value("flag", value))
                .foregroundStyle(Theme.auditInk)
                .lineStyle(StrokeStyle(lineWidth: 1, dash: [4, 3]))
                .annotation(position: .top, alignment: .leading, spacing: 2) {
                    Text(text).font(Theme.mono(9)).foregroundStyle(Theme.faint)
                }
        }
    }

    private func scoreAxis() -> some AxisContent {
        AxisMarks(position: .trailing, values: [0, 0.5, 1]) { v in
            AxisGridLine(stroke: StrokeStyle(lineWidth: 0.5)).foregroundStyle(Theme.lineSoft)
            AxisValueLabel {
                if let x = v.as(Double.self) { Text(Fmt.num(x, digits: 1)).font(Theme.mono(9)).foregroundStyle(Theme.faint) }
            }
        }
    }

    // ------------------------------------------------------------------ 보호 사건, 행정 활동 (쌓은 막대)
    private struct Bar: Identifiable {
        var id: String { "\(kind)-\(t0.timeIntervalSince1970)" }
        let t0: Date
        let t1: Date
        let y0: Double
        let y1: Double
        let kind: String
    }

    /// 칸마다 종류별로 위로 쌓은 사각형. 막대 너비 = 칸 너비(앞뒤 12% 띄움). 15분 칸도 보이게 단위 대신 시각으로 그림
    private func bars(_ s: Stats, _ kinds: [(String, String)]) -> [Bar] {
        var out: [Bar] = []
        let pad: Double = s.step * 0.12
        let g: Double = grown ? 1 : 0
        for i in 0..<s.t.count {
            var base: Double = 0
            for (key, name) in kinds {
                let values: [Double?] = s.counts?[key] ?? []
                guard i < values.count, let v = values[i], v > 0 else { continue }
                let h: Double = v * g
                out.append(Bar(t0: date(s.t[i] + pad), t1: date(s.t[i] + s.step - pad), y0: base, y1: base + h, kind: name))
                base += h
            }
        }
        return out
    }

    /// 한 칸에 쌓인 가장 큰 합 (y 축 위 끝)
    private func stackTop(_ s: Stats, _ keys: [String]) -> Double {
        var top: Double = 1
        for i in 0..<s.t.count {
            var sum: Double = 0
            for key in keys {
                let values: [Double?] = s.counts?[key] ?? []
                if i < values.count, let v = values[i] { sum += v }
            }
            top = Swift.max(top, sum)
        }
        return top
    }

    private func stackedChart(_ s: Stats, _ kinds: [(String, String, Color)]) -> some View {
        let data: [Bar] = bars(s, kinds.map { ($0.0, $0.1) })
        let names: [String] = kinds.map { $0.1 }
        let colors: [Color] = kinds.map { $0.2 }
        let xDomain: ClosedRange<Date> = date(s.start)...date(s.end)
        let top: Double = stackTop(s, kinds.map { $0.0 })
        return VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 12) {
                ForEach(Array(kinds.enumerated()), id: \.offset) { _, k in legend(k.2, k.1) }
            }
            Chart(data) { b in
                RectangleMark(xStart: .value("t", b.t0), xEnd: .value("t", b.t1),
                              yStart: .value("n", b.y0), yEnd: .value("n", b.y1))
                    .foregroundStyle(by: .value("kind", b.kind))
            }
            .chartForegroundStyleScale(domain: names, range: colors)
            .chartLegend(.hidden)
            .chartXScale(domain: xDomain)
            .chartYScale(domain: 0...top)
            .chartXAxis { xAxis(s) }
            .chartYAxis { countAxis() }
            .frame(height: 150)
            .overlay {
                if data.isEmpty && grown {
                    Text(L10n.t("no_data")).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.faint)
                }
            }
        }
    }

    private func countAxis() -> some AxisContent {
        AxisMarks(position: .trailing, values: .automatic(desiredCount: 3)) { v in
            AxisGridLine(stroke: StrokeStyle(lineWidth: 0.5)).foregroundStyle(Theme.lineSoft)
            AxisValueLabel {
                if let x = v.as(Double.self) { Text(Fmt.num(x)).font(Theme.mono(9)).foregroundStyle(Theme.faint) }
            }
        }
    }

    private func eventsBand(_ s: Stats) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            BandHeader(title: L10n.t("s_events"), square: Theme.block)
            InfoText(text: L10n.t("s_events_info"))
            stackedChart(s, [("cut", L10n.t("kpi_cut"), Theme.block), ("flag", L10n.t("kpi_flag"), Theme.audit),
                             ("req", L10n.t("kpi_req"), Theme.judge)])
        }
    }

    private func execBand(_ s: Stats) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            BandHeader(title: L10n.t("s_exec"), square: Theme.exec)
            InfoText(text: L10n.t("s_exec_info"))
            stackedChart(s, [("act", L10n.t("acts"), Theme.exec), ("cmd", L10n.t("cmds"), Theme.muted)])
        }
    }

    // ------------------------------------------------------------------ 명령 시각 (요일 × 시)
    private struct Cell: Identifiable {
        var id: String { "\(day)-\(hour)" }
        let day: String
        let hour: String
        let v: Double
        let color: Color
    }

    private static let hours = (0..<24).map { String(format: "%02d", $0) }

    private func heatBand(_ s: Stats) -> some View {
        let wd = L10n.list("wd")
        let heat = s.heat ?? []
        let maxV: Double = Swift.max(1, heat.flatMap { $0 }.max() ?? 1)
        var cells: [Cell] = []
        for (r, row) in heat.enumerated() where r < wd.count {
            for (c, v) in row.enumerated() where c < 24 {
                let level: Double = 0.18 + 0.82 * (v / maxV) * (grown ? 1 : 0)
                let color: Color = v > 0 ? Theme.exec.opacity(level) : Theme.raised
                cells.append(Cell(day: wd[r], hour: StatsView.hours[c], v: v, color: color))
            }
        }
        return VStack(alignment: .leading, spacing: 8) {
            BandHeader(title: L10n.t("s_heat"), square: Theme.exec)
            InfoText(text: L10n.t("s_heat_info_phone"))
            Chart(cells) { c in
                RectangleMark(x: .value("h", c.hour), y: .value("d", c.day), width: .ratio(0.86), height: .ratio(0.86))
                    .foregroundStyle(c.color)
            }
            .chartXScale(domain: StatsView.hours)
            .chartYScale(domain: wd)
            .chartXAxis {
                AxisMarks(values: ["00", "06", "12", "18", "23"]) { _ in
                    AxisValueLabel().font(Theme.mono(9)).foregroundStyle(Theme.faint)
                }
            }
            .chartYAxis {
                AxisMarks(position: .leading) { _ in AxisValueLabel().font(Theme.mono(9)).foregroundStyle(Theme.faint) }
            }
            .frame(height: 170)
            HStack(spacing: 6) {
                Text(L10n.t("low")).font(Theme.sans(11, relativeTo: .caption2)).foregroundStyle(Theme.faint)
                ForEach(0..<5, id: \.self) { i in
                    Rectangle().fill(i == 0 ? Theme.raised : Theme.exec.opacity(0.18 + 0.82 * Double(i) / 4)).frame(width: 14, height: 8)
                }
                Text(L10n.t("high")).font(Theme.sans(11, relativeTo: .caption2)).foregroundStyle(Theme.faint)
            }
        }
    }

    // ------------------------------------------------------------------ 판정한 감사관
    private func whoBand(_ s: Stats) -> some View {
        let auds = (s.auditors ?? [:]).sorted { ($0.value.first ?? 0) > ($1.value.first ?? 0) }
        let top = max(1, auds.first?.value.first ?? 1)
        return VStack(alignment: .leading, spacing: 8) {
            BandHeader(title: L10n.t("s_who"), square: Theme.audit)
            InfoText(text: L10n.t("s_who_info"))
            if auds.isEmpty { Text(L10n.t("no_data")).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.faint) }
            ForEach(auds, id: \.key) { who, v in
                let n = v.first ?? 0, f = v.count > 1 ? v[1] : 0
                hbar(label: L10n.t(or: "auditor_" + who, who), value: n, top: top, color: Theme.audit,
                     note: L10n.t("flagged", ["n": Fmt.num(f)]) + "  (" + Fmt.num(n > 0 ? 100 * f / n : 0, digits: 1) + "%)")
            }
        }
    }

    private func hbar(label: String, value: Double, top: Double, color: Color, note: String = "") -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(label).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.ink)
                Spacer()
                Text(Fmt.num(value)).font(Theme.mono(12, .medium)).foregroundStyle(Theme.ink)
            }
            GeometryReader { g in
                Rectangle().fill(color).frame(width: max(2, g.size.width * CGFloat(value / top) * (grown ? 1 : 0)), height: 8)
            }
            .frame(height: 8)
            if !note.isEmpty { Text(note).font(Theme.mono(10)).foregroundStyle(Theme.faint) }
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
    }

    // ------------------------------------------------------------------ 건강
    private func healthBand(_ s: Stats) -> some View {
        let powers = ["exec", "audit", "judge"]
        return VStack(alignment: .leading, spacing: 8) {
            BandHeader(title: L10n.t("s_health"))
            InfoText(text: L10n.t("s_health_info"))
            ForEach(powers, id: \.self) { p in
                let values = s.health?[p] ?? []
                HStack(spacing: 10) {
                    Text(L10n.t(p)).font(Theme.sans(12, .medium, relativeTo: .caption)).foregroundStyle(Theme.ink)
                        .frame(width: 70, alignment: .leading)
                    Canvas { gc, size in
                        guard !values.isEmpty else { return }
                        let w = size.width / CGFloat(values.count)
                        for (i, v) in values.enumerated() {
                            let rect = CGRect(x: CGFloat(i) * w, y: 0, width: max(1, w - 1), height: size.height)
                            let color: Color
                            if let v {
                                color = v >= 0.999 ? Theme.color(of: p).opacity(p == "judge" ? 0.85 : 0.9) : (v <= 0.001 ? Theme.block : Theme.color(of: p).opacity(0.35))
                            } else {
                                color = Theme.lineSoft
                            }
                            gc.fill(Path(rect), with: .color(color))
                        }
                    }
                    .frame(height: 14)
                    Text((s.uptime?[p] ?? nil).map { Fmt.num($0, digits: 1) + "%" } ?? "-")
                        .font(Theme.mono(11)).foregroundStyle(Theme.muted).frame(width: 52, alignment: .trailing)
                }
                .accessibilityElement(children: .combine)
            }
            HStack(spacing: 12) {
                legend(Theme.ink.opacity(0.9), L10n.t("health_legend_ok"))
                legend(Theme.ink.opacity(0.35), L10n.t("health_legend_part"))
                legend(Theme.block, L10n.t("health_legend_down"))
                legend(Theme.lineSoft, L10n.t("health_legend_none"))
            }
            .padding(.top, 2)
        }
    }

    private func legend(_ color: Color, _ text: String) -> some View {
        HStack(spacing: 4) {
            Rectangle().fill(color).frame(width: 8, height: 8)
            Text(text).font(Theme.sans(10, relativeTo: .caption2)).foregroundStyle(Theme.faint).lineLimit(1)
        }
    }

    // ------------------------------------------------------------------ 감사 응답 시간
    private func latencyBand(_ s: Stats) -> some View {
        let bins = s.latency?.bins ?? [], counts = s.latency?.counts ?? []
        let top = max(1, counts.max() ?? 1)
        func ms(_ v: Double) -> String { v >= 1000 ? Fmt.num(v / 1000, digits: v.truncatingRemainder(dividingBy: 1000) == 0 ? 0 : 1) + " " + L10n.t("s") : Fmt.num(v) + " " + L10n.t("ms") }
        return VStack(alignment: .leading, spacing: 8) {
            BandHeader(title: L10n.t("s_latency"), square: Theme.audit)
            InfoText(text: L10n.t("s_latency_info"))
            if !counts.contains(where: { $0 > 0 }) {
                Text(L10n.t("no_data")).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.faint)
            } else {
                ForEach(Array(counts.enumerated()), id: \.offset) { i, n in
                    hbar(label: i < bins.count ? "≤ " + ms(bins[i]) : L10n.t("lat_over", ["v": ms(bins.last ?? 0)]), value: n, top: top, color: Theme.audit)
                }
            }
        }
    }
}
