"""Modul Analisis Ko-Sitasi (Co-Citation) & Bibliographic Coupling multi-orde (k = 2, 3, 4, 5)."""

from __future__ import annotations

import json
from collections import Counter
from itertools import combinations

import networkx as nx
import pandas as pd


def compute_co_citation_groups(
    DG: nx.DiGraph,
    k: int = 2,
    min_freq: int = 2,
    top_ref_limit: int = 40,
) -> tuple[pd.DataFrame, nx.Graph]:
    """
    Hitung kelompok k referensi (k = 2, 3, 4, 5) yang dikutip bersamaan (Co-Citation).
    Mengembalikan (DataFrame hasil, Graf tak-berarah hubungan kelompok teratas).
    """
    if k < 2 or k > 5:
        raise ValueError("Nilai k harus antara 2 hingga 5.")

    citing_to_refs: dict[str, set[str]] = {}
    ref_to_citers: dict[str, set[str]] = {}
    for u, v in DG.edges():
        citing_to_refs.setdefault(u, set()).add(v)
        ref_to_citers.setdefault(v, set()).add(u)

    # Fokus pada referensi paling populer (dikutip terbanyak) agar kombinasi k=4,5 tetap cepat & bermakna
    ranked_refs = [
        r for r, citers in sorted(ref_to_citers.items(), key=lambda x: len(x[1]), reverse=True)
        if len(citers) >= min_freq
    ][:top_ref_limit]
    ranked_ref_set = set(ranked_refs)
    ref_priority = {r: i for i, r in enumerate(ranked_refs)}

    group_citers: dict[tuple[str, ...], list[str]] = {}

    for u, refs in citing_to_refs.items():
        common = [r for r in refs if r in ranked_ref_set]
        if len(common) < k:
            continue
        # Batasi per-dokumen maks 16 referensi teratas untuk menghindari ledakan kombinatorial di k=5
        if len(common) > 16:
            common = sorted(common, key=lambda r: ref_priority[r])[:16]
        common_sorted = sorted(common, key=lambda r: ref_priority[r])
        for comb in combinations(common_sorted, k):
            group_citers.setdefault(comb, []).append(u)

    # Filter berdasarkan frekuensi minimal & urutkan tertinggi
    valid_groups = [
        (comb, citers)
        for comb, citers in group_citers.items()
        if len(citers) >= min_freq
    ]
    valid_groups.sort(key=lambda item: len(item[1]), reverse=True)

    rows = []
    for idx, (comb, citers) in enumerate(valid_groups[:300], start=1):
        titles = [f"{DG.nodes[n].get('title', n)} ({DG.nodes[n].get('year', '-')})" for n in comb]
        citer_titles = [DG.nodes[c].get("title", c)[:45] for c in citers[:4]]
        if len(citers) > 4:
            citer_preview = "; ".join(citer_titles) + f" (+{len(citers) - 4} lainnya)"
        else:
            citer_preview = "; ".join(citer_titles)

        row: dict = {
            "Rank": idx,
            f"Kelompok {k} Jurnal/Referensi (Ko-Sitasi)": "  |  ".join(
                f"{DG.nodes[n].get('title', n)[:42]} ({DG.nodes[n].get('year', '-')})" for n in comb
            ),
            "Frekuensi Dikutip Bersama": len(citers),
        }
        for j_idx, t_str in enumerate(titles, start=1):
            row[f"Referensi #{j_idx}"] = t_str
        row["Contoh Paper yang Menyitasi"] = citer_preview
        rows.append(row)

    df = pd.DataFrame(rows)

    # Bangun graf tak-berarah dari kelompok teratas agar perubahan threshold 1..4 tampak jelas di graf
    G = nx.Graph()
    top_for_vis = valid_groups[:150]
    pair_weights: Counter[tuple[str, str]] = Counter()
    node_freq: Counter[str] = Counter()

    for comb, citers in top_for_vis:
        freq = len(citers)
        for n in comb:
            node_freq[n] = max(node_freq[n], freq)
            if n not in G:
                info = DG.nodes[n]
                G.add_node(
                    n,
                    title=info.get("title", n),
                    authors=info.get("authors", "-"),
                    year=info.get("year", "-"),
                    journal=info.get("journal", "-"),
                    doi=info.get("doi", ""),
                    in_degree_global=DG.in_degree(n),
                    max_group_freq=freq,
                )
        for a, b in combinations(comb, 2):
            pair = tuple(sorted((a, b)))
            pair_weights[pair] += freq

    for (a, b), w in pair_weights.items():
        G.add_edge(a, b, weight=w)

    return df, G


def compute_bibliographic_coupling_groups(
    DG: nx.DiGraph,
    k: int = 2,
    scope: str = "crawled",
    min_shared: int = 1,
    top_citer_limit: int = 38,
) -> tuple[pd.DataFrame, nx.Graph]:
    """
    Hitung kelompok k jurnal (k = 2, 3, 4, 5) yang saling terhubung melalui
    kesamaan daftar referensi (Bibliographic Coupling).
    scope: 'crawled' (hanya 24 jurnal hasil crawling) atau 'all' (seluruh penyitasi di graf).
    """
    if k < 2 or k > 5:
        raise ValueError("Nilai k harus antara 2 hingga 5.")

    citing_to_refs: dict[str, set[str]] = {}
    ref_to_citers: dict[str, set[str]] = {}
    for u, v in DG.edges():
        citing_to_refs.setdefault(u, set()).add(v)
        ref_to_citers.setdefault(v, set()).add(u)

    if scope == "crawled":
        eligible_citers = [
            n for n in DG.nodes()
            if DG.nodes[n].get("is_crawled") and len(citing_to_refs.get(n, set())) > 0
        ]
    else:
        eligible_citers = [
            u for u, refs in sorted(citing_to_refs.items(), key=lambda x: len(x[1]), reverse=True)[:top_citer_limit]
        ]

    eligible_set = set(eligible_citers)
    citer_priority = {n: i for i, n in enumerate(eligible_citers)}

    # Balik dari tiap referensi: temukan semua kombinasi k jurnal yang sama-sama mengutip referensi itu
    group_shared_refs: dict[tuple[str, ...], list[str]] = {}
    for ref_id, citers in ref_to_citers.items():
        matched = sorted([c for c in citers if c in eligible_set], key=lambda c: citer_priority[c])
        if len(matched) < k:
            continue
        if len(matched) > 16:
            matched = matched[:16]
        for comb in combinations(matched, k):
            group_shared_refs.setdefault(comb, []).append(ref_id)

    valid_groups = [
        (comb, shared_refs)
        for comb, shared_refs in group_shared_refs.items()
        if len(shared_refs) >= min_shared
    ]
    valid_groups.sort(key=lambda item: len(item[1]), reverse=True)

    rows = []
    for idx, (comb, shared_refs) in enumerate(valid_groups[:300], start=1):
        titles = [f"{DG.nodes[n].get('title', n)} ({DG.nodes[n].get('year', '-')})" for n in comb]
        ref_previews = [
            f"{DG.nodes[r].get('title', r)[:40]} ({DG.nodes[r].get('year', '-')})"
            for r in shared_refs[:4]
        ]
        if len(shared_refs) > 4:
            ref_str = "; ".join(ref_previews) + f" (+{len(shared_refs) - 4} lainnya)"
        else:
            ref_str = "; ".join(ref_previews)

        row: dict = {
            "Rank": idx,
            f"Kelompok {k} Jurnal (Bibliographic Coupling)": "  |  ".join(
                f"{DG.nodes[n].get('title', n)[:38]} ({DG.nodes[n].get('year', '-')})" for n in comb
            ),
            "Jumlah Referensi Sama": len(shared_refs),
        }
        for j_idx, t_str in enumerate(titles, start=1):
            row[f"Jurnal #{j_idx}"] = t_str
        row["Referensi yang Dikutip Bersama"] = ref_str
        rows.append(row)

    df = pd.DataFrame(rows)

    # Bangun graf tak-berarah dari kelompok teratas agar perubahan threshold 1..4 tampak jelas di graf
    G = nx.Graph()
    top_for_vis = valid_groups[:150]
    pair_weights: Counter[tuple[str, str]] = Counter()

    for comb, shared_refs in top_for_vis:
        shared_cnt = len(shared_refs)
        for n in comb:
            if n not in G:
                info = DG.nodes[n]
                G.add_node(
                    n,
                    title=info.get("title", n),
                    authors=info.get("authors", "-"),
                    year=info.get("year", "-"),
                    journal=info.get("journal", "-"),
                    doi=info.get("doi", ""),
                    out_degree_refs=len(citing_to_refs.get(n, set())),
                    is_crawled=bool(info.get("is_crawled")),
                    max_shared=shared_cnt,
                )
        for a, b in combinations(comb, 2):
            pair = tuple(sorted((a, b)))
            pair_weights[pair] = max(pair_weights[pair], shared_cnt)

    for (a, b), w in pair_weights.items():
        G.add_edge(a, b, weight=w)

    return df, G


def generate_bibliometric_vis_html(
    G: nx.Graph,
    mode: str = "cocitation",
    k: int = 2,
    height: int = 540,
) -> str:
    """Bangun visualisasi graf tak-berarah Vis.js untuk Ko-Sitasi atau Bibliographic Coupling."""
    if G.number_of_nodes() == 0:
        return "<div style='padding:2rem;text-align:center;font-family:Consolas,monospace;'>Tidak ada kelompok yang memenuhi filter untuk divisualisasikan.</div>"

    deg_dict = dict(G.degree(weight="weight"))
    max_deg = max(deg_dict.values(), default=1) or 1
    ranked = sorted(deg_dict.items(), key=lambda x: x[1], reverse=True)
    top1_id = ranked[0][0] if ranked else None
    top5_set = {n for n, _ in ranked[:5]}

    nodes_data = []
    for n in G.nodes():
        info = G.nodes[n]
        w_deg = deg_dict.get(n, 1)
        size = 13 + (w_deg / max_deg) * 26

        if n == top1_id:
            bg, border = "#f59e0b", "#b45309"
        elif n in top5_set:
            bg, border = "#38bdf8", "#0369a1"
        elif info.get("is_crawled"):
            bg, border = "#10b981", "#047857"
        else:
            bg, border = "#cbd5e1", "#64748b"

        full_title = info.get("title", n)
        short_label = f"{full_title[:24]}..." if len(full_title) > 24 else full_title
        mode_label = "Ko-Sitasi" if mode == "cocitation" else "Bibliographic Coupling"

        tooltip = (
            f"<div style='font-family:Consolas,monospace; font-size:12px; line-height:1.5; color:#111; max-width:330px;'>"
            f"<b>{full_title}</b><br>"
            f"<span style='color:#555;'>Penulis: {info.get('authors', '-')}</span><br>"
            f"<span style='color:#555;'>Tahun: {info.get('year', '-')} | Jurnal: {info.get('journal', '-')}</span>"
            f"<hr style='margin:4px 0; border:0; border-top:1px solid #ccc;'>"
            f"<b>Mode:</b> {mode_label} (Orde k = {k})<br>"
            f"<b>Koneksi Simpul di Graf Ini:</b> {G.degree(n)} jurnal terhubung<br>"
            f"<b>Total Bobot Keterhubungan:</b> {w_deg}"
            f"</div>"
        )

        nodes_data.append({
            "id": n,
            "label": short_label,
            "size": round(size, 1),
            "color": {"background": bg, "border": border, "highlight": {"background": "#141425", "border": "#ffffff"}},
            "titleHtml": tooltip,
        })

    max_w = max((d.get("weight", 1) for _, _, d in G.edges(data=True)), default=1) or 1
    edges_data = []
    for idx, (u, v, d) in enumerate(G.edges(data=True), start=1):
        w = d.get("weight", 1)
        width = 1.0 + (w / max_w) * 4.0
        edges_data.append({
            "id": f"e{idx}",
            "from": u,
            "to": v,
            "width": round(width, 2),
            "title": f"Kekuatan relasi bersama: {w}",
        })

    nodes_json = json.dumps(nodes_data)
    edges_json = json.dumps(edges_data)

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <script type="text/javascript" src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
  <style>
    * {{ box-sizing: border-box; font-family: 'Consolas', 'Courier New', monospace; }}
    html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; background-color: #faf9f7; overflow: hidden; }}
    #graph-wrapper {{ width: 100%; height: {height}px; background-color: #faf9f7; border: 1.5px solid #d5d0c8; border-radius: 8px; position: relative; }}
    #mynetwork {{ width: 100%; height: 100%; }}
    .graph-legend {{
      position: absolute; bottom: 10px; left: 10px; z-index: 100;
      background: rgba(255, 255, 255, 0.95); border: 1px solid #d5d0c8;
      border-radius: 6px; padding: 7px 11px; font-size: 11px;
    }}
    .legend-item {{ display: flex; align-items: center; margin: 2px 0; }}
    .dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; margin-right: 6px; }}
  </style>
</head>
<body>
  <div id="graph-wrapper">
    <div class="graph-legend">
      <div class="legend-item"><span class="dot" style="background:#f59e0b; border: 1.5px solid #b45309;"></span> <b>Pusat Klaster #1 (Bobot Terkuat)</b></div>
      <div class="legend-item"><span class="dot" style="background:#38bdf8; border: 1.5px solid #0369a1;"></span> <b>Top 5 Simpul Utama (k = {k})</b></div>
      <div class="legend-item"><span class="dot" style="background:#cbd5e1; border: 1.5px solid #64748b;"></span> <b>Anggota Klaster Lainnya</b></div>
    </div>
    <div id="mynetwork"></div>
  </div>
  <script type="text/javascript">
    var rawNodes = {nodes_json};
    var rawEdges = {edges_json};
    rawNodes.forEach(function(node) {{
      if (node.titleHtml) {{
        var el = document.createElement("div");
        el.innerHTML = node.titleHtml;
        node.title = el;
      }}
    }});
    var nodes = new vis.DataSet(rawNodes);
    var edges = new vis.DataSet(rawEdges);
    var network = new vis.Network(
      document.getElementById('mynetwork'),
      {{ nodes: nodes, edges: edges }},
      {{
        nodes: {{
          shape: 'dot',
          font: {{ face: 'Consolas, Courier New, monospace', size: 11, color: '#111111', strokeWidth: 2.5, strokeColor: '#ffffff' }},
          borderWidth: 2
        }},
        edges: {{
          arrows: {{ to: {{ enabled: false }} }},
          color: {{ color: '#64748b', highlight: '#141425', hover: '#0f172a', opacity: 0.65 }},
          smooth: {{ type: 'continuous' }}
        }},
        physics: {{
          solver: 'forceAtlas2Based',
          forceAtlas2Based: {{ gravitationalConstant: -65, centralGravity: 0.01, springLength: 120, springConstant: 0.07, damping: 0.6 }},
          stabilization: {{ enabled: true, iterations: 160 }}
        }},
        interaction: {{ hover: true, tooltipDelay: 80, zoomView: true, dragView: true, dragNodes: true }}
      }}
    );
    var highlightActive = false;
    network.on("click", function(params) {{
      if (params.nodes.length > 0) {{
        highlightActive = true;
        var sel = params.nodes[0];
        var cn = network.getConnectedNodes(sel);
        var ce = network.getConnectedEdges(sel);
        nodes.update(rawNodes.map(function(n) {{
          if (n.id === sel || cn.indexOf(n.id) !== -1) return {{ id: n.id, opacity: 1.0 }};
          return {{ id: n.id, opacity: 0.15 }};
        }}));
        edges.update(rawEdges.map(function(e) {{
          if (ce.indexOf(e.id) !== -1) return {{ id: e.id, color: {{ color: '#141425', opacity: 0.95 }} }};
          return {{ id: e.id, color: {{ color: '#e2e8f0', opacity: 0.10 }} }};
        }}));
      }} else if (highlightActive) {{
        highlightActive = false;
        nodes.update(rawNodes.map(function(n) {{ return {{ id: n.id, opacity: 1.0 }}; }}));
        edges.update(rawEdges.map(function(e) {{ return {{ id: e.id, color: {{ color: '#64748b', opacity: 0.65 }} }}; }}));
      }}
    }});
  </script>
</body>
</html>"""
