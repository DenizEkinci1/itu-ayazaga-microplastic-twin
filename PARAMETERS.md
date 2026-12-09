# PARAMETERS — field model of the scenario interface

This document lists, for every slider in the `uv run python -m twin.app` interface and for the field model (`twin/field.py`), the equation, source, range, default, uncertainty and **how it will be validated with the instrument**. The single source of numerical values is the `field:` section of `params.yaml`. Every value there either has a source or carries `assumption: true` plus a justification.

> **Model estimate — testable hypothesis, not a measurement.** Each equation produces a prediction that can be falsified in the field with the validation design below.

## 1. Model structure

The airborne-microplastic concentration (≥10–20 µm, MP/m³) is computed on a 25 m grid as the sum:

```
C_true(r)     = C_bg · f_PM10                  (calibrated mode)
              | C_bg / (1 + Λ·L/U)             (literature mode)
              + [Σ_source (K_wind,stability ⊛ Q_source)](r) · S_shelter(r) · (1 − f_leaf(r))
C_measured(r) = C_true(r) + P_pollen · r_fp
```

- **Sources (Q, MP/s/cell):**
  - Main-road tyre wear.
  - Stop-and-go zones.
  - Road-dust resuspension.
  - Campus vehicles.
  - Human activity.
  - Pond water→air flux.
- **Calibrated mode (default; `MODEL_CARD.md` §7):**
  - `f_PM10 = (PM10 / PM10_ref)^γ`, PM10 from the measured İBB Maslak value of the loaded 2025 block (the change of a smooth scenario model is added when sliders move; a model estimate in a manual scenario), PM10_ref = 29.5 µg/m³ (`field.calibration.background_pm10_ref_ug_m3`), γ = 1 (`microplastics.background_pm10_exponent`, ASSUMPTION).
  - The stability index entering the kernel is `D + s·(index − D)` with s = 0.37 (`field.calibration.stability_sensitivity`, fitted to the Maslak NO2 response).
  - The measured PM10 already contains rain scavenging, and the scenario model responds to the rain slider, so the background has no separate washout term in calibrated mode.
  - In literature mode f_PM10 = 1, s = 1 and the background is washed out by C_bg/(1 + Λ·L/U).
- **Kernel K:** Gaussian dispersion for a ground-level source (Briggs urban σ, full reflection):

  `K(x, y) = 1/(π σy σz U) · exp(−y²/2σy²) · F_dry(x) · F_wet(x)`, x > 0 (downwind)

  where σ² = σ(x)² + σ0². The source cell is averaged by sub-cell sampling. The sum is computed by FFT convolution (one evaluation ≤ 0.3 s).
- **Assumptions and limits:**
  - The wind has a single direction at campus scale.
  - The terrain is treated as flat in the kernel. Elevation enters only through local wind speed-up.
  - The receptor is at ground level.
  - These are deliberate simplifications and are tested by the measurements in §4.
- **Source contribution panel:** the convolution of each source group is kept separately. "Source contributions" in the interface are the campus means of these separate fields.

## 2. Well-established parameters

### 2.1 Wind speed and direction

| | |
|---|---|
| **Equation** | In the kernel U = max(U10, U_min); the downwind axis is the direction the wind comes from + 180°. |
| **Source** | Open-Meteo/ERA5 2025 hourly (`data/raw/openmeteo_2025.json`). U_min = 1 m/s (ISC3 calm-wind convention, ASSUMPTION). |
| **Range / default** | 0–10 m/s; 0–360°. Default: block 2025-05-14 08:00. |
| **Uncertainty** | ERA5 ≈30 km resolution; it does not resolve valley-channelled flow. The kernel assumes one direction across the campus. |
| **Behaviour with wind (checked)** | The local source contribution decreases ≈1/U through Gaussian dilution; because the atmosphere approaches neutral as the wind increases, the decrease is slower than 1/U. In the default block the 9-point mean goes from 10.3 to 3.8 MP/m³ between 0.5 and 10 m/s; the largest increase per 0.1 m/s step is ≤ 0.5% (`test_wind_increase_never_jumps_up`). Below 1 m/s the value is constant: the Gaussian model is not valid in calm wind and is computed at the 1 m/s floor. **Not in the model:** the wind itself lifting particles from the surface. A U-shaped relation, with concentrations rising again at high wind, has been reported for coarse particles; the model does not contain this branch, so values at high wind should be read as lower bounds. |
| **Validation** | Place a sonic or cup anemometer at 2 m next to the instrument. Compare block means with ERA5 (target r > 0.6). In MP measurements grouped by wind direction, a downwind/upwind ratio > 1 is expected (Arı Gate higher when Büyükdere Avenue is upwind). |

### 2.2 Temperature and relative humidity

| | |
|---|---|
| **Equation** | Tyre and dust emission × exp(β_T(T − 15 °C)); resuspension and the human source × exp(−β_RH(RH − 70 %)). |
| **Source** | Coefficients of the existing point model (`microplastics.temp_coef`, `rh_coef`). Direction: Wu et al. 2025 (R = 0.91 with T; R = −0.84 with RH). Magnitudes are ASSUMPTION. |
| **Validation** | Take block means with a temperature/humidity logger at the same point. In blocks with fixed dry and wind class, compare the slope of the regression log(MP) ~ T and RH with β (sign test). |

### 2.3 Precipitation (below-cloud scavenging) and leaf capture

| | |
|---|---|
| **Equation** | Λ = a·R^b (1/h). In the kernel F_wet(x) = exp(−Λ·x/U). For the background, a replenishment–scavenging balance: C_bg/(1 + Λ·L/U), L = model domain diagonal (≈2.7 km). Leaves: f_leaf = capture × canopy × leaf_index. |
| **Source** | b = 0.61 (Jung et al. 2023, GEOS-Chem). a and capture (0.25) are ASSUMPTION. Canopy from the green share of the OSM tiles. Leaf index from the phenology calendar. |
| **Validation** | Take consecutive 4-hour samples before, during and after rain; compare the expected drop with Λ. At the same wind, compare the canopy-point/open-point ratio with leaves (May) and without leaves (December). |

### 2.4 Main-road traffic and speed (tyre wear)

| | |
|---|---|
| **Equation** | q = Q_road/3600 · EF_TSP,fleet · (1 − f_PM10) / m_p · S_T(V) · f_T (MP/m/s). Fleet EF = (1 − h)·EF_PC + h·(N_axle/2)·(1.41 + 1.38·LF)·EF_PC. |
| **Source** | EF_PC = 0.0107 g/km (EMEP/EEA 2023 Table 3-4). PM10 share 0.6 (Table 3-5). Heavy-duty equations 3–4. m_p = π/6·d³·ρ (d = 50 µm, ρ = 1.2 g/cm³; ASSUMPTION, shared with the point model). Road class shares are ASSUMPTION. |
| **Range / default** | 0–8000 veh/h. 2025 İBB-derived flow (block total/4) and speed. |
| **Uncertainty** | EMEP EF range 0.0067–0.0162 g/km (±50%). The conversion to ≥10 µm counts uses a single diameter (the largest uncertainty). |
| **Validation** | Sample simultaneously with three samplers at 5, 15 and 40 m from the roadside at Arı Gate. The model predicts the decay curve with distance (σ_z growth + dry depletion). Measure and compare the ratios C5/C15 and C15/C40. Count the share of black, elastic (tyre) particles separately with FTIR/pyrolysis-GC-MS. |

### 2.5 Campus population (human source)

| | |
|---|---|
| **Equation** | Q_people = N · f_outdoor · e_p · A(r). A is normalised from campus building density × (1 + Σ coef_people · exp(−d²/2R²)). |
| **Source** | N: 2025 cohort simulation. f_outdoor = 0.1, e_p = 30 MP/s/person, R = 80 m are ASSUMPTION (scaled to the same order as the point model). |
| **Validation** | Compare blocks in front of the library during class breaks (many pedestrians) and at night in exam week (few). Test the linear relation between turnstile counts and MP and the sign of its slope. Fibre/fragment morphology ratio: the fibre share should increase in blocks dominated by people. |

### 2.6 Campus vehicles

| | |
|---|---|
| **Equation** | Uniform line source on campus roads: q = N_veh/3600 · L_trip · EF_fleet · (1 − f_PM10)/m_p · S_T(20 km/h) / L_campus_roads. |
| **Source** | EMEP (above). L_trip = 1 km and 20 km/h are ASSUMPTION. Vehicle count: 2025 gate count simulation. |
| **Validation** | Place a sampler at a car-park entrance. The weekday/weekend difference should scale with the vehicle count. |

## 3. Six under-studied parameters (new)

Topics that are rare in the airborne-MP literature in `GAP_ANALYSIS.md` were selected. Each was connected to an established physics/engineering formula. Coefficients without a source are ASSUMPTION and can be adjusted openly with a slider.

### 3.1 Vehicle speed and stop-and-go

| | |
|---|---|
| **Equation** | S_T(V): V < 40 → 1.39; 40 ≤ V ≤ 90 → −0.00974·V + 1.78; V > 90 → 0.902. In stop-and-go zones (within 50 m of traffic lights, stop and give-way signs, bus stops, speed bumps) emission × M_sg. |
| **Source** | S_T: EMEP/EEA 2023 equation 5 (data from Luhana et al. 2002). The EMEP text states that wear is highest near junctions. Upper bound: Stalnaker 1996 (in urban driving 63% of wear occurs over 5% of the distance → M_sg ≤ 12.6). M_sg = 1.6 is ASSUMPTION. |
| **Range** | Speed 10–100 km/h; M_sg 1–5. |
| **Testable prediction** | Speed 30 → 80 km/h: tyre contribution ×1.39 → ×1.00 (−28%). Around lights/stops, M_sg times more than a straight road segment with the same flow. |
| **Validation** | Sample simultaneously at a signalised junction and a straight segment on the same road (Büyükdere Avenue), at the same distance from the road. Ratio = estimate of M_sg. Split speed into blocks using İBB speed data; compare congested (≤ 30 km/h) and free-flowing (≥ 60 km/h) blocks. Expected ratio ≈ S_T(30)/S_T(60) = 1.39/1.196 = 1.16. |

### 3.2 Atmospheric stability

| | |
|---|---|
| **Equation** | The daytime class comes from the SRDT table (radiation ≥925 / 925–675 / 675–175 / <175 W/m² × wind <2, 2–3, 3–5, 5–6, ≥6 m/s). The night-time class comes from the Pasquill–Turner cloud table (≥4/8: F E D D D; ≤3/8: F F E D D). Because the table is discrete, the concentration jumps artificially at class boundaries (e.g. +18% from 4.9 to 5.0 m/s). To prevent this, the class index (A=0 … F=5) is interpolated linearly between interval centres (fractional class; exact table values at the centres), and σy and σz are interpolated logarithmically between neighbouring classes. Between 0 and 87.5 W/m² radiation the night and day indices are blended. The class sets the Briggs urban σy, σz. Daytime cloud cover has no effect (the class comes from radiation). |
| **Source** | US EPA 2000 (EPA-454/R-99-005) Table 6-7; Pasquill 1961 / Turner 1964; Briggs 1973 urban (ISC3 Vol. II). Radiation and cloud: ERA5 (`data/raw/cams_2025.json` → era5_radiation_cloud). |
| **Range** | Automatic (fractional) or manual A–F (whole class). The interface shows the nearest letter and the index, e.g. "C (1.8)". |
| **Testable prediction** | At the same emission and wind, ground-level concentration F > D > A. On clear, calm nights the roadside concentration is several times the daytime value. |
| **Validation** | Measure the 2 m and 10 m temperature difference (ΔT) on the instrument mast; derive an independent class with the SRDT night-time ΔT method and compare it with the ERA5 cloud class. Measure the roadside/background ratio per class in 3 class groups (A–B, C–D, E–F); run an ordering test (Jonckheere). |

### 3.3 Urban morphology (building density)

| | |
|---|---|
| **Equation** | λp = building plan-area fraction, λf ≈ Σ √A·H / A_window (isotropic), H = mean height (125 m window). Macdonald: d/H = 1 + (λp − 1)·α^(−λp); z0/H = (1 − d/H)·exp{−[0.5·β·C_D·λf/κ²·(1 − d/H)]^(−0.5)}. In-canopy wind from the Macdonald 2000 exponential profile: U(z_r) = U_H·exp(10·λf·(z_r/H − 1)), U_H = u*/κ·ln((H − d)/z0); in sparse built-up areas it cannot exceed the ground log profile. λf is computed by distributing each building's frontal area (√A·h) over its footprint. Shelter factor S = U_open(z_r)/U_local(z_r), capped at 4. |
| **Source** | Macdonald et al. 1998; staggered array α = 4.43, β = 1.0, C_D = 1.2 (the CERC ADMS P34/01B summary gives C_D ≈ 1); κ = 0.4; in-canopy profile Macdonald 2000 (Boundary-Layer Meteorol. 97:25–45; a ≈ 10·λf for cube arrays, from the summary in the HARMO-11 paper — the primary article was not accessible). The (1 − λp)²·U(2d) form used in the first version increased the wind with density in sparse areas; this was found in an audit and replaced. Building geometry: OSM export (`data/raw/buildings_osm.geojson`). The density-scale slider is for hypothetical development. |
| **Range** | Density scale 0.5–2 (λp ≤ 0.8). |
| **Testable prediction** | As building density increases, local wind decreases and the concentration from the same source increases. |
| **Validation** | Place an instrument and an anemometer in a street canyon (between buildings) and at an open point at the same distance from the road. Compare the measured U_canyon/U_open ratio with the Macdonald 1998 + 2000 estimate, and the MP ratio with 1/S. |

### 3.4 Antecedent dry period (build-up and wash-off)

| | |
|---|---|
| **Equation** | Road-dust silt loading sL(D) = sL_base·(max(D, D_min)/7)^b. Resuspension E = (k_PM30 − k_PM10)·sL^0.91·W^1.02 · f_MP / m_p. Wash-off in rain F_w = C_F(I)·(1 − e^(−k·I·t)), C_F = 0.5·min(I/40, 1). Suppression on a wet surface ×(1 − 0.6). |
| **Source** | AP-42 13.2.1 (01/2011) equation 1, Tables 13.2.1-1/-2. Egodawatta 2007 (power-law build-up, C_F). b = 0.2; k = 8×10⁻⁴; f_MP = 0.005 are ASSUMPTION. |
| **Range** | 0–60 days. When loading a 2025 block, if there is no measurable precipitation before the block (the first blocks of 1 April 2025), the dry-days slider is set to its upper bound (60). |
| **Testable prediction** | Resuspension increases with dry days, with diminishing increments (concave; 14 → 21 days < 10%). Rain sweeps away C_F of the load. |
| **Validation** | Take road-dust samples with a 1 m² vacuum at the roadside (AP-42 silt loading method); fit the sL(D) curve and b on days 1, 3, 7 and 14 after rain. On the same days, examine the relation between airborne MP and sL^0.91. Compare the before/after rain sL ratio with C_F. |

### 3.5 Pond water–air exchange

| | |
|---|---|
| **Equation** | Whitecap fraction W = 3.84×10⁻⁶·U10^3.41. Flux F = C_water·Z·(v_ej·W + s_r·R)·scale (MP/m²/s). Pond cells are an area source; there is no local resuspension over the water surface. |
| **Source** | Monahan & O'Muircheartaigh 1980. C_water: 2025 pond mass balance (`pond_water`, ≈0.08 MP/L). v_ej, s_r, Z = 10 and scale are ASSUMPTION. |
| **Range** | C_water 0–10 MP/L; scale 0–1000 (sensitivity). |
| **Testable prediction** | At low wind and without rain the flux is ≈ 0: the pond is a net sink for airborne MP (dry deposition > bubble flux). The flux grows with U^3.41, but at realistic C_water its effect on the campus mean is negligible. |
| **Validation** | Sample simultaneously downwind and upwind on the pond shore; look for a downwind excess on the shore in blocks with wind ≥ 6 m/s. Measure Z with glass-plate samples from the surface microlayer (SML) of the pond. For raindrop splash, place a sticky trap 30 cm above the water. |

### 3.6 Pollen confusion (measurement false positive)

| | |
|---|---|
| **Equation** | C_measured = C_true + P·r_fp. Pollen does not change the true MP. |
| **Source** | Pollen (P): CAMS Europe (alder, birch, grass, mugwort, olive, ragweed), `data/raw/cams_2025.json` → cams_pollen. Nile Red has been reported qualitatively to stain natural organics too; r_fp = 0.01 is ASSUMPTION. |
| **Range** | P 0–1200 grains/m³; r_fp 0–0.1. |
| **Testable prediction** | The measured/true difference increases in the pollen season; FTIR/Raman confirmation closes this gap. |
| **Validation** | In a subset of every filter (≥ 10%), identify Nile Red-positive particles with µFTIR/Raman. The share identified as pollen is a direct measurement of r_fp. Measure P with a Hirst-type pollen trap on the same days. |

## 4. Summary of the validation design

| Hypothesis | Measurement | Comparison | Failure criterion |
|---|---|---|---|
| Decay with distance (Gaussian + dry depletion) | Arı Gate 5/15/40 m triple sampler | Measured vs model ratios | Ratios outside the model confidence interval (EF ±50%) |
| Speed effect S_T | Congested vs free-flowing blocks | Ratio ≈1.16 | Ratio < 1 or > 1.6 |
| Stop-and-go M_sg | Junction vs straight segment | M_sg ∈ [1, 12.6] | Ratio ≤ 1 |
| Stability | ΔT class + road/background ratio | Ordering F > D > A | Ordering reversed |
| Morphology | Canyon vs open area (MP + U) | U ratio and 1/S | MP falls while wind falls |
| Dry period | sL(D) + airborne MP | Concave b, C_F | sL does not increase with dry days |
| Pond | Downwind/upwind shore + SML | Flux ≈ 0 at low wind | Downwind excess on a calm, dry day |
| Pollen | µFTIR/Raman subsample | Measurement of r_fp | — (the parameter is measured directly) |

For every measurement campaign, blanks (field + laboratory), recovery tests and LOD reporting follow the same method as the `sensor:` parameters.

## 5. Calibration result and known limits

- **There is no free calibration multiplier.** Source magnitudes are derived from physical emission factors. The single particle diameter (50 µm), the MP share of road dust (0.005) and the human emission (30 MP/s/person) that set the conversion to counts are ASSUMPTION and carry the largest uncertainty.
- **The background level and the stability sensitivity are calibrated** with İBB Maslak data (`MODEL_CARD.md` §7); the source magnitudes are not.
- **All 2025 blocks (1,098), calibrated mode:**
  - 9-point mean 4.30 MP/m³ (target 1–10; 4.32 with literature parameters).
  - Arı Gate highest: mean 13.04 MP/m³, 90th percentile 23.9 (highest in 1,072 of 1,098 blocks).
  - Pond lowest: 1.51 MP/m³; almost background only (lowest in 1,024 blocks).
  - These conditions are checked by `tests/test_field_model.py::test_2025_levels_and_ranking` on every 5th block (which covers all 6 blocks of the day).
- **Difference from the point model:** at the roadside gates the field model is 2–3 times the 2025 point model (Arı Gate 13.0 vs 5.0). This difference is not hidden. Which model is right should be decided by measuring along the distance transect in §4 (5/15/40 m).
- **Scope:** the field model does **not regenerate** the 2025 dataset. The interface loads the 2025 block inputs (meteorology, traffic and speed, population, vehicles, pond, pollen); the microplastic output comes from the new field model.
- **Deliberate simplifications:**
  - Flat-terrain kernel and a single wind direction.
  - Ground-level receptor and a single particle diameter.
  - No valley channelling and no recirculation in building wakes.
  - λf is estimated isotropically (√A·H).
  - Large faculty buildings are single polygons without courtyards in OSM, so λp locally reaches 1; the model caps it at 0.8.
- **Speed:** one evaluation for a new wind/stability, including kernel set-up, takes typically 10–20 ms, measured maximum ≈33 ms (depends on machine load; the 1,098 blocks of 2025); ≈7 ms with the same kernel (target ≤ 0.3 s).
