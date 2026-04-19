# TODO — Future Features

Tracking planned work beyond the v1 scope. Add items as they come up; move to a `## Done` section (or strike through) when shipped.

## Planned

- [ ] **Pi-hole / external Unbound integration** — ingest query logs from the Raspberry Pi running Pi-hole + Unbound recursive resolver. Should share the same syslog endpoint and DNS parser where possible.
- [ ] **GeoIP + ASN enrichment** — resolve outbound destination IPs to country + ASN (MaxMind GeoLite2 or equivalent). Feeds the "new country/ASN egress" anomaly rule.
- [ ] **TP-Link Omada logs** — ingest syslog from Omada controller covering wireless APs and switches. Useful for client association events, roaming, switch port state, PoE.
- [ ] **Ability to choose app logs to ingest** — UI-driven picker for which applications/hardware sources to accept. Each source plugs in as a parser module so the user (or anyone else) can extend with new integrations over time.

## Ideas / Backlog

<!-- Drop loose ideas here; promote to Planned when scoped. -->
