import SwiftUI

@main
struct HWPtoPDFApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate

    var body: some Scene {
        Window("HWP to PDF", id: "main") {
            ContentView().environment(ConverterStore.shared)
        }
        .defaultSize(width: 600, height: 460)
        .commands {
            CommandGroup(after: .appSettings) {
                Button("Open HWP Files with This App") { PreviewWindows.becomeDefaultOpener() }
            }
            CommandGroup(replacing: .newItem) {
                Button("Convert Files…") { ConverterStore.shared.chooseFiles() }
                    .keyboardShortcut("o")
                Button("View Document…") { PreviewWindows.choose() }
                    .keyboardShortcut("o", modifiers: [.command, .shift])
            }
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        PreviewWindows.finishedLaunching = true
        // The converter window can appear after the documents were opened; a launch from Finder hides it.
        if PreviewWindows.launchedForDocuments, ConverterStore.shared.jobs.isEmpty {
            DispatchQueue.main.async { PreviewWindows.closeConverterWindow() }
        }
    }

    /// Files double-clicked in Finder, opened with "Open With" or dropped on the Dock icon open for viewing.
    func application(_ application: NSApplication, open urls: [URL]) {
        PreviewWindows.open(urls)
    }

    /// Closing the window quits, unless that would throw work away; then the app stays in the Dock.
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        !ConverterStore.shared.hasUnsavedWork
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        let store = ConverterStore.shared
        guard store.hasUnsavedWork else { return .terminateNow }
        return Alerts.confirm("Quit HWP to PDF?", detail: Self.lostWork(store), action: "Quit Anyway")
            ? .terminateNow : .terminateCancel
    }

    @MainActor private static func lostWork(_ store: ConverterStore) -> String {
        if store.isRunning { return "A conversion is still running." }
        if store.isRunningAlone { return "A preview is still making its pages or a Word file." }
        return "Converted files that are not saved are deleted."
    }

    /// AppKit does not close the preview windows on quit, so their runs are stopped here too.
    func applicationWillTerminate(_ notification: Notification) {
        ConverterStore.shared.stopEverything()
        ConverterStore.shared.removeTemporaryFiles()
    }
}
