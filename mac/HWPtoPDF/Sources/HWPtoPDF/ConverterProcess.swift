import Foundation

/// Runs `hwp2pdf --json` and hands each decoded progress line back on the main actor.
final class ConverterProcess: @unchecked Sendable {
    static let toolCandidates = [
        NSHomeDirectory() + "/.local/bin/hwp2pdf",
        "/opt/homebrew/bin/hwp2pdf",
        "/usr/local/bin/hwp2pdf",
    ]

    static func findTool() -> URL? {
        toolCandidates.first { FileManager.default.isExecutableFile(atPath: $0) }.map(URL.init(fileURLWithPath:))
    }

    private let process = Process()
    private let lock = NSLock()
    private var pending = Data()

    init(tool: URL, files: [URL], outputFolder: URL, format: OutputFormat = .pdf) {
        process.executableURL = tool
        process.arguments = files.map(\.path) + ["--json", "--format", format.rawValue, "-o", outputFolder.path]
    }

    /// Starts the run. `onEvent` gets each line as it arrives; `onExit` gets the exit code once.
    func start(errorLog: URL, onEvent: @escaping @MainActor (ConversionEvent) -> Void,
               onExit: @escaping @MainActor (Int32) -> Void) throws {
        let output = Pipe()
        process.standardOutput = output
        // Kept so a crash can be explained, not just noticed.
        FileManager.default.createFile(atPath: errorLog.path, contents: nil)
        process.standardError = try FileHandle(forWritingTo: errorLog)
        // End of output (an empty read) is the finish signal: it always comes after every line,
        // on the same reader, so no progress line can land after onExit.
        output.fileHandleForReading.readabilityHandler = { [weak self] handle in
            guard let self else { return }
            let chunk = handle.availableData
            let atEnd = chunk.isEmpty
            let batch = atEnd ? self.events(from: Data("\n".utf8)) : self.events(from: chunk)
            if atEnd {
                handle.readabilityHandler = nil
                self.process.waitUntilExit()
            }
            let code = atEnd ? self.process.terminationStatus : 0
            // The main queue is first in, first out, so steps never arrive out of order.
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    batch.forEach(onEvent)
                    if atEnd { onExit(code) }
                }
            }
        }
        try process.run()
    }

    /// Why a run that exited with `code` before reporting every file stopped, for the person reading the row.
    static func crashReason(code: Int32, log: URL) -> String {
        let text = (try? String(contentsOf: log, encoding: .utf8)) ?? ""
        let last = text.split(whereSeparator: \.isNewline).last.map(String.init)?
            .trimmingCharacters(in: .whitespaces)
        let base = "The converter stopped unexpectedly (exit code \(code))"
        guard let last, !last.isEmpty else { return base }
        return base + ": " + String(last.prefix(200))
    }

    /// True once stop() was called, so the exit that follows is not reported as a crash.
    private(set) var stopRequested = false

    func stop() {
        stopRequested = true
        if process.isRunning { process.terminate() }
    }

    /// Splits buffered bytes on newlines; keeps a partial last line for the next chunk.
    func events(from chunk: Data) -> [ConversionEvent] {
        lock.lock()
        defer { lock.unlock() }
        pending.append(chunk)
        var lines: [Data] = []
        while let newline = pending.firstIndex(of: UInt8(ascii: "\n")) {
            lines.append(pending[pending.startIndex..<newline])
            pending.removeSubrange(pending.startIndex...newline)
        }
        // Lines that are not progress JSON (a stray library message) are skipped, not fatal.
        return lines.compactMap { try? JSONDecoder().decode(ConversionEvent.self, from: $0) }
    }
}
