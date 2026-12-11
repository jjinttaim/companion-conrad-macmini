// 첫 설정: 언어 → 이름 → 연결 → 규칙 하나. 맥 앱과 같은 순서(화면 크기 단계는 폰에서는 시스템 설정을 따름).
// 연결은 세 가지: 맥미니가 보여 주는 QR 찍기, 코드와 주소 치기, 맥미니 없이 데모.

import SwiftUI

struct OnboardingView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduce
    @State private var step = 0
    @State private var forward = true

    private let steps = ["lang", "you", "connect", "rights"]

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            progress
            HStack(spacing: 14) {
                FaceView(mood: step == 2 ? .thinking : .calm).frame(width: 52, height: 52)
                Text("CompAnIon").font(Theme.sans(20, .bold, relativeTo: .title3)).foregroundStyle(Theme.ink)
                Spacer()
            }
            .padding(.top, 22)
            ZStack(alignment: .topLeading) {
                Group {
                    switch step {
                    case 0: LanguageStep()
                    case 1: NameStep()
                    case 2: ConnectStep(onDone: { go(3) })
                    default: RightsStep()
                    }
                }
                .id(step)
                .transition(.asymmetric(insertion: .move(edge: forward ? .trailing : .leading).combined(with: .opacity),
                                        removal: .move(edge: forward ? .leading : .trailing).combined(with: .opacity)))
            }
            .frame(maxHeight: .infinity, alignment: .top)
            .padding(.top, 24)
            buttons
        }
        .padding(.horizontal, 22)
        .padding(.bottom, 16)
        .background(Theme.surface)
        .onAppear { step = min(max(model.setupStart, 0), 3) }
        .onChange(of: model.incomingLink) { _, link in
            if link != nil && step != 2 { go(2) }
        }
    }

    private var progress: some View {
        HStack(spacing: 6) {
            ForEach(0..<steps.count, id: \.self) { i in
                VStack(alignment: .leading, spacing: 5) {
                    Rectangle().fill(i <= step ? Theme.exec : Theme.lineSoft).frame(height: 3)
                    Text(L10n.list("su_steps_phone").indices.contains(i) ? L10n.list("su_steps_phone")[i] : "")
                        .font(Theme.sans(10, .medium, relativeTo: .caption2))
                        .foregroundStyle(i == step ? Theme.ink : Theme.faint)
                        .lineLimit(1)
                }
            }
        }
        .padding(.top, 12)
        .animation(.companion(reduce), value: step)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(L10n.t("su_step_of", ["n": String(step + 1), "m": String(steps.count)]))
    }

    @ViewBuilder
    private var buttons: some View {
        HStack(spacing: 10) {
            if step > 0 {
                Button(L10n.t("back")) { go(step - 1) }
                    .buttonStyle(LineButtonStyle())
                    .frame(width: 110)
            }
            switch step {
            case 2:
                Button(model.isConnected ? L10n.t("next") : L10n.t("skip")) { go(3) }
                    .accessibilityIdentifier("setup-next")
                    .buttonStyle(LineButtonStyle(color: model.isConnected ? Theme.exec : Theme.muted))
            case 3:
                Button(L10n.t("start")) {
                    model.onboarded = true
                    model.tab = .home
                }
                .buttonStyle(PrimaryButtonStyle())
                .accessibilityIdentifier("setup-start")
            default:
                Button(L10n.t("next")) { go(step + 1) }
                    .buttonStyle(PrimaryButtonStyle())
                    .accessibilityIdentifier("setup-next")
            }
        }
    }

    private func go(_ to: Int) {
        forward = to > step
        withAnimation(.companion(reduce, .spring(response: 0.42, dampingFraction: 0.9))) { step = max(0, min(3, to)) }
    }
}

// ---------------------------------------------------------------------- 단계들

private struct StepTitle: View {
    let title: String
    let body_: String
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(Theme.sans(26, .semibold, relativeTo: .largeTitle)).foregroundStyle(Theme.ink)
                .fixedSize(horizontal: false, vertical: true)
            Text(body_).font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.bottom, 22)
    }
}

private struct LangOption: Identifiable {
    let code: String
    let name: String
    let sub: String
    var id: String { code }
}

private struct LanguageStep: View {
    @Environment(AppModel.self) private var model
    private let options = [LangOption(code: "en", name: "English", sub: "The app speaks English"),
                           LangOption(code: "ko", name: "한국어", sub: "앱이 한국어로 말해요")]
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            StepTitle(title: L10n.t("su_lang_t"), body_: L10n.t("su_lang_b"))
            ForEach(options) { option in
                let code = option.code, name = option.name, sub = option.sub
                Button { model.lang = code } label: {
                    HStack(spacing: 14) {
                        Rectangle().stroke(model.lang == code ? Theme.exec : Theme.line, lineWidth: 1.5)
                            .background(model.lang == code ? Theme.exec : Color.clear)
                            .frame(width: 14, height: 14)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(name).font(.custom(code == "ko" ? "IBMPlexSansKR-Medm" : "IBMPlexSans-Medm", size: 19, relativeTo: .title3))
                                .foregroundStyle(Theme.ink)
                            Text(sub).font(.custom(code == "ko" ? "IBMPlexSansKR" : "IBMPlexSans", size: 13, relativeTo: .footnote))
                                .foregroundStyle(Theme.muted)
                        }
                        Spacer()
                    }
                    .padding(16)
                    .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(model.lang == code ? Theme.exec : Theme.lineSoft, lineWidth: 1))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .padding(.bottom, 10)
                .accessibilityAddTraits(model.lang == code ? .isSelected : [])
            }
        }
    }
}

private struct NameStep: View {
    @Environment(AppModel.self) private var model
    @FocusState private var focused: Bool
    var body: some View {
        @Bindable var model = model
        VStack(alignment: .leading, spacing: 0) {
            StepTitle(title: L10n.t("su_you_t"), body_: L10n.t("su_you_b"))
            TextField(L10n.t("pr_name_place"), text: $model.name)
                .font(Theme.sans(20, relativeTo: .title3))
                .textContentType(.givenName)
                .focused($focused)
                .padding(.vertical, 10)
                .overlay(alignment: .bottom) { Rule(color: focused ? Theme.exec : Theme.line) }
            Text(model.greeting).font(Theme.sans(15, relativeTo: .body)).foregroundStyle(Theme.exec).padding(.top, 16)
        }
    }
}

private struct RightsStep: View {
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                StepTitle(title: L10n.t("su_rights_t"), body_: L10n.t("su_rights_b"))
                RightsList()
            }
        }
        .scrollIndicators(.hidden)
    }
}

// ---------------------------------------------------------------------- 연결

struct ConnectStep: View {
    @Environment(AppModel.self) private var model
    var onDone: () -> Void
    @State private var mode = "scan"
    @State private var scanning = false
    @State private var address = ""
    @State private var code = ""
    @State private var busy = false
    @State private var error: String?
    @State private var done = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                StepTitle(title: L10n.t("su_pair_t"), body_: L10n.t("su_pair_b_phone"))
                Text("companionctl.sh phone-qr").font(Theme.mono(13, .medium)).foregroundStyle(Theme.exec)
                    .padding(.horizontal, 10).padding(.vertical, 8)
                    .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.lineSoft, lineWidth: 1))
                    .textSelection(.enabled)
                    .padding(.bottom, 18)
                if done || (model.isConnected && !busy) {
                    connected
                } else {
                    Segmented(items: [("scan", L10n.t("su_scan")), ("type", L10n.t("su_type"))], selection: $mode, id: "connect")
                        .padding(.bottom, 16)
                    if mode == "scan" { scan } else { typed }
                    if let error {
                        HStack(alignment: .top, spacing: 6) {
                            Image(systemName: "exclamationmark.triangle").font(.system(size: 12, weight: .semibold))
                            Text(error).fixedSize(horizontal: false, vertical: true)
                        }
                        .font(Theme.sans(14, relativeTo: .body))
                        .foregroundStyle(Theme.block)
                        .padding(.top, 12)
                    }
                    Rule().padding(.vertical, 18)
                    Button {
                        model.useDemo()
                        done = true
                    } label: {
                        HStack(spacing: 8) {
                            Image(systemName: "play.rectangle")
                            Text(L10n.t("su_demo"))
                        }
                    }
                    .buttonStyle(LineButtonStyle())
                    .accessibilityIdentifier("setup-demo")
                    InfoText(text: L10n.t("su_demo_info")).padding(.top, 8)
                }
            }
        }
        .scrollIndicators(.hidden)
        .scrollDismissesKeyboard(.interactively)
        .sheet(isPresented: $scanning) {
            QRScannerSheet { text in
                scanning = false
                guard let link = PairLink.parse(text) else { error = L10n.t("su_qr_not_ours"); return }
                Task { await pair(link) }
            }
        }
        .onChange(of: model.incomingLink) { _, link in
            guard let link else { return }
            model.incomingLink = nil
            Task { await pair(link) }
        }
        .onAppear {
            if let link = model.incomingLink {
                model.incomingLink = nil
                Task { await pair(link) }
            }
        }
    }

    private var connected: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 10) {
                Image(systemName: "checkmark").font(.system(size: 16, weight: .bold)).foregroundStyle(.black)
                    .frame(width: 30, height: 30).background(Theme.exec)
                VStack(alignment: .leading, spacing: 2) {
                    Text(L10n.t("su_pair_ok")).font(Theme.sans(17, .semibold, relativeTo: .headline)).foregroundStyle(Theme.ink)
                    Text(model.gateName).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.muted)
                }
            }
            if let fp = model.gate?.fingerprint {
                Text(L10n.t("su_fingerprint_check") + "  " + SettingsView.shortFingerprint(fp))
                    .font(Theme.mono(11)).foregroundStyle(Theme.faint)
            }
        }
        .padding(.vertical, 8)
    }

    private var scan: some View {
        VStack(alignment: .leading, spacing: 10) {
            Button { error = nil; scanning = true } label: {
                HStack(spacing: 8) {
                    if busy { ProgressView().tint(.black) } else { Image(systemName: "qrcode.viewfinder") }
                    Text(busy ? L10n.t("su_pairing") : L10n.t("su_scan_go"))
                }
            }
            .buttonStyle(PrimaryButtonStyle())
            .disabled(busy)
            InfoText(text: L10n.t("su_scan_info"))
        }
    }

    private var typed: some View {
        VStack(alignment: .leading, spacing: 12) {
            field(L10n.t("su_address"), text: $address, placeholder: "192.168.1.37", mono: true, keyboard: .numbersAndPunctuation)
            field(L10n.t("su_pair_code"), text: $code, placeholder: "XXXX-XXXX-XXXX", mono: true, keyboard: .asciiCapable)
            Button {
                error = nil
                guard let a = PairLink.address(address) else { error = L10n.t("su_address_bad"); return }
                guard PairProof.normalize(code).count >= 8 else { error = L10n.t("su_pair_wrong"); return }
                Task { await pair(PairLink(code: code, addresses: [a], name: "CompAnIon")) }
            } label: {
                HStack(spacing: 8) {
                    if busy { ProgressView().tint(.black) }
                    Text(busy ? L10n.t("su_pairing") : L10n.t("su_pair_go"))
                }
            }
            .buttonStyle(PrimaryButtonStyle())
            .disabled(busy || address.isEmpty || code.isEmpty)
            InfoText(text: L10n.t("su_address_info"))
        }
    }

    private func field(_ label: String, text: Binding<String>, placeholder: String, mono: Bool, keyboard: UIKeyboardType) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(label).font(Theme.sans(13, .medium, relativeTo: .footnote)).foregroundStyle(Theme.muted)
            TextField(placeholder, text: text)
                .font(mono ? Theme.mono(16) : Theme.sans(16, relativeTo: .body))
                .keyboardType(keyboard)
                .textInputAutocapitalization(.characters)
                .autocorrectionDisabled()
                .padding(.horizontal, 12).padding(.vertical, 11)
                .overlay(RoundedRectangle(cornerRadius: Theme.r2).stroke(Theme.line, lineWidth: 1))
        }
    }

    private func pair(_ link: PairLink) async {
        busy = true
        error = nil
        defer { busy = false }
        do {
            try await model.pair(link)
            done = true
            onDone()
        } catch let e as GateError {
            error = e.message
        } catch {
            self.error = L10n.t("err_generic")
        }
    }
}
