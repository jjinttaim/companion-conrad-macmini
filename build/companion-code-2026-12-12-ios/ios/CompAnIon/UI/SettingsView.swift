// 설정: 언어, 이름, 목소리, 연결, 이 앱이 할 수 있는 일, 개인정보.

import AVFoundation
import SwiftUI

struct SettingsView: View {
    @Environment(AppModel.self) private var model
    @State private var confirmForget = false
    @State private var showRights = false
    @State private var showPrivacy = false
    @State private var showLicense = false

    var body: some View {
        @Bindable var model = model
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                Text(L10n.t("p_prefs")).font(Theme.sans(22, .semibold, relativeTo: .title2)).foregroundStyle(Theme.ink)
                    .padding(.top, 14)

                // 언어
                BandHeader(title: L10n.t("pr_language"))
                Segmented(items: [("en", "English"), ("ko", "한국어")], selection: $model.lang)
                InfoText(text: L10n.t("pr_language_info_phone")).padding(.top, 8)

                // 이름
                BandHeader(title: L10n.t("pr_you"))
                TextField(L10n.t("pr_name_place"), text: $model.name)
                    .font(Theme.sans(16, relativeTo: .body))
                    .textContentType(.givenName)
                    .padding(.horizontal, 12).padding(.vertical, 11)
                    .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.line, lineWidth: 1))
                InfoText(text: L10n.t("pr_name_info")).padding(.top, 8)

                // 목소리
                BandHeader(title: L10n.t("pr_voice"))
                toggleRow("pr_speak", "pr_speak_info", $model.speakReplies)
                Rule()
                replyVoice
                Rule()
                toggleRow("pr_on_device", "pr_on_device_info", $model.onDeviceSpeech)
                Rule()
                VStack(alignment: .leading, spacing: 4) {
                    HStack(spacing: 8) {
                        Image(systemName: "waveform").foregroundStyle(Theme.exec)
                        Text(L10n.t("pr_siri")).font(Theme.sans(15, .medium, relativeTo: .body)).foregroundStyle(Theme.ink)
                    }
                    InfoText(text: L10n.t("pr_siri_info"))
                }
                .padding(.vertical, 12)

                // 연결
                BandHeader(title: L10n.t("pr_connection")) { LinkIndicator() }
                connection

                // 행정 AI (보기만. 연결은 맥 앱에서)
                BandHeader(title: L10n.t("pr_ai"), square: Theme.exec)
                aiSection

                // 권리, 개인정보, 정보
                BandHeader(title: L10n.t("pr_about"))
                linkRow("p_rights", icon: "hand.raised") { showRights = true }
                Rule()
                linkRow("pr_privacy", icon: "lock") { showPrivacy = true }
                Rule()
                linkRow("pr_licenses", icon: "doc.text") { showLicense = true }
                Rule()
                linkRow("pr_setup_again", icon: "arrow.counterclockwise") {
                    model.setupStart = 0
                    model.onboarded = false
                }
                Rule()
                HStack {
                    Text(L10n.t("pr_app_version")).font(Theme.sans(14, relativeTo: .body)).foregroundStyle(Theme.muted)
                    Spacer()
                    Text(appVersion).font(Theme.mono(12)).foregroundStyle(Theme.muted)
                }
                .padding(.vertical, 12)
            }
            .padding(.horizontal, 18)
            .padding(.bottom, 40)
        }
        .scrollIndicators(.hidden)
        .scrollDismissesKeyboard(.interactively)
        .confirmationDialog(L10n.t("pr_unpair_confirm_phone"), isPresented: $confirmForget, titleVisibility: .visible) {
            Button(L10n.t("pr_unpair_yes"), role: .destructive) { Task { await model.forget() } }
            Button(L10n.t("cancel"), role: .cancel) {}
        }
        .task(id: model.lang) { await model.speaker.prepare(lang: model.lang, fresh: true) }
        .sheet(isPresented: $showRights) { RightsView().presentationBackground(Theme.surface) }
        .sheet(isPresented: $showPrivacy) { TextPage(title: L10n.t("pr_privacy"), paragraphs: L10n.list("privacy_body")).presentationBackground(Theme.surface) }
        .sheet(isPresented: $showLicense) { LicensePage().presentationBackground(Theme.surface) }
    }

    private var appVersion: String {
        let v = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.0"
        let b = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "1"
        return "\(v) (\(b))"
    }

    @ViewBuilder
    private var connection: some View {
        if model.demo {
            infoRow(L10n.t("pr_server"), L10n.t("demo_name"))
            InfoText(text: L10n.t("demo_info")).padding(.vertical, 8)
            Button(L10n.t("pr_connect_real")) { Task { await model.forget() } }
                .buttonStyle(LineButtonStyle(color: Theme.exec))
                .padding(.top, 6)
        } else if let gate = model.gate {
            infoRow(L10n.t("pr_name_gate"), gate.name)
            infoRow(L10n.t("pr_server"), model.addressLabel, mono: true)
            if gate.addresses.count > 1 {
                infoRow(L10n.t("pr_other_addresses"), gate.addresses.filter { $0 != model.addressLabel }.joined(separator: "\n"), mono: true)
            }
            infoRow(L10n.t("pr_fingerprint"), Self.shortFingerprint(gate.fingerprint), mono: true)
            infoRow(L10n.t("pr_paired_since"), Fmt.dateTime(gate.pairedAt.timeIntervalSince1970))
            if let v = model.version { infoRow(L10n.t("pr_version"), v, mono: true) }
            if case .stopped(let e) = model.link {
                Banner(text: e.message, icon: e == .certificateChanged ? "lock.trianglebadge.exclamationmark" : "link", power: "block")
                    .padding(.vertical, 8)
            }
            HStack(spacing: 10) {
                Button(L10n.t("pr_reconnect")) { model.connect() }
                    .buttonStyle(LineButtonStyle())
                Button(L10n.t("pr_unpair")) { confirmForget = true }
                    .buttonStyle(LineButtonStyle(color: Theme.block))
            }
            .padding(.top, 12)
        } else {
            InfoText(text: L10n.t("link_none"))
            Button(L10n.t("su_pair_t")) {
                model.setupStart = 2
                model.onboarded = false
            }
            .buttonStyle(PrimaryButtonStyle())
            .padding(.top, 10)
        }
    }

    // 대답 목소리: 맥미니 목소리(있으면)와 이 아이폰의 목소리
    @ViewBuilder
    private var replyVoice: some View {
        @Bindable var model = model
        let hubReady = (model.speech?.ready ?? false) && !model.demo
        VStack(alignment: .leading, spacing: 0) {
            if hubReady {
                toggleRow("pr_hub_voice", "pr_hub_voice_info", $model.hubVoice)
                if model.hubVoice {
                    VStack(alignment: .leading, spacing: 8) {
                        voiceRow("pr_voice_f", prefix: "F")
                        voiceRow("pr_voice_m", prefix: "M")
                        listenButton(hub: true)
                    }
                    .padding(.bottom, 12)
                }
            } else if !model.demo, model.isConnected {
                VStack(alignment: .leading, spacing: 4) {
                    HStack(spacing: 8) {
                        Image(systemName: "waveform.badge.exclamationmark").foregroundStyle(Theme.muted)
                        Text(L10n.t("pr_hub_voice")).font(Theme.sans(15, .medium, relativeTo: .body)).foregroundStyle(Theme.ink)
                    }
                    InfoText(text: L10n.t(model.speech?.state == "broken" ? "pr_hub_voice_broken" : "pr_hub_voice_missing"))
                }
                .padding(.vertical, 12)
            }
            if hubReady && model.hubVoice { Rule() }
            VStack(alignment: .leading, spacing: 6) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Image(systemName: "iphone.gen3").foregroundStyle(Theme.muted)
                    Text(L10n.t("pr_phone_voice")).font(Theme.sans(15, .medium, relativeTo: .body)).foregroundStyle(Theme.ink)
                    Spacer(minLength: 8)
                    Text(phoneVoiceLabel).font(Theme.mono(12)).foregroundStyle(Theme.muted)
                        .accessibilityIdentifier("phone-voice-name")
                }
                InfoText(text: L10n.t(model.speaker.voiceQuality == .default ? "pr_phone_voice_get" : "pr_phone_voice_info"))
                listenButton(hub: false)
            }
            .padding(.vertical, 12)
        }
    }

    private var phoneVoiceLabel: String {
        let q: String
        switch model.speaker.voiceQuality {
        case .premium: q = L10n.t("pr_voice_q_premium")
        case .enhanced: q = L10n.t("pr_voice_q_enhanced")
        default: q = L10n.t("pr_voice_q_default")
        }
        let name = model.speaker.voiceName
        return name.isEmpty ? q : "\(name) (\(q))"
    }

    private func voiceRow(_ key: String, prefix: String) -> some View {
        @Bindable var model = model
        return HStack(spacing: 10) {
            Text(L10n.t(key)).font(Theme.sans(13, .medium, relativeTo: .subheadline)).foregroundStyle(Theme.muted)
                .frame(width: 56, alignment: .leading)
            Segmented(items: (1...5).map { ("\(prefix)\($0)", "\($0)") }, selection: $model.voiceStyle,
                      id: "voice-\(prefix)")
        }
    }

    private func listenButton(hub: Bool) -> some View {
        Button {
            model.previewVoice(hub: hub)
        } label: {
            Label(L10n.t("pr_voice_try"), systemImage: "play")
        }
        .buttonStyle(LineButtonStyle())
        .accessibilityIdentifier(hub ? "voice-try-hub" : "voice-try-phone")
    }

    @ViewBuilder
    private var aiSection: some View {
        let via: String = model.ai?.via ?? ""
        let viaText: String = via.isEmpty ? L10n.t("pr_ai_via_unknown") : L10n.t(or: "pr_ai_via_" + via, via)
        let modelName: String = model.ai?.model ?? ""
        if model.isConnected || model.demo {
            infoRow(L10n.t("pr_ai_now"), viaText)
            if !modelName.isEmpty { infoRow(L10n.t("pr_ai_model"), modelName, mono: true) }
        }
        InfoText(text: L10n.t("pr_ai_phone_info")).padding(.vertical, 10)
        toggleRow("pr_ai_consent", "pr_ai_consent_info", Binding(get: { model.aiConsent }, set: { model.aiConsent = $0 }))
    }

    /// 인증서 값 앞 16자를 4자씩 (맥미니에서 phone-qr 이 보여 주는 값과 맞춰 볼 수 있게)
    static func shortFingerprint(_ fp: String) -> String {
        let head = Array(fp.uppercased().prefix(16))
        return stride(from: 0, to: head.count, by: 4).map { String(head[$0..<min($0 + 4, head.count)]) }.joined(separator: " ")
    }

    private func infoRow(_ label: String, _ value: String, mono: Bool = false) -> some View {
        VStack(spacing: 0) {
            HStack(alignment: .firstTextBaseline) {
                Text(label).font(Theme.sans(14, relativeTo: .body)).foregroundStyle(Theme.muted)
                Spacer(minLength: 12)
                Text(value).font(mono ? Theme.mono(12) : Theme.sans(14, .medium, relativeTo: .body)).foregroundStyle(Theme.ink)
                    .multilineTextAlignment(.trailing).textSelection(.enabled)
            }
            .padding(.vertical, 11)
            Rule()
        }
        .accessibilityElement(children: .combine)
    }

    private func toggleRow(_ key: String, _ info: String, _ value: Binding<Bool>) -> some View {
        Toggle(isOn: value) {
            VStack(alignment: .leading, spacing: 3) {
                Text(L10n.t(key)).font(Theme.sans(15, .medium, relativeTo: .body)).foregroundStyle(Theme.ink)
                InfoText(text: L10n.t(info))
            }
        }
        .tint(Theme.exec)
        .padding(.vertical, 12)
    }

    private func linkRow(_ key: String, icon: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 10) {
                Image(systemName: icon).font(.system(size: 14)).foregroundStyle(Theme.muted).frame(width: 20)
                Text(L10n.t(key)).font(Theme.sans(15, .medium, relativeTo: .body)).foregroundStyle(Theme.ink)
                Spacer()
                Image(systemName: "chevron.right").font(.system(size: 11, weight: .semibold)).foregroundStyle(Theme.faint)
            }
            .padding(.vertical, 13)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

/// 이 앱이 할 수 있는 일과 없는 일 (맥 앱과 같은 글)
struct RightsView: View {
    @Environment(\.dismiss) private var dismiss
    var inline = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if !inline {
                    HStack {
                        Text(L10n.t("p_rights")).font(Theme.sans(22, .semibold, relativeTo: .title2)).foregroundStyle(Theme.ink)
                        Spacer()
                        Button { dismiss() } label: {
                            Image(systemName: "xmark").font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.ink).frame(width: 32, height: 32)
                        }
                        .accessibilityLabel(L10n.t("close"))
                    }
                    InfoText(text: L10n.t("sub_rights")).padding(.top, 4)
                }
                RightsList()
                BandHeader(title: L10n.t("r_why"))
                InfoText(text: L10n.t("r_why_body"))
                BandHeader(title: L10n.t("r_how"))
                InfoText(text: L10n.t("r_how_body_phone"))
            }
            .padding(20)
        }
    }
}

struct RightsList: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            BandHeader(title: L10n.t("r_can"), square: Theme.exec)
            ForEach(["r_can_1", "r_can_2_phone", "r_can_3"], id: \.self) { k in
                row(L10n.t(k), icon: "checkmark", color: Theme.exec)
            }
            BandHeader(title: L10n.t("r_cannot"), square: Theme.block)
            ForEach(["r_cannot_1", "r_cannot_2", "r_cannot_3", "r_cannot_4"], id: \.self) { k in
                row(L10n.t(k), icon: "xmark", color: Theme.block)
            }
        }
    }

    private func row(_ text: String, icon: String, color: Color) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: icon).font(.system(size: 12, weight: .bold)).foregroundStyle(color).frame(width: 16).padding(.top, 3)
            Text(text).font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.ink).fixedSize(horizontal: false, vertical: true)
        }
        .padding(.vertical, 7)
        .accessibilityElement(children: .combine)
    }
}

/// 글 여러 문단 (개인정보 안내)
struct TextPage: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    let paragraphs: [String]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                HStack {
                    Text(title).font(Theme.sans(22, .semibold, relativeTo: .title2)).foregroundStyle(Theme.ink)
                    Spacer()
                    Button { dismiss() } label: {
                        Image(systemName: "xmark").font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.ink).frame(width: 32, height: 32)
                    }
                    .accessibilityLabel(L10n.t("close"))
                }
                ForEach(Array(paragraphs.enumerated()), id: \.offset) { _, p in
                    Text(p).font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.ink).fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(20)
        }
    }
}

/// 앱에 들어 있는 글꼴의 사용 허락 (SIL Open Font License 1.1)
struct LicensePage: View {
    var body: some View {
        let text: String = {
            guard let url = Bundle.main.url(forResource: "OFL-IBM-Plex-LICENSE", withExtension: "txt"),
                  let s = try? String(contentsOf: url, encoding: .utf8) else { return "IBM Plex: SIL Open Font License 1.1" }
            return s
        }()
        TextPage(title: L10n.t("pr_licenses"), paragraphs: [L10n.t("licenses_intro"), text])
    }
}
