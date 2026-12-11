// 대화: 행정 AI 에게 목소리나 글로 말합니다. "책상 조명 켜 줘" 처럼.
// 마이크 단추를 누르면 듣기 시작하고, 말을 멈추면 저절로 보냅니다. 대답은 화면에 쓰고 소리 내어 읽습니다.

import SwiftUI

struct TalkView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduce
    @State private var text = ""
    @FocusState private var typing: Bool
    @State private var sending = false

    var body: some View {
        VStack(spacing: 0) {
            top
            Rule()
            transcript
            if model.voice.isListening {
                ListeningPanel()
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
            composer
        }
        .animation(.companion(reduce), value: model.voice.isListening)
        .sensoryFeedback(.success, trigger: model.replyCount)
        .sensoryFeedback(.start, trigger: model.voice.isListening) { _, new in new }
        #if DEBUG
        .onAppear {
            // 화면 찍기 시험용: 듣는 화면을 마이크 없이 보여 줌
            if ProcessInfo.processInfo.arguments.contains("-uiVoice") {
                model.voice.pretend(L10n.lang == "ko" ? "거실 불 꺼 줘" : "Turn off the desk lamp")
            }
        }
        #endif
    }

    // ------------------------------------------------------------------ 위
    private var top: some View {
        HStack(spacing: 12) {
            FaceView(mood: model.faceMood, level: model.voice.level).frame(width: 40, height: 40)
            VStack(alignment: .leading, spacing: 2) {
                Text(L10n.t("p_talk")).font(Theme.sans(18, .semibold, relativeTo: .headline)).foregroundStyle(Theme.ink)
                Text(statusLine).font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(Theme.muted)
                    .contentTransition(.opacity)
            }
            Spacer()
            if model.speaker.isSpeaking {
                Button { model.speaker.stop() } label: {
                    Image(systemName: "speaker.slash").font(.system(size: 15, weight: .medium)).foregroundStyle(Theme.ink)
                        .frame(width: 36, height: 36)
                        .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.line, lineWidth: 1))
                }
                .accessibilityLabel(L10n.t("voice_stop_reading"))
            }
            LinkIndicator()
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 10)
    }

    private var statusLine: String {
        if model.voice.isListening { return L10n.t("voice_listening") }
        if model.thinking { return L10n.t("talk_waiting") }
        if model.speaker.isSpeaking { return L10n.t("voice_speaking") }
        return L10n.t("talk_rule")
    }

    // ------------------------------------------------------------------ 대화 내용
    private var transcript: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 14) {
                    if model.talkMore {
                        Button(L10n.t("load_more")) { Task { await model.loadOlderTalk() } }
                            .buttonStyle(LineButtonStyle())
                            .padding(.bottom, 6)
                    }
                    if model.talk.isEmpty {
                        empty
                    }
                    ForEach(Array(model.talk.enumerated()), id: \.element.id) { i, item in
                        if i == 0 || !Calendar.current.isDate(Date(timeIntervalSince1970: model.talk[i - 1].ts),
                                                              inSameDayAs: Date(timeIntervalSince1970: item.ts)) {
                            DayDivider(ts: item.ts)
                        }
                        TalkRow(item: item)
                            .id(item.id)
                            .transition(.asymmetric(insertion: .move(edge: .bottom).combined(with: .opacity), removal: .opacity))
                    }
                    if model.thinking {
                        ThinkingRow().id("thinking")
                    }
                    Color.clear.frame(height: 4).id("bottom")
                }
                .padding(.horizontal, 18)
                .padding(.top, 14)
                .animation(.companion(reduce), value: model.talk.count)
            }
            .scrollDismissesKeyboard(.interactively)
            .onAppear { proxy.scrollTo("bottom", anchor: .bottom) }
            .onChange(of: model.talk.count) { _, _ in
                withAnimation(.companion(reduce)) { proxy.scrollTo("bottom", anchor: .bottom) }
            }
            .onChange(of: model.thinking) { _, _ in
                withAnimation(.companion(reduce)) { proxy.scrollTo("bottom", anchor: .bottom) }
            }
        }
    }

    private var empty: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(L10n.t("talk_empty")).font(Theme.sans(17, relativeTo: .body)).foregroundStyle(Theme.muted)
            suggestions
        }
        .padding(.vertical, 30)
    }

    private var suggestions: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 8) {
                ForEach(["sug_1", "sug_2", "sug_3", "sug_4"], id: \.self) { key in
                    Chip(text: L10n.t(key)) { send(L10n.t(key), voice: false) }
                        .accessibilityIdentifier(key)
                }
            }
        }
        .scrollIndicators(.hidden)
    }

    // ------------------------------------------------------------------ 아래: 글 칸, 마이크
    private var composer: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let err = model.sendError ?? model.voice.problem.map({ L10n.t($0.rawValue) }) {
                HStack(spacing: 6) {
                    Image(systemName: "exclamationmark.triangle").font(.system(size: 11, weight: .semibold))
                    Text(err).font(Theme.sans(13, relativeTo: .footnote)).fixedSize(horizontal: false, vertical: true)
                }
                .foregroundStyle(Theme.block)
            }
            if !model.talk.isEmpty && text.isEmpty && !model.voice.isListening {
                suggestions
            }
            HStack(alignment: .bottom, spacing: 8) {
                TextField(L10n.t(model.typingAllowed ? "talk_place" : "talk_off"), text: $text, axis: .vertical)
                    .font(Theme.sans(16, relativeTo: .body))
                    .foregroundStyle(Theme.ink)
                    .lineLimit(1...4)
                    .focused($typing)
                    .submitLabel(.send)
                    .onSubmit { send(text, voice: false) }
                    .disabled(!model.typingAllowed || !model.isConnected)
                    .accessibilityIdentifier("talk-input")
                    .padding(.horizontal, 12)
                    .padding(.vertical, 11)
                    .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(typing ? Theme.exec : Theme.line, lineWidth: 1))
                if !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    Button { send(text, voice: false) } label: {
                        Image(systemName: "arrow.up").font(.system(size: 17, weight: .bold))
                            .foregroundStyle(.black)
                            .frame(width: 46, height: 46)
                            .background(Theme.exec)
                            .clipShape(RoundedRectangle(cornerRadius: Theme.r2))
                    }
                    .accessibilityLabel(L10n.t("talk_send"))
                    .disabled(sending)
                } else {
                    MicButton()
                }
            }
        }
        .padding(.horizontal, 18)
        .padding(.top, 10)
        .padding(.bottom, 10)
        .background(Theme.surface)
        .overlay(alignment: .top) { Rule() }
    }

    private func send(_ raw: String, voice: Bool) {
        let t = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty, !sending else { return }
        sending = true
        text = ""
        Task {
            let failure = await model.say(t, voice: voice)
            if failure != nil && !voice { text = t }
            sending = false
        }
    }
}

/// 큰 마이크 단추. 누르면 듣고, 다시 누르면 보냄.
struct MicButton: View {
    @Environment(AppModel.self) private var model
    var size: CGFloat = 46

    var body: some View {
        let on = model.voice.isListening
        Button {
            if on { model.voice.stop() } else { model.startVoice() }
        } label: {
            Image(systemName: on ? "stop.fill" : "mic.fill")
                .font(.system(size: size * 0.38, weight: .semibold))
                .foregroundStyle(on ? .black : Theme.exec)
                .frame(width: size, height: size)
                .background(on ? Theme.exec : Theme.execSoft)
                .overlay(RoundedRectangle(cornerRadius: Theme.r6).stroke(Theme.exec, lineWidth: 1))
                .clipShape(RoundedRectangle(cornerRadius: Theme.r6))
        }
        .disabled(!model.isConnected)
        .accessibilityLabel(on ? L10n.t("voice_stop") : L10n.t("voice_start"))
        .accessibilityHint(L10n.t("voice_hint"))
    }
}

/// 듣는 중: 소리 막대와 지금까지 받아 적은 글
struct ListeningPanel: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Rectangle().fill(Theme.exec).frame(width: 7, height: 7)
                Text(L10n.t("voice_listening")).font(Theme.sans(13, .semibold, relativeTo: .subheadline)).foregroundStyle(Theme.exec)
                Spacer()
                Button(L10n.t("cancel")) { model.voice.cancel() }
                    .font(Theme.sans(13, .medium, relativeTo: .subheadline))
                    .foregroundStyle(Theme.muted)
            }
            Waveform(levels: model.voice.levels).frame(height: 44)
            Text(model.voice.partial.isEmpty ? L10n.t("voice_try") : model.voice.partial)
                .font(Theme.sans(19, .medium, relativeTo: .title3))
                .foregroundStyle(model.voice.partial.isEmpty ? Theme.faint : Theme.ink)
                .fixedSize(horizontal: false, vertical: true)
                .animation(.easeOut(duration: 0.12), value: model.voice.partial)
            Text(L10n.t(model.onDeviceSpeech ? "voice_private_note" : "voice_server_note"))
                .font(Theme.sans(11, relativeTo: .caption2)).foregroundStyle(Theme.faint)
        }
        .padding(16)
        .background(Theme.surface)
        .overlay(alignment: .top) { Rule(color: Theme.exec) }
        .accessibilityElement(children: .combine)
    }
}

/// 소리 크기 막대 (가운데서 위아래로)
struct Waveform: View {
    let levels: [Float]
    var body: some View {
        Canvas { gc, size in
            let n = levels.count
            guard n > 0 else { return }
            let gap: CGFloat = 3
            let w = (size.width - gap * CGFloat(n - 1)) / CGFloat(n)
            for (i, l) in levels.enumerated() {
                let h = max(2, CGFloat(l) * size.height)
                let rect = CGRect(x: CGFloat(i) * (w + gap), y: (size.height - h) / 2, width: w, height: h)
                gc.fill(Path(roundedRect: rect, cornerRadius: min(2, w / 2)), with: .color(Theme.exec.opacity(0.35 + 0.65 * Double(l))))
            }
        }
        .accessibilityHidden(true)
    }
}

/// 생각하는 중: 세 칸이 차례로 켜짐
struct ThinkingRow: View {
    @Environment(\.accessibilityReduceMotion) private var reduce
    var body: some View {
        HStack(spacing: 10) {
            Rectangle().fill(Theme.exec).frame(width: 2, height: 22).padding(.leading, 8).padding(.trailing, 8)
            TimelineView(.animation(minimumInterval: 1.0 / 12, paused: reduce)) { ctx in
                let k = Int(ctx.date.timeIntervalSinceReferenceDate * 3) % 3
                HStack(spacing: 5) {
                    ForEach(0..<3, id: \.self) { i in
                        Rectangle().fill(Theme.exec.opacity(reduce || i == k ? 1 : 0.3)).frame(width: 7, height: 7)
                    }
                }
            }
            Text(L10n.t("talk_waiting")).font(Theme.sans(14, relativeTo: .subheadline)).foregroundStyle(Theme.muted)
        }
        .accessibilityElement(children: .combine)
    }
}

struct DayDivider: View {
    let ts: Double
    var body: some View {
        HStack(spacing: 10) {
            Text(Fmt.day(ts)).font(Theme.sans(12, .medium, relativeTo: .caption)).foregroundStyle(Theme.faint)
            Rule()
        }
        .padding(.top, 6)
    }
}
