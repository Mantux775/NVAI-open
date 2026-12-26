import Foundation

/// Die ersten Sekunden nach dem Start: Der Server hört sofort zu (`/api/version`, `/api/health`), Ablage und unfertige Aufträge
/// kommen kurz danach. Alle übrigen Aufrufe warten bis dahin, statt mit „unbekannt“ oder einer leeren Liste zu antworten.
actor StartGate {
    static let shared = StartGate()
    private var open = false
    private var waiting: [CheckedContinuation<Void, Never>] = []

    func release() {
        open = true
        waiting.forEach { $0.resume() }
        waiting = []
    }

    func pass() async {
        if open { return }
        await withCheckedContinuation { waiting.append($0) }
    }
}
