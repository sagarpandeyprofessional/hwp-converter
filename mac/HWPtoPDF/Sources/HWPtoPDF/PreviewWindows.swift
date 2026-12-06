import AppKit
import SwiftUI
import UniformTypeIdentifiers

/// One preview window per document; opening a document that is already shown brings its window forward.
@MainActor
enum PreviewWindows {
    private static var open: [String: PreviewWindowController] = [:]
    /// The app was launched to show documents (a Finder double-click), so the converter window stays hidden.
    static var launchedForDocuments = false
    static var finishedLaunching = false

    static func choose() {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        panel.allowedContentTypes = SavePanels.documentTypes
        panel.message = "Choose .hwp or .hwpx files to view"
        if panel.runModal() == .OK { open(panel.urls) }
    }

    static func open(_ urls: [URL]) {
        let documents = urls.filter { ConverterStore.supported.contains($0.pathExtension.lowercased()) }
        documents.forEach { open($0) }
        // Launched from Finder: show the document, not an empty converter window. The main window may
        // already exist or appear a moment later; ContentView closes itself in the second case.
        if !documents.isEmpty, !finishedLaunching {
            launchedForDocuments = true
            closeConverterWindow()
        }
    }

    /// The converter window is the app's one window that is not a preview (panels and alerts are not windows
    /// that can become main).
    static func closeConverterWindow() {
        let previews = Set(open.values.compactMap { $0.window.map(ObjectIdentifier.init) })
        NSApp.windows
            .filter { $0.canBecomeMain && $0.isVisible && !previews.contains(ObjectIdentifier($0)) }
            .forEach { $0.close() }
    }

    /// Asks macOS to open .hwp and .hwpx with this app when they are double-clicked.
    static func becomeDefaultOpener() {
        let types = ["hwp", "hwpx"].compactMap { UTType(filenameExtension: $0) }
        Task {
            var failures: [String] = []
            for type in types {
                do {
                    try await NSWorkspace.shared.setDefaultApplication(at: Bundle.main.bundleURL, toOpen: type)
                } catch {
                    failures.append("\(type.preferredFilenameExtension ?? type.identifier): \(error.localizedDescription)")
                }
            }
            let alert = NSAlert()
            alert.messageText = failures.isEmpty ? "Double-clicking .hwp and .hwpx files now opens HWP to PDF."
                : "macOS did not change the default app."
            alert.informativeText = failures.joined(separator: "\n")
            // A modal loop inside this task would hold the main actor and every progress update with it.
            RunLoop.main.perform { MainActor.assumeIsolated { _ = alert.runModal() } }
        }
    }

    static func open(_ source: URL, converted: FileJob? = nil) {
        let key = ConverterStore.identity(source)
        if let existing = open[key] {
            existing.showWindow(nil)
            return
        }
        let controller = PreviewWindowController(model: PreviewModel(source: source, converted: converted)) {
            open[key] = nil
        }
        open[key] = controller
        controller.showWindow(nil)
    }
}

final class PreviewWindowController: NSWindowController, NSWindowDelegate {
    private let model: PreviewModel
    private let onClose: () -> Void

    init(model: PreviewModel, onClose: @escaping () -> Void) {
        self.model = model
        self.onClose = onClose
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 760, height: 900),
                              styleMask: [.titled, .closable, .miniaturizable, .resizable],
                              backing: .buffered, defer: false)
        window.title = model.source.lastPathComponent
        window.representedURL = model.source
        window.contentMinSize = Self.minSize
        let content = NSHostingController(rootView: PreviewView(model: model))
        // The window keeps its own size; the page view would otherwise grow it to the whole screen.
        content.sizingOptions = []
        window.contentViewController = content
        window.setContentSize(Self.defaultSize(on: NSScreen.main))
        window.isReleasedWhenClosed = false
        super.init(window: window)
        window.delegate = self
        if !window.setFrameUsingName(Self.frameName) { window.center() }
        window.setFrameAutosaveName(Self.frameName)
    }

    private static let frameName = "PreviewWindowFrame"
    /// The bar's compact row must fit this width (a test measures it).
    static let minSize = NSSize(width: 480, height: 360)

    /// A4-shaped and comfortably inside the screen.
    static func defaultSize(on screen: NSScreen?) -> NSSize {
        let room = screen?.visibleFrame.size ?? NSSize(width: 1440, height: 900)
        let height = min(900, room.height * 0.9)
        return NSSize(width: min(height * 0.82, room.width * 0.9), height: height)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { nil }

    func windowWillClose(_ notification: Notification) {
        model.close()
        onClose()
    }
}
