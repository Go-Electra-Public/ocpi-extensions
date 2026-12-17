# Congestion fee (overstay) — OCPI 2.2.1

**Status:** Draft (v0.2)
**Applies to:** OCPI 2.2.1 (and 2.2) connections
**Roles:** the CPO computes and sends; the eMSP receives, displays and settles
**Other versions:** [OCPI 2.1.1](ocpi-2.1.1.md)

The key words MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are to be interpreted as described in
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

Read [`README.md`](README.md) first for the rationale and the design principles. This document
is the normative wire contract.

---

## 1. Overview

The extension adds, to three standard modules, one tariff dimension, one tariff restriction,
one session status and one CDR attribute:

| Module | Addition | Section |
| --- | --- | --- |
| Tariffs (`GET /ocpi/cpo/2.2.1/tariffs`) | `CONGESTION_TIME` price component, `min_vehicle_soc` restriction | §3 |
| Sessions (`PUT` / `PATCH /ocpi/emsp/2.2.1/sessions`) | `CONGESTED` status, `CONGESTION_TIME` dimension in `charging_periods` | §4 |
| CDRs (`POST /ocpi/emsp/2.2.1/cdrs`) | `CONGESTION_TIME` dimension in `charging_periods`, `total_congestion_time` | §5 |

No module is added and no endpoint is added. Every addition is **optional and additive**: it
appears only on connections where the extension has been agreed, and the standard requirements
of each module still hold (§2).

**The CPO computes the congestion volume; the eMSP bills it as-is.** The CPO decides when a
connector is congested and when the vehicle crossed the SOC threshold. The eMSP MUST NOT
recompute the volume (§6).

Future versions of this extension MAY add optional fields. A receiver MUST ignore fields it
does not know.

### 1.1 Terminology

- **Congestion fee / overstay fee**: a time-based fee charged while a vehicle stays connected
  at a congested site after reaching the SOC threshold.
- **SOC**: vehicle state of charge, in percent.
- **Congestion window**: starts at the first moment the site is congested **and** the vehicle's
  SOC is ≥ the tariff's `min_vehicle_soc`; ends with the session.
- **Grace period**: the first minutes of the congestion window, priced at 0.
- **Cap**: the maximum congestion fee for one session, expressed as the `max_duration` of the
  priced `CONGESTION_TIME` element.

---

## 2. Compatibility with standard OCPI

- The extension MUST NOT be used on a connection where it has not been agreed. Until it is
  enabled, none of the additions below appear in the CPO's messages.
- Every addition is a new optional field or a new enum value. No standard field changes
  meaning. A message that carries no congestion data is a standard message.
- An eMSP that has not enabled the extension is unaffected. An eMSP that has enabled it MUST
  accept the new values: an unknown `TariffDimensionType`, `CdrDimensionType` or `SessionStatus`
  value would otherwise make a strict parser reject the whole object.
- The CDR remains the authoritative billing record, as in standard OCPI.

---

## 3. Tariffs

The CPO advertises the congestion fee as additional tariff elements with the new
`CONGESTION_TIME` dimension. The eMSP pulls tariffs as usual (paginated, `date_from` /
`date_to`) and SHOULD display the congestion tariff to the driver before and during the session.

### 3.1 New `TariffDimensionType`

| Name | Description |
| --- | --- |
| `CONGESTION_TIME` | Time during which the vehicle occupies a connector at a **congested** site **after** its SOC has crossed the `min_vehicle_soc` threshold. Volume is expressed **in hours**; `price` is the amount **per hour**; `step_size` is the billing increment **in seconds** (for example `60`). |

### 3.2 New `TariffRestriction`

| Name | Type | Card. | Description |
| --- | --- | --- | --- |
| `min_vehicle_soc` | `int` | ? | Minimum vehicle SOC, in percent, from which the congestion fee applies. The fee only starts accruing once the vehicle reports an SOC ≥ this value. |

The grace period and the cap use the standard `min_duration` / `max_duration` restrictions.

### 3.3 Requirements

- A tariff MUST carry exactly **one** `min_vehicle_soc` value across its `CONGESTION_TIME`
  elements.
- For `CONGESTION_TIME`, `min_duration` / `max_duration` count **from the start of the
  congestion window**, not from the start of the session.
- A grace period is a `CONGESTION_TIME` element with `price` 0 and `max_duration` equal to the
  grace length. The cap is the `max_duration` of the priced element.
- Prices in examples are illustrative; the authoritative values are those served by the live
  tariffs endpoint.

### 3.4 Example

```json
{
  "country_code": "FR",
  "party_id": "ABC",
  "id": "c588d9e9-c0c5-4894-9a6d-ed61c873e24a",
  "currency": "EUR",
  "tariff_alt_text": [
    {
      "language": "en",
      "text": "A congestion fee applies at busy sites once your vehicle reaches 80%. The first few minutes are free."
    }
  ],
  "elements": [
    {
      "price_components": [{ "type": "CONGESTION_TIME", "price": 0, "vat": 20.0, "step_size": 60 }],
      "restrictions": { "min_duration": 0, "max_duration": 300, "min_vehicle_soc": 80 }
    },
    {
      "price_components": [{ "type": "CONGESTION_TIME", "price": 24, "vat": 20.0, "step_size": 60 }],
      "restrictions": { "min_duration": 300, "max_duration": 7800, "min_vehicle_soc": 80 }
    }
  ],
  "last_updated": "2026-07-21T07:00:00Z"
}
```

The first 300 seconds of the congestion window are free (grace). After that the fee is
24 per hour, capped by `max_duration` 7800: `(24 / 60) × ((7800 − 300) / 60)` = 50.00 excluding
VAT.

---

## 4. Sessions

The CPO pushes sessions as usual (`PUT` to create, `PATCH` to update). Both signals below are
**informational**: the CDR is authoritative (§6).

### 4.1 `CONGESTED` session status

The CPO extends `SessionStatus` with one value:

| Status | Meaning |
| --- | --- |
| `CONGESTED` | The session's congestion window has started: the site is congested and the vehicle's SOC is ≥ the tariff's `min_vehicle_soc`. |

Lifecycle:

- A session starts `ACTIVE`.
- The CPO switches it to `CONGESTED` when the congestion window starts, using the same
  computation as the CDR `CONGESTION_TIME`. This applies to DC connectors only.
- The CPO MUST NOT revert a `CONGESTED` session to `ACTIVE`, even after the site stops being
  congested. The session ends `COMPLETED` or `INVALID` like any other.
- A session whose charge has stopped, with the vehicle still plugged, can switch to
  `CONGESTED` if the site congests.
- A tariff without a `CONGESTION_TIME` element never produces `CONGESTED`.

### 4.2 `CONGESTION_TIME` in `charging_periods`

New `CdrDimensionType`:

| Name | Description |
| --- | --- |
| `CONGESTION_TIME` | Time in this `ChargingPeriod` within the congestion window. Defined in hours. |

The CPO starts a new charging period each time a congestion price component starts or stops
applying. A session carries up to four periods:

1. From plug-in: no `CONGESTION_TIME`.
2. From the start of the congestion window: `CONGESTION_TIME` priced by the grace element.
3. From the end of the grace period: `CONGESTION_TIME` priced by the paid element.
4. From the paid element's `max_duration` (the cap): `CONGESTION_TIME` that no element prices,
   at 0.

A session that unplugs before the cap stops at period 3.

### 4.3 Example

Snapshot at 08:35. The congestion window started at 08:20, the 5-minute grace ended at 08:25,
and the vehicle has spent 10 minutes in the paid phase.

```json
{
  "country_code": "FR",
  "party_id": "ABC",
  "id": "TG322269002705-0-1694389082",
  "start_datetime": "2026-07-21T08:00:00Z",
  "kwh": 30.0,
  "cdr_token": { "uid": "12345678", "type": "RFID", "contract_id": "FR-CMP-C00004QZC" },
  "auth_method": "AUTH_REQUEST",
  "location_id": "LOC001",
  "evse_uid": "3256",
  "connector_id": "1",
  "currency": "EUR",
  "status": "CONGESTED",
  "charging_periods": [
    {
      "start_date_time": "2026-07-21T08:00:00Z",
      "dimensions": [
        { "type": "ENERGY", "volume": 30.0 },
        { "type": "TIME", "volume": 0.3333 }
      ],
      "tariff_id": "c588d9e9-c0c5-4894-9a6d-ed61c873e24a"
    },
    {
      "start_date_time": "2026-07-21T08:20:00Z",
      "dimensions": [
        { "type": "TIME", "volume": 0.0833 },
        { "type": "CONGESTION_TIME", "volume": 0.0833 }
      ],
      "tariff_id": "c588d9e9-c0c5-4894-9a6d-ed61c873e24a"
    },
    {
      "start_date_time": "2026-07-21T08:25:00Z",
      "dimensions": [
        { "type": "TIME", "volume": 0.1667 },
        { "type": "CONGESTION_TIME", "volume": 0.1667 }
      ],
      "tariff_id": "c588d9e9-c0c5-4894-9a6d-ed61c873e24a"
    }
  ],
  "last_updated": "2026-07-21T08:35:00Z"
}
```

### 4.4 Telling the driver which phase they are in

The eMSP can combine the session status with the tariff (§3):

- **Not congested**: status `ACTIVE`. No notification is warranted.
- **Grace period**: status `CONGESTED`, and applying the tariff to the summed
  `CONGESTION_TIME` volume yields **0**. The eMSP MAY notify the driver that the vehicle
  occupies a connector at a congested site and that a fee is imminent.
- **Billing period**: status `CONGESTED`, and applying the tariff to the summed
  `CONGESTION_TIME` volume yields **more than 0**. The eMSP MAY notify the driver that a
  congestion fee is accruing.

---

## 5. CDRs

The CDR is the **authoritative** record for billing.

### 5.1 `CONGESTION_TIME` in `charging_periods`

The CDR follows the same period split as the session (§4.2), with the same dimension.
`CONGESTION_TIME` appears in up to three periods: grace, paid, and past the cap. The CPO
assigns rounding leftovers to the last congestion period, so the period volumes add up to
`total_congestion_time`. `ENERGY` stays in the first charging period.

### 5.2 New CDR attribute

| Name | Type | Card. | Description |
| --- | --- | --- | --- |
| `total_congestion_time` | `number` | ? | Total congestion time for the session, in hours. Equals the sum of `CONGESTION_TIME` volumes across all charging periods. |

### 5.3 Example

Same session as §4.3. The charge stops at 08:40 and the vehicle unplugs at 08:50: 30 minutes
of congestion, of which 5 minutes of grace and 25 minutes paid (10.00 at 24 per hour, excluding
VAT). Other amounts are illustrative.

```json
{
  "id": "TG322269002705-0-1694389082",
  "start_date_time": "2026-07-21T08:00:00Z",
  "currency": "EUR",
  "charging_periods": [
    {
      "start_date_time": "2026-07-21T08:00:00Z",
      "dimensions": [
        { "type": "ENERGY", "volume": 45.0 },
        { "type": "TIME", "volume": 0.3333 }
      ],
      "tariff_id": "c588d9e9-c0c5-4894-9a6d-ed61c873e24a"
    },
    {
      "start_date_time": "2026-07-21T08:20:00Z",
      "dimensions": [
        { "type": "TIME", "volume": 0.0833 },
        { "type": "CONGESTION_TIME", "volume": 0.0833 }
      ],
      "tariff_id": "c588d9e9-c0c5-4894-9a6d-ed61c873e24a"
    },
    {
      "start_date_time": "2026-07-21T08:25:00Z",
      "dimensions": [
        { "type": "TIME", "volume": 0.25 },
        { "type": "CONGESTION_TIME", "volume": 0.4167 },
        { "type": "PARKING_TIME", "volume": 0.1667 }
      ],
      "tariff_id": "c588d9e9-c0c5-4894-9a6d-ed61c873e24a"
    }
  ],
  "total_congestion_time": 0.5,
  "total_energy": 45.0,
  "total_time": 0.8333,
  "total_parking_time": 0.1667,
  "total_cost": { "excl_vat": 23.15, "incl_vat": 27.78 },
  "last_updated": "2026-07-21T08:50:00Z"
}
```

---

## 6. Settlement rule

**The CDR is authoritative.** The eMSP MUST bill the congestion fee from the
`total_congestion_time` delivered in the CDR, not from `CONGESTION_TIME` dimension volumes. The
eMSP MUST NOT recompute the volume from session statuses, SOC readings or its own timers.

---

## 7. Naming

The enum values `CONGESTION_TIME` and `CONGESTED`, the restriction `min_vehicle_soc` and the
CDR field `total_congestion_time` are plain names with no vendor prefix. OCPI 2.3.0 advises
against prefixing extension fields, so these names remain valid if a connection later moves to
2.3.0.

---

## 8. Implementation checklist (eMSP)

- [ ] Agree with the CPO that the extension is enabled for the connection.
- [ ] Tariffs: accept the `CONGESTION_TIME` dimension and the `min_vehicle_soc` restriction;
      display price, grace period, cap and SOC threshold to the driver.
- [ ] Sessions: accept the `CONGESTED` status (it never reverts to `ACTIVE`) and the
      `CONGESTION_TIME` dimension in any `charging_periods` entry. Treat both as informational.
- [ ] CDRs: accept the `CONGESTION_TIME` dimension in any `charging_periods` entry and the
      `total_congestion_time` field.
- [ ] Settle the congestion fee from `total_congestion_time` at the end of the charge.
