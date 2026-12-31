# Assumptions and limits
- Loads expire at the end of their day. Real loads wait, which makes matching easier.
- Trucks identical, one load per trip, no weight or truck-type constraints, no driver hours, no return-time windows.
- A stranded truck waits `patience_days` (2), then drives home empty; the distance is counted.
- Pickup distance limited to 250 km. Fuel 0.45 and 0.33 litres per km are placeholders.
- `optimal` maximises loads served first, then minimises empty km. That is a choice: it can show a slightly higher empty-km ratio than nearest_first (seen at backhaul share 1.0) because it serves more loads.
- Town coordinates approximate. Circuity 1.2 assumed.
- Fake-load flags (duplicates, impossible speed) are leads for a human, not proof.
