import PDFKit
import SwiftUI

struct PreviewView: View {
    let model: PreviewModel

    var body: some View {
        VStack(spacing: 0) {
            PreviewBar(model: model)
            Divider()
            content.frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .frame(minWidth: PreviewWindowController.minSize.width, minHeight: PreviewWindowController.minSize.height)
    }

    @ViewBuilder private var content: some View {
        let job = model.pages
        switch job.state {
        case .waiting:
            RenderProgress(step: 0, of: 4, label: "Starting")
        case let .working(step, of, label):
            RenderProgress(step: step, of: of, label: label)
        case let .failed(reason, problems):
            if let pdf = job.output {
                VStack(spacing: 0) {
                    CheckWarning(reason: reason, problems: problems)
                    PDFPages(url: pdf, zoom: model.zoom)
                }
            } else if model.toolMissing {
                MissingToolView { model.retry() }
            } else {
                ContentUnavailableView("Could not show this document", systemImage: "exclamationmark.triangle",
                                       description: Text(reason))
            }
        case .stopped:
            ContentUnavailableView("Preview stopped", systemImage: "stop.circle")
        case .done:
            if let pdf = job.output { PDFPages(url: pdf, zoom: model.zoom) }
        }
    }
}

struct RenderProgress: View {
    let step: Int
    let of: Int
    let label: String

    var body: some View {
        VStack(spacing: 10) {
            ProgressView(value: max(Double(step) - 0.5, 0), total: Double(of))
                .frame(width: 280)
                .accessibilityLabel("Preparing pages")
                .accessibilityValue("Step \(step) of \(of), \(label)")
            Text(step > 0 ? "Step \(step) of \(of): \(label)" : "Starting").foregroundStyle(.secondary)
        }
    }
}

/// Opened from Finder with no converter installed: the install command, and a way to try again after.
struct MissingToolView: View {
    let retry: () -> Void

    var body: some View {
        ContentUnavailableView {
            Label("The hwp2pdf converter is not installed", systemImage: "wrench.and.screwdriver")
        } description: {
            VStack(spacing: 8) {
                Text("Run this command in Terminal, then try again:")
                Text(MissingToolBanner.install).font(.callout.monospaced()).textSelection(.enabled)
            }
        } actions: {
            Button("Copy Command") { MissingToolBanner.copyCommand() }
            Button("Try Again", action: retry).buttonStyle(.borderedProminent)
        }
    }
}

struct CheckWarning: View {
    let reason: String
    let problems: [String]

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Label(reason, systemImage: "exclamationmark.triangle.fill").font(.callout.weight(.semibold))
            ForEach(problems.prefix(3), id: \.self) { Text($0).font(.caption).lineLimit(2) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .background(.orange.opacity(0.16))
    }
}

/// The pages, scrollable and zoomable like Preview (pinch works too).
struct PDFPages: NSViewRepresentable {
    let url: URL
    let zoom: PageZoom

    func makeNSView(context: Context) -> FittingPDFView {
        let view = FittingPDFView()
        view.displayMode = .singlePageContinuous
        view.displaysPageBreaks = true
        view.backgroundColor = .underPageBackgroundColor
        view.document = PDFDocument(url: url)
        zoom.attach(view)
        context.coordinator.observe(view, zoom: zoom)
        return view
    }

    func makeCoordinator() -> ScaleObserver { ScaleObserver() }

    /// Keeps the percentage right after pinches, trackpad zooms and window resizes while fitted.
    final class ScaleObserver {
        private var token: NSObjectProtocol?

        func observe(_ view: FittingPDFView, zoom: PageZoom) {
            token = NotificationCenter.default.addObserver(forName: .PDFViewScaleChanged, object: view,
                                                           queue: .main) { _ in
                MainActor.assumeIsolated { zoom.scaleChanged() }
            }
        }

        deinit {
            if let token { NotificationCenter.default.removeObserver(token) }
        }
    }

    func updateNSView(_ view: FittingPDFView, context: Context) {
        if view.document?.documentURL != url { view.document = PDFDocument(url: url) }
    }
}
