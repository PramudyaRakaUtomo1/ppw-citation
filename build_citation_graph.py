#!/usr/bin/env python3
"""
build_citation_graph.py — Membangun Graf Sitasi Berarah (Directed Graph),
menghitung PageRank & metrik sentralitas jaringan referensi, serta menghasilkan
visualisasi graf statis (PNG) dan graf interaktif (HTML Vis.js).

Input : hasil_referensi/citation_network_data.json
Output (folder hasil_graf/):
  - peringkat_pagerank_graf.csv : Peringkat seluruh simpul (Jurnal & Referensi)
  - relasi_sitasi_graf.csv      : Daftar sisi berarah (Jurnal Asal -> Referensi)
  - ringkasan_graf.json         : Statistik graf & jejak konvergensi Power Iteration
  - graf_sitasi_referensi.png   : Gambar graf inti keterhubungan jurnal & referensi
  - graf_sitasi_interaktif.html : Visualisasi graf interaktif (bisa dibuka di browser)
"""

from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import networkx as nx


def log(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def compute_power_iteration_trace(
    DG: nx.DiGraph,
    alpha: float = 0.85,
    max_iter: int = 15,
) -> list[dict]:
    """Hitung jejak konvergensi manual Power Iteration PageRank (termasuk dangling mass)."""
    nodes = list(DG.nodes())
    N = len(nodes)
    if N == 0:
        return []

    pr = {n: 1.0 / N for n in nodes}
    trace = [{
        "Iterasi": 0,
        "Delta_Konvergensi": 1.0,
        "Simpul_Tertinggi": (DG.nodes[nodes[0]].get("title") or nodes[0])[:50],
        "Skor_Tertinggi": round(1.0 / N, 6),
    }]

    for it in range(1, max_iter + 1):
        pr_next = {}
        dangling_sum = sum(pr[n] for n in nodes if DG.out_degree(n) == 0)
        base = (1.0 - alpha) / N + (alpha * dangling_sum / N)

        for i in nodes:
            in_sum = sum(pr[j] / DG.out_degree(j) for j in DG.predecessors(i))
            pr_next[i] = base + (alpha * in_sum)

        delta = sum(abs(pr_next[n] - pr[n]) for n in nodes)
        pr = pr_next
        top_node, top_val = max(pr.items(), key=lambda item: item[1])
        top_title = DG.nodes[top_node].get("title") or top_node

        trace.append({
            "Iterasi": it,
            "Delta_Konvergensi": round(delta, 8),
            "Simpul_Tertinggi": top_title[:50] + ("..." if len(top_title) > 50 else ""),
            "Skor_Tertinggi": round(top_val, 6),
        })
        if delta < 1e-8:
            break

    return trace


def classify_node(DG: nx.DiGraph, node_id: str) -> str:
    info = DG.nodes[node_id]
    if info.get("is_crawled"):
        return "Jurnal Hasil Crawling"
    if DG.in_degree(node_id) >= 2:
        return "Referensi Ko-Sitasi (>=2 Sitasi)"
    return "Referensi Tunggal"


def render_static_graph_png(
    DG: nx.DiGraph,
    pagerank: dict[str, float],
    out_png: Path,
    max_nodes: int = 32,
) -> int:
    """Visualisasikan subgraf inti terpenting (Top PageRank + Jurnal Crawling terhubung) agar terbaca rapi."""
    ranked_nodes = [n for n, _ in sorted(pagerank.items(), key=lambda x: (x[1], DG.in_degree(x[0])), reverse=True)]

    # Ambil Top-12 simpul otoritas tertinggi (mayoritas referensi bersama)
    top_refs = [n for n in ranked_nodes if not DG.nodes[n].get("is_crawled")][:12]
    top_ref_set = set(top_refs)

    # Cari jurnal hasil crawling yang mengutip Top-12 referensi tersebut agar sisi terhubung penuh
    connected_crawled = [
        n for n in ranked_nodes
        if DG.nodes[n].get("is_crawled")
        and any(DG.has_edge(n, r) for r in top_ref_set)
    ][:18]

    core_nodes: list[str] = []
    for n in top_refs + connected_crawled:
        if n not in core_nodes:
            core_nodes.append(n)
    for n in ranked_nodes:
        if len(core_nodes) >= max_nodes:
            break
        if n not in core_nodes and DG.degree(n) > 0:
            core_nodes.append(n)

    subG = DG.subgraph(core_nodes).copy()
    if subG.number_of_nodes() == 0:
        subG = DG.copy()

    fig, ax = plt.subplots(figsize=(15, 10.5), dpi=180)
    fig.patch.set_facecolor("#faf9f7")
    ax.set_facecolor("#faf9f7")

    # Tata letak konsentris: Top otoritas di tengah, jurnal crawling di lingkaran luar
    center_nodes = [n for n in subG.nodes() if n in top_ref_set]
    outer_nodes = [n for n in subG.nodes() if n not in top_ref_set]
    if center_nodes and outer_nodes:
        pos = nx.shell_layout(subG, nlist=[center_nodes[:5], center_nodes[5:] + outer_nodes[:8], outer_nodes[8:]])
    else:
        pos = nx.spring_layout(subG, k=2.2 / max(len(subG) ** 0.5, 1), iterations=150, seed=42)

    top1_node = ranked_nodes[0] if ranked_nodes else None
    max_pr = max((pagerank.get(n, 0.0) for n in subG.nodes()), default=1.0) or 1.0

    node_list = list(subG.nodes())
    node_sizes = [450 + (pagerank[n] / max_pr) * 2300 for n in node_list]
    node_colors = []
    edge_colors_node = []

    for n in node_list:
        info = subG.nodes[n]
        if n == top1_node:
            node_colors.append("#f59e0b")
            edge_colors_node.append("#b45309")
        elif info.get("is_crawled"):
            node_colors.append("#10b981")
            edge_colors_node.append("#047857")
        elif DG.in_degree(n) >= 2:
            node_colors.append("#38bdf8")
            edge_colors_node.append("#0369a1")
        else:
            node_colors.append("#cbd5e1")
            edge_colors_node.append("#64748b")

    nx.draw_networkx_edges(
        subG,
        pos,
        ax=ax,
        width=1.15,
        alpha=0.45,
        edge_color="#475569",
        arrows=True,
        arrowsize=12,
        arrowstyle="-|>",
        connectionstyle="arc3,rad=0.12",
        node_size=node_sizes,
    )
    nx.draw_networkx_nodes(
        subG,
        pos,
        ax=ax,
        nodelist=node_list,
        node_size=node_sizes,
        node_color=node_colors,
        edgecolors=edge_colors_node,
        linewidths=1.8,
    )

    rank_lookup = {n: i for i, n in enumerate(ranked_nodes, start=1)}
    labels = {}
    for n in node_list:
        raw_title = subG.nodes[n].get("title") or n
        short_t = raw_title[:22] + ("..." if len(raw_title) > 22 else "")
        yr = subG.nodes[n].get("year") or ""
        labels[n] = f"#{rank_lookup[n]} {short_t} ({yr})"

    nx.draw_networkx_labels(
        subG,
        pos,
        labels=labels,
        ax=ax,
        font_size=7.8,
        font_family="Consolas",
        font_color="#111111",
        bbox=dict(boxstyle="round,pad=0.22", fc="#ffffff", ec="#d5d0c8", alpha=0.90),
    )

    legend_items = [
        mpatches.Patch(facecolor="#f59e0b", edgecolor="#b45309", label="Rank #1 PageRank (Referensi Paling Berpengaruh)"),
        mpatches.Patch(facecolor="#10b981", edgecolor="#047857", label="Jurnal Hasil Crawling (Scopus / WoS)"),
        mpatches.Patch(facecolor="#38bdf8", edgecolor="#0369a1", label="Referensi Bersama (>= 2 Sitasi Masuk)"),
        mpatches.Patch(facecolor="#cbd5e1", edgecolor="#64748b", label="Referensi Lainnya"),
    ]
    leg = ax.legend(handles=legend_items, loc="upper left", frameon=True, fontsize=8.5)
    leg.get_frame().set_facecolor("#ffffff")
    leg.get_frame().set_edgecolor("#d5d0c8")

    ax.set_title(
        f"Graf Berarah Jaringan Sitasi & Referensi (Subgraf Inti {subG.number_of_nodes()} Simpul dari Total {DG.number_of_nodes()} Simpul)",
        fontsize=12.5,
        fontweight="bold",
        fontfamily="Consolas",
        color="#111111",
        pad=14,
    )
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out_png, dpi=180, facecolor="#faf9f7")
    plt.close(fig)
    return subG.number_of_nodes()


def generate_interactive_vis_html(
    DG: nx.DiGraph,
    pagerank: dict[str, float],
    max_nodes: int = 120,
    height: int = 660,
) -> str:
    """Bangun HTML graf interaktif Vis.js ForceAtlas2 untuk jaringan sitasi & referensi."""
    ranked_nodes = [n for n, _ in sorted(pagerank.items(), key=lambda x: (x[1], DG.in_degree(x[0])), reverse=True)]

    if max_nodes < len(ranked_nodes):
        selected: list[str] = []
        # 1. Semua referensi bersama (>= 2 sitasi masuk)
        for n in ranked_nodes:
            if DG.in_degree(n) >= 2:
                selected.append(n)
        # 2. Semua jurnal hasil crawling
        for n in ranked_nodes:
            if n not in selected and DG.nodes[n].get("is_crawled"):
                selected.append(n)
        # 3. Isi sisa kuota dengan peringkat PageRank teratas
        for n in ranked_nodes:
            if n not in selected and len(selected) < max_nodes:
                selected.append(n)
        subG = DG.subgraph(selected).copy()
    else:
        subG = DG.copy()

    top1_node = ranked_nodes[0] if ranked_nodes else None
    rank_lookup = {n: i for i, n in enumerate(ranked_nodes, start=1)}
    max_pr = max((pagerank.get(n, 0.0) for n in subG.nodes()), default=1.0) or 1.0

    nodes_data = []
    for n in subG.nodes():
        info = subG.nodes[n]
        score = pagerank.get(n, 0.0)
        in_deg = DG.in_degree(n)
        out_deg = DG.out_degree(n)
        size = 12 + (score / max_pr) * 32

        if n == top1_node:
            bg, border = "#f59e0b", "#b45309"
        elif info.get("is_crawled"):
            bg, border = "#10b981", "#047857"
        elif in_deg >= 2:
            bg, border = "#38bdf8", "#0369a1"
        else:
            bg, border = "#cbd5e1", "#64748b"

        full_title = info.get("title") or n
        short_label = f"#{rank_lookup[n]} {full_title[:24]}" + ("..." if len(full_title) > 24 else "")
        kategori = classify_node(DG, n)

        title_html = (
            f"<div style='font-family:Consolas,monospace; font-size:12px; line-height:1.5; color:#111; max-width:340px;'>"
            f"<b>#{rank_lookup[n]} — {full_title}</b><br>"
            f"<span style='color:#0369a1; font-weight:700;'>{kategori}</span><br>"
            f"<span style='color:#555;'>Penulis: {info.get('authors', '-')}</span><br>"
            f"<span style='color:#555;'>Tahun: {info.get('year', '-')} | Jurnal: {info.get('journal', '-')}</span><br>"
            f"<span style='color:#555;'>DOI: {info.get('doi') or '-'}</span>"
            f"<hr style='margin:5px 0; border:0; border-top:1px solid #ccc;'>"
            f"<b>Skor PageRank:</b> {score:.6f} ({score * 100:.2f}%)<br>"
            f"<b>Sitasi Masuk (In-Degree):</b> {in_deg} kali<br>"
            f"<b>Referensi Keluar (Out-Degree):</b> {out_deg} referensi"
            f"</div>"
        )

        nodes_data.append({
            "id": n,
            "label": short_label,
            "size": round(size, 1),
            "color": {
                "background": bg,
                "border": border,
                "highlight": {"background": "#141425", "border": "#ffffff"},
            },
            "titleHtml": title_html,
        })

    edges_data = [
        {"id": f"e{idx}", "from": u, "to": v}
        for idx, (u, v) in enumerate(subG.edges(), start=1)
    ]

    nodes_json = json.dumps(nodes_data)
    edges_json = json.dumps(edges_data)

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Graf Berarah Sitasi & Referensi Jurnal</title>
  <script type="text/javascript" src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
  <style>
    * {{ box-sizing: border-box; font-family: 'Consolas', 'Courier New', monospace; }}
    html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; background-color: #faf9f7; overflow: hidden; }}
    #graph-wrapper {{ width: 100%; height: {height}px; background-color: #faf9f7; border: 1.5px solid #d5d0c8; border-radius: 8px; position: relative; }}
    #mynetwork {{ width: 100%; height: 100%; }}
    .graph-legend {{
      position: absolute;
      bottom: 12px;
      left: 12px;
      z-index: 100;
      background: rgba(255, 255, 255, 0.95);
      border: 1px solid #d5d0c8;
      border-radius: 6px;
      padding: 8px 12px;
      font-size: 11px;
      box-shadow: 0 1px 4px rgba(0,0,0,0.06);
    }}
    .legend-item {{ display: flex; align-items: center; margin: 3px 0; }}
    .dot {{ width: 11px; height: 11px; border-radius: 50%; display: inline-block; margin-right: 7px; }}
  </style>
</head>
<body>
  <div id="graph-wrapper">
    <div class="graph-legend">
      <div class="legend-item"><span class="dot" style="background:#f59e0b; border: 1.5px solid #b45309;"></span> <b>Rank #1 PageRank (Otoritas Tertinggi)</b></div>
      <div class="legend-item"><span class="dot" style="background:#10b981; border: 1.5px solid #047857;"></span> <b>Jurnal Hasil Crawling</b></div>
      <div class="legend-item"><span class="dot" style="background:#38bdf8; border: 1.5px solid #0369a1;"></span> <b>Referensi Ko-Sitasi (&ge;2 Sitasi Masuk)</b></div>
      <div class="legend-item"><span class="dot" style="background:#cbd5e1; border: 1.5px solid #64748b;"></span> <b>Referensi Tunggal</b></div>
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
          borderWidth: 2,
          shadow: {{ enabled: true, color: 'rgba(0,0,0,0.06)', size: 5, x: 2, y: 2 }}
        }},
        edges: {{
          arrows: {{ to: {{ enabled: true, scaleFactor: 0.7, type: 'arrow' }} }},
          color: {{ color: '#94a3b8', highlight: '#141425', hover: '#0f172a', opacity: 0.6 }},
          width: 1.2,
          hoverWidth: 2.4,
          smooth: {{ type: 'curvedCW', roundness: 0.14 }}
        }},
        physics: {{
          solver: 'forceAtlas2Based',
          forceAtlas2Based: {{ gravitationalConstant: -75, centralGravity: 0.008, springLength: 135, springConstant: 0.06, damping: 0.58 }},
          maxVelocity: 35,
          minVelocity: 0.25,
          stabilization: {{ enabled: true, iterations: 180, updateInterval: 25 }}
        }},
        interaction: {{ hover: true, tooltipDelay: 80, zoomView: true, dragView: true, dragNodes: true, navigationButtons: false }}
      }}
    );

    var highlightActive = false;
    network.on("click", function(params) {{
      if (params.nodes.length > 0) {{
        highlightActive = true;
        var selectedNode = params.nodes[0];
        var connectedNodes = network.getConnectedNodes(selectedNode);
        var connectedEdges = network.getConnectedEdges(selectedNode);
        nodes.update(rawNodes.map(function(node) {{
          if (node.id === selectedNode) return {{ id: node.id, opacity: 1.0, font: {{ color: '#000000', size: 13 }} }};
          if (connectedNodes.indexOf(node.id) !== -1) return {{ id: node.id, opacity: 0.95, font: {{ color: '#111111', size: 11 }} }};
          return {{ id: node.id, opacity: 0.15, font: {{ color: 'rgba(0,0,0,0.15)', size: 9 }} }};
        }}));
        edges.update(rawEdges.map(function(edge) {{
          if (connectedEdges.indexOf(edge.id) !== -1) return {{ id: edge.id, color: {{ color: '#141425', opacity: 0.95 }}, width: 2.4 }};
          return {{ id: edge.id, color: {{ color: '#e2e8f0', opacity: 0.08 }}, width: 0.5 }};
        }}));
      }} else if (highlightActive) {{
        highlightActive = false;
        nodes.update(rawNodes.map(function(n) {{ return {{ id: n.id, opacity: 1.0, font: {{ color: '#111111', size: 11 }} }}; }}));
        edges.update(rawEdges.map(function(e) {{ return {{ id: e.id, color: {{ color: '#94a3b8', opacity: 0.6 }}, width: 1.2 }}; }}));
      }}
    }});
  </script>
</body>
</html>"""


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    in_json = base_dir / "hasil_referensi" / "citation_network_data.json"
    out_dir = base_dir / "hasil_graf"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not in_json.exists():
        raise SystemExit(f"Data ekstraksi referensi belum ditemukan: {in_json}")

    payload = json.loads(in_json.read_text(encoding="utf-8"))
    nodes_dict = payload["nodes"]
    edges_list = payload["edges"]

    DG = nx.DiGraph()
    for nid, info in nodes_dict.items():
        DG.add_node(nid, **info)
    for e in edges_list:
        DG.add_edge(e["source_id"], e["target_id"], extraction_source=e.get("extraction_source", ""))

    log(f"Graf dibangun: {DG.number_of_nodes()} simpul, {DG.number_of_edges()} sisi berarah")

    alpha = 0.85
    pagerank = nx.pagerank(DG, alpha=alpha, max_iter=500, tol=1e-9)
    power_trace = compute_power_iteration_trace(DG, alpha=alpha, max_iter=15)

    # Susun peringkat_pagerank_graf.csv
    sorted_pr = sorted(pagerank.items(), key=lambda x: (x[1], DG.in_degree(x[0])), reverse=True)
    ranking_rows = []
    for idx, (nid, score) in enumerate(sorted_pr, start=1):
        info = DG.nodes[nid]
        ranking_rows.append({
            "Rank": idx,
            "Judul_Jurnal_atau_Referensi": info.get("title", nid),
            "Kategori_Simpul": classify_node(DG, nid),
            "PageRank": round(score, 6),
            "Persentase (%)": round(score * 100, 2),
            "Sitasi_Masuk (In-Degree)": DG.in_degree(nid),
            "Referensi_Keluar (Out-Degree)": DG.out_degree(nid),
            "Penulis": info.get("authors", "-"),
            "Tahun": info.get("year", "-"),
            "Wadah_Jurnal": info.get("journal", "-"),
            "DOI": info.get("doi", ""),
            "Sitasi_Global_OpenAlex": info.get("cited_by_global", 0),
        })

    with open(out_dir / "peringkat_pagerank_graf.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ranking_rows[0].keys()))
        w.writeheader()
        w.writerows(ranking_rows)

    # Susun relasi_sitasi_graf.csv
    edge_rows = []
    for u, v, data in DG.edges(data=True):
        edge_rows.append({
            "Jurnal_Asal (Source)": DG.nodes[u].get("title", u),
            "Referensi_Dikutip (Target)": DG.nodes[v].get("title", v),
            "PageRank_Target": round(pagerank.get(v, 0.0), 6),
            "In_Degree_Target": DG.in_degree(v),
            "Tahun_Target": DG.nodes[v].get("year", "-"),
            "DOI_Target": DG.nodes[v].get("doi", ""),
            "Sumber_Ekstraksi": data.get("extraction_source", ""),
        })
    edge_rows.sort(key=lambda r: (r["PageRank_Target"], r["In_Degree_Target"]), reverse=True)

    with open(out_dir / "relasi_sitasi_graf.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(edge_rows[0].keys()))
        w.writeheader()
        w.writerows(edge_rows)

    # Visualisasi statis & interaktif
    sub_count = render_static_graph_png(DG, pagerank, out_dir / "graf_sitasi_referensi.png", max_nodes=32)
    vis_html = generate_interactive_vis_html(DG, pagerank, max_nodes=120, height=680)
    (out_dir / "graf_sitasi_interaktif.html").write_text(vis_html, encoding="utf-8")

    # Ringkasan graf JSON
    shared_refs = sum(1 for n in DG.nodes() if not DG.nodes[n].get("is_crawled") and DG.in_degree(n) >= 2)
    crawled_cnt = sum(1 for n in DG.nodes() if DG.nodes[n].get("is_crawled"))
    summary = {
        "total_nodes": DG.number_of_nodes(),
        "total_edges": DG.number_of_edges(),
        "crawled_papers": crawled_cnt,
        "shared_references_count": shared_refs,
        "graph_density": round(nx.density(DG), 6),
        "static_subgraph_nodes": sub_count,
        "top_5_nodes": ranking_rows[:5],
        "power_trace": power_trace,
    }
    (out_dir / "ringkasan_graf.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    log("=" * 60)
    log("SELESAI PEMBANGUNAN GRAF & PAGERANK")
    log(f"  Total Simpul (Nodes)     : {DG.number_of_nodes()}")
    log(f"  Total Relasi (Edges)     : {DG.number_of_edges()}")
    log(f"  Referensi Bersama (>=2)  : {shared_refs}")
    log(f"  Top #1 PageRank          : {ranking_rows[0]['Judul_Jurnal_atau_Referensi'][:60]} ({ranking_rows[0]['PageRank']})")
    log(f"  Output graf              : {out_dir}")


if __name__ == "__main__":
    main()
