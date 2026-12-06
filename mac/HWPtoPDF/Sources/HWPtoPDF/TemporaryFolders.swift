import AppKit

/// Converted files wait in a private temporary folder until saved. Nothing is left behind.
enum TemporaryFolders {
    static let prefix = "hwp2pdf-app-"
    /// Folders older than this belong to an app run that ended without cleaning up (a crash).
    static let staleAfter: TimeInterval = 24 * 60 * 60

    static func makeNew() -> URL {
        sweepStale()
        return FileManager.default.temporaryDirectory
            .appendingPathComponent(prefix + UUID().uuidString, isDirectory: true)
    }

    static func remove(_ folder: URL) {
        do {
            try FileManager.default.removeItem(at: folder)
        } catch CocoaError.fileNoSuchFile {
            return
        } catch {
            NSLog("hwp2pdf: could not remove %@: %@", folder.path, error.localizedDescription)
        }
    }

    static func sweepStale(in parent: URL = FileManager.default.temporaryDirectory, now: Date = Date()) {
        let keys: [URLResourceKey] = [.contentModificationDateKey]
        let items: [URL]
        do {
            items = try FileManager.default.contentsOfDirectory(at: parent, includingPropertiesForKeys: keys)
        } catch {
            NSLog("hwp2pdf: could not list %@: %@", parent.path, error.localizedDescription)
            return
        }
        for item in items where item.lastPathComponent.hasPrefix(prefix) {
            let modified = (try? item.resourceValues(forKeys: Set(keys)).contentModificationDate) ?? now
            if now.timeIntervalSince(modified) > staleAfter { remove(item) }
        }
    }
}

@MainActor
enum Alerts {
    /// A two-button warning; true when the person chose `action`.
    static func confirm(_ message: String, detail: String, action: String) -> Bool {
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = message
        alert.informativeText = detail
        alert.addButton(withTitle: action)
        alert.addButton(withTitle: "Cancel")
        return alert.runModal() == .alertFirstButtonReturn
    }
}
