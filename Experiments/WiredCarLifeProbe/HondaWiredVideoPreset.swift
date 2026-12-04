import Foundation

enum HondaWiredVideoPreset: Int, CaseIterable, Identifiable {
    case fullHD = 0, accordWide = 1, hd = 2
    static let defaultPreset: Self = .accordWide
    var id: Int { rawValue }
    var width: Int { self == .hd ? 1280 : 1920 }
    var height: Int { self == .fullHD ? 1080 : 720 }
    var title: String {
        switch self {
        case .fullHD: return "1080P · 1920×1080"
        case .accordWide: return "雅阁宽屏 · 1920×720"
        case .hd: return "720P · 1280×720"
        }
    }
}
