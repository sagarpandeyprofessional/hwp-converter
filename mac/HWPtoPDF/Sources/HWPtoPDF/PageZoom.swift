import Observation
import PDFKit

/// A page view that keeps the page width fitted to the window until the person zooms.
final class FittingPDFView: PDFView {
    var fitsWidth = true {
        didSet { if fitsWidth { needsLayout = true } }
    }

    /// No size of its own: otherwise SwiftUI grows the window to the zoomed page, which zooms again.
    override var intrinsicContentSize: NSSize {
        NSSize(width: NSView.noIntrinsicMetric, height: NSView.noIntrinsicMetric)
    }

    override func layout() {
        super.layout()
        // PDFKit's own autoScales measures once, before the view has a size; fit again on every layout.
        guard fitsWidth, bounds.width > 0, document != nil else { return }
        let fit = scaleFactorForSizeToFit
        if fit > 0, abs(scaleFactor - fit) > 0.001 { scaleFactor = fit }
    }
}

/// Zoom for one preview's pages. The percentage follows pinches and keyboard zooms as well as the buttons.
@MainActor @Observable
final class PageZoom {
    static let minScale: CGFloat = 0.1
    static let maxScale: CGFloat = 8

    private(set) var percent = 100
    private(set) var isFitted = true
    @ObservationIgnored weak var view: FittingPDFView?

    var canZoomIn: Bool { (view?.scaleFactor ?? 1) < Self.maxScale }
    var canZoomOut: Bool { (view?.scaleFactor ?? 1) > Self.minScale }

    func attach(_ pdfView: FittingPDFView) {
        pdfView.minScaleFactor = Self.minScale
        pdfView.maxScaleFactor = Self.maxScale
        view = pdfView
        sync()
    }

    func zoomIn() {
        view?.fitsWidth = false
        view?.zoomIn(nil)
        sync()
    }

    func zoomOut() {
        view?.fitsWidth = false
        view?.zoomOut(nil)
        sync()
    }

    /// Whole page width in the window, following window resizes.
    func fit() {
        view?.fitsWidth = true
        view?.layoutSubtreeIfNeeded()
        sync()
    }

    /// A pinch also ends fitting; PDFKit reports every scale change here.
    func scaleChanged() {
        if let view, view.fitsWidth, abs(view.scaleFactor - view.scaleFactorForSizeToFit) > 0.01 {
            view.fitsWidth = false
        }
        sync()
    }

    func sync() {
        guard let view else { return }
        percent = Int((view.scaleFactor * 100).rounded())
        isFitted = view.fitsWidth
    }
}
