# LITERATURE — literature inputs for the Ayazağa synthetic dataset

Compiled: 2026-09-24.

**Tags**
- **[P]** Finding from the preliminary survey ([`research/ayazaga_air_quality_survey.md`](research/ayazaga_air_quality_survey.md)).
- **[A]** Additional source found during discovery for this dataset.

The preliminary survey did **not cover** microplastics, so every microplastic row is [A]. For articles whose full text was not accessible, only the value in the abstract was used; this is marked "(abstract)".

## 1. Airborne microplastics: unit and level

The unit depends strongly on the method. The main unit is **MP/m³** (particles/m³). Absolute values vary by a factor of 10³–10⁵ with the lower size limit measured and the analytical method.

| Parameter | Value / range | Unit | Setting | Source | Tag |
|---|---|---|---|---|---|
| Outdoor mean (meta-analysis, 21 studies) | 102.45 (indoor 1,380) | MP/m³ | Outdoor / indoor | Rahmani et al. 2026, *Rev. Environ. Health*, [10.1515/reveh-2025-0059](https://doi.org/10.1515/reveh-2025-0059) | [A] |
| Largest cause of differences between studies | Instrument (FTIR > microscopy/Raman) and sampling duration | — | — | Same source | [A] |
| Respirable (PM10) microplastics, single-particle analysis | Mean ≈1,300; 95% <10 µm, 40% <2.5 µm | MP/m³ | Urban outdoor (Korea) | Yoo et al. 2026, *Environ. Int.*, [10.1016/j.envint.2026.110288](https://doi.org/10.1016/j.envint.2026.110288) | [A] |
| Urban total suspended microplastics (1-year measurement) | Mean ≈6.0 | MP/m³ | Urban outdoor (Taipei) | Chen et al. 2024, *Environ. Pollut.*, [10.1016/j.envpol.2024.124994](https://doi.org/10.1016/j.envpol.2024.124994) | [A] |
| Coastal atmosphere, suspended | 0.016–0.238 | MP/m³ | Coastal, rural (England) | Kyriakoudes & Turner 2023, *Chemosphere*, [10.1016/j.chemosphere.2023.140258](https://doi.org/10.1016/j.chemosphere.2023.140258) | [A] |
| Urban suspended (Ningbo, 1 year) | 0.15 ± 0.08 | MP/m³ | Urban | Nafea et al. 2025, *J. Clean. Prod.*, [10.1016/j.jclepro.2025.147325](https://doi.org/10.1016/j.jclepro.2025.147325) | [A] |
| Outdoor fibres (Paris) | 0.3–1.5 (indoor 1–60) | fibres/m³ | Urban outdoor | Dris et al. 2017, *Environ. Pollut.*, [10.1016/j.envpol.2016.12.013](https://doi.org/10.1016/j.envpol.2016.12.013) | [A] |
| **Istanbul**, metro station air | 0.4–2.93; deposition 278,571–865,714 MP/m²/day; more than 70% fibres (PE 25%, PET 21%) | MP/m³ | **Indoor** (metro platform) | Coşgun et al. 2025, *Air Qual. Atmos. Health* 18:2213–2227, [10.1007/s11869-025-01764-x](https://doi.org/10.1007/s11869-025-01764-x) | [A] |
| Suggested secondary unit | µg/m³ | — | — | Conversion needs a size and density assumption → `ASSUMPTION` | — |

## 2. Traffic and microplastics

| Parameter | Value | Unit | Setting | Source | Tag |
|---|---|---|---|---|---|
| Roads as the source of airborne microplastics | 84% (ocean 11%, agricultural dust 5%) | source share | Western USA (model + observations) | Brahney et al. 2021, *PNAS*, [10.1073/pnas.2020719118](https://doi.org/10.1073/pnas.2020719118) | [A] |
| Tyre wear particles in roadside air (>5 µm) | 1.4–2.4; bitumen wear 0.3–0.9 | µg/m³ | Rural motorway roadside | Järlskog et al. 2022, *Environ. Int.*, [10.1016/j.envint.2022.107618](https://doi.org/10.1016/j.envint.2022.107618) | [A] |
| Decay with distance from the road | Particle concentration falls with distance from the road | — | Motorway roadside transect | Same source (abstract) | [A] |
| Tyre wear share in PM10 | 1.8% suburban, 10.5% at urban roadsides | % mass | Switzerland | Same source (search summary) | [A] |
| Tyre particle deposition by distance and traffic | Motorway at 5/15/30 m: 340 / 180 / 99; boulevard 184; slow street 29 | particles/cm²/day | Roadside, passive sampler | *Front. Environ. Sci.* 2022, [10.3389/fenvs.2022.1022697](https://doi.org/10.3389/fenvs.2022.1022697) (search summary) | [A] |
| **University with heavy traffic** (Türkiye) | PM10 highest on Thursday, lowest on Sunday, lower at weekends. Microplastics rise with PM10; the highest values at the main entrance (heaviest traffic). Dominant type: black particles (PE, PP, polybutadiene) | qualitative | **University campus**, main entrance | Özen & Mutuk 2025, *Environ. Pollut.* 367:125536, [10.1016/j.envpol.2024.125536](https://doi.org/10.1016/j.envpol.2024.125536) (abstract; full text not accessible) | [A] |
| Tyre wear emission (per vehicle-km) | Review (to be taken from the full text) | mg/vehicle-km | Review | Kole et al. 2017, *IJERPH*, [10.3390/ijerph14101265](https://doi.org/10.3390/ijerph14101265) | [A] |
| Traffic contribution to NOx (an analogue for microplastics) | ≈20% | share | FSM Bridge corridor | Birinci et al. 2026, *Atmosphere* 17(6):591 | [P] |

## 3. Effect of meteorology

| Factor | Finding | Direction | Source | Tag |
|---|---|---|---|---|
| **Precipitation** | The microplastic concentration in rain falls as rainfall increases; scavenging is fast at the start of the rain | Negative | Kyriakoudes & Turner 2023 | [A] |
| Precipitation | Wet deposition is highest in the first 10 min; 260 MP/m² in total in 30 min | Fast scavenging | Abbasi 2021, *J. Hazard. Mater. Adv.*, [10.1016/j.hazadv.2021.100035](https://doi.org/10.1016/j.hazadv.2021.100035) | [A] |
| Precipitation | Washout ratio (1.02 ± 0.42)×10⁶; suspended and deposited microplastics inversely related across seasons | Negative | Nafea et al. 2025 | [A] |
| Precipitation (parameterisation) | Below-cloud scavenging coefficient Λ = a·Rᵇ. GEOS-Chem: 0.00106·R^0.61; observation-based: 0.0144·R^0.9268 [1/h, R in mm/h]. a and b vary strongly with the size distribution | Negative, exponential decay | Jung et al. 2023, *J. Environ. Sci.*, [10.1016/j.jes.2022.07.031](https://doi.org/10.1016/j.jes.2022.07.031). Note: for the fine mode; applying it to coarse microplastics is `ASSUMPTION` | [A] |
| **Wind speed** | No clear dependence of suspended microplastics on wind speed and direction | None / weak | Kyriakoudes & Turner 2023 | [A] |
| Wind speed | Particle and fibre concentrations positively related to wind speed (resuspension) | Positive | Chen et al. 2024 | [A] |
| Wind speed | Wind mainly affects redistribution, not emission strength | Dilution / transport | Search summary (Hangzhou 2026) | [A] |
| **Temperature** | Ground temperature increases traffic-related microplastic release (R = 0.91); high humidity increases deposition (R = −0.84) | Positive | Wu et al. 2025, *J. Hazard. Mater.*, [10.1016/j.jhazmat.2025.139431](https://doi.org/10.1016/j.jhazmat.2025.139431) | [A] |
| Temperature / season | Higher in the warm season; positive relation with temperature and UV, negative with humidity and rain | Summer > winter | Chen et al. 2024 | [A] |
| Season | Other studies found lower values in summer; higher in the dry period | **Conflicting** | Search summary (*Sci. Total Environ.* 2025) | [A] |
| **Diurnal cycle** | Night values ≈60% higher than daytime (boundary-layer effect) | Night > day | Yoo et al. 2026 | [A] |
| Boundary layer | Boundary-layer height is not measured in the Turkish State Meteorological Service (MGM) network; it can be taken from ERA5/Open-Meteo | — | Birinci et al. 2026, *Atmosphere* 17(7):681 | [P] |

Conflicting directions (wind, season) are kept as parameters in `params.yaml`. The default direction is chosen with the justification given in the task contract.

## 4. Transport and regional meteorology

| Parameter | Value | Unit | Source | Tag |
|---|---|---|---|---|
| Net deposition velocity | 7–180 | m/h | Kyriakoudes & Turner 2023 | [A] |
| Ayazağa wind, 2021–2025, annual | NE 43.1% · SW 16.8% · N 16.0%; mean 3.6 m/s | — | Open-Meteo ERA5, grid cell 41.09 N / 29.06 E | [P] |
| Prevailing direction, winter / summer | Winter: SW 26.6%, NE 24.0% · Summer: NE 65.5% | — | Same source | [P] |
| Kağıthane valley | NOx/CO from the TEM motorway rise with northerly wind | — | Efe et al. 2022, [10.1007/s11869-022-01184-1](https://doi.org/10.1007/s11869-022-01184-1) | [P] |

## 5. Traffic, campus and calendar inputs (numerical)

| Parameter | Value | Source | Tag |
|---|---|---|---|
| Arı Gate location | 41.10816, 29.02234; roads in front: Büyükdere Avenue (primary, 3 lanes, 70 km/h) and Katar Street (2 lanes) | OSM ways 249905679, 1149362621, 43735549 | [A] |
| Vehicle gates (OSM) | Akademik Gate (41.10636, 29.01498), Etiler Gate (vehicles) (41.09946, 29.0323), İstinye Gate (41.11083, 29.0364), 1773 Gate (41.10842, 29.02915). İstinyePark Gate and Kolej Gate are pedestrian-only with turnstiles | OpenStreetMap (Overpass, 2026-09-24) | [A] |
| Arı Gate geohash | `sxk9u7` (41.1053–41.1108 N; 29.0149–29.0259 E) | Computed | [A] |
| January 2025 traffic, cell `sxk9u7` | 744/744 hours present; median 153.5 veh/h; 95th percentile 321; mean speed 49 km/h; ~25 at 03:00, ~241 at 08:00, ~226 at 12:00, ~169 at 18:00, ~127 at 22:00 | İBB hourly traffic density (January 2025), [data.ibb.gov.tr](https://data.ibb.gov.tr/dataset/hourly-traffic-density-data-set) | [A] |
| Coverage of the İBB data | For 2025 only January is published; all 12 months of 2024 are available | Same portal (CKAN API) | [A] |
| Number of students | 37,156 (31.12.2025); 36,694 in 2024 (25,363 undergraduates) | [İTÜ in Numbers](https://sayilarla.itu.edu.tr/), YÖKAK institutional self-evaluation report (KİDR) 2024 | [A] |
| Academic staff | 2,456 (2025) | İTÜ in Numbers | [A] |
| Dormitory capacity (all campuses) | 3,683 (2025) | İTÜ in Numbers | [A] |
| Ayazağa dormitories (catalogue, year not stated) | Vadi 1,537 · Gölet 664 · Ferhunde Birkan 360 · Ayazağa Girls' 144 · Ayşe Birkan 60 · Gök 60 · Arıoğlu 58 → total 2,883 | [Dormitory catalogue](https://yurtburs.itu.edu.tr/docs/librariesprovider174/default-document-library/yurtlarkatalog.pdf) | [A] |
| Dormitory retrofitting | Vadi Men's Dormitories and Ayazağa Girls' Dormitory under seismic retrofitting within KADEV (2024) | YÖKAK KİDR 2024 | [A] |
| Number of staff housing units | **Not found** (no number on the İMİD page) | [İMİD](http://imid.itu.edu.tr/hizmetler/lojman-hizmetleri/itu-lojmanlari) | — |
| Campus shuttle | Weekdays every 20 minutes between 07:30 and 02:00; weekends 18:00–23:00 trips to staff housing | YÖKAK KİDR 2024 | [A] |
| İTÜ calendar 2024-25 spring | Start 17.02.2025 · break 31.03–04.04 · end of term 30.05 · final exams 10–23.06 · graduation design project exams 24–27.06 · graduation ceremony 12.07.2025 | [takvim.sis.itu.edu.tr](https://www.takvim.sis.itu.edu.tr/AkademikTakvim/TR/akademik-takvim/AkademikTakvimTablo.php?akademikyil=2&takvimadi=15) | [A] |
| 2024-25 fall term (part extending into 2025) | End of term 10.01.2025 · final exams 13–26.01 · make-up exams 28–30.01 | Same source | [A] |
| Summer term 2025 | Registration 30.06–02.07 · start 07.07 · end 15.08 · exams 16–23.08 | [takvimadi=21](https://www.takvim.sis.itu.edu.tr/AkademikTakvim/TR/akademik-takvim/AkademikTakvimTablo.php?akademikyil=2&takvimadi=21) | [A] |
| İTÜ calendar 2025-26 fall | Course registration 16–20.09 · start 29.09.2025 · orientation 01.10 · end of term 02.01.2026 · final exams 05–18.01.2026 | [akademikyil=564](https://www.takvim.sis.itu.edu.tr/AkademikTakvim/TR/akademik-takvim/AkademikTakvimTablo.php?akademikyil=564&takvimadi=15) | [A] |
| Midterm week and resit exams | **Not** in the calendar. Midterms are held by instructors during the term; İTÜ has "additional exams" instead of resits | Same sources | [A] |
| 2025 public holidays | 01.01 · 30.03–01.04 Ramadan Feast · 23.04 · 01.05 · 19.05 · 06–09.06 Feast of Sacrifice · 15.07 · 30.08 · 29.10 | [Nager.Date TR 2025](https://date.nager.at/api/v3/PublicHolidays/2025/TR) | [A] |
| Holiday eves | 29.03 (Ramadan, Saturday) · 05.06 (Sacrifice, Thursday) afternoon; 28.10 afternoon (eve of Republic Day) | Kariyer.net, CottGroup (public holiday lists) | [A] |
| Friday noon prayer time | Diyanet (Presidency of Religious Affairs) has no separate entry for Sarıyer; the "İSTANBUL" (ID 9541) times are used. AlAdhan method 13 (Diyanet method) matches Diyanet within ±1 min at the campus coordinates (comparison 19.09–18.10.2026) | [ezanvakti API](https://ezanvakti.emushaf.net/), [AlAdhan](https://aladhan.com/prayer-times-api) | [A] |
| Events | Of the 56 events on etkinlik.itu.edu.tr starting in 2025, 38 were at Ayazağa and in person (academic 14, professional 12, other 7, culture & arts 4, sports 1) | [etkinlik.itu.edu.tr](https://etkinlik.itu.edu.tr/) | [A] |
| Large events (other sources) | İTÜ Festival (Ayazağa, open to the public); Career Summit 14–16.04.2025 (Central Lecture Hall Building) | [istanbul.net.tr](https://www.istanbul.net.tr/etkinlik/festival/itu-festival/12350/6), [ID 2576](https://etkinlik.itu.edu.tr/EtkinlikDetay.aspx?etkinlik=2576) | [A] |

## 6. Point inputs (9 points, from the photograph)

| Parameter | Value | Source | Tag |
|---|---|---|---|
| Point coordinates | Fitted with an affine transform to 4 known points in the photograph (Arı Gate, Etiler Gate, stadium, Vadi); control error 11–59 m. 1 = Akademik Gate, 3 = 1773 Gate | OSM, Nominatim, user photograph | [A] |
| Elevation (m), points 1–9 | 97, 117, 143, 131, 97, 108, 88, 87, 30 | [Open-Meteo Elevation API](https://open-meteo.com/en/docs/elevation-api) (Copernicus DEM GLO-90) | [A] |
| Vadi Dormitories population | 4 blocks × ~480 = ~1,920 residents (1,537 in the catalogue) | User; dormitory catalogue | User |
| Pond capacity | 120,000 t of water; about 90,000 t/year irrigation demand; on the Sera stream; opened in 2019 | Search summary ([AA 2019](https://www.aa.com.tr/tr/turkiye/itu-goleti-torenle-acildi/1462861), [Denizcilik Dergisi](https://www.denizcilikdergisi.com/denizcilik-gundem-haberleri/itu-goleti-acildi/)) | [A] |
| Pond area and mean depth | ≈32,100 m² (from the photograph polygon) → mean depth ≈3.7 m | Derived → `ASSUMPTION` | — |
| Wind reduction under the canopy | A leafless mature deciduous canopy reduces wind by ≈33%. In a neighbourhood with 77% tree cover, trees + buildings reduce it by 65% in winter and 70% in summer | Heisler 1990, *ASHRAE Trans.* 96(1):1389–1396 ([USFS](https://research.fs.usda.gov/treesearch/37282)) | [A] |
| Leafless woodland (another example) | Reduces wind by 40% in winter | [Penn State Extension](https://extension.psu.edu/windbreaks-and-shade-trees) | [A] |
| Microplastic capture on leaves | 0.1–50 MP/cm² (two orders of magnitude at the same site); small leaves and conifers capture more | [Leonard et al. 2023, *Atmos. Pollut. Res.*](https://ui.adsabs.harvard.edu/abs/2023AtmPR..1401651L/abstract); [*Sci. Total Environ.* 2024](https://www.sciencedirect.com/science/article/pii/S0048969724050575) | [A] |
| Belgrad Forest oak stand | Throughfall is 75.4% of open-field rainfall in the leafed period and 82.7% in the leafless period | [JFFIU (DergiPark)](https://dergipark.org.tr/en/pub/jffiu/article/197968) | [A] |
| Leaf phenology dates | No exact dates found for Belgrad/Istanbul → leaf-out mid-April to early May, leaf fall in November, leafless in December | `ASSUMPTION` (MODIS phenology thesis: [Polen repository](https://polen.itu.edu.tr/entities/publication/1b08471b-9a10-4481-b37a-d400dbe5f934)) | — |
| Atmospheric deposition to water surfaces | Atmospheric deposition is one of the main pathways of freshwater microplastics; rain increases the deposition flux. 6.4–8.8 MP/m³ in a reservoir | Search summaries ([Water Res. 2022](https://www.sciencedirect.com/science/article/abs/pii/S0043135422010624), [Rawal Lake](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8965908/)) | [A] |

## 7. Additional technical sources used for modelling

| Parameter | Value | Source | Tag |
|---|---|---|---|
| Temperature lapse rate | 6.5 K/km | ICAO standard atmosphere (ISO 2533:1975) | [A] |
| Saturation flow | 1,900 veh/h/lane | HCM 2010 (Highway Capacity Manual) | [A] |
| Holiday-eve half day | Holiday from 13:00 | Law No. 2394 on National Holidays and General Holidays | [A] |
| Below-cloud scavenging form | Λ = a·R^b, b = 0.61 | Jung et al. 2023 (GEOS-Chem default) | [A] |
| Net deposition velocity | 7–180 m/h (10 m/h in the model) | Kyriakoudes & Turner 2023 | [A] |
| Urban deposition flux | 474 ± 349 MP/m²/day | Nafea et al. 2025 | [A] |
| Pond capacity | 120,000 m³; ≈90,000 t/year irrigation outflow | Press information (AA 2019, Denizcilik Dergisi) | [A] |

Every numerical value used in the model is in `params.yaml` with its source or its `ASSUMPTION` justification. Validation results are in `output/reports/validation.md`.

## 8. Not found

These values are modelled as `ASSUMPTION`:
- Number and household size of staff housing at Ayazağa.
- Vehicle capacity of the campus car parks.
- Vehicle and people counts per gate.
- Share of the Arı Gate turnstiles in total pedestrian entries.
- Factor converting the İBB probabilistic (probe) vehicle count to true traffic volume.
- Limit of detection and noise of the microplastic sensor.
- Size distribution and density needed to convert particle counts to mass.
- An **outdoor** airborne-microplastic measurement in Istanbul (not found; only the metro, i.e. indoors).
