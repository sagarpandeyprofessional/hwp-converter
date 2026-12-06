import Foundation
import Observation

/// What a document becomes. The raw value is the CLI's --format value and the file extension.
enum OutputFormat: String, CaseIterable, Identifiable, Sendable {
    case pdf, docx
    var id: String { rawValue }
    var title: String { self == .pdf ? "PDF" : "Word" }
    var noun: String { self == .pdf ? "PDF" : "Word file" }
}

/// One line of `hwp2pdf --json` output.
struct ConversionEvent: Decodable, Equatable {
    let event: String
    let file: String
    var step: Int?
    var of: Int?
    var label: String?
    var output: String?
    var format: String?
    var pages: Int?
    var reason: String?
    var problems: [String]?
    var warnings: [String]?
}

enum JobState: Equatable {
    case waiting
    case working(step: Int, of: Int, label: String)
    case done(pages: Int?)
    case failed(reason: String, problems: [String])
    case stopped
}

/// One dropped document and everything known about its conversion.
@MainActor @Observable
final class FileJob: Identifiable {
    let id = UUID()
    let source: URL
    let format: OutputFormat
    var state: JobState = .waiting
    var output: URL?
    var warnings: [String] = []
    var savedTo: URL?
    /// Set when the converted file could not be written where the person chose; the conversion itself stands.
    var saveError: String?

    init(source: URL, format: OutputFormat = .pdf) {
        self.source = source
        self.format = format
    }

    var name: String { source.lastPathComponent }
    var outputName: String { source.deletingPathExtension().lastPathComponent + "." + format.rawValue }
    var isFinished: Bool {
        switch state {
        case .done, .failed, .stopped: true
        case .waiting, .working: false
        }
    }
    var isDone: Bool {
        if case .done = state { true } else { false }
    }
    /// Written, but the checks found cropped or missing content; it can still be saved on purpose.
    var failedChecks: Bool {
        if case .failed = state { output != nil } else { false }
    }
    var isSavable: Bool { output != nil && savedTo == nil && isFinished && state != .stopped }

    func apply(_ event: ConversionEvent) {
        switch event.event {
        case "step":
            state = .working(step: event.step ?? 1, of: event.of ?? 4, label: event.label ?? "Working")
        case "done":
            state = .done(pages: event.pages)
            output = event.output.map { URL(fileURLWithPath: $0) }
            warnings = event.warnings ?? []
        case "failed":
            state = .failed(reason: event.reason ?? "Could not convert", problems: event.problems ?? [])
            output = event.output.map { URL(fileURLWithPath: $0) }
            warnings = event.warnings ?? []
        default:
            break
        }
    }
}
