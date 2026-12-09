# İTÜ Ayazağa Pilot Area — Preliminary Survey for an Air-Quality Digital Twin

Date: 24.09.2026. Campus reference point: 41.105° N, 29.025° E ([Wikipedia – İTÜ](https://en.wikipedia.org/wiki/Istanbul_Technical_University)). Distances below are computed from this point (haversine).

## 1. Regional monitoring network

Station IDs and coordinates were taken from the station list of the Ministry of Environment's continuous monitoring centre SİM (`/STN/STN_Report/StationDataDownloadNewDefaults`) and from the İBB (Istanbul Metropolitan Municipality) API (`GetAQIStations`); the IDs are the same in both sources. The pollutant column shows the parameters that **actually returned data** in the hourly SİM data fetched for 01–21.09.2026.

| Station (SİM name) | ID (GUID) / İBB code | Location (lat, lon) | Distance, direction | Class (SİM area/source; İBB label) | Operator, start date, elevation | Parameters returning data (Sep 2026) |
|---|---|---|---|---|---|---|
| Istanbul - Maslak | 6b7a9840-1e13-4045-a79d-0f881c4852ad / 0134017 | 41.10007, 29.02450 | 0.55 km, S | Suburban / background; İBB: city background | İBB, 01.04.2016, 70 m | PM10, PM2.5, SO2, NO2, NOx, NO, O3 (no CO) |
| Istanbul - Sarıyer | ed81dc69-345a-479d-8b9b-e82db11b276e / 0134028 | 41.12792, 29.04850 | 3.2 km, NE | Suburban / traffic; İBB: urban | İBB, 01.01.1998, 104 m | PM10, SO2, NO2, NOx, NO, O3 (PM2.5 and CO monitors defined, no data) |
| Istanbul - Kağıthane-MTHM ("Kağıthane 2" at İBB) | d9f15eae-128a-4a71-ad30-141b4728a520 / 0134013 | 41.09235, 28.97482 | 4.4 km, WSW | Urban / traffic; İBB: urban | Ministry (MTHM), 01.03.2013, 91 m | PM2.5, SO2, NO2, NOx, NO, O3 |
| Istanbul - Kandilli-MTHM | e3cf98ea-d56d-4703-9dc2-b102c2a8b199 | 41.07464, 29.05901 | 4.4 km, SE (Asian side) | Urban / traffic, subtype "ship traffic" | Ministry (MTHM) | PM10, SO2, NO2, NOx, NO, CO |
| Istanbul - Mecidiyeköy-MTHM (Şişli) | 540c64a9-8411-4504-8982-9fc23ac2679e / 0134008 | 41.06599, 28.99434 | 5.0 km, SW | Urban / traffic; İBB: traffic | Ministry, 01.03.2013, 120 m | PM10, NO2, NOx, NO, CO |
| Istanbul - Kağıthane ("Kağıthane 1" at İBB) | 2f8ab9f0-eb04-4d62-bf67-d165cb015035 / 0134020 | 41.07850, 28.97079 | 5.4 km, SW | Urban / traffic; İBB: urban traffic | İBB, 01.06.2014, 4 m (as written on the page) | PM10, PM2.5, SO2, NO2, NOx, NO, O3, CO |
| Istanbul - Kandilli | 61c3752d-2ff9-4d46-bc84-d7f303fa92e0 | 41.06248, 29.05825 | 5.5 km, SE (Asian side) | Urban / traffic | İBB | (only PM10 and O3 present in the İBB API) |
| Istanbul - Beşiktaş | 179cd958-11aa-4e7a-8fa4-6eb2c852c2f6 / 0134024 | 41.05201, 29.00940 | 6.0 km, S | SİM: urban / industrial; İBB: traffic (the two sources disagree) | İBB, 01.01.1998, 85 m | all 8 parameters |

- **Measurement frequency:** data is stored as hourly means. The ministry system sends hourly means to the centre in Ankara, and the measurements are validated monthly ([SİM – UHKİA](https://sim.csb.gov.tr/Intro/Uhkia)). The İBB API also returns hourly records.
- **Levent:** no station named Levent was **found** in the SİM list. The nearest stations to that area are Mecidiyeköy and Beşiktaş.
- **Inconsistencies:** the İBB station pages list all six pollutants, but the actual data stream differs by station (last column of the table). Classifications can also differ between the two sources. A paper should rely on the SİM metadata and state the differences.
- Sources: [İBB Maslak](https://havakalitesi.ibb.gov.tr/Pages/AirQualityDetails/6b7a9840-1e13-4045-a79d-0f881c4852ad), [İBB Sarıyer](https://havakalitesi.ibb.gov.tr/Pages/AirQualityDetails/ed81dc69-345a-479d-8b9b-e82db11b276e), [İBB Kağıthane 1](https://havakalitesi.ibb.gov.tr/Pages/AirQualityDetails/2f8ab9f0-eb04-4d62-bf67-d165cb015035), [İBB Kağıthane 2](https://havakalitesi.ibb.gov.tr/Pages/AirQualityDetails/d9f15eae-128a-4a71-ad30-141b4728a520), [İBB Mecidiyeköy](https://havakalitesi.ibb.gov.tr/Pages/AirQualityDetails/540c64a9-8411-4504-8982-9fc23ac2679e), [İBB Beşiktaş](https://havakalitesi.ibb.gov.tr/Pages/AirQualityDetails/179cd958-11aa-4e7a-8fa4-6eb2c852c2f6), [SİM data download](https://sim.csb.gov.tr/STN/STN_Report/StationDataDownloadNew).

## 2. İTÜ's own infrastructure

- **Meteorological Observation Park** (Department of Climate Science and Meteorological Engineering): an automatic station measures temperature, relative humidity and wind speed at 2 m and 10 m. Wind direction is measured at 10 m, radiation at 2 m, precipitation at 1 m; soil temperature at five depths between 5 and 100 cm. There are also mechanical instruments. Whether the data is public is **not stated**. Access requires contacting the department ([page](https://meteoroloji.itu.edu.tr/arastirma/laboratuvarlar/meteoroloji-gozlem-parki), [contact](https://meteoroloji.itu.edu.tr/iletisim)).
- **İTÜ Mobile campus weather (2022):** a model forecast, not a measurement, prepared by the İTÜ Modelling Team ([arı24](https://ari24.com/haber/itu-mobile-yeni-ozellik-kampuste-hava-durumu-2657)).
- **Digital twin / smart campus:** in July 2023 İTÜ and SAMPAŞ founded the Smart Cities Innovation Centre (AKİM) and produced a digital twin of the Ayazağa campus. The project is promoted as "Türkiye's first smart campus based on a digital twin". The announcements **do not mention** an air-quality or sensor component. Platform access is promised to students and researchers, but the conditions were **not found** ([ICT Media](https://ictmedia.com.tr/haber/sampas-holding-ve-itu-is-birligiyle-akilli-kentler-inovasyon-merkezi-akim-hayata-geciyor), [Hürriyet](https://www.hurriyet.com.tr/gundem/sehirlere-dijital-ikiz-42452811)).
- An air-quality station or low-cost sensor network installed on campus: **not found**. The nearest official station to the campus reference point is İBB Maslak (≈0.55 km).

## 3. Regional pollution sources

- **TEM motorway:** Efe et al. (2022) found that NOx and CO rise with northerly winds at the Kağıthane station. The paper points to the TEM motorway and the Hasdal–Okmeydanı junction as possible sources ([Springer](https://link.springer.com/article/10.1007/s11869-022-01184-1)). A measurement study specific to the Ayazağa/Maslak junction was **not found**.
- **Traffic share:** Birinci et al. (2026) estimated the traffic contribution to NOx along the FSM Bridge corridor at about 20%; wind speed was the strongest causal driver of NOx ([MDPI](https://www.mdpi.com/2073-4433/17/6/591)).
- **Büyükdere Avenue:** no peer-reviewed traffic–pollution study was **found**. Usable data: İBB hourly traffic density (vehicle count and speed per geohash) and daily sensor counts (since 2016) ([hourly](https://data.ibb.gov.tr/dataset/hourly-traffic-density-data-set), [daily](https://data.ibb.gov.tr/dataset/gunluk-arac-sayimi)). The RTMS sensors of the İBB Traffic Management Centre produce 2-minute data; the Barbaros Street paper obtained this data from İBB.
- **Emission inventory:** Markakis et al. (2012) prepared a high-resolution, GIS-based emission inventory for Istanbul (APR 3:112–125, [doi:10.5094/apr.2012.011](https://doi.org/10.5094/apr.2012.011)). It could be the basis of an emission layer in the digital twin.
- **Heating/cooling emissions of the Maslak office buildings:** no specific study was **found**.

## 4. Topography and meteorology

- **Wind (computed for this study):** data from the Open-Meteo reanalysis archive, hourly 10 m wind 2021–2025; nearest grid point 41.09 N, 29.06 E, 109 m. Mean speed 3.6 m/s.
  - Annual: NE 43.1%, SW 16.8%, N 16.0%.
  - Winter (Dec–Feb): SW 26.6%, NE 24.0%.
  - Summer (Jun–Aug): NE 65.5%.
  - This is reanalysis data, not a station measurement. It cannot resolve valley and ridge effects; it should be validated with İTÜ Observation Park or Turkish State Meteorological Service (MGM) data.
- **Kağıthane valley:** has conditions unfavourable for dispersion, and the station with the highest PM10, SO2 and CO means is here (Efe et al. 2022).
- **Urban–forest contrast precedent:** Toros (2000, İTÜ PhD thesis) compared precipitation chemistry at the İTÜ Maslak campus (urban) and the forest research site at Bahçeköy (Belgrad Forest). 31% of precipitation came from WSW and 24% from NNW; SO4²⁻ and NO3⁻ loads were highest in SSW precipitation ([PDF](https://web.itu.edu.tr/~toros/yayinlar/dktr.pdf)).
- **Missing boundary-layer measurements:** the MGM network does not measure planetary boundary-layer height (PBLH), and the nearest radiosonde is at Kartal (Barbaros Street paper).
- No study was **found** that directly examines the effect of Ayazağa–Maslak topography, the Belgrad Forest or Bosphorus winds on pollutant dispersion.
- **Sources of prevailing-wind data:**
  - MGM: Sarıyer (Kireçburnu) station and the Şişli automatic weather station (AWS). Station numbers could **not be verified**.
  - İTÜ Meteorological Observation Park.
  - Open-Meteo / ERA5 reanalysis.

## 5. Academic precedents

1. Efe B., Öztaner Y.B., Deniz A., Ünal A. (2022). *Analysis of air pollutants in Kagithane valley and Istanbul Metropolitan Area*. Air Quality, Atmosphere & Health 15:1027–1041. [doi:10.1007/s11869-022-01184-1](https://doi.org/10.1007/s11869-022-01184-1)
   - 2010–2013, 11 stations, cluster analysis. Kağıthane forms a separate cluster; the TEM motorway is identified as a NOx/CO source.
2. Birinci E., Özdemir H., Özdemir E., Deniz A., Khan J. (2026). *Part A: …Street-Scale Air Quality Modeling in Barbaros Street, Beşiktaş*. Atmosphere 17(7):681. [doi:10.3390/atmos17070681](https://doi.org/10.3390/atmos17070681)
   - 2016–2023; Beşiktaş station, Şişli AWS, ERA5 PBLH, İBB RTMS traffic data.
   - Preparation for the OSPM model; Part B not yet published.
   - Its data infrastructure is the closest methodological precedent for a digital-twin paper.
3. Birinci E., Özdemir H., Deniz A. (2026). *Multi-Method Explainable AI Framework…Bosphorus Bridge Corridor*. Atmosphere 17(6):591. [doi:10.3390/atmos17060591](https://doi.org/10.3390/atmos17060591)
   - Hourly data 2022–2023. A CatBoost model reaches R² = 0.876 for PM2.5.
   - Traffic contribution to NOx ≈20%.
4. Özdemir E.T., Birinci E., Deniz A. (2024). *Multi-source observations on the effect of atmospheric blocking on air quality in İstanbul*. Environmental Monitoring and Assessment 196:698. [doi:10.1007/s10661-024-12873-y](https://doi.org/10.1007/s10661-024-12873-y)
   - 16 stations, ERA5 and ceilometer data.
   - During blocking, PM10 rose to 572.8 µg/m³ and PM2.5 to 254.2 µg/m³.
5. Birinci E., Özdemir E., Deniz A., Plocoste T. (2025). *Assessment of chaotic features for PM10 concentrations in İstanbul*. Nonlinear Dynamics 113:23577–23594. [doi:10.1007/s11071-025-11328-4](https://doi.org/10.1007/s11071-025-11328-4)
6. Çapraz Ö., Deniz A. (2021). *PM10 and PM2.5 concentrations during a Saharan dust episode in Istanbul*. Air Quality, Atmosphere & Health 14:109–116. [doi:10.1007/s11869-020-00917-4](https://doi.org/10.1007/s11869-020-00917-4)
7. Im U. et al. (2013). *Analysis of surface ozone and nitrogen oxides at urban, semi-rural and rural sites in Istanbul*. Science of the Total Environment 443:920–931. [doi:10.1016/j.scitotenv.2012.11.048](https://doi.org/10.1016/j.scitotenv.2012.11.048)
8. Im U. et al. (2010). *Study of a winter PM episode in Istanbul using the high resolution WRF/CMAQ modeling system*. Atmospheric Environment. [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S135223101000419X)
   - The model used a 2 km emission inventory.
9. Markakis K. et al. (2012). Emission inventory, Atmospheric Pollution Research 3:112–125. [doi:10.5094/apr.2012.011](https://doi.org/10.5094/apr.2012.011)
10. Toros H. (2000). Acid precipitation in Istanbul, its sources and effects (in Turkish). PhD thesis, İTÜ Graduate School of Science (advisor Prof. Dr. Orhan Şen). Compares Maslak and Bahçeköy. [PDF](https://web.itu.edu.tr/~toros/yayinlar/dktr.pdf)
11. EGU 2025 abstract: *Street-scale Air Pollution Modelling in İstanbul – The Case of Beşiktaş District*. [ADS](https://ui.adsabs.harvard.edu/abs/2025EGUGA..2716770O/abstract)

**Not found:**
- A published air-quality digital-twin study in Istanbul or at Ayazağa.
- A measurement or modelling paper specific to Ayazağa, Maslak or Sarıyer.
- A thesis on the same topic in the national thesis database (YÖK), other than Toros 2000.

**Note:** studies 2–5 come from the group of Prof. Dr. Ali Deniz in the İTÜ Department of Climate Science and Meteorological Engineering. This group could be a channel for collaboration or advice.

## 6. Data access

1. **İBB API** (no key required, [documentation](https://data.ibb.gov.tr/tr/dataset/hava-kalitesi-istasyon-olcum-sonuclari-web-servisi)):
   - Station list: `https://api.ibb.gov.tr/havakalitesi/OpenDataPortalHandler/GetAQIStations`
   - Measurements: `.../GetAQIByStationId?StationId=<GUID>&StartDate=14.09.2026%2000:00:00&EndDate=21.09.2026%2000:00:00`
   - Returns hourly concentrations and AQI, but only the fields PM10, SO2, O3, NO2 and CO; **PM2.5 is not returned**.
   - A 7-day range worked without problems. A 20-day range returned text instead of JSON, so the data should be fetched in weekly chunks.
2. **SİM** ([data download](https://sim.csb.gov.tr/STN/STN_Report/StationDataDownloadNew)):
   - Choose the station, parameter (including PM2.5, NOx, NO) and period, and download as Excel.
   - Real-time raw data is at [havaizleme.gov.tr](https://www.havaizleme.gov.tr/); validated data is updated monthly.
   - Meteorological parameters are listed in this interface, but the query returned no data for these stations.
3. **MGM:** data is requested through MEVBİS via e-Devlet ([MEVBİS](https://www.turkiye.gov.tr/mevbis-meteorolojik-veri-bilgi-satis-sunum-sistemi), [products](https://www.mgm.gov.tr/site/urunler.aspx?u=tum)).
   - There are free-data terms for institutions and universities. Data obtained free of charge cannot be shared with third parties, and citing MGM in publications is mandatory.
   - The terms for free access for an undergraduate student are **not clear**. Applying through an advisor is the safest route.
4. **Open-Meteo** (no key required):
   - Weather archive: `https://archive-api.open-meteo.com/v1/archive?latitude=41.105&longitude=29.025&start_date=2021-01-01&end_date=2025-12-31&hourly=wind_speed_10m,wind_direction_10m,temperature_2m,boundary_layer_height&wind_speed_unit=ms`
   - Air quality (CAMS model data): `https://air-quality-api.open-meteo.com/v1/air-quality?latitude=41.105&longitude=29.025&hourly=pm10,pm2_5,nitrogen_dioxide,ozone`
   - Both are model/reanalysis products; they should not replace measurements, but can serve as a background field.
5. **OpenAQ v3:** requires an API key; a request without a key returned 401 (registration at [explore.openaq.org](https://explore.openaq.org)). Whether the Istanbul stations are in OpenAQ could **not be verified**.
6. **İBB traffic:** [hourly density (geohash)](https://data.ibb.gov.tr/dataset/hourly-traffic-density-data-set), [daily vehicle counts](https://data.ibb.gov.tr/dataset/gunluk-arac-sayimi). RTMS data can be requested through a [data request](https://data.ibb.gov.tr/datarequest).
