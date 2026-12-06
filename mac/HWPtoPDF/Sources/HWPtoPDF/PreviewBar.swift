import SwiftUI

/// Zoom, print and save. A narrow window gets the compact row; the Word file's progress or problem sits on
/// its own line underneath, so it never squeezes the buttons.
struct PreviewBar: View {
    let model: PreviewModel

    /// The narrowest form the bar takes; the window's minimum width must fit it.
    static func narrowest(_ model: PreviewModel) -> some View { BarRow(model: model, compact: true).padded() }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ViewThatFits(in: .horizontal) {
                BarRow(model: model, compact: false).padded()
                BarRow(model: model, compact: true).padded()
            }
            WordStatus(model: model)
        }
    }
}

private extension View {
    func padded() -> some View { padding(.horizontal, 14).padding(.vertical, 10) }

    /// The default button, or a plain one when saving this file is a deliberate choice.
    @ViewBuilder func prominent(_ isDefault: Bool) -> some View {
        if isDefault { buttonStyle(.borderedProminent) } else { self }
    }
}

struct BarRow: View {
    let model: PreviewModel
    let compact: Bool

    var body: some View {
        let wordTitle = PreviewModel.saveTitle(.docx, for: model.word)
        let pdfTitle = PreviewModel.saveTitle(.pdf, for: model.pages)
        HStack(spacing: compact ? 6 : 10) {
            ZoomControls(zoom: model.zoom, compact: compact).disabled(model.pages.output == nil)
            Spacer(minLength: 8)
            Button { model.printPages() } label: {
                if compact { Image(systemName: "printer") } else { Label("Print…", systemImage: "printer") }
            }
            .keyboardShortcut("p")
            .disabled(model.pages.output == nil)
            .help("Print (Command P)")
            .accessibilityLabel("Print")
            Button(compact ? short(wordTitle) : wordTitle) { model.saveAsWord() }
                .disabled(model.isMakingWord || model.pages.output == nil)
                .help(wordTitle)
                .accessibilityLabel(wordTitle)
            Button(compact ? short(pdfTitle) : pdfTitle) { model.savePDF() }
                .prominent(model.pdfIsTheDefault)
                .disabled(model.pages.output == nil)
                .help(pdfTitle)
                .accessibilityLabel(pdfTitle)
        }
    }

    /// "Save as Word…" becomes "Word…", "Save PDF Anyway…" becomes "PDF Anyway…".
    private func short(_ title: String) -> String {
        title.replacingOccurrences(of: "Save as ", with: "").replacingOccurrences(of: "Save ", with: "")
    }
}

/// The Word file's progress, its failed checks, or why saving it failed; nothing when there is nothing to say.
struct WordStatus: View {
    let model: PreviewModel

    var body: some View {
        if let (text, color) = line {
            HStack(spacing: 6) {
                if model.isMakingWord { ProgressView().controlSize(.small) }
                Text(text).font(.callout).foregroundStyle(color).lineLimit(2).help(text)
            }
            .padding(.horizontal, 14)
            .padding(.bottom, 8)
        }
    }

    private var line: (String, Color)? {
        guard let word = model.word else { return nil }
        if let error = word.saveError { return (error, .red) }
        switch word.state {
        case .waiting: return ("Making Word file", .secondary)
        case let .working(step, of, _): return ("Making Word file, step \(step) of \(of)", .secondary)
        case let .failed(reason, problems):
            let detail = problems.first.map { "\(reason): \($0)" } ?? reason
            return word.output == nil ? (detail, .red) : (detail, .orange)
        case .done, .stopped: return nil
        }
    }
}

/// Zoom out, the current size, zoom in, and fit to the window; the shortcuts match Preview.
struct ZoomControls: View {
    let zoom: PageZoom
    var compact = false

    var body: some View {
        HStack(spacing: compact ? 4 : 6) {
            Button { zoom.zoomOut() } label: { Image(systemName: "minus.magnifyingglass") }
                .keyboardShortcut("-")
                .disabled(!zoom.canZoomOut)
                .help("Zoom Out (Command Minus)")
                .accessibilityLabel("Zoom out")
            Text("\(zoom.percent)%")
                .monospacedDigit()
                .frame(minWidth: compact ? 40 : 48)
                .accessibilityLabel("Zoom \(zoom.percent) percent")
            Button { zoom.zoomIn() } label: { Image(systemName: "plus.magnifyingglass") }
                .keyboardShortcut("=")
                .disabled(!zoom.canZoomIn)
                .help("Zoom In (Command Plus)")
                .accessibilityLabel("Zoom in")
            Button { zoom.fit() } label: {
                if compact { Image(systemName: "arrow.left.and.right.square") } else { Text("Fit") }
            }
            .keyboardShortcut("0")
            .disabled(zoom.isFitted)
            .help("Fit the page width to the window (Command 0)")
            .accessibilityLabel("Fit")
        }
        .controlSize(compact ? .regular : .large)
    }
}
