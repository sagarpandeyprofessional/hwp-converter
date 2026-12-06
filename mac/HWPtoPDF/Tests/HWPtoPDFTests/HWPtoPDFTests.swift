import Foundation
import PDFKit
import Testing
@testable import HWPtoPDF

@Suite struct ProgressParsing {
    let process = ConverterProcess(tool: URL(fileURLWithPath: "/usr/bin/true"), files: [],
                                   outputFolder: URL(fileURLWithPath: "/tmp"))

    @Test func splitLineIsHeldUntilItsNewlineArrives() {
        let first = process.events(from: Data(#"{"event":"step","file":"/a.hwp","st"#.utf8))
        let second = process.events(from: Data((#"ep":2,"of":4,"label":"Laying out pages"}"# + "\n").utf8))
        #expect(first.isEmpty)
        #expect(second == [ConversionEvent(event: "step", file: "/a.hwp", step: 2, of: 4, label: "Laying out pages")])
    }

    @Test func nonJsonLinesAreSkipped() {
        let events = process.events(from: Data("warning from a library\n{\"event\":\"done\",\"file\":\"/a.hwp\",\"pages\":3}\n".utf8))
        #expect(events.map(\.event) == ["done"])
    }
}

@MainActor @Suite struct JobStates {
    @Test func doneEventMakesTheJobSavable() {
        let job = FileJob(source: URL(fileURLWithPath: "/docs/form.hwp"))
        job.apply(ConversionEvent(event: "step", file: "/docs/form.hwp", step: 3, of: 4, label: "Printing PDF"))
        #expect(job.state == .working(step: 3, of: 4, label: "Printing PDF"))
        job.apply(ConversionEvent(event: "done", file: "/docs/form.hwp", output: "/tmp/form.pdf", pages: 2))
        #expect(job.isDone && job.isSavable && job.outputName == "form.pdf")
    }

    @Test func wordJobsGetADocxNameAndNoPageCount() {
        let job = FileJob(source: URL(fileURLWithPath: "/docs/form.hwp"), format: .docx)
        job.apply(ConversionEvent(event: "done", file: "/docs/form.hwp", output: "/tmp/form.docx", format: "docx"))
        #expect(job.state == .done(pages: nil) && job.outputName == "form.docx")
    }

    @Test func failedCheckKeepsThePdfForSaveAnyway() {
        let job = FileJob(source: URL(fileURLWithPath: "/docs/form.hwpx"))
        job.apply(ConversionEvent(event: "failed", file: "/docs/form.hwpx", output: "/tmp/form.pdf",
                                  reason: "PDF written but failed checks", problems: ["page 1: overlap"]))
        #expect(!job.isDone && job.isSavable)
    }
}

@MainActor @Suite struct Saving {
    @Test func takenNamesGetANumber() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        #expect(SavePanels.uniqueURL(in: folder, name: "a.pdf").lastPathComponent == "a.pdf")
        try Data().write(to: folder.appendingPathComponent("a.pdf"))
        #expect(SavePanels.uniqueURL(in: folder, name: "a.pdf").lastPathComponent == "a (2).pdf")
        try Data().write(to: folder.appendingPathComponent("a.docx"))
        #expect(SavePanels.uniqueURL(in: folder, name: "a.docx").lastPathComponent == "a (2).docx")
    }
}

@Suite struct Robustness {
    @Test func crashReasonQuotesTheLastErrorLine() throws {
        let log = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".log")
        defer { try? FileManager.default.removeItem(at: log) }
        try "Traceback (most recent call last):\nImportError: No module named fitz\n".write(to: log, atomically: true, encoding: .utf8)
        #expect(ConverterProcess.crashReason(code: 1, log: log)
                == "The converter stopped unexpectedly (exit code 1): ImportError: No module named fitz")
        try "".write(to: log, atomically: true, encoding: .utf8)
        #expect(ConverterProcess.crashReason(code: 2, log: log) == "The converter stopped unexpectedly (exit code 2)")
    }

    @Test @MainActor func symlinkedPathsAreTheSameFile() throws {
        // Dropped files always exist; /tmp is a symlink to /private/tmp on macOS.
        let name = "hwp2pdf-test-\(UUID().uuidString).hwp"
        try Data().write(to: URL(fileURLWithPath: "/private/tmp/" + name))
        defer { try? FileManager.default.removeItem(atPath: "/private/tmp/" + name) }
        #expect(ConverterStore.identity(URL(fileURLWithPath: "/tmp/" + name))
                == ConverterStore.identity(URL(fileURLWithPath: "/private/tmp/" + name)))
    }

    @Test func staleTemporaryFoldersAreSweptAndFreshOnesKept() throws {
        let parent = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: parent) }
        let old = parent.appendingPathComponent(TemporaryFolders.prefix + "old")
        let fresh = parent.appendingPathComponent(TemporaryFolders.prefix + "fresh")
        let other = parent.appendingPathComponent("unrelated")
        for folder in [old, fresh, other] { try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true) }
        try FileManager.default.setAttributes([.modificationDate: Date(timeIntervalSinceNow: -3 * 86_400)], ofItemAtPath: old.path)
        try FileManager.default.setAttributes([.modificationDate: Date(timeIntervalSinceNow: -3 * 86_400)], ofItemAtPath: other.path)
        TemporaryFolders.sweepStale(in: parent)
        #expect(!FileManager.default.fileExists(atPath: old.path))
        #expect(FileManager.default.fileExists(atPath: fresh.path) && FileManager.default.fileExists(atPath: other.path))
    }
}

@MainActor @Suite struct Previews {
    static func done(_ pdf: URL) -> FileJob {
        let job = FileJob(source: URL(fileURLWithPath: "/docs/form.hwp"))
        job.apply(ConversionEvent(event: "done", file: "/docs/form.hwp", output: pdf.path))
        return job
    }

    @Test func aPdfAlreadyMadeIsShownWithoutConvertingAgain() throws {
        let pdf = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".pdf")
        try Data("%PDF-1.4".utf8).write(to: pdf)
        defer { try? FileManager.default.removeItem(at: pdf) }
        let model = PreviewModel(source: URL(fileURLWithPath: "/docs/form.hwp"), converted: Self.done(pdf))
        #expect(model.pages.state == .done(pages: nil) && model.pages.output == pdf)
    }
}

@MainActor @Suite struct Zooming {
    /// A one-page A4 PDF drawn in memory, so the view has something to fit.
    static func a4Document() -> PDFDocument {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 595, height: 842)
        let context = CGContext(consumer: CGDataConsumer(data: data)!, mediaBox: &box, nil)!
        context.beginPDFPage(nil)
        context.endPDFPage()
        context.closePDF()
        return PDFDocument(data: data as Data)!
    }

    static func laidOutView(width: CGFloat) -> FittingPDFView {
        let view = FittingPDFView(frame: NSRect(x: 0, y: 0, width: width, height: 800))
        view.document = a4Document()
        view.layout()
        return view
    }

    @Test func fitFollowsTheViewWidthNotTheMinimum() {
        let view = Self.laidOutView(width: 600)
        let zoom = PageZoom()
        zoom.attach(view)
        #expect(zoom.isFitted && zoom.percent > 50, "fitted 600 pt to an A4 page, got \(zoom.percent)%")
        view.frame.size.width = 1200
        view.layout()
        zoom.sync()
        #expect(zoom.percent > 120)
    }

    @Test func zoomingLeavesFitAndFitComesBack() {
        let view = Self.laidOutView(width: 600)
        let zoom = PageZoom()
        zoom.attach(view)
        let fitted = zoom.percent
        zoom.zoomIn()
        #expect(zoom.percent > fitted && !zoom.isFitted)
        view.layout()
        zoom.sync()
        #expect(zoom.percent > fitted, "a layout must not undo a manual zoom")
        zoom.fit()
        #expect(zoom.isFitted && zoom.percent == fitted)
    }

    @Test func zoomStopsAtItsLimits() {
        let view = Self.laidOutView(width: 600)
        let zoom = PageZoom()
        zoom.attach(view)
        view.fitsWidth = false
        view.scaleFactor = PageZoom.maxScale
        #expect(!zoom.canZoomIn && zoom.canZoomOut)
    }
}

@MainActor @Suite struct PreviewWindowSizing {
    @Test func defaultSizeFitsInsideTheScreen() {
        let size = PreviewWindowController.defaultSize(on: nil)
        #expect(size.height <= 900 && size.width < size.height && size.width > 0)
    }
}
