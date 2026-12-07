"""Dashboard Streamlit — Network Analysis Sitasi & Referensi Jurnal (Proposal BBC News)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

import networkx as nx
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from build_citation_graph import generate_interactive_vis_html
from bibliometric_analysis import (
    compute_co_citation_groups,
    compute_bibliographic_coupling_groups,
    generate_bibliometric_vis_html,
)


def _apply_custom_css() -> None:
    st.markdown(
        """
        <style>
            html, body, [data-testid="stAppViewContainer"], .main {
                background-color: #faf9f7 !important;
                color: #111111 !important;
                font-family: 'Consolas', 'Courier New', monospace !important;
            }
            header[data-testid="stHeader"],
            [data-testid="stHeader"],
            [data-testid="stSidebarCollapseButton"],
            [data-testid="collapsedControl"] {
                display: none !important;
                visibility: hidden !important;
                height: 0 !important;
            }
            [class*="material-symbols"],
            [data-testid="stIconMaterial"] {
                font-family: 'Material Symbols Rounded', 'Material Icons', sans-serif !important;
            }
            [data-testid="stSidebar"] {
                background-color: #f3f0ea !important;
                border-right: 1px solid #e5e0d8 !important;
            }
            [data-testid="stSidebar"] * {
                font-family: 'Consolas', 'Courier New', monospace !important;
                color: #222222 !important;
            }

            /* ── Perbaikan Inline Code & Blok Kode (Sidebar & Main) ── */
            code,
            [data-testid="stSidebar"] code {
                background-color: #e8e3da !important;
                color: #141425 !important;
                -webkit-text-fill-color: #141425 !important;
                padding: 0.12rem 0.38rem !important;
                border-radius: 4px !important;
                border: 1px solid #d5d0c8 !important;
                font-size: 0.85em !important;
            }
            [data-testid="stCode"],
            [data-testid="stCode"] pre,
            pre {
                background-color: #ffffff !important;
                color: #141425 !important;
                border: 1px solid #d5d0c8 !important;
                border-radius: 6px !important;
            }
            [data-testid="stCode"] code,
            pre code {
                background-color: transparent !important;
                border: none !important;
                color: #141425 !important;
                -webkit-text-fill-color: #141425 !important;
            }

            .block-container {
                padding-top: 2.0rem !important;
                padding-bottom: 4.0rem !important;
                max-width: 1020px !important;
                margin: 0 auto !important;
            }
            .hero { text-align: center; padding: 10px 0 0; }
            .hero-kicker {
                font-size: 0.82rem !important;
                font-weight: 700 !important;
                text-transform: uppercase !important;
                letter-spacing: 2px !important;
                color: #777777 !important;
                margin-bottom: 0.5rem !important;
            }
            .hero h1 {
                font-size: 2.05rem !important;
                font-weight: 700 !important;
                line-height: 1.3 !important;
                color: #111111 !important;
                margin-bottom: 10px !important;
            }
            .hero-subtitle {
                font-size: 0.90rem !important;
                color: #555555 !important;
                line-height: 1.6 !important;
                max-width: 860px;
                margin: 0 auto 0.5rem auto !important;
            }
            .divider {
                width: 40px;
                height: 2px;
                background: #bbb;
                margin: 20px auto 24px;
            }
            .metric-pill {
                background: #ffffff;
                border: 1px solid #dcd8d0;
                border-radius: 6px;
                padding: 0.8rem 1.1rem;
                font-size: 0.84rem;
                color: #555555;
                text-align: center;
                box-shadow: 0 1px 3px rgba(0, 0, 0, 0.02);
            }
            .metric-pill-val {
                font-size: 1.4rem;
                font-weight: 700;
                color: #111111;
                margin-top: 0.2rem;
            }

            /* ── Tombol Download CSV (Kotak Putih, Teks Gelap Kontras Tinggi) ── */
            .stDownloadButton,
            .stDownloadButton > button,
            [data-testid="stDownloadButton"] > button {
                font-family: 'Consolas', 'Courier New', monospace !important;
                background-color: #ffffff !important;
                background: #ffffff !important;
                color: #141425 !important;
                -webkit-text-fill-color: #141425 !important;
                border: 1.5px solid #d5d0c8 !important;
                border-radius: 6px !important;
                font-size: 0.88rem !important;
                font-weight: 600 !important;
                padding: 0.55rem 1.3rem !important;
                margin: 0.6rem 0 !important;
                box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04) !important;
                transition: all 0.15s ease !important;
            }
            .stDownloadButton > button *,
            [data-testid="stDownloadButton"] > button * {
                color: #141425 !important;
                -webkit-text-fill-color: #141425 !important;
                font-family: 'Consolas', 'Courier New', monospace !important;
                font-size: 0.88rem !important;
                font-weight: 600 !important;
            }
            .stDownloadButton > button:hover,
            [data-testid="stDownloadButton"] > button:hover {
                border-color: #141425 !important;
                background-color: #f4f1eb !important;
                background: #f4f1eb !important;
            }

            /* ── Styling Tab Streamlit (st.tabs) ── */
            div[data-baseweb="tab-list"] {
                gap: 0.5rem !important;
                border-bottom: 2px solid #e0ddd7 !important;
                overflow: visible !important;
                mask-image: none !important;
                -webkit-mask-image: none !important;
            }
            div[data-baseweb="tab-list"]::before,
            div[data-baseweb="tab-list"]::after,
            [data-testid="stTabs"] div[role="tablist"]::before,
            [data-testid="stTabs"] div[role="tablist"]::after,
            [data-testid="stTabs"] > div::before,
            [data-testid="stTabs"] > div::after {
                display: none !important;
                content: none !important;
                background: none !important;
                background-image: none !important;
            }
            button[data-baseweb="tab"],
            button[data-baseweb="tab"] * {
                font-family: 'Consolas', 'Courier New', monospace !important;
                color: #555555 !important;
                -webkit-text-fill-color: #555555 !important;
                font-weight: 600 !important;
                font-size: 0.84rem !important;
                background: transparent !important;
            }
            button[data-baseweb="tab"] {
                padding: 0.45rem 0.65rem !important;
            }
            button[data-baseweb="tab"][aria-selected="true"],
            button[data-baseweb="tab"][aria-selected="true"] * {
                color: #141425 !important;
                -webkit-text-fill-color: #141425 !important;
                font-weight: 700 !important;
            }
            button[data-baseweb="tab"][aria-selected="true"] {
                border-bottom: 2px solid #141425 !important;
            }

            /* ── Styling TextInput, Selectbox, Radio, Slider & Expander (Kotak Putih, Teks Hitam) ── */
            .stTextInput label p,
            .stSelectbox label p,
            .stRadio label p,
            .stSlider label p,
            [data-testid="stSlider"] label p,
            [data-testid="stSliderTickBarMin"],
            [data-testid="stSliderTickBarMax"],
            div[data-testid="stRadio"] * {
                color: #111111 !important;
                -webkit-text-fill-color: #111111 !important;
                font-family: 'Consolas', 'Courier New', monospace !important;
            }
            .stTextInput label p,
            .stSelectbox label p,
            .stRadio > label p,
            .stSlider > label p,
            [data-testid="stSlider"] > label p {
                font-weight: 700 !important;
            }
            div[data-baseweb="input"],
            div[data-baseweb="base-input"],
            div[data-baseweb="select"] > div {
                background-color: #ffffff !important;
                background: #ffffff !important;
                border: 1.5px solid #c8c3ba !important;
                border-radius: 6px !important;
                color: #111111 !important;
            }
            div[data-baseweb="input"] input,
            div[data-baseweb="select"] span,
            div[data-baseweb="select"] div {
                color: #111111 !important;
                -webkit-text-fill-color: #111111 !important;
                font-family: 'Consolas', 'Courier New', monospace !important;
            }
            [data-testid="stExpander"] {
                background-color: #ffffff !important;
                border: 1px solid #d5d0c8 !important;
                border-radius: 6px !important;
            }
            [data-testid="stExpander"] summary,
            [data-testid="stExpander"] summary p {
                color: #111111 !important;
                -webkit-text-fill-color: #111111 !important;
                font-weight: 600 !important;
            }
            [data-testid="stAlert"] {
                background-color: #f4f1eb !important;
                border: 1px solid #d5d0c8 !important;
                color: #111111 !important;
            }
            [data-testid="stAlert"] * {
                color: #111111 !important;
                -webkit-text-fill-color: #111111 !important;
            }

            div[data-testid="stVerticalBlockBorderWrapper"] {
                background: #ffffff !important;
                border: 1px solid #e0ddd7 !important;
                border-radius: 6px !important;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _read_csv_smart(path: Path) -> pd.DataFrame:
    """Baca CSV secara aman baik berpemisah koma (,) maupun titik koma (;) hasil simpan Excel."""
    first_line = ""
    with open(path, "r", encoding="utf-8-sig", errors="ignore") as f:
        first_line = f.readline()
    sep = ";" if first_line.count(";") > first_line.count(",") else ","
    return pd.read_csv(path, sep=sep, encoding="utf-8-sig")


@st.cache_data
def _load_all_data() -> dict:
    base_dir = Path(CURRENT_DIR)
    crawled_df = _read_csv_smart(base_dir / "hasil_referensi" / "jurnal_crawled.csv")
    refs_df = _read_csv_smart(base_dir / "hasil_referensi" / "referensi_per_jurnal.csv")
    ranking_df = _read_csv_smart(base_dir / "hasil_graf" / "peringkat_pagerank_graf.csv")
    edges_df = _read_csv_smart(base_dir / "hasil_graf" / "relasi_sitasi_graf.csv")
    summary = json.loads((base_dir / "hasil_graf" / "ringkasan_graf.json").read_text(encoding="utf-8"))
    net_payload = json.loads((base_dir / "hasil_referensi" / "citation_network_data.json").read_text(encoding="utf-8"))
    kw_text = (base_dir / "kata_kunci.txt").read_text(encoding="utf-8")
    png_path = base_dir / "hasil_graf" / "graf_sitasi_referensi.png"

    DG = nx.DiGraph()
    for nid, info in net_payload["nodes"].items():
        DG.add_node(nid, **info)
    for e in net_payload["edges"]:
        DG.add_edge(e["source_id"], e["target_id"])
    pagerank = nx.pagerank(DG, alpha=0.85, max_iter=500, tol=1e-9)

    return {
        "crawled_df": crawled_df,
        "refs_df": refs_df,
        "ranking_df": ranking_df,
        "edges_df": edges_df,
        "summary": summary,
        "kw_text": kw_text,
        "png_path": png_path,
        "DG": DG,
        "pagerank": pagerank,
    }


@st.cache_data
def _compute_bibliometric_cached(
    _DG: nx.DiGraph,
    mode: str,
    k: int,
    scope: str,
    min_val: int,
) -> tuple[pd.DataFrame, str, int, int]:
    if mode == "cocitation":
        df, G_bib = compute_co_citation_groups(_DG, k=k, min_freq=min_val)
    else:
        df, G_bib = compute_bibliographic_coupling_groups(_DG, k=k, scope=scope, min_shared=min_val)
    html_str = generate_bibliometric_vis_html(G_bib, mode=mode, k=k, height=540)
    return df, html_str, G_bib.number_of_nodes(), G_bib.number_of_edges()


@st.cache_data
def _compute_top_bib_summary(_DG: nx.DiGraph) -> tuple[int, int]:
    """Hitung ringkasan jumlah pasangan Ko-Sitasi (>=2) dan Bibliographic Coupling (>=2)."""
    df_cocit, _ = compute_co_citation_groups(_DG, k=2, min_freq=2)
    df_bib, _ = compute_bibliographic_coupling_groups(_DG, k=2, scope="all", min_shared=2)
    return len(df_cocit), len(df_bib)


def main() -> None:
    st.set_page_config(
        page_title="Tugas Jurnal — Network Analysis Referensi (Proposal BBC News)",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _apply_custom_css()

    data = _load_all_data()
    crawled_df = data["crawled_df"]
    refs_df = data["refs_df"]
    ranking_df = data["ranking_df"]
    edges_df = data["edges_df"]
    summary = data["summary"]
    DG = data["DG"]
    pagerank = data["pagerank"]

    with st.sidebar:
        st.markdown(
            "**Kata Kunci:**\n"
            "- Klasifikasi Teks\n"
            "- BBC News\n"
            "- TF-IDF\n"
            "- Support Vector Machine\n"
            "- Multinomial Naive Bayes\n"
            "- SMOTE"
        )

        st.markdown("---")
        bib_mode_label = st.radio(
            "Pilih Jenis Graf Analisis:",
            options=[
                "Ko-Sitasi (Co-Citation)",
                "Bibliographic Coupling",
                "Sitasi Berarah (Jurnal -> Referensi)",
            ],
        )

        if bib_mode_label.startswith("Sitasi Berarah"):
            mode_key = "directed"
            scope_key = "all"
            min_val = 2
            k_val = 2
            max_vis_nodes = st.slider(
                "Number of Nodes (Simpul):",
                min_value=20,
                max_value=min(250, DG.number_of_nodes()),
                value=min(100, DG.number_of_nodes()),
                step=10,
                help="Parameter Biblioshiny: membatasi jumlah simpul teratas (jurnal crawling, Ko-Sitasi terbanyak, dan PageRank tertinggi).",
            )
        else:
            max_vis_nodes = min(100, DG.number_of_nodes())
            is_cocit = bib_mode_label.startswith("Ko-Sitasi")
            mode_key = "cocitation" if is_cocit else "bibcoupling"
            if is_cocit:
                scope_key = "all"
                strength_label = "Min. Link Strength (Ko-Sitasi):"
                strength_help = "Parameter VOSviewer (Min. link strength): frekuensi minimal pasangan/kelompok referensi dikutip bersamaan."
            else:
                scope_label = st.radio(
                    "Cakupan Unit Analisis:",
                    options=["Seluruh Jaringan Graf (Top 38 Penyitasi)", "Hanya 24 Jurnal Hasil Crawling"],
                )
                scope_key = "all" if scope_label.startswith("Seluruh") else "crawled"
                strength_label = "Min. Link Strength (Coupling):"
                strength_help = "Parameter VOSviewer (Min. link strength): jumlah minimal referensi sama yang dikutip oleh jurnal."

            min_val = st.slider(
                strength_label,
                min_value=1,
                max_value=4,
                value=2,
                step=1,
                help=strength_help,
            )
            k_val = st.slider(
                "Orde Relasi (k-Tuple):",
                min_value=2,
                max_value=5,
                value=2,
                step=1,
                help="Jumlah item dalam satu relasi (k=2 pasangan standar VOSviewer/Biblioshiny; k=3..5 untuk kelompok lebih besar).",
            )

    st.markdown(
        """
        <div class="hero">
            <div class="hero-kicker">PPW - Citation and Bibliographic</div>
            <h1>Sitasi dan Referensi BBC News</h1>
            <p class="hero-subtitle">
                Crawling Scopus &amp; Web of Science berdasarkan kata kunci, ekstraksi daftar referensi per jurnal, serta analisis graf &amp; PageRank.
            </p>
            <div class="divider"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cocit_pair_cnt, bib_pair_cnt = _compute_top_bib_summary(DG)
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        st.markdown(
            f"""<div class="metric-pill">Jurnal Crawling<div class="metric-pill-val">{summary['crawled_papers']}</div></div>""",
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            f"""<div class="metric-pill">Total Simpul<div class="metric-pill-val">{summary['total_nodes']}</div></div>""",
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            f"""<div class="metric-pill">Total Sitasi<div class="metric-pill-val">{summary['total_edges']}</div></div>""",
            unsafe_allow_html=True,
        )
    with m4:
        st.markdown(
            f"""<div class="metric-pill">Ko-Sitasi (&ge;2)<div class="metric-pill-val">{cocit_pair_cnt}</div></div>""",
            unsafe_allow_html=True,
        )
    with m5:
        st.markdown(
            f"""<div class="metric-pill">Bib. Coupling (&ge;2)<div class="metric-pill-val">{bib_pair_cnt}</div></div>""",
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 1.5rem;'></div>", unsafe_allow_html=True)
    st.subheader("Top 15 Simpul Terpenting Berdasarkan PageRank & Sitasi Masuk")
    st.dataframe(
        ranking_df.head(15),
        hide_index=True,
        width="stretch",
        column_config={
            "PageRank": st.column_config.NumberColumn(format="%.6f"),
        },
    )

    st.markdown("<div class='divider'></div>", unsafe_allow_html=True)
    st.subheader(f"Visualisasi Graf: {bib_mode_label}")

    if mode_key == "directed":
        vis_html = generate_interactive_vis_html(DG, pagerank, max_nodes=max_vis_nodes, height=620)
        components.html(vis_html, height=640)
    else:
        bib_df, bib_vis_html, bib_nodes_cnt, bib_edges_cnt = _compute_bibliometric_cached(
            DG, mode_key, k_val, scope_key, min_val
        )

        bm1, bm2, bm3, bm4 = st.columns(4)
        with bm1:
            st.markdown(
                f"""<div class="metric-pill">Total Relasi (k-Tuple)<div class="metric-pill-val">{len(bib_df)}</div></div>""",
                unsafe_allow_html=True,
            )
        with bm2:
            st.markdown(
                f"""<div class="metric-pill">Nodes (Simpul)<div class="metric-pill-val">{bib_nodes_cnt}</div></div>""",
                unsafe_allow_html=True,
            )
        with bm3:
            st.markdown(
                f"""<div class="metric-pill">Links (Edges)<div class="metric-pill-val">{bib_edges_cnt}</div></div>""",
                unsafe_allow_html=True,
            )
        with bm4:
            st.markdown(
                f"""<div class="metric-pill">Min. Link Strength<div class="metric-pill-val">&ge; {min_val} (k={k_val})</div></div>""",
                unsafe_allow_html=True,
            )

        st.markdown("<div style='height: 0.7rem;'></div>", unsafe_allow_html=True)
        if bib_df.empty:
            st.warning(
                f"Tidak ada relasi k={k_val} yang memenuhi Min. Link Strength >= {min_val}. "
                "Turunkan nilai Min. Link Strength di sidebar (misal ke 1)."
            )
        else:
            components.html(bib_vis_html, height=580)
            with st.expander(f"Lihat Tabel Detail {bib_mode_label} (Min. Link Strength >= {min_val}, k={k_val})"):
                st.dataframe(bib_df, hide_index=True, width="stretch")
                st.download_button(
                    f"Download Hasil {mode_key.upper()} (Min={min_val}, k={k_val}) CSV",
                    data=bib_df.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"hasil_{mode_key}_min{min_val}_k{k_val}.csv",
                    mime="text/csv",
                )

    st.markdown("<div class='divider'></div>", unsafe_allow_html=True)
    tab1, tab2, tab3 = st.tabs([
        f"Jurnal Hasil Crawling ({len(crawled_df)})",
        f"Referensi per Jurnal ({len(refs_df)})",
        f"Semua Peringkat Graf ({len(ranking_df)})",
    ])

    with tab1:
        st.dataframe(crawled_df, hide_index=True, width="stretch")
        st.download_button(
            "Download Daftar Jurnal Crawling (CSV)",
            data=crawled_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="jurnal_crawled.csv",
            mime="text/csv",
        )

    with tab2:
        selected_journal = st.selectbox(
            "Filter berdasarkan Jurnal Asal:",
            options=["Semua Jurnal"] + sorted(refs_df["Judul_Jurnal_Asal"].dropna().unique().tolist()),
        )
        view_refs = refs_df if selected_journal == "Semua Jurnal" else refs_df[refs_df["Judul_Jurnal_Asal"] == selected_journal]
        st.dataframe(view_refs, hide_index=True, width="stretch")
        st.download_button(
            "Download Semua Referensi terekstrak (CSV)",
            data=refs_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="referensi_per_jurnal.csv",
            mime="text/csv",
        )

    with tab3:
        q_rank = st.text_input("Cari judul paper/referensi:", placeholder="Misal: SMOTE, Joachims, TF-IDF...")
        view_rank = ranking_df
        if q_rank.strip():
            view_rank = ranking_df[
                ranking_df["Judul_Jurnal_atau_Referensi"].str.contains(q_rank.strip(), case=False, na=False)
            ]
        st.dataframe(view_rank, hide_index=True, width="stretch")
        st.download_button(
            "Download Peringkat PageRank Lengkap (CSV)",
            data=ranking_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="peringkat_pagerank_graf.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()
