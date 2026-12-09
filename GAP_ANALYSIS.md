# Literature Gap Analysis — Under-studied Parameters for Airborne Microplastics

Date: 27.09.2026 · Data and script: [`research/lit_gap/`](research/lit_gap/). To reproduce:

```
python3 research/lit_gap/lit_gap.py
```

**Aim:** to find parameters that are rarely used or overlooked in the airborne-microplastic literature. For each candidate three questions are answered:
1. **Evidence:** is it really under-studied? (counts + the reviews' own statements)
2. **Mechanism:** is there a physical rationale? (at least one pioneering study or evidence from another medium)
3. **Feasibility:** is there 2025 data for Ayazağa?

---

## 1. Method

**Database:** Europe PMC REST API (including PubMed/MEDLINE and PMC).

**Two corpora were built:**
- **Air corpus: 835 articles.** Title or abstract contains `microplastic*` together with air or atmosphere terms (airborne, atmospheric deposition, suspended atmospheric, air samples…).
- **All-microplastics corpus: 23,435 articles.** Title or abstract contains `microplastic*`.

**Measure:** for each parameter a query was built from synonyms, and the number of articles matching it in the air corpus and in the all-microplastics corpus was counted. The terms are in `gap_counts.csv`.

**CSV columns:**
- `air_corpus_pct`: the parameter's share of the air corpus. This is the main measure of a gap in air.
- `all_mp_pct`: its share of the whole microplastic literature. If low, the parameter is rarely mentioned in general; this literature is dominated by water and soil studies.
- `air_share_pct`: the percentage of the microplastic articles on the parameter that concern air. **Baseline 3.6%** (835 / 23,435). A parameter clearly below the baseline is disproportionately neglected in air.

**Two gap types were defined:**
- **Type 1, not studied at all:** rare in the whole literature too.
- **Type 2, mechanism shown in another medium:** there is a body of work in other media (≥ 10 articles), but only 1–3 articles in air.
  - This shows that the **absolute number** in air is very small; it does not mean disproportionate neglect.
  - For example the air share is 3.1% for artificial turf and 5.6% for vehicle speed; both are close to the baseline. These parameters are therefore not neglected specifically in air; they are under-studied in every medium.
  - Only machine learning (1.7%) and electrostatics (2.7%; mostly filter studies) are clearly below the baseline.

**Thresholds:**
- Below 1% of the air corpus (≤ 8 articles): **strong gap**
- 1–2.5%: moderate gap
- Above 2.5%: not a gap

**Comparison baseline** (well-studied parameters):

| Parameter | Articles | Share |
|---|---|---|
| Precipitation | 88 | 10.5% |
| Wind | 87 | 10.4% |
| Traffic | 77 | 9.2% |
| Population / human activity | 50 | 6.0% |
| Temperature | 35 | 4.2% |

**Counts are upper bounds.** Term matching also catches off-topic articles; for example, most "electrostatic" results are air-filter membranes. Therefore the existing articles were checked one by one for every low-count candidate (`research/lit_gap/pioneer_abstracts.json`; for copyright reasons the repository keeps only bibliographic metadata — title, DOI, year, journal — and the abstracts can be read through the DOI). See §6 for limitations.

---

## 2. Results

Columns:
- **Air / all MP:** number of articles matching the parameter in the air corpus and in the all-microplastics corpus.
- **Gap:** Type 1 or Type 2 (see §1).
- **Ayazağa data:** ✓ available · ◐ partial or needs an assumption · ✗ none.
- **In model:** whether the current synthetic model contains this parameter.

| # | Parameter | Air n (%) | All MP n | Gap | Pioneering study / mechanism evidence | Ayazağa data | In model |
|---|---|---|---|---|---|---|---|
| 1 | **Digital twin for airborne microplastics** | **0** (0) | 3 (none atmospheric) | Type 1 | None. The 3 matches in the whole literature are ocean and water models | ✓ (this project) | Framework |
| 2 | **Urban morphology / street canyon** | **0** (0) | 0 | Type 1 | Only 1 wind-tunnel study: Chaloupecká et al. 2025, *Atmos. Pollut. Res.* [10.1016/j.apr.2025.102481](https://doi.org/10.1016/j.apr.2025.102481) | ✓ building layer (188 campus buildings) | ✗ |
| 3 | **Freshwater surface to air (pond)** | 0 specific to microplastics | — | Type 1 | Evidence only for the sea: bubble bursting (Masry et al. 2021, [10.1016/j.envpol.2021.116949](https://doi.org/10.1016/j.envpol.2021.116949)). Pool-to-air transfer shown for pathogens (Zhang et al. 2025, [10.1016/j.jhazmat.2025.140463](https://doi.org/10.1016/j.jhazmat.2025.140463)) | ✓ pond, wind, precipitation | Deposition only (no water-to-air transfer) |
| 4 | **Artificial turf / synthetic sports surfaces** | **1** (0.12) | **32** | **Type 2** | The only air study is a review: Fu, Wang, Kumar 2026, *Environ. Geochem. Health* [10.1007/s10653-026-03043-9](https://doi.org/10.1007/s10653-026-03043-9) | ✓ campus five-a-side pitch (YÖKAK KİDR 2024 reports that the pitch's artificial turf was renewed); the stadium track needs checking | ✗ |
| 5 | **Vehicle speed / stop-and-go / braking** | **3** (0.36) | **54** | **Type 2** | Liu et al. 2022, *STOTEN* [10.1016/j.scitotenv.2022.156950](https://doi.org/10.1016/j.scitotenv.2022.156950): driving behaviour determines tyre wear (hybrid 72, petrol 53 mg/vehicle-km) | ✓ İBB hourly mean/min/max speed; OSM gate and speed-bump locations | ✗ (vehicle count only) |
| 6 | **Antecedent dry period and road-dust build-up** | **1** (0.12) | 14 | Type 2 (present in the stormwater literature) | Österlund et al. 2023 review: "mobilisation in cities is poorly understood" [10.1016/j.scitotenv.2022.159781](https://doi.org/10.1016/j.scitotenv.2022.159781) | ✓ can be derived from the precipitation series | Partly (post-rain wetness exists, build-up does not) |
| 7 | **Pedestrians / shoe and clothing abrasion** | **1** (0.12) | 12 | Type 2 | Forster et al. 2023: shoe soles and clothing release microplastics in running events [10.1016/j.jenvman.2023.117304](https://doi.org/10.1016/j.jenvman.2023.117304) | ✓ people per point (`people_points`) | Generic "people" coefficient; no abrasion mechanism |
| 8 | **Co-transport with desert dust events** | **3** (0.36) | 11 | Type 1 | Abbasi et al. 2022, microplastics in a dust storm [10.1016/j.chemosphere.2021.133456](https://doi.org/10.1016/j.chemosphere.2021.133456). **Istanbul precedent:** Çapraz & Deniz 2021, PM in a Saharan dust episode [10.1007/s11869-020-00917-4](https://doi.org/10.1007/s11869-020-00917-4) | ✓ CAMS dust and aerosol optical depth (Open-Meteo, 2025) | ✗ |
| 9 | **Atmospheric stability / inversion** | **2** (0.24) | 15 | Type 1 | Yuan et al. 2023: measurements at 4 heights on the Canton Tower; a stable layer traps microplastics [10.1016/j.scitotenv.2023.165190](https://doi.org/10.1016/j.scitotenv.2023.165190) | ✓ ERA5 boundary-layer height, radiation, wind → a stability class can be derived | Partly (boundary-layer multiplier exists) |
| 10 | **Pollen / bioaerosol confusion (measurement)** | 5 (0.6) | 27 | Type 1 (measurement side) | Fluorescence-based online measurement (Gratzl et al. 2024, [10.1039/d4ea00010b](https://doi.org/10.1039/d4ea00010b)); sampling with a pollen trap (Chapman et al. 2024, [10.1016/j.jhazmat.2024.136129](https://doi.org/10.1016/j.jhazmat.2024.136129)) | ✓ CAMS grass, olive and birch pollen (2025) | ✗ |
| 11 | Turbulence / wind gusts | 7 (0.84) | 64 | Type 2 | Resuspension threshold velocity; Zhang et al. 2025 [10.1016/j.envpol.2025.126405](https://doi.org/10.1016/j.envpol.2025.126405) | ✓ ERA5 `wind_gusts_10m` | ✗ (mean wind only) |
| 12 | Tumble-dryer exhausts | 6 (0.72) | 22 | Type 2 | O'Brien et al. 2020, tumble dryers release fibres to air [10.1016/j.scitotenv.2020.141175](https://doi.org/10.1016/j.scitotenv.2020.141175) | ◐ Vadi Dormitories have a laundry room (dormitory catalogue); usage hours assumed | ✗ |
| 13 | Heavy-vehicle share | 6 (0.72) | 22 | Type 2 | Review of tyre and road wear (Baensch-Baltruschat et al. 2020, [10.1016/j.scitotenv.2020.137823](https://doi.org/10.1016/j.scitotenv.2020.137823)) | ◐ no vehicle class in the İBB data | ✗ |
| 14 | Street sweeping / road cleaning | 2 (0.24) | 11 | Type 2 | Österlund 2023: "effectiveness unknown" | ◐ the campus cleaning schedule could be requested from İTÜ | ✗ |
| 15 | Road-marking paint | 5 (0.6) | 21 | Type 2 | Järlskog et al. 2022 [10.1016/j.envint.2022.107618](https://doi.org/10.1016/j.envint.2022.107618) | ✗ | ✗ |
| 16 | Sea spray (Bosphorus / Black Sea) | 11 (1.3) | 29 | Moderate | Allen et al. 2020 [10.1371/journal.pone.0232746](https://doi.org/10.1371/journal.pone.0232746) | ◐ wind direction (north-easterly); the campus is ≈4 km from the Bosphorus | ✗ |
| 17 | Boundary-layer height | 13 (1.6) | 32 | Moderate | Yoo et al. 2026 (night/day difference); Pic du Midi 2021 | ✓ | **Yes** |
| 18 | Ventilation / indoor–outdoor exchange | 15 (1.8) | 32 | Moderate | Kek et al. 2024 review [10.1016/j.envres.2023.118055](https://doi.org/10.1016/j.envres.2023.118055) | ◐ building layer + occupancy | ✗ |
| 19 | Construction / demolition | 15 (1.8) | 168 | Moderate | Mentioned in source lists, few quantitative studies | ◐ İTÜ construction projects page | ✗ |
| 20 | Electric field / electrostatic charge | 13* (1.6) | 488* | Type 1 (*mostly filter studies) | Zhang et al. 2025: above 120 kV/m the lift-off threshold falls by 10% | ✗ no measurements in Istanbul | ✗ |
| 21 | Electric vehicles / vehicle mass | 1 (0.12) | 5 | Type 1 | OECD 2020, *Non-exhaust Particulate Emissions from Road Transport* [10.1787/4a4dc6ca-en](https://doi.org/10.1787/4a4dc6ca-en) | ◐ electric vehicle share in Istanbul (TÜİK, needs checking) | ✗ |
| 22 | Fog / dew | 3 (0.36) | 6 | Type 1 | No direct study | ✓ dew point (ERA5) | ✗ |
| 23 | Landscaping: mowing / trimmer line | 0 | 2 (unrelated) | Type 1 (**hypothesis**) | **Not found**; the mechanism is reasoning only (abrasion of nylon trimmer line) | ◐ campus maintenance schedule | ✗ |

**Not gaps** (above 2.5% of the air corpus):

| Parameter | Articles | Share |
|---|---|---|
| Vegetation / leaves | 39 | 4.7% |
| UV / photo-ageing | 32 | 3.8% |
| Topography | 32 | 3.8% |
| Relative humidity | 29 | 3.5% |
| Resuspension | 25 | 3.0% |
| Dispersion model | 24 | 2.9% |

These parameters are kept in the model but do not add originality to a paper.

---

## 3. Gaps in the reviews' own words

- **Liu et al. 2025**, meteorology review ([10.1016/j.envres.2024.120460](https://doi.org/10.1016/j.envres.2024.120460)): questions about the transport and deposition of microplastics in the atmosphere remain unanswered.
- **Zhang, Slade, Ault, Chan 2025**, *ES&T* perspective ([10.1021/acs.est.5c03264](https://doi.org/10.1021/acs.est.5c03264)): aerosol characterisation techniques are under-used. A bridge is needed between the microplastic and atmospheric aerosol communities.
- **Österlund et al. 2023** ([10.1016/j.scitotenv.2022.159781](https://doi.org/10.1016/j.scitotenv.2022.159781)): the mobilisation of microplastics in cities and their retention by green areas are poorly understood. The effectiveness of street cleaning is unknown.
- **Kek et al. 2024** ([10.1016/j.envres.2023.118055](https://doi.org/10.1016/j.envres.2023.118055)): detailed temporal analysis, interaction with other pollutants and the transport of ≤10 µm microplastics should be studied.
- **Sridharan et al. 2021** ([10.1016/j.jhazmat.2021.126245](https://doi.org/10.1016/j.jhazmat.2021.126245)): the contribution of microplastics to urban air quality is unknown.

---

## 4. Suggested priority

**Selection criterion:** strong gap + mechanism evidence + 2025 data at Ayazağa.

### A. Priority (all three conditions met)
1. **Urban morphology and building layout (#2).**
   - Almost zero in the literature.
   - The building layer is available (188 buildings).
   - Building density, sky view factor and frontal area facing the wind can be computed for each point.
2. **Pond-to-air transfer (#3).**
   - Transfer of microplastics from freshwater surfaces to air has not been studied; the campus has an original test site.
   - The current model computes deposition only; two-way exchange would be a new contribution.
3. **Artificial turf / synthetic surfaces (#4).**
   - Only 1 article (a review) in air; a body of 32 articles in other media supports the mechanism.
   - The campus has a recently renewed artificial-turf pitch; the stadium track needs checking.
4. **Vehicle speed and stop-and-go (#5).**
   - Only 3 articles in air; 54 articles in other media support the tyre-wear mechanism.
   - Speed data is available from İBB; gates and speed bumps can be used as braking points.
5. **Antecedent dry period and road-dust build-up (#6).**
   - The natural complement of the existing "post-rain wetness" effect: build-up on dry days, wash-off in the first rain.
6. **Desert dust events (#8).**
   - Saharan dust episodes are documented in Istanbul (Çapraz & Deniz 2021).
   - CAMS dust data is available for 2025.
7. **Atmospheric stability (#9).**
   - The existing boundary-layer multiplier becomes physically more robust with a stability class.
8. **Pollen and bioaerosol confusion (#10). Critical for the instrument.**
   - Pollen produces false positives in fluorescence- or optics-based microplastic measurements.
   - CAMS pollen data is available.
   - A realistic false-positive term can be added to the `measured` column.

### B. Secondary (gap exists, data partial or assumption needed)
- Wind gusts and turbulence (#11)
- Pedestrian shoe and clothing abrasion (#7)
- Tumble-dryer exhausts (#12)
- Sea spray (#16)
- Ventilation / indoor–outdoor exchange (#18)
- Street sweeping (#14)

### C. Not recommended for now
- **Electric field (#20):** no measurement data, and dust storms are rare in Istanbul.
- **Electric vehicle mass (#21):** the electric vehicle share in Istanbul is low; the effect is uncertain.
- **Fog and dew (#22):** rare.
- **Road-marking paint and heavy-vehicle share (#15, #13):** no data.
- **Trimmer line (#23):** no evidence found. If added, only explicitly as a "hypothesis".

### Framework-level gaps (the paper's main originality claim)
- **Digital twin for airborne microplastics:** 0 studies in the literature.
- **High temporal resolution:** only 11 studies in the air corpus. Most existing studies sample daily or weekly; this project has 4-hour blocks and an hourly internal model.
- **Synthetic data combined with a measurement model:** sensor noise, limit of detection and (as proposed) pollen confusion are modelled together.

---

## 5. Position of the current model in the literature

Some parameters already in the model are also under-studied in the literature:
- boundary-layer height (1.6%),
- being downwind because of wind direction,
- deposition in the pond,
- leaf-season-dependent capture and wind change (leaf mechanism: vegetation literature 4.7%).

In a paper these can be presented as "rarely used parameters". The new additions (§4-A) increase originality.

---

## 6. Limitations

- **Single database.** Europe PMC does not cover all of Scopus and Web of Science; journals not indexed in PubMed may be missing. For example, the street-canyon study (APR 2025) was not in Europe PMC and was found by web search. Repeating the same query in Scopus is recommended for a paper.
- **Term sensitivity.** Studies phrased differently can be missed. For vegetation, the count was 0 with a narrow term and 39 with a broad term. Low-count candidates were therefore checked one by one.
- **Counts are upper bounds.** Especially in the electrostatic and freshwater searches most results were off-topic.
- **Antecedent dry period and fog/dew:** the 1–3 articles in the air corpus are not directly about air.
- **Date.** The queries were run on 27.09.2026.
