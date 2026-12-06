import AppKit
import Observation

/// The window's state: the queue of dropped files, the running conversion, and saving.
@MainActor @Observable
final class ConverterStore {
    static let shared = ConverterStore()
    static let supported: Set<String> = ["hwp", "hwpx"]

    var jobs: [FileJob] = []
    var toolMissing = false
    var notice: String?
    /// Applies to files added from now on; remembered between launches.
    var format = OutputFormat(rawValue: UserDefaults.standard.string(forKey: "format") ?? "") ?? .pdf {
        didSet { UserDefaults.standard.set(format.rawValue, forKey: "format") }
    }
    private(set) var running: ConverterProcess?
    /// One-file runs outside the queue (preview pages, Word copies); see SoloRun.swift.
    var soloRuns: [SoloRun] = []
    private var stopRequested = false
    private var saveQueue: [FileJob] = []
    private var asking = false
    @ObservationIgnored let findTool: () -> URL?
    private let outputFolder: URL

    /// Tests pass a stub tool and their own folder; the app uses the installed converter.
    init(findTool: @escaping () -> URL? = ConverterProcess.findTool, outputFolder: URL = TemporaryFolders.makeNew()) {
        self.findTool = findTool
        self.outputFolder = outputFolder
        toolMissing = findTool() == nil
    }

    var isRunning: Bool { running != nil }
    var finishedCount: Int { jobs.filter(\.isFinished).count }
    /// Converted and checked, not yet saved. Files that failed a check are saved one by one, on purpose.
    var unsaved: [FileJob] { jobs.filter { $0.isDone && $0.isSavable } }
    /// Quitting now would throw away a converted file, a conversion in progress, or a preview's run.
    var hasUnsavedWork: Bool {
        isRunning || isRunningAlone || jobs.contains { $0.isSavable || $0.state == .waiting }
    }

    /// The same file reached through a symlink or a different spelling is one file.
    static func identity(_ url: URL) -> String { url.resolvingSymlinksInPath().standardizedFileURL.path }

    /// Queue new documents (ignoring other file types and ones already converting) and start converting.
    func add(_ urls: [URL]) {
        var seen = Set(jobs.filter { !$0.isFinished }.map { Self.identity($0.source) })
        let fresh = urls.filter {
            Self.supported.contains($0.pathExtension.lowercased()) && seen.insert(Self.identity($0)).inserted
        }
        let skipped = urls.count - fresh.count
        let plural = skipped == 1 ? "file that is" : "files that are"
        notice = skipped > 0 ? "Skipped \(skipped) \(plural) not .hwp or .hwpx, or already converting" : nil
        jobs += fresh.map { FileJob(source: $0, format: format) }
        startIfIdle()
    }

    func chooseFiles() {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        panel.allowedContentTypes = SavePanels.documentTypes
        panel.message = "Choose .hwp or .hwpx files to convert"
        if panel.runModal() == .OK { add(panel.urls) }
    }

    /// Stops the running file and everything queued behind it.
    func stop() {
        guard let running else { return }
        stopRequested = true
        for job in jobs where job.state == .waiting { job.state = .stopped }
        running.stop()
    }

    func clearFinished() {
        let unsavedCount = jobs.filter { $0.isFinished && $0.isSavable }.count
        if unsavedCount > 0 {
            let what = unsavedCount == 1 ? "1 converted file that is" : "\(unsavedCount) converted files that are"
            guard Alerts.confirm("Clear \(what) not saved?", detail: "The converted copies are deleted.",
                                 action: "Clear") else { return }
        }
        jobs.removeAll(where: \.isFinished)
    }

    func removeTemporaryFiles() {
        TemporaryFolders.remove(outputFolder)
    }

    private func startIfIdle() {
        guard running == nil, let first = jobs.first(where: { $0.state == .waiting }) else { return }
        guard let tool = findTool() else {
            toolMissing = true
            for job in jobs where job.state == .waiting {
                job.state = .failed(reason: "The hwp2pdf converter is not installed", problems: [])
            }
            return
        }
        toolMissing = false
        stopRequested = false
        // One run converts to one format: the oldest waiting file's. Each run gets its own folder, so a
        // later same-named file never replaces an unsaved result.
        let batch = jobs.filter { $0.state == .waiting && $0.format == first.format }
        do {
            running = try launch(tool: tool, files: batch.map(\.source), format: first.format,
                                 onEvent: { [weak self] in self?.route($0) },
                                 onExit: { [weak self] in self?.finish(batch, code: $0, errorLog: $1) }).process
        } catch {
            let reason = "Could not start the converter: \(error.localizedDescription)"
            batch.forEach { $0.state = .failed(reason: reason, problems: []) }
        }
    }

    /// Starts the converter in a fresh folder of its own; onExit also gets the run's error log.
    func launch(tool: URL, files: [URL], format: OutputFormat,
                onEvent: @escaping @MainActor (ConversionEvent) -> Void,
                onExit: @escaping @MainActor (Int32, URL) -> Void) throws -> (process: ConverterProcess, folder: URL) {
        let folder = outputFolder.appendingPathComponent(UUID().uuidString, isDirectory: true)
        let errorLog = folder.appendingPathComponent("errors.log")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let process = ConverterProcess(tool: tool, files: files, outputFolder: folder, format: format)
        try process.start(errorLog: errorLog, onEvent: onEvent, onExit: { onExit($0, errorLog) })
        return (process, folder)
    }

    private func route(_ event: ConversionEvent) {
        let path = Self.identity(URL(fileURLWithPath: event.file))
        jobs.first { Self.identity($0.source) == path && !$0.isFinished }?.apply(event)
    }

    private func finish(_ batch: [FileJob], code: Int32, errorLog: URL) {
        running = nil
        let live = batch.filter { job in jobs.contains { $0 === job } }
        let crash = code != 0 && !stopRequested ? ConverterProcess.crashReason(code: code, log: errorLog) : nil
        for job in live where !job.isFinished {
            job.state = crash.map { .failed(reason: $0, problems: []) } ?? .stopped
        }
        let converted = live.filter(\.isDone)
        announce(batch: live, converted: converted.count)
        startIfIdle()
        // Run the save dialog outside this progress callback, so the next run's progress keeps arriving.
        RunLoop.main.perform { MainActor.assumeIsolated { self.askToSave(converted) } }
    }

    /// One dialog at a time; runs that finish while it is open are asked about right after.
    private func askToSave(_ converted: [FileJob]) {
        saveQueue += converted
        guard !asking else { return }
        asking = true
        defer { asking = false }
        while !saveQueue.isEmpty {
            let next = saveQueue.filter { job in job.isSavable && jobs.contains { $0 === job } }
            saveQueue.removeAll()
            SavePanels.askWhereToSave(next)
        }
    }

    private func announce(batch: [FileJob], converted: Int) {
        guard !batch.isEmpty else { return }
        let message = "Converted \(converted) of \(batch.count) file\(batch.count == 1 ? "" : "s")"
        NSAccessibility.post(element: NSApp as Any, notification: .announcementRequested,
                             userInfo: [.announcement: message, .priority: NSAccessibilityPriorityLevel.high.rawValue])
    }
}
