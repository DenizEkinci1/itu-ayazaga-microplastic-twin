# Ayazağa Microplastic Twin

A physics-based, literature-parameterised digital twin of airborne microplastics (≥10–20 µm) at the İTÜ Ayazağa campus (Istanbul Technical University), Istanbul. The repository has three parts:

1. **Synthetic 2025 dataset.** 9 sampling points, 4-hour blocks, April–June and October–December 2025. Details: [`DATA_CARD.md`](DATA_CARD.md); sources: [`LITERATURE.md`](LITERATURE.md).
2. **Scenario interface.** An airborne-microplastic field over a 3-D model of Ayazağa that updates as parameter sliders move. Equations, sources and the measurement design: [`PARAMETERS.md`](PARAMETERS.md); literature gaps: [`GAP_ANALYSIS.md`](GAP_ANALYSIS.md).
3. **Maslak PM10 / NO2 model.** A gradient-boosting model trained on real 2023 station data and tested on 2024, used to check the wind and stability response of the physical model. Details: [`MODEL_CARD.md`](MODEL_CARD.md).

> **No microplastic value in this repository is a measurement.** Values in the interface are model estimates: testable hypotheses to be checked against field measurements (see [`PARAMETERS.md`](PARAMETERS.md) for the validation design).

Background survey of the monitoring network, sources and data access around the campus: [`research/ayazaga_air_quality_survey.md`](research/ayazaga_air_quality_survey.md).

## Installation

Requires Python 3.12–3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

## Generating the 2025 dataset

```bash
uv run python -m twin.build
```

Outputs are written to `output/` (CSV, parquet, reports, plots). Raw inputs are cached in the repository under `data/raw/`. To download them again, run `uv run python -m twin.fetch --force`.

- `output/csv/`: standard CSV (comma separator, dot decimal, ISO timestamps).
- `output/csv_excel_tr/`: optional Turkish-locale copy for Excel (semicolon separator, comma decimal).

## Running the scenario interface

```bash
uv run python -m twin.app
```

- Opens `http://127.0.0.1:8080` in the browser. The server is reachable only from this computer and keeps no logs.
- Designed for desktop screens (≥1280 px).
- Options:
  - `--port 8765`: use another port.
  - `--server`: do not open the browser automatically.
  - `--data-dir <folder>`: use another 2025 output folder instead of `output/`.
  - `--points-file <file>`: where the edited point list is saved (default `output/ui_points.json`).
- If the 2025 outputs are missing, the interface shows an error box. The sliders still work for manual scenarios.

### Screen

- **Left panel:**
  - Day and 4-hour block selection, **Load from 2025 data**, **Reset to default**.
  - Meteorology, traffic and people sliders.
  - Six parameters that are rarely studied in the literature: vehicle speed and stop-and-go, atmospheric stability, building density, antecedent dry days, pond water→air flux, pollen false positives.
  - Sliders labelled `ASSUMPTION` use a coefficient that could not be found in the literature.
  - Sliders that differ from the loaded block turn orange.
- **Centre:** 3-D terrain, campus buildings, a 25 m colour field and columns for the sampling points. Buttons to reset the view and to show or hide buildings and points.
- **Right panel:**
  - Mean over the points: true and measured (sensor) values, with the % change from the loaded block.
  - Point table (values below the limit of detection are marked). Each row has a pencil (rename, Enter to save) and a bin (delete).
  - **+ Add point:** click on the map (the location is picked on the terrain) or type a latitude/longitude, give a name and press **Add**. At most 30 points; names must be non-empty and unique; the location must lie inside the model domain.
  - **Default 9 points:** restores the 9 sampling points defined in `params.yaml`.
  - The point list is saved to `output/ui_points.json` and loaded on the next start. Use `--points-file` for another file.
  - Source contributions: main-road tyre wear, campus vehicles, road dust, people, pond, background.

## Maslak PM10 / NO2 model (real data)

A separate, data-driven model trained on **real** hourly measurements from the İBB Maslak air-quality station (≈0.55 km south of the campus). It is not connected to the interface.

```bash
uv run python -m twin.ml
```

- Downloads and caches the inputs on first run (`uv run python -m twin.ml_data`): İBB hourly PM10/NO2 2023–2024, ERA5 meteorology (Open-Meteo), İBB hourly traffic and public holidays. The İTÜ academic calendar is recorded in `params.yaml` with its sources.
- Trains on 2023 and tests on 2024: a climatology baseline, a ridge-regression baseline and a gradient-boosting model, for PM10 (primary) and NO2 (traffic check). No lagged pollutant values are used.
- Writes the trained models and their metadata (features, training period, sha256) to `models/`, and metrics, permutation importance, partial-dependence curves and the comparison with the physical field model to [`results/maslak_model/`](results/maslak_model/report.md).
- **PM10 is a proxy for coarse airborne particles, not a microplastic measurement.** Data, features, results and limitations: [`MODEL_CARD.md`](MODEL_CARD.md).
- The models are pickled scikit-learn objects: load them only from a trusted source and with the scikit-learn version in `models/metadata.json`.

## Tests

```bash
uv run pytest
```

- `tests/test_m*.py`: 2025 dataset.
- `tests/test_field_layers.py`, `tests/test_field_model.py`: field model.
- `tests/test_app.py`: interface state.
- `tests/test_app_e2e.py`: real-browser test. Drives the local Google Chrome through playwright; no extra browser download is needed.
- `tests/test_ml_data.py`, `tests/test_ml.py`: quality of the cached Maslak data; model time split, no leakage, determinism, and agreement between the committed models and the reported metrics.
- `tests/test_language.py`: tracked text files are in English, except allowed proper names and source-side labels.

## Videos

```bash
uv run python -m twin.video
```

```bash
uv run python -m twin.flow3d
```

Details in [`DATA_CARD.md`](DATA_CARD.md) §8.

## Licence

- **Code:** [MIT](LICENSE).
- **Documentation and synthetic data** (`output/`): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Raw data** (`data/raw/`): each file stays under its source's licence (OpenStreetMap ODbL, Open-Meteo CC BY 4.0, Copernicus, İBB Open Data Licence v1.0 …). Required attribution texts: [`DATA_LICENSE.md`](DATA_LICENSE.md).
- OpenStreetMap map tiles are not in the repository; they are downloaded on first run.

## Citation

If you use this work, please cite it with the information in [`CITATION.cff`](CITATION.cff) (the "Cite this repository" button on GitHub).
