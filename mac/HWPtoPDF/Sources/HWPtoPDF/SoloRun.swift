import Foundation

/// One file converted outside the queue: a preview's pages, or a Word copy made from a preview.
@MainActor
final class SoloRun {
    let process: ConverterProcess
    /// The run's own folder under the store's temporary folder; it holds the result and the error log.
    let folder: URL
    var ended = false
    /// Its preview closed: nothing waits for the result, so the folder goes as soon as the run ends.
    var discarded = false

    init(process: ConverterProcess, folder: URL) {
        self.process = process
        self.folder = folder
    }
}

/// Filled in once the run has started; its exit handler, made before that, reads it.
@MainActor
private final class RunSlot {
    var run: SoloRun?
}

extension ConverterStore {
    var isRunningAlone: Bool { !soloRuns.isEmpty }

    /// Runs one file outside the queue. `completion` gets the finished job.
    @discardableResult
    func runAlone(_ job: FileJob, then completion: @escaping @MainActor (FileJob) -> Void = { _ in }) -> SoloRun? {
        guard let tool = findTool() else {
            toolMissing = true
            job.state = .failed(reason: "The hwp2pdf converter is not installed", problems: [])
            return nil
        }
        let slot = RunSlot()
        do {
            let started = try launch(tool: tool, files: [job.source], format: job.format, onEvent: { job.apply($0) },
                                     onExit: { [weak self] code, log in
                guard let run = slot.run else { return }
                self?.ended(run, job: job, code: code, log: log, then: completion)
            })
            let run = SoloRun(process: started.process, folder: started.folder)
            slot.run = run
            soloRuns.append(run)
            toolMissing = false
        } catch {
            job.state = .failed(reason: "Could not start the converter: \(error.localizedDescription)", problems: [])
        }
        return slot.run
    }

    /// Its preview closed: stop the run and delete its folder, now or once the run has ended.
    func discard(_ run: SoloRun) {
        run.discarded = true
        soloRuns.removeAll { $0 === run }
        if run.ended {
            TemporaryFolders.remove(run.folder)
        } else {
            run.process.stop()
        }
    }

    /// Quitting: the queue and every preview's run.
    func stopEverything() {
        stop()
        soloRuns.forEach { $0.process.stop() }
    }

    private func ended(_ run: SoloRun, job: FileJob, code: Int32, log: URL,
                       then completion: @escaping @MainActor (FileJob) -> Void) {
        run.ended = true
        soloRuns.removeAll { $0 === run }
        if !job.isFinished {
            job.state = run.process.stopRequested ? .stopped
                : .failed(reason: ConverterProcess.crashReason(code: code, log: log), problems: [])
        }
        if run.discarded {
            TemporaryFolders.remove(run.folder)
            return
        }
        // The completion may open a Save dialog. Run it outside this progress callback (a main-queue block),
        // so other runs' progress keeps arriving while the dialog is open.
        RunLoop.main.perform { MainActor.assumeIsolated { completion(job) } }
    }
}
