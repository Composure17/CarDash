import Foundation

var state = FusionWiFiRecovery()
// Being connected again without an observed loss must not undo a manual stop.
state.observePath(available: true)
precondition(!state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
// The phone leaves while backgrounded, then rejoins using the same IP. Keep the
// event even though foreground sampling never saw an absent Wi-Fi address.
state.observePath(available: false)
precondition(!state.consumeIfReady(available: false, foreground: false, autoStartEnabled: true))
state.observePath(available: true)
precondition(!state.consumeIfReady(available: true, foreground: false, autoStartEnabled: true))
precondition(state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
precondition(!state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
// A user stop after recovery stays effective in this same network session.
state.observePath(available: true)
precondition(!state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
// Explicitly disabling auto-start cancels pending recovery.
state.observePath(available: false)
precondition(!state.consumeIfReady(available: true, foreground: true, autoStartEnabled: false))
precondition(!state.consumeIfReady(available: true, foreground: true, autoStartEnabled: true))
print("Wi-Fi recovery: 8 event-sequence checks passed")
