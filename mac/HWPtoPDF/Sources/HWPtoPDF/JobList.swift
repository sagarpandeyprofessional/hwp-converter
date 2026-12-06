import SwiftUI

struct JobList: View {
    @Environment(ConverterStore.self) private var store

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text(summary).font(.headline)
                Spacer()
                if store.isRunning {
                    Button("Stop") { store.stop() }
                        .keyboardShortcut(.cancelAction)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            Divider()
            List(store.jobs) { job in
                FileRow(job: job)
            }
            .listStyle(.inset)
            Divider()
            footer
        }
    }

    private var footer: some View {
        HStack(spacing: 10) {
            Button("Add Files…") { store.chooseFiles() }
            Button("Clear Finished") { store.clearFinished() }
                .disabled(store.finishedCount == 0)
            if let notice = store.notice {
                Text(notice).font(.callout).foregroundStyle(.secondary).lineLimit(1)
            }
            Spacer()
            if store.unsaved.count > 1 {
                Button("Save All \(store.unsaved.count)…") { SavePanels.saveMany(store.unsaved) }
                    .buttonStyle(.borderedProminent)
                    .keyboardShortcut(.defaultAction)
            }
        }
        .padding(12)
    }

    private var summary: String {
        let total = store.jobs.count
        if store.isRunning {
            return "Converting \(min(store.finishedCount + 1, total)) of \(total)"
        }
        let done = store.jobs.filter(\.isDone).count
        let failed = store.finishedCount - done
        return failed == 0 ? "\(done) of \(total) converted" : "\(done) converted, \(failed) not converted"
    }
}
