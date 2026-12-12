// 맨 바깥 화면: 첫 설정이 끝나지 않았으면 첫 설정, 끝났으면 아래 탭 다섯 개.
// 언어를 바꾸면 화면 전체를 새로 그립니다 (.id(lang)).

import SwiftUI

struct RootView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        Group {
            if model.onboarded {
                MainView()
                    .transition(.opacity)
            } else {
                OnboardingView()
                    .modifier(ReadableColumn(width: 600))
                    .modifier(MeasureWidth())
                    .transition(.opacity)
            }
        }
        .animation(.companion(reduce, .easeInOut(duration: 0.3)), value: model.onboarded)
        .id(model.lang)
        .background(Theme.surface.ignoresSafeArea())
        .tint(Theme.exec)
    }
}

struct MainView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        VStack(spacing: 0) {
            linkBanner
            // 아래 막대는 iOS 의 기본 탭 막대입니다. iOS 26 에서는 시스템이 리퀴드 글라스로 그리고
            // (떠 있는 유리 막대, 고른 탭으로 미끄러지는 유리 알), iOS 17, 18 에서는 보통 탭 막대입니다.
            TabView(selection: $model.tab) {
                page(.home) { OverviewView() }
                page(.talk) { TalkView() }
                page(.records) { RecordsView() }
                page(.stats) { StatsView() }
                page(.settings) { SettingsView() }
            }
            .sensoryFeedback(.selection, trigger: model.tab)
            .sheet(item: $model.consentAsk) { _ in
                AIConsentSheet()
                    .presentationDetents([.large])
                    .presentationBackground(Theme.surface)
                    .interactiveDismissDisabled()
            }
        }
        .background(Theme.surface.ignoresSafeArea())
        .overlay(alignment: .top) {
            // 맨 위 상태 막대 자리를 바탕색으로 덮음 (스크롤한 글이 시계와 겹치지 않게)
            Color.clear.frame(height: 0)
                .background(Theme.surface.ignoresSafeArea(edges: .top))
                .allowsHitTesting(false)
        }
        .sensoryFeedback(.warning, trigger: model.cutCount)
        .sheet(item: $model.incomingLink) { link in
            ConfirmLinkSheet(link: link)
                .presentationDetents([.medium])
                .presentationBackground(Theme.surface)
        }
    }

    /// 탭 하나: 내용, 바탕, 고를 때의 전환, 탭 막대의 아이콘과 이름. 끊긴 기기가 있으면 개요 탭에 빨간 숫자.
    private func page<Content: View>(_ t: Tab, @ViewBuilder _ content: () -> Content) -> some View {
        content()
            .modifier(ReadableColumn(width: t == .home || t == .stats ? .infinity : WideLayout.column))
            .modifier(MeasureWidth())
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Theme.surface.ignoresSafeArea())
            .modifier(TabEntrance(selected: model.tab == t))
            .tabItem { Label(t.title, systemImage: t.icon) }
            .badge(t == .home ? model.cutDevices.count : 0)
            .tag(t)
    }

    @ViewBuilder
    private var linkBanner: some View {
        if case .stopped(let e) = model.link {
            Button { model.tab = .settings } label: {
                Banner(text: e.message, icon: e == .certificateChanged ? "lock.trianglebadge.exclamationmark" : "link", power: "block")
            }
            .buttonStyle(.plain)
            .padding(.horizontal, 12)
            .padding(.top, 4)
        } else if model.link == .reconnecting {
            HStack(spacing: 8) {
                ProgressView().controlSize(.mini).tint(Theme.muted)
                Text(L10n.t("offline_banner")).font(Theme.sans(12, relativeTo: .caption)).foregroundStyle(Theme.muted)
                Spacer()
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 6)
            .background(Theme.raised)
            .transition(.move(edge: .top).combined(with: .opacity))
        }
    }
}

extension Tab {
    var icon: String {
        switch self {
        case .home: return "house"
        case .talk: return "waveform"
        case .records: return "clock.arrow.circlepath"
        case .stats: return "chart.xyaxis.line"
        case .settings: return "gearshape"
        }
    }

    var title: String {
        switch self {
        case .home: return L10n.t("p_overview")
        case .talk: return L10n.t("p_talk")
        case .records: return L10n.t("g_records")
        case .stats: return L10n.t("p_stats")
        case .settings: return L10n.t("g_settings")
        }
    }
}

/// 탭을 고르면 내용이 아래에서 살짝 떠오르며 나타납니다 (스프링). 움직임 줄이기를 켜면 바로 바뀝니다.
struct TabEntrance: ViewModifier {
    let selected: Bool
    @Environment(\.accessibilityReduceMotion) private var reduce
    @State private var shown: Bool

    init(selected: Bool) {
        self.selected = selected
        _shown = State(initialValue: selected)
    }

    func body(content: Content) -> some View {
        content
            .opacity(shown ? 1 : 0)
            .offset(y: shown || reduce ? 0 : 10)
            .onChange(of: selected) { _, now in
                if now {
                    withAnimation(.companion(reduce, .spring(response: 0.42, dampingFraction: 0.88))) { shown = true }
                } else {
                    shown = false              // 떠날 때는 바로 (다음에 고를 때 다시 떠오르게)
                }
            }
    }
}

/// 이미 설정을 마친 뒤 QR 링크를 열었을 때: 새 CompAnIon 에 연결할지 묻기
struct ConfirmLinkSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let link: PairLink
    @State private var busy = false
    @State private var error: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(L10n.t("su_pair_t")).font(Theme.sans(22, .semibold, relativeTo: .title2)).foregroundStyle(Theme.ink)
            Text(link.name).font(Theme.sans(16, .medium, relativeTo: .body)).foregroundStyle(Theme.ink)
            Text(link.addresses.joined(separator: "\n")).font(Theme.mono(13)).foregroundStyle(Theme.muted)
            if model.isConnected {
                InfoText(text: L10n.t("su_replace_info"))
            }
            if let error {
                Text(error).font(Theme.sans(14, relativeTo: .body)).foregroundStyle(Theme.block)
            }
            Spacer()
            Button {
                busy = true
                error = nil
                Task {
                    do {
                        try await model.pair(link)
                        dismiss()
                    } catch let e as GateError {
                        error = e.message
                    } catch {
                        self.error = L10n.t("err_generic")
                    }
                    busy = false
                }
            } label: {
                HStack(spacing: 8) {
                    if busy { ProgressView().tint(.black) }
                    Text(busy ? L10n.t("su_pairing") : L10n.t("su_pair_go"))
                }
            }
            .buttonStyle(PrimaryButtonStyle())
            .disabled(busy)
            Button(L10n.t("cancel")) { dismiss() }
                .buttonStyle(LineButtonStyle())
        }
        .padding(22)
    }
}

/// 처음 말하기 전에 한 번: 내 말이 어디로 가는지 보여 주고 허락을 받음 (App Review 5.1.2(i)).
/// 허용하기 전에는 아무것도 보내지 않고, 집을 보는 것은 그대로 됨
struct AIConsentSheet: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        let aiName: String = model.cloudAIName ?? L10n.t("consent_ai_unknown")
        let voiceKey: String = model.onDeviceSpeech ? "consent_3_local" : "consent_3_apple"
        VStack(alignment: .leading, spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    FaceView(mood: .asking).frame(width: 56, height: 56).padding(.top, 26)
                    Text(L10n.t("consent_t"))
                        .font(Theme.sans(24, .semibold, relativeTo: .title2)).foregroundStyle(Theme.ink)
                        .padding(.top, 14).padding(.bottom, 18)
                    point("iphone", Theme.ink, L10n.t("consent_1"))
                    point("cloud", Theme.exec, L10n.t("consent_2", ["ai": aiName]))
                    point("waveform", Theme.muted, L10n.t(voiceKey))
                    point("hand.raised", Theme.judge, L10n.t("consent_4"))
                    if model.demo {
                        HStack(alignment: .top, spacing: 8) {
                            SimulationStamp()
                            Text(L10n.t("consent_demo")).font(Theme.sans(13, relativeTo: .footnote)).foregroundStyle(Theme.muted)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .padding(.top, 16)
                    }
                }
            }
            .scrollIndicators(.hidden)
            VStack(spacing: 10) {
                Button(L10n.t("consent_allow")) { model.allowAI() }
                    .buttonStyle(PrimaryButtonStyle())
                    .accessibilityIdentifier("ai-consent-allow")
                Button(L10n.t("consent_later")) { model.declineAI() }
                    .buttonStyle(LineButtonStyle())
                    .accessibilityIdentifier("ai-consent-later")
            }
            .padding(.vertical, 16)
        }
        .padding(.horizontal, 22)
        .environment(\.locale, L10n.locale)
    }

    private func point(_ icon: String, _ color: Color, _ text: String) -> some View {
        VStack(spacing: 0) {
            HStack(alignment: .top, spacing: 12) {
                Image(systemName: icon).font(.system(size: 16, weight: .medium)).foregroundStyle(color)
                    .frame(width: 24)
                Text(text).font(Theme.sans(16, relativeTo: .body)).foregroundStyle(Theme.ink)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
            }
            .padding(.vertical, 13)
            Rule()
        }
        .accessibilityElement(children: .combine)
    }
}
