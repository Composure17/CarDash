import Foundation
#if canImport(AppIntents) && !targetEnvironment(macCatalyst)
import AppIntents

struct StartCarDashProjectionIntent: AppIntent {
    static let title: LocalizedStringResource = "启动 CarDash 投屏"
    static let openAppWhenRun = true
    @MainActor func perform() async throws -> some IntentResult {
        FusionProjectionRequestStore.shared.request(.start)
        return .result()
    }
}

struct StopCarDashProjectionIntent: AppIntent {
    static let title: LocalizedStringResource = "停止 CarDash 投屏"
    static let openAppWhenRun = true
    @MainActor func perform() async throws -> some IntentResult {
        FusionProjectionRequestStore.shared.request(.stop)
        return .result()
    }
}
#endif
