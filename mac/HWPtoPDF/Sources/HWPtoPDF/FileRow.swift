import SwiftUI

struct FileRow: View {
    let job: FileJob

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: "doc.text")
                .font(.title2)
                .foregroundStyle(.secondary)
                .frame(width: 28)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 6) {
                HStack(spacing: 8) {
                    Text(job.name).font(.body.weight(.medium)).lineLimit(1).truncationMode(.middle)
                    StatusBadge(state: job.state, saved: job.savedTo != nil)
                }
                detail
            }
            Spacer(minLength: 8)
            RowActions(job: job)
        }
        .padding(.vertical, 6)
        .accessibilityElement(children: .contain)
    }

    @ViewBuilder private var detail: some View {
        switch job.state {
        case .waiting:
            Text("Waiting to start").font(.callout).foregroundStyle(.secondary)
        case let .working(step, of, label):
            // The bar fills half of the current step: each step is a real stage, so it never runs ahead.
            ProgressView(value: Double(step) - 0.5, total: Double(of))
                .accessibilityLabel("Converting \(job.name)")
                .accessibilityValue("Step \(step) of \(of), \(label)")
            Text("Step \(step) of \(of): \(label)").font(.callout).foregroundStyle(.secondary)
        case let .done(pages):
            Text(doneText(pages)).font(.callout).foregroundStyle(.secondary).lineLimit(2)
            ForEach(job.warnings.prefix(3), id: \.self) { warning in
                Label(warning, systemImage: "info.circle").font(.caption).foregroundStyle(.secondary).lineLimit(2)
            }
        case let .failed(reason, problems):
            Text(reason).font(.callout).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true)
            ForEach(problems.prefix(3), id: \.self) { problem in
                Text(problem).font(.caption).foregroundStyle(.secondary).lineLimit(2)
            }
        case .stopped:
            Text("Stopped before it finished").font(.callout).foregroundStyle(.secondary)
        }
        if let saveError = job.saveError {
            Text(saveError).font(.callout).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true)
        }
    }

    private func doneText(_ pages: Int?) -> String {
        let size = pages.map { "\($0) A4 page\($0 == 1 ? "" : "s")" } ?? "A4 Word file"
        let base = "\(size), nothing cropped or missing"
        guard let saved = job.savedTo else { return base }
        return base + " · saved to \(saved.deletingLastPathComponent().lastPathComponent)"
    }
}

/// A hugging rectangle, never a pill.
struct StatusBadge: View {
    let state: JobState
    let saved: Bool

    var body: some View {
        if let (text, color) = style {
            // Primary text on a tint keeps contrast above 4.5:1 in light and dark mode; colour alone carries no meaning.
            Text(text)
                .font(.caption.weight(.semibold))
                .foregroundStyle(.primary)
                .padding(.horizontal, 6)
                .padding(.vertical, 2)
                .background(color.opacity(0.22), in: RoundedRectangle(cornerRadius: 4))
                .overlay(RoundedRectangle(cornerRadius: 4).strokeBorder(color.opacity(0.6)))
        }
    }

    private var style: (String, Color)? {
        switch state {
        case .done: saved ? ("Saved", .green) : ("Ready to save", .blue)
        case .failed: ("Not converted", .red)
        case .stopped: ("Stopped", .secondary)
        case .waiting, .working: nil
        }
    }
}

struct RowActions: View {
    let job: FileJob

    var body: some View {
        HStack(spacing: 8) {
            Button("View") { PreviewWindows.open(job.source, converted: job) }
                .help("Show the document's pages")
            if let saved = job.savedTo {
                Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([saved]) }
            } else if job.isSavable {
                Button(job.isDone ? "Save…" : "Save Anyway…") { SavePanels.saveOne(job) }
            }
        }
        .controlSize(.regular)
    }
}
