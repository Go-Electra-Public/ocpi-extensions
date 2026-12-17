# Congestion fee (overstay)

Extension Number: EVRF-TBD (assigned by the EV Roaming Foundation on submission)

> **In one sentence:** the CPO prices the time a vehicle keeps occupying a connector at a busy
> site after it is sufficiently charged, and tells the eMSP through new tariff, session and CDR
> values; the eMSP shows the fee to the driver and bills the volume the CPO computed, as-is.

| | |
| --- | --- |
| Status | Draft (v0.2) |
| OCPI versions | [2.1.1](ocpi-2.1.1.md) · [2.2.1](ocpi-2.2.1.md) |
| Direction | CPO → eMSP (the CPO is the sender of all the data) |
| New module | none |
| Modified messages | `Tariffs`, `Sessions`, `CDRs`: one new dimension, one new restriction, one new status, one new CDR attribute. All optional and additive |

## Requirement terminology

The key words "MUST", "MUST NOT", "SHOULD", "SHOULD NOT" and "MAY" in the normative documents
linked below are to be interpreted as described in
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

## Motivation

At busy sites, a driver whose vehicle is nearly full can keep a connector occupied while others
queue. A CPO can encourage them to free it with a **congestion fee** (also called *overstay*
fee). The fee accrues only when two conditions hold at the same time: the **site is congested**
and the vehicle's **state of charge (SOC) has crossed a threshold**.

Standard OCPI cannot carry this fee to a roaming partner:

- No tariff restriction expresses a vehicle SOC, so the eMSP cannot show the condition.
- `PARKING_TIME` and `TIME` are tied to the session or to the end of charge, not to a window
  that opens when a site becomes congested.
- A session has no state that tells the eMSP the driver is now in the fee window.
- The CDR has no volume the eMSP can bill for it.

Without this, either the CPO does not charge roaming drivers the fee, or each partner gets a
private, undocumented variant. This extension specifies one shape for any CPO and eMSP.

## Domain

### Use cases

1. **UC1.** As a CPO, I want to set a congestion fee, to manage congestion on my stations.
2. **UC2.** As a roaming driver, I want to see the congestion fee, its grace period and its SOC threshold before and during the session, to decide when to unplug.
3. **UC3.** As an eMSP, I want to know when a session enters the congestion window, to warn the driver that a fee is imminent or accruing.
4. **UC4.** As an eMSP, I want the CPO's computed congestion volume in the CDR, to bill the fee without measuring congestion or SOC myself.
5. **UC5.** As a CPO, I want partners that did not enable the fee to be unaffected, to keep existing connections unchanged.

### Design principles

**The CPO computes the volume; the eMSP bills it as-is.**
Only the CPO knows whether a site is congested and what the vehicle's SOC is. The eMSP MUST NOT
recompute the congestion volume from statuses, SOC readings or its own timers.

**The CDR is authoritative.**
The session status and the session `CONGESTION_TIME` periods are informational, for the
driver's display. Settlement comes from `total_congestion_time` in the CDR.

**Reuse OCPI shapes.**
The fee is a standard price component, grace and cap are standard `min_duration` /
`max_duration` restrictions, and the volume is a standard charging-period dimension. The only
new tariff restriction is `min_vehicle_soc`.

**Additive, per-connection opt-in.**
Every addition is an optional field or a new enum value. They appear only on connections where
the extension has been agreed, so a partner that has not enabled it is unaffected, and no
standard requirement is relaxed.

**Informational monotonic status.**
`CONGESTED` never reverts to `ACTIVE`: once the window has started, the session stays
`CONGESTED` until it ends.

### Cost semantics

The congestion fee is part of the CPO ↔ eMSP amounts (`Session.total_cost`, CDR `total_cost`),
priced from the CPO's tariff. What the eMSP bills its driver on top of it is the eMSP's own
business.

| Quantity | Where | Authoritative? |
| --- | --- | --- |
| `CONGESTION_TIME` in session `charging_periods` | Sessions | No, informational |
| `CONGESTION_TIME` in CDR `charging_periods` | CDRs | Detail only |
| `total_congestion_time` | CDRs | **Yes**, the volume the eMSP settles |

### Differences from Tesla's OCPI 2.1.1 guide

Tesla publishes a similar congestion fee in its MSP onboarding guide (V2.1, May 2025). The two
agree on the `CONGESTION_TIME` dimension (hours, `step_size` in seconds), the `min_vehicle_soc`
restriction, a free grace element and a `CONGESTED` session status. They differ on the points
below. An eMSP that implements both MUST NOT assume the same behaviour.

| Topic | Tesla | This extension |
| --- | --- | --- |
| `CONGESTED` | The site is congested and the vehicle *may start* accruing | The congestion window has started: site congested **and** SOC ≥ `min_vehicle_soc`. Never reverts |
| `IDLING` status | Defined | Not defined |
| `min_congestion_threshold` restriction | Site congestion % above which the fee applies | Not defined. The CPO computes congestion and exposes it as a binary |
| `CONGESTION_TIME` in session and CDR `charging_periods` | Not described | Dedicated periods (grace, paid, past cap) |
| `total_congestion_time` | Not defined | Defined; the eMSP settles from it |
| VAT-inclusive CDR total | `total_cost_incl_vat` | Not defined; 2.1.1 amounts keep their standard meaning |
| Cap | None in the example | `max_duration` of the paid element |

### Security and privacy concerns

The extension adds no authentication mechanism and no new endpoint: it uses the existing OCPI
credentials of the connection. It exposes no personal data beyond what Sessions and CDRs
already carry. The SOC threshold is a tariff value; the vehicle's measured SOC is **not**
transmitted to the eMSP, only the resulting volume and status.

## Use of the extension

### What it adds

| Module | Addition |
| --- | --- |
| Tariffs | `CONGESTION_TIME` price component (per hour), `min_vehicle_soc` restriction |
| Sessions | `CONGESTED` status, `CONGESTION_TIME` dimension in `charging_periods` |
| CDRs | `CONGESTION_TIME` dimension in `charging_periods`, `total_congestion_time` |

### Normative documents

- OCPI 2.2.1 → [`ocpi-2.2.1.md`](ocpi-2.2.1.md)
- OCPI 2.1.1 → [`ocpi-2.1.1.md`](ocpi-2.1.1.md)
- Machine-readable definitions → [`schemas/`](schemas)
- Copy-pasteable payloads → [`examples/`](examples)

### Scope

**In scope:** direct OCPI 2.1.1 and 2.2.1 connections between a CPO and an eMSP. DC connectors
only for the `CONGESTED` status.

**Out of scope:**

- **Hubs.** Direct connections only.
- **OICP / Hubject.** Different protocol, not covered.
- **OCPI 2.3.0 and 3.0.** Not covered yet.
- **How the CPO detects congestion.** Site congestion and SOC acquisition are the CPO's
  business; the extension specifies only what is exchanged.
- **Driver-facing rendering.** How the eMSP displays or notifies is at its discretion.

## References

| Abbreviation | Title | URL |
| --- | --- | --- |
| RFC 2119 | Key words for use in RFCs to Indicate Requirement Levels | https://www.rfc-editor.org/rfc/rfc2119 |
| Extending OCPI | EV Roaming Foundation guidance on extensions | https://evroaming.org/extending-ocpi/ |

## Changelog

| Version | Date | Notes |
| --- | --- | --- |
| v0.1 | 2026-07-21 | Initial draft: congestion fee for roaming partners |
| v0.2 | 2026-10-14 | `CONGESTION_TIME` gets its own charging periods; new `CONGESTED` session status |
