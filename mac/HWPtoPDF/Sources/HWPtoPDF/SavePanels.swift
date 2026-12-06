import AppKit
import UniformTypeIdentifiers

/// Asking where converted files go, and copying them there without overwriting anything silently.
@MainActor
enum SavePanels {
    static let documentTypes: [UTType] = ["hwp", "hwpx"].compactMap { UTType(filenameExtension: $0) }

    static func contentType(_ format: OutputFormat) -> UTType {
        format == .pdf ? .pdf : UTType(filenameExtension: "docx") ?? .data
    }

    /// One file gets a Save dialog; several get a folder picker.
    static func askWhereToSave(_ jobs: [FileJob]) {
        let ready = jobs.filter(\.isSavable)
        if ready.count == 1, let job = ready.first {
            saveOne(job)
        } else if ready.count > 1 {
            saveMany(ready)
        }
    }

    static func saveOne(_ job: FileJob) {
        guard let output = job.output else { return }
        let panel = NSSavePanel()
        panel.allowedContentTypes = [contentType(job.format)]
        panel.nameFieldStringValue = job.outputName
        panel.directoryURL = job.source.deletingLastPathComponent()
        let text = panelText(for: job)
        panel.message = text.message
        panel.prompt = text.prompt
        // NSSavePanel already asks before replacing an existing file.
        guard panel.runModal() == .OK, let target = panel.url else { return }
        copy(output, to: target, replacing: true, for: job)
    }

    /// A file that failed its checks says why in the dialog itself and is saved with "Save Anyway".
    static func panelText(for job: FileJob) -> (message: String, prompt: String) {
        guard job.failedChecks, case let .failed(reason, problems) = job.state else {
            return ("Save the \(job.format.noun) of \(job.name)", "Save")
        }
        let why = problems.first.map { "\(reason): \($0)" } ?? reason
        return ("\(why). Save the \(job.format.noun) of \(job.name) anyway?", "Save Anyway")
    }

    static func saveMany(_ jobs: [FileJob]) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        panel.prompt = "Save Here"
        panel.message = "Choose a folder for \(jobs.count) converted files"
        panel.directoryURL = jobs.first?.source.deletingLastPathComponent()
        guard panel.runModal() == .OK, let folder = panel.url else { return }
        for job in jobs {
            guard let output = job.output else { continue }
            copy(output, to: uniqueURL(in: folder, name: job.outputName), replacing: false, for: job)
        }
    }

    /// name.pdf, or name (2).pdf and so on when that name is taken (same for .docx).
    static func uniqueURL(in folder: URL, name: String) -> URL {
        let base = (name as NSString).deletingPathExtension
        let ext = (name as NSString).pathExtension
        var candidate = folder.appendingPathComponent(name)
        var number = 2
        while FileManager.default.fileExists(atPath: candidate.path) {
            candidate = folder.appendingPathComponent("\(base) (\(number)).\(ext)")
            number += 1
        }
        return candidate
    }

    private static func copy(_ file: URL, to target: URL, replacing: Bool, for job: FileJob) {
        do {
            if replacing, FileManager.default.fileExists(atPath: target.path) {
                try replace(target, with: file)
            } else {
                try FileManager.default.copyItem(at: file, to: target)
            }
            job.savedTo = target
            job.saveError = nil
        } catch {
            job.saveError = "Could not save: \(error.localizedDescription)"
        }
    }

    /// replaceItemAt moves its source and cannot cross disks, so stage a copy on the target's own disk.
    private static func replace(_ target: URL, with file: URL) throws {
        let staging = try FileManager.default.url(for: .itemReplacementDirectory, in: .userDomainMask,
                                                  appropriateFor: target, create: true)
        defer { TemporaryFolders.remove(staging) }
        let copy = staging.appendingPathComponent(target.lastPathComponent)
        try FileManager.default.copyItem(at: file, to: copy)
        _ = try FileManager.default.replaceItemAt(target, withItemAt: copy)
    }
}
