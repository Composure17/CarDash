// Unofficial integration, modified 2026-12-02. Synthetic vehicle identifiers only.
import XCTest
import Foundation
@testable import TDSCarKitCore

final class FusionVehicleBindingTests: XCTestCase {
    private func vehicle(_ number: Int, name: String) -> NinebotVehicle {
        NinebotVehicle(id: UUID(uuidString: String(format: "00000000-0000-0000-0000-%012d", number))!,
                       name: name, protocolVersion: 2, serialLength: 14)
    }

    func testFirstAuthenticatedVehicleIsImmediatelySharedAndSurvivesReload() throws {
        let paired = vehicle(1, name: "TEST-CAR-A")
        var garage = NinebotVehicleSelection()
        XCTAssertNil(garage.selected)
        garage.bindAuthenticatedVehicleForFusion(paired)
        XCTAssertEqual(garage.selected, paired)
        let restored = try JSONDecoder().decode(NinebotVehicleSelection.self, from: JSONEncoder().encode(garage))
        XCTAssertEqual(restored.selected, paired)
    }

    func testExplicitlyPairingAnotherVehicleSwitchesBothModesWithoutLosingGarage() {
        let first = vehicle(1, name: "TEST-CAR-A")
        let second = vehicle(2, name: "TEST-CAR-B")
        var garage = NinebotVehicleSelection()
        garage.bindAuthenticatedVehicleForFusion(first)
        garage.bindAuthenticatedVehicleForFusion(second)
        XCTAssertEqual(garage.selected, second)
        XCTAssertEqual(garage.vehicles, [first, second])
        garage.select(first.id)
        XCTAssertEqual(garage.selected, first)
    }

    func testRebindingUpdatesExistingVehicleAndForgettingClearsSharedSelection() {
        var garage = NinebotVehicleSelection()
        garage.bindAuthenticatedVehicleForFusion(vehicle(1, name: "OLD-NAME"))
        let refreshed = vehicle(1, name: "NEW-NAME")
        garage.bindAuthenticatedVehicleForFusion(refreshed)
        XCTAssertEqual(garage.vehicles, [refreshed])
        XCTAssertEqual(garage.selected, refreshed)
        garage.remove(refreshed.id)
        XCTAssertNil(garage.selected)
        XCTAssertTrue(garage.vehicles.isEmpty)
    }
}
