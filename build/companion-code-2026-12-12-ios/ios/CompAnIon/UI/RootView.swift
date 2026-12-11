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
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        @Bindable var model = model
        VStack(spacing: 0) {
            linkBanner
            ZStack {
                switch model.tab {
                case .home: OverviewView()
                case .talk: TalkView()
                case .records: RecordsView()
                case .stats: StatsView()
                case .settings: SettingsView()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            TabBar()
        }
        .background(Theme.surface.ignoresSafeArea())
        .sensoryFeedback(.warning, trigger: model.cutCount)
        .sheet(item: $model.incomingLink) { link in
            ConfirmLinkSheet(link: link)
                .presentationDetents([.medium])
                .presentationBackground(Theme.surface)
        }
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

/// 아래 탭 막대. 고른 탭은 위에 초록 선과 흰 글자.
struct TabBar: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduce
    @Namespace private var ns

    private func icon(_ t: Tab) -> String {
        switch t {
        case .home: return "house"
        case .talk: return "waveform"
        case .records: return "clock.arrow.circlepath"
        case .stats: return "chart.xyaxis.line"
        case .settings: return "gearshape"
        }
    }

    private func title(_ t: Tab) -> String {
        switch t {
        case .home: return L10n.t("p_overview")
        case .talk: return L10n.t("p_talk")
        case .records: return L10n.t("g_records")
        case .stats: return L10n.t("p_stats")
        case .settings: return L10n.t("g_settings")
        }
    }

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Tab.allCases) { t in
                let on = model.tab == t
                Button {
                    withAnimation(.companion(reduce, .spring(response: 0.32, dampingFraction: 0.86))) { model.tab = t }
                } label: {
                    VStack(spacing: 5) {
                        ZStack {
                            if on {
                                Rectangle().fill(Theme.exec).frame(height: 2).matchedGeometryEffect(id: "bar", in: ns)
                            } else {
                                Rectangle().fill(Color.clear).frame(height: 2)
                            }
                        }
                        Image(systemName: icon(t))
                            .font(.system(size: 18, weight: on ? .semibold : .regular))
                            .foregroundStyle(on ? Theme.exec : Theme.muted)
                            .frame(height: 22)
                            .symbolEffect(.bounce, value: on)
                        Text(title(t))
                            .font(Theme.sans(10, on ? .semibold : .medium, relativeTo: .caption2))
                            .foregroundStyle(on ? Theme.ink : Theme.muted)
                            .lineLimit(1)
                            .minimumScaleFactor(0.7)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.bottom, 4)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(title(t))
                .accessibilityIdentifier("tab-" + t.rawValue)
                .accessibilityAddTraits(on ? [.isSelected, .isButton] : .isButton)
                .overlay(alignment: .topTrailing) {
                    if t == .home && !model.cutDevices.isEmpty {
                        Rectangle().fill(Theme.block).frame(width: 7, height: 7).offset(x: -18, y: 8)
                    }
                }
            }
        }
        .padding(.horizontal, 6)
        .background(Theme.surface)
        .overlay(alignment: .top) { Rule() }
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
