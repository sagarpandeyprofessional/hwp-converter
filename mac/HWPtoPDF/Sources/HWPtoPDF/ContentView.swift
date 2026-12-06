import SwiftUI

struct ContentView: View {
    @Environment(ConverterStore.self) private var store
    @State private var isTargeted = false
    @Environment(\.dismissWindow) private var dismissWindow

    var body: some View {
        VStack(spacing: 0) {
            if store.toolMissing { MissingToolBanner() }
            FormatBar()
            if store.jobs.isEmpty {
                DropPrompt(isTargeted: isTargeted)
            } else {
                JobList()
            }
        }
        .frame(minWidth: 480, minHeight: 360)
        .onAppear {
            // Launched by double-clicking a document: its preview is the window to show.
            if PreviewWindows.launchedForDocuments && store.jobs.isEmpty {
                PreviewWindows.launchedForDocuments = false
                dismissWindow(id: "main")
            }
        }
        .dropDestination(for: URL.self) { urls, _ in
            store.add(urls)
            return true
        } isTargeted: { isTargeted = $0 }
        .overlay {
            if isTargeted && !store.jobs.isEmpty {
                RoundedRectangle(cornerRadius: 10)
                    .strokeBorder(Color.accentColor, lineWidth: 3)
                    .padding(6)
                    .allowsHitTesting(false)
            }
        }
    }
}

/// The empty state: the first thing people see, so it says exactly what to do.
struct DropPrompt: View {
    @Environment(ConverterStore.self) private var store
    let isTargeted: Bool

    var body: some View {
        VStack(spacing: 14) {
            Image(systemName: "doc.badge.arrow.up")
                .font(.system(size: 52, weight: .light))
                .foregroundStyle(isTargeted ? Color.accentColor : Color.secondary)
                .accessibilityHidden(true)
            Text(isTargeted ? "Release to convert" : "Drop .hwp or .hwpx files here")
                .font(.title2.weight(.semibold))
            Text("Each file becomes an A4 \(store.format.noun) that is checked for cropped or missing text. You choose where to save it.")
                .multilineTextAlignment(.center)
                .foregroundStyle(.secondary)
                .frame(maxWidth: 360)
            HStack(spacing: 12) {
                Button("Choose Files…") { store.chooseFiles() }
                    .buttonStyle(.borderedProminent)
                    .keyboardShortcut("o")
                Button("View a Document…") { PreviewWindows.choose() }
            }
            .controlSize(.large)
        }
        .padding(32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background {
            RoundedRectangle(cornerRadius: 14)
                .strokeBorder(isTargeted ? Color.accentColor : Color.secondary.opacity(0.4),
                              style: StrokeStyle(lineWidth: 2, dash: isTargeted ? [] : [8, 6]))
                .background(isTargeted ? Color.accentColor.opacity(0.08) : .clear,
                            in: RoundedRectangle(cornerRadius: 14))
                .padding(16)
        }
    }
}

/// PDF or Word: always visible, applies to the next files dropped.
struct FormatBar: View {
    @Environment(ConverterStore.self) private var store

    var body: some View {
        @Bindable var store = store
        HStack {
            Picker("Convert to", selection: $store.format) {
                ForEach(OutputFormat.allCases) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented)
            .fixedSize()
            Spacer()
        }
        .padding(.horizontal, 16)
        .padding(.top, 12)
    }
}

struct MissingToolBanner: View {
    static let install = "uv tool install git+https://github.com/sagarpandeyprofessional/hwp-converter"

    static func copyCommand() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(install, forType: .string)
    }

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
            Text("The hwp2pdf converter is not installed. Run the install command in Terminal, then drop the files again.")
                .fixedSize(horizontal: false, vertical: true)
            Spacer()
            Button("Copy Command") { Self.copyCommand() }
        }
        .padding(12)
        .background(.orange.opacity(0.12))
    }
}
