"""Streamlit dashboard: browse saved runs, upload metrics.csv or run a new simulation.

Run with: ``streamlit run app.py``
"""

from dataclasses import fields
import json
from pathlib import Path
import time

import streamlit as st

from src import charts
from src.config import SimulationConfig

ROOT = Path(__file__).resolve().parent
RUNS_ROOT = ROOT / "data" / "runs"
DEFAULT_CONFIG = ROOT / "configs" / "default.json"

SOURCE_SAVED = "Zapisany przebieg"
SOURCE_UPLOAD = "Wgraj metrics.csv"
SOURCE_NEW = "Nowa symulacja"

PARAMETER_LABELS = {
    "population": "Populacja",
    "initial_infected": "Początkowo zakaźni (I)",
    "initial_exposed": "Początkowo zakażeni (E)",
    "days": "Liczba dni",
    "latent_hours": "Latencja [h]",
    "infectious_hours": "Czas zakaźności [h]",
    "contacts_per_day": "Kontakty na dobę",
    "transmission_probability": "Prawdopodobieństwo transmisji",
    "seed": "Seed",
}


def default_config() -> SimulationConfig:
    try:
        return SimulationConfig.from_json(DEFAULT_CONFIG)
    except (OSError, ValueError, TypeError):
        return SimulationConfig()


def reset_session() -> None:
    for key in list(st.session_state):
        del st.session_state[key]


def run_simulation(config: SimulationConfig, save: bool) -> None:
    from src.model import EpidemicModel
    from src.results import save_results

    start = time.perf_counter()
    model = EpidemicModel(config)
    history = model.run()
    elapsed = time.perf_counter() - start
    output = None
    if save:
        output = save_results(
            history, config, RUNS_ROOT, elapsed,
            components={"city": type(model.city).__name__, "policy": type(model.policy).__name__, "behavior": type(model.behavior).__name__},
        )
    st.session_state["sim_history"] = charts.validate_metrics(history)
    st.session_state["sim_config"] = config.to_dict()
    st.session_state["sim_label"] = output.name if output else f"Niezapisany przebieg (seed={config.seed})"
    st.session_state["sim_elapsed"] = elapsed


def simulation_form() -> None:
    base = default_config()
    with st.sidebar.form("simulation"):
        st.caption("Zmiana pól nie uruchamia symulacji — dopiero przycisk.")
        values = {}
        for field in fields(SimulationConfig):
            value = getattr(base, field.name)
            label = PARAMETER_LABELS.get(field.name, field.name)
            if field.name == "transmission_probability":
                values[field.name] = st.number_input(label, 0.0, 1.0, float(value), step=0.01, format="%.3f")
            elif isinstance(value, float):
                values[field.name] = st.number_input(label, 0.0, value=float(value), step=1.0)
            else:
                minimum = 0 if field.name in ("initial_infected", "initial_exposed", "seed") else 1
                values[field.name] = st.number_input(label, minimum, value=int(value), step=1)
        save = st.checkbox("Zapisz wyniki w data/runs", value=False)
        submitted = st.form_submit_button("Uruchom symulację", type="primary")
    if submitted:
        try:
            config = SimulationConfig(**values)
        except ValueError as error:
            st.sidebar.error(f"Niepoprawne parametry: {error}")
            return
        with st.spinner("Trwa symulacja…"):
            run_simulation(config, save)


def select_source():
    """Return (history, label, config, summary) for the chosen source, or None."""
    source = st.sidebar.radio("Źródło danych", (SOURCE_SAVED, SOURCE_UPLOAD, SOURCE_NEW), key="source")

    if source == SOURCE_SAVED:
        runs = charts.list_runs(RUNS_ROOT)
        if not runs:
            st.info("Brak zapisanych przebiegów w `data/runs`. Uruchom `python main.py` albo wybierz „Nowa symulacja”.")
            return None
        run = st.sidebar.selectbox(
            "Przebieg", runs, format_func=lambda path: str(path.relative_to(RUNS_ROOT)), key="run",
        )
        history = charts.load_metrics(run / "metrics.csv")
        return history, run.name, charts.read_json(run / "config.json"), charts.read_json(run / "metadata.json")

    if source == SOURCE_UPLOAD:
        upload = st.sidebar.file_uploader("Plik metrics.csv", type="csv", key="upload")
        if upload is None:
            st.info("Wgraj plik `metrics.csv` z katalogu przebiegu.")
            return None
        return charts.load_metrics(upload.getvalue()), upload.name, None, None

    simulation_form()
    if "sim_history" not in st.session_state:
        st.info("Ustaw parametry w panelu bocznym i kliknij „Uruchom symulację”.")
        return None
    metadata = {"simulation_seconds": st.session_state["sim_elapsed"]}
    return st.session_state["sim_history"], st.session_state["sim_label"], st.session_state["sim_config"], metadata


def show_metrics(history) -> None:
    summary = charts.summary_metrics(history)
    columns = st.columns(5)
    columns[0].metric("Populacja", summary["population"])
    columns[1].metric("Dni symulacji", f"{summary['simulated_days']:g}")
    columns[2].metric("Szczyt I", summary["peak_infectious"], help=f"Dzień {summary['peak_day']:.2f}")
    columns[3].metric("Łącznie zakażonych", summary["cumulative_infections"], help="Z początkowymi E/I")
    columns[4].metric("Odsetek zakażonych", f"{summary['attack_rate']:.1%}")
    final = summary["final_states"]
    st.caption(
        f"Szczyt I w dniu {summary['peak_day']:.2f}. Stan końcowy: "
        + " | ".join(f"{state}={final[state]}" for state in charts.STATES)
        + f". Nowe zakażenia w trakcie przebiegu: {summary['new_infections']}."
    )


def chart_with_download(figure, name: str, key: str) -> None:
    st.pyplot(figure, clear_figure=False)
    st.download_button("Pobierz PNG", charts.figure_png(figure), file_name=f"{name}.png", mime="image/png", key=key)


def main() -> None:
    st.set_page_config(page_title="Symulacja epidemii — dashboard", layout="wide")
    st.title("Symulacja epidemii SEIR — dashboard")
    st.sidebar.button("Reset", on_click=reset_session, help="Wyczyść wybory i wynik bieżącej symulacji.")

    try:
        selected = select_source()
    except ValueError as error:
        st.error(str(error))
        return
    if selected is None:
        return
    history, label, config, metadata = selected

    resolution = st.radio("Rozdzielczość", ("Dzienna", "Godzinowa"), horizontal=True, key="resolution")
    daily = resolution == "Dzienna"
    view = charts.daily_view(history) if daily else history
    st.subheader(label)
    show_metrics(history)

    selected_states = st.multiselect(
        "Stany na wykresie", charts.STATES, default=list(charts.STATES),
        format_func=charts.STATE_LABELS.get, key="states",
    )
    tabs = st.tabs(["S/E/I/R", "Nowe zakażenia", "Łącznie zakażeni", "Mnożniki kontaktów", "Dane i eksport"])
    with tabs[0]:
        chart_with_download(charts.seir_figure(view, daily=daily, states=tuple(selected_states)), "seir", "png_seir")
    with tabs[1]:
        chart_with_download(charts.new_infections_figure(view, daily=daily), "new_infections", "png_new")
    with tabs[2]:
        chart_with_download(charts.cumulative_figure(view, daily=daily), "cumulative_infections", "png_cumulative")
    with tabs[3]:
        figure = charts.multipliers_figure(view, daily=daily)
        if figure is None:
            st.info("Plik nie zawiera kolumn mnożników kontaktów.")
        else:
            if "policy_name" in history.columns:
                st.caption("Polityki w przebiegu: " + ", ".join(history["policy_name"].astype(str).unique()))
            chart_with_download(figure, "contact_multipliers", "png_multipliers")
    with tabs[4]:
        suffix = "daily" if daily else "hourly"
        st.download_button(
            f"Pobierz CSV ({resolution.lower()})", view.to_csv(index=False).encode("utf-8"),
            file_name=f"metrics_{suffix}.csv", mime="text/csv", key="csv",
        )
        st.download_button(
            "Pobierz podsumowanie JSON",
            json.dumps(charts.summary_metrics(history), ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="summary.json", mime="application/json", key="summary",
        )
        st.dataframe(view, hide_index=True, width="stretch")
        if config:
            with st.expander("Konfiguracja"):
                st.json(config)
        if metadata:
            with st.expander("Metadane"):
                st.json(metadata)


main()
