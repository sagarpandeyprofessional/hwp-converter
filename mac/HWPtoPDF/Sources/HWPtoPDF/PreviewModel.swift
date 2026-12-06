import AppKit
import Observation
import PDFKit

/// One document shown in a preview window: its pages are the same checked A4 PDF a conversion makes.
@MainActor @Observable
final class PreviewModel {
    let source: URL
    let pages: FileJob
    let zoom = PageZoom()
    private(set) var word: FileJob?
    /// Opens the Save dialog; tests record the call instead.
    @ObservationIgnored var saveFile: @MainActor (FileJob) -> Void = SavePanels.saveOne
    @ObservationIgnored private var runs: [SoloRun] = []
    @ObservationIgnored private let store: ConverterStore

    /// `converted` is the queue's PDF job for this file. With its PDF on disk the preview shows that very job:
    /// a failed check keeps its warning, and saving from here marks the queue row saved.
    init(source: URL, converted: FileJob? = nil, store: ConverterStore = .shared) {
        self.source = source
        self.store = store
        if let converted, converted.format == .pdf, let output = converted.output,
           FileManager.default.fileExists(atPath: output.path) {
            pages = converted
        } else {
            pages = FileJob(source: source, format: .pdf)
            render()
        }
    }

    var isMakingWord: Bool { word.map { !$0.isFinished } ?? false }
    /// The converter is not installed, so there are no pages; the preview shows the install command.
    var toolMissing: Bool { store.toolMissing && pages.output == nil && pages.isFinished }
    /// A PDF that failed its checks is saved on purpose, so its button is not the prominent default.
    var pdfIsTheDefault: Bool { !pages.failedChecks }

    /// The converter list's wording: a file that failed its checks is saved with "Anyway".
    static func saveTitle(_ format: OutputFormat, for job: FileJob?) -> String {
        job?.failedChecks == true ? "Save \(format.title) Anyway…" : "Save as \(format.title)…"
    }

    /// Renders the pages again, for when the converter was installed after the preview opened.
    func retry() {
        guard pages.isFinished, pages.output == nil else { return }
        pages.state = .waiting
        render()
    }

    private func render() {
        if let run = store.runAlone(pages) { runs.append(run) }
    }

    /// Makes the Word file on first use, then asks where to save it.
    func saveAsWord() {
        if let word, word.output != nil {
            saveFile(word)
            return
        }
        let job = FileJob(source: source, format: .docx)
        word = job
        if let run = store.runAlone(job, then: { [weak self] in if $0.output != nil { self?.saveFile($0) } }) {
            runs.append(run)
        }
    }

    func savePDF() {
        saveFile(pages)
    }

    /// The checked A4 pages, through the standard print dialog as a sheet on the preview window.
    func printPages() {
        guard let view = zoom.view, let document = view.document else { return }
        let info = NSPrintInfo.shared.copy() as? NSPrintInfo ?? NSPrintInfo()
        info.paperSize = NSSize(width: 595.28, height: 841.89)
        info.topMargin = 0
        info.bottomMargin = 0
        info.leftMargin = 0
        info.rightMargin = 0
        // Most printers cannot print the outer few millimetres, so scaling down to their printable area prints
        // each page at about 97% of true size. That is the trade: nothing near the page edge is cut off.
        guard let operation = document.printOperation(for: info, scalingMode: .pageScaleDownToFit, autoRotate: true)
        else { return }
        operation.jobTitle = source.deletingPathExtension().lastPathComponent
        if let window = view.window {
            operation.runModal(for: window, delegate: nil, didRun: nil, contextInfo: nil)
        } else {
            operation.run()
        }
    }

    /// Stops this preview's runs and deletes their folders. A queue job shown here is left alone.
    func close() {
        runs.forEach(store.discard)
        runs.removeAll()
    }
}
