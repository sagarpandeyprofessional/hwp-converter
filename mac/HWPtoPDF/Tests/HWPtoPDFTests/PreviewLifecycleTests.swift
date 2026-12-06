import AppKit
import Foundation
import SwiftUI
import Testing
@testable import HWPtoPDF

/// A private folder with stub converters, so no test launches the real hwp2pdf or writes to the app's folder.
@MainActor
final class Scratch {
    let folder = FileManager.default.temporaryDirectory.appendingPathComponent("hwp2pdf-test-" + UUID().uuidString)

    init() throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    }

    /// A shell script standing in for hwp2pdf. Its arguments are: file --json --format F -o folder.
    func tool(_ body: String) throws -> URL {
        let url = folder.appendingPathComponent("tool-" + UUID().uuidString)
        try ("#!/bin/sh\n" + body + "\n").write(to: url, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: url.path)
        return url
    }

    func store(tool: URL?) -> ConverterStore {
        ConverterStore(findTool: { tool }, outputFolder: folder.appendingPathComponent("out"))
    }

    func file(_ name: String) throws -> URL {
        let url = folder.appendingPathComponent(name)
        try Data("%PDF-1.4".utf8).write(to: url)
        return url
    }

    func remove() { TemporaryFolders.remove(folder) }

    /// A queue job whose PDF was written but failed its checks.
    func failedPDF() throws -> FileJob {
        let job = FileJob(source: try file("form.hwp"))
        job.apply(ConversionEvent(event: "failed", file: job.source.path, output: try file("form.pdf").path,
                                  reason: "PDF written but failed checks", problems: ["page 1: text cut at the edge"]))
        return job
    }
}

/// Polls while letting the main queue and the main run loop work.
@MainActor
func waitUntil(_ what: String, seconds: Double = 5, _ condition: () -> Bool) async throws {
    let deadline = Date() + seconds
    while !condition() {
        guard Date() < deadline else {
            Issue.record("timed out waiting for \(what)")
            return
        }
        try await Task.sleep(for: .milliseconds(10))
    }
}

final class Flag: @unchecked Sendable {
    var on = false
}

let wordFailsChecks = """
printf '{"event":"failed","file":"%s","output":"%s/x.docx","reason":"Word file written but failed checks",\
"problems":["table wider than the page"]}\\n' "$1" "$6"
"""

@MainActor @Suite(.serialized) struct PreviewLifecycle {
    @Test func quittingStopsPreviewRunsAndAsksFirst() async throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let store = scratch.store(tool: try scratch.tool("exec sleep 30"))
        let model = PreviewModel(source: try scratch.file("a.hwp"), store: store)
        defer { model.close() }
        #expect(store.hasUnsavedWork, "a preview still making its pages must make Quit ask first")
        store.stopEverything()
        try await waitUntil("the preview run to stop") { model.pages.isFinished }
        #expect(model.pages.state == .stopped)
    }

    @Test func aSaveDialogFromACompletionDoesNotFreezeTheMainQueue() async throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let store = scratch.store(tool: URL(fileURLWithPath: "/usr/bin/true"))
        let drained = Flag()
        let finished = Flag()
        store.runAlone(FileJob(source: try scratch.file("a.hwp"))) { _ in
            // What NSSavePanel.runModal does: a nested run loop. Other runs' progress must still arrive.
            let queued = Flag()
            DispatchQueue.main.async { queued.on = true }
            let deadline = Date() + 1
            while !queued.on && Date() < deadline { RunLoop.current.run(mode: .modalPanel, before: deadline) }
            drained.on = queued.on
            finished.on = true
        }
        try await waitUntil("the completion") { finished.on }
        #expect(drained.on)
    }

    @Test func aQueuePdfThatFailedItsChecksKeepsItsWarning() throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let job = try scratch.failedPDF()
        let model = PreviewModel(source: job.source, converted: job, store: scratch.store(tool: nil))
        #expect(model.pages.state == .failed(reason: "PDF written but failed checks",
                                             problems: ["page 1: text cut at the edge"]))
    }

    @Test func savingFromThePreviewMarksTheQueueRowSaved() throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let job = try scratch.failedPDF()
        let model = PreviewModel(source: job.source, converted: job, store: scratch.store(tool: nil))
        #expect(model.pages === job, "the preview saves the queue's own job, so the row sees savedTo")
    }

    @Test func closingAPreviewDeletesItsRunFolder() async throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let store = scratch.store(tool: URL(fileURLWithPath: "/usr/bin/true"))
        let model = PreviewModel(source: try scratch.file("a.hwp"), store: store)
        try await waitUntil("the render to end") { model.pages.isFinished }
        let runFolders = try FileManager.default.contentsOfDirectory(at: scratch.folder.appendingPathComponent("out"),
                                                                     includingPropertiesForKeys: nil)
        #expect(runFolders.count == 1)
        model.close()
        #expect(runFolders.allSatisfy { !FileManager.default.fileExists(atPath: $0.path) })
    }

    @Test func closingWhileRunningDeletesTheFolderOnceTheRunEnds() async throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let store = scratch.store(tool: try scratch.tool("exec sleep 30"))
        let model = PreviewModel(source: try scratch.file("a.hwp"), store: store)
        let out = scratch.folder.appendingPathComponent("out")
        model.close()
        #expect(!store.hasUnsavedWork, "a closed preview's run no longer counts")
        try await waitUntil("the run folder to go") {
            ((try? FileManager.default.contentsOfDirectory(atPath: out.path)) ?? []).isEmpty
        }
    }

    @Test func aMissingRenderedFileIsNotTrusted() {
        let gone = URL(fileURLWithPath: "/nonexistent/\(UUID().uuidString).pdf")
        let job = FileJob(source: URL(fileURLWithPath: "/nonexistent/form.hwp"))
        job.apply(ConversionEvent(event: "done", file: job.source.path, output: gone.path))
        let model = PreviewModel(source: job.source, converted: job,
                                 store: ConverterStore(findTool: { nil }, outputFolder: URL(fileURLWithPath: "/nonexistent")))
        #expect(model.pages.output != gone)
    }
}

@MainActor @Suite(.serialized) struct PreviewSaving {
    @Test func aWordFileThatFailedItsChecksIsSavedWithAWarning() async throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let store = scratch.store(tool: try scratch.tool(wordFailsChecks))
        let model = PreviewModel(source: try scratch.file("a.hwp"), converted: try scratch.failedPDF(), store: store)
        var asked: FileJob?
        model.saveFile = { asked = $0 }
        model.saveAsWord()
        try await waitUntil("the Word run to end") { asked != nil }
        let word = try #require(asked)
        let text = SavePanels.panelText(for: word)
        #expect(text.prompt == "Save Anyway")
        #expect(text.message.contains("table wider than the page"))
        #expect(PreviewModel.saveTitle(.docx, for: model.word) == "Save Word Anyway…")
    }

    @Test func aPdfThatFailedItsChecksIsNotTheDefaultSave() throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let model = PreviewModel(source: try scratch.file("a.hwp"), converted: try scratch.failedPDF(),
                                 store: scratch.store(tool: nil))
        #expect(PreviewModel.saveTitle(.pdf, for: model.pages) == "Save PDF Anyway…")
        #expect(!model.pdfIsTheDefault)
        let clean = PreviewModel(source: try scratch.file("b.hwp"), converted: Previews.done(try scratch.file("b.pdf")),
                                 store: scratch.store(tool: nil))
        #expect(PreviewModel.saveTitle(.pdf, for: clean.pages) == "Save as PDF…" && clean.pdfIsTheDefault)
    }

    @Test func aMissingConverterShowsTheInstallCommandAndCanTryAgain() async throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let installed = Flag()
        let tool = URL(fileURLWithPath: "/usr/bin/true")
        let store = ConverterStore(findTool: { installed.on ? tool : nil },
                                   outputFolder: scratch.folder.appendingPathComponent("out"))
        let model = PreviewModel(source: try scratch.file("a.hwp"), store: store)
        #expect(model.toolMissing)
        installed.on = true
        model.retry()
        #expect(!model.toolMissing && !store.toolMissing)
        try await waitUntil("the retried render to end") { model.pages.isFinished }
        model.close()
    }
}

@MainActor @Suite struct PreviewBarLayout {
    @Test func theBarFitsTheSmallestWindowWithTheLongestLabels() throws {
        let scratch = try Scratch()
        defer { scratch.remove() }
        let model = PreviewModel(source: try scratch.file("a.hwp"), converted: try scratch.failedPDF(),
                                 store: scratch.store(tool: nil))
        let width = NSHostingView(rootView: PreviewBar.narrowest(model)).fittingSize.width
        #expect(width <= PreviewWindowController.minSize.width, "the narrowest bar needs \(width) pt")
    }
}
