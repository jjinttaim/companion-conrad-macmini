// Siri 와 단축어: "CompAnIon 에게 말하기" → 무엇을 말할지 물음 → 행정의 대답을 Siri 가 읽어 줌.
// 앱을 열지 않고 돕니다. 보내는 것은 앱 안에서와 같은 "행정에게 하는 말" 하나뿐입니다.

import AppIntents

struct TellCompanionIntent: AppIntent {
    static let title: LocalizedStringResource = "Tell CompAnIon"
    static let description = IntentDescription("Say something to the executive AI of your CompAnIon, for example: turn on the desk lamp.")
    static let openAppWhenRun = false

    @Parameter(title: "Message", requestValueDialog: IntentDialog("What should I tell CompAnIon?"))
    var message: String

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let reply = await AppModel.shared.sayAndWait(message)
        return .result(dialog: IntentDialog(stringLiteral: reply))
    }
}

struct CompanionShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: TellCompanionIntent(),
                    phrases: [
                        "Tell \(.applicationName)",
                        "Talk to \(.applicationName)",
                        "Ask \(.applicationName)",
                    ],
                    shortTitle: "Tell CompAnIon",
                    systemImageName: "waveform")
    }
}
