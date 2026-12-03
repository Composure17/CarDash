// Unofficial integration, modified 2026-12-02. Combined work: AGPL-3.0-only.
import Foundation

extension NinebotVehicleSelection {
    /// Called only after the vehicle accepts 0x5D and its key has been confirmed.
    /// Both projection modes then resolve this same selected vehicle record.
    mutating func bindAuthenticatedVehicleForFusion(_ vehicle: NinebotVehicle) {
        save(vehicle)
        select(vehicle.id)
    }
}
