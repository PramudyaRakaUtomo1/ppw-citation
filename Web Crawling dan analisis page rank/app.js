const form = document.querySelector("#crawl-form");
const crawlButton = document.querySelector("#crawl-button");
const crawlStatus = document.querySelector("#crawl-status");
const errorMessage = document.querySelector("#error-message");
const progressTrack = document.querySelector(".progress-track");
const progressBar = document.querySelector("#progress-bar");
const graph = document.querySelector("#graph");
const graphStage = document.querySelector(".graph-stage");
const zoomControls = document.querySelector("#zoom-controls");
const zoomLevel = document.querySelector("#zoom-level");
const emptyGraph = document.querySelector("#empty-graph");
const summary = document.querySelector("#rank-summary");
const exportButton = document.querySelector("#export-button");
const searchInput = document.querySelector("#search-titles");
const titlesRange = document.querySelector("#titles-range");
const importanceRange = document.querySelector("#importance-range");

const colors = ["#4c91dc", "#ff9f43", "#42bd55", "#e95858", "#a778dc", "#39b8c5", "#e977bd", "#b68770", "#aebc35"];
let graphData = { nodes: [], edges: [] };
let activeLayout = "force";
let graphLayer = null;
let zoomScale = 1;
let zoomTranslateX = 0;
let zoomTranslateY = 0;
let graphAnimationFrame = 0;
let panState = null;
const reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  errorMessage.hidden = true;
  crawlStatus.hidden = false;
  crawlButton.disabled = true;
  progressBar.style.width = "30%";
  progressTrack.classList.add("is-running");
  setStatus("Memeriksa alamat website…", "", "");

  try {
    const response = await fetch("/api/crawl", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: form.elements.url.value.trim(),
        max_depth: Number(form.elements.max_depth.value),
      }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || "Permintaan crawling gagal.");
    await pollJob(payload.job_id);
  } catch (error) {
    showError(error.message || "Terjadi kesalahan saat menghubungi server.");
    crawlButton.disabled = false;
  }
});

async function pollJob(jobId) {
  while (true) {
    const response = await fetch(`/api/status?id=${encodeURIComponent(jobId)}`, {
      cache: "no-store",
    });
    const status = await response.json();
    if (!response.ok) throw new Error(status.error || "Status crawling tidak tersedia.");

    setStatus(
      status.message,
      `${status.attempted} URL diperiksa`,
      status.current,
    );

    if (status.status === "completed") {
      progressTrack.classList.remove("is-running");
      progressBar.style.width = "100%";
      crawlButton.disabled = false;
      renderResults(status);
      return;
    }
    if (status.status === "failed") {
      throw new Error(status.message || "Crawling gagal.");
    }
    await new Promise((resolve) => window.setTimeout(resolve, 900));
  }
}

function setStatus(message, count, current) {
  document.querySelector("#status-message").textContent = message;
  document.querySelector("#status-count").textContent = count;
  document.querySelector("#current-url").textContent = current;
}

function showError(message) {
  progressTrack.classList.remove("is-running");
  crawlStatus.hidden = true;
  errorMessage.textContent = message;
  errorMessage.hidden = false;
}

function renderResults(data) {
  graphData = { nodes: data.nodes || [], edges: data.edges || [] };
  const { nodes, edges } = graphData;
  summary.hidden = false;
  zoomControls.hidden = nodes.length === 0;
  document.querySelector("#page-count").textContent = String(nodes.length);
  document.querySelector("#edge-count").textContent = String(edges.length);

  const top = nodes[0];
  document.querySelector("#top-page").textContent = top ? shortHost(top.url) : "—";
  document.querySelector("#top-score").textContent = top
    ? `PageRank ${(top.rank * 100).toFixed(2)}%`
    : "Tidak ada halaman";
  exportButton.disabled = nodes.length === 0;
  resetGraphZoom();
  renderRanking(nodes);
  renderWarnings(data.errors || []);
  renderGraph();
}

function renderRanking(nodes) {
  const panel = document.querySelector("#top-ten-panel");
  const list = document.querySelector("#top-ten-list");
  const rankedNodes = [...nodes].sort(
    (left, right) => right.rank - left.rank || left.url.localeCompare(right.url),
  );
  const topTen = rankedNodes.slice(0, 10);
  list.replaceChildren();
  panel.hidden = topTen.length === 0;
  document.querySelector("#top-ten-count").textContent =
    `${topTen.length} dari ${nodes.length} halaman`;

  topTen.forEach((node, index) => {
    const item = document.createElement("li");
    const number = document.createElement("span");
    const details = document.createElement("span");
    const title = document.createElement("a");
    const url = document.createElement("span");
    const score = document.createElement("span");

    number.className = "ranking-number";
    number.textContent = String(index + 1).padStart(2, "0");
    details.className = "ranking-details";
    title.className = "ranking-title";
    title.href = node.url;
    title.target = "_blank";
    title.rel = "noopener noreferrer";
    title.textContent = node.title;
    url.className = "ranking-url";
    url.textContent = node.url;
    score.className = "ranking-score";
    score.textContent = `${(node.rank * 100).toFixed(2)}%`;
    details.append(title, url);
    item.append(number, details, score);
    list.append(item);
  });
}

function updateGraphTransform() {
  if (!graphLayer) return;
  graphLayer.setAttribute(
    "transform",
    `translate(${zoomTranslateX} ${zoomTranslateY}) scale(${zoomScale})`,
  );
  zoomLevel.textContent = `${Math.round(zoomScale * 100)}%`;
}

function resetGraphZoom() {
  zoomScale = 1;
  zoomTranslateX = 0;
  zoomTranslateY = 0;
  updateGraphTransform();
}

function zoomAt(point, requestedScale) {
  const nextScale = Math.max(0.5, Math.min(4, requestedScale));
  const graphX = (point.x - zoomTranslateX) / zoomScale;
  const graphY = (point.y - zoomTranslateY) / zoomScale;
  zoomTranslateX = point.x - graphX * nextScale;
  zoomTranslateY = point.y - graphY * nextScale;
  zoomScale = nextScale;
  updateGraphTransform();
}

function screenToGraphPoint(clientX, clientY) {
  const matrix = graph.getScreenCTM();
  if (!matrix) return null;
  const point = graph.createSVGPoint();
  point.x = clientX;
  point.y = clientY;
  return point.matrixTransform(matrix.inverse());
}

function renderGraph() {
  stopGraphAnimation();
  const { nodes, edges } = graphData;
  graph.replaceChildren();
  graphLayer = null;
  emptyGraph.hidden = nodes.length > 0;
  zoomControls.hidden = nodes.length === 0;
  graphStage.classList.toggle("is-draggable", nodes.length > 0);
  if (!nodes.length) return;

  const positions = getPositions(nodes, edges, activeLayout);
  const maxRank = Math.max(...nodes.map((node) => node.rank), 0);
  const importanceThreshold = Number(importanceRange.value) / 100;
  const titleLimit = Number(titlesRange.value);
  const query = searchInput.value.trim().toLocaleLowerCase();
  const labeledNodes = new Set(
    [...nodes]
      .sort((left, right) => right.rank - left.rank || left.url.localeCompare(right.url))
      .slice(0, titleLimit)
      .map((node) => node.url),
  );
  const visibleNodes = new Set(
    nodes
      .filter((node) => maxRank === 0 || node.rank / maxRank >= importanceThreshold)
      .map((node) => node.url),
  );
  const visibleEdges = edges.filter(
    (edge) => visibleNodes.has(edge.source) && visibleNodes.has(edge.target),
  );

  const defs = svgElement("defs");
  const filter = svgElement("filter", { id: "node-shadow", x: "-80%", y: "-80%", width: "260%", height: "260%" });
  filter.append(svgElement("feDropShadow", {
    dx: "0", dy: "1", stdDeviation: "1.5", "flood-color": "#26332b", "flood-opacity": ".15",
  }));
  defs.append(filter);
  graphLayer = svgElement("g", { class: "graph-content" });
  graph.append(defs, graphLayer);
  const edgeViews = [];
  const nodeViews = [];
  let hoveredNodeUrl = null;
  let focusedNodeUrl = null;

  const updateInteractionHighlight = () => {
    const activeUrl = hoveredNodeUrl || focusedNodeUrl;
    const connectedNodes = new Set(activeUrl ? [activeUrl] : []);
    edgeViews.forEach(({ line, source, target }) => {
      const connected = activeUrl && (source === activeUrl || target === activeUrl);
      line.classList.toggle("is-highlighted", Boolean(connected));
      line.classList.remove("is-muted");
      if (connected) {
        connectedNodes.add(source);
        connectedNodes.add(target);
      }
    });

    nodeViews.forEach((view) => {
      const active = view.node.url === activeUrl;
      const neighbor = !active && connectedNodes.has(view.node.url);
      view.group.classList.toggle("is-hovered", active);
      view.group.classList.toggle("is-neighbor", neighbor);
      const radius = active
        ? Math.min(50, view.radius * 1.18)
        : neighbor
          ? Math.min(36, view.radius * 1.08)
          : view.radius;
      view.circle.setAttribute("r", String(radius));
      view.circle.setAttribute("fill", view.fill);
    });

    if (activeUrl) document.querySelector("#graph-tooltip").hidden = true;
  };

  for (const edge of visibleEdges) {
    const source = positions.get(edge.source);
    const target = positions.get(edge.target);
    if (!source || !target) continue;

    const line = svgElement("line", {
      x1: source.x,
      y1: source.y,
      x2: target.x,
      y2: target.y,
      class: "graph-edge",
    });
    graphLayer.append(line);
    edgeViews.push({ line, source: edge.source, target: edge.target });
  }

  for (let index = 0; index < nodes.length; index += 1) {
    const node = nodes[index];
    if (!visibleNodes.has(node.url)) continue;
    const point = positions.get(node.url);
    const match = !query
      || node.title.toLocaleLowerCase().includes(query)
      || node.url.toLocaleLowerCase().includes(query);
    const importance = maxRank ? node.rank / maxRank : 0;
    const radius = 3 + Math.sqrt(importance) * 22;
    const group = svgElement("g", {
      class: `graph-node-group${match ? "" : " is-dimmed"}`,
      tabindex: "0",
      role: "button",
      "aria-label": `${node.title}, PageRank ${(node.rank * 100).toFixed(2)}%`,
    });
    const title = svgElement("title");
    title.textContent = `${node.title} · PageRank ${(node.rank * 100).toFixed(2)}%`;
    const fill = colors[clusterFor(node.url) % colors.length];
    const circle = svgElement("circle", {
      cx: point.x,
      cy: point.y,
      r: radius,
      fill,
      class: "graph-node",
      filter: "url(#node-shadow)",
    });
    group.append(title, circle);

    const titleVisible = query ? match : labeledNodes.has(node.url);
    let label = null;
    if (titleVisible && (radius >= 15 || query)) {
      const lines = wrapNodeLabel(shortLabel(node.title, node.url));
      label = svgElement("text", {
        x: point.x,
        y: point.y - (lines.length > 1 ? 5 : 0),
        class: "graph-node-label",
      });
      label.setAttribute("text-anchor", "middle");
      label.setAttribute("dominant-baseline", "middle");
      lines.forEach((line, lineIndex) => {
        const tspan = svgElement("tspan", {
          x: point.x,
          dy: lineIndex === 0 ? 0 : 11,
        });
        tspan.textContent = line;
        label.append(tspan);
      });
      group.append(label);
    }

    const hoverLines = wrapNodeLabel(shortLabel(node.title, node.url));
    const hoverLabel = svgElement("text", {
      x: point.x,
      y: point.y - (hoverLines.length > 1 ? 5 : 0),
      class: "graph-node-hover-label",
    });
    hoverLabel.setAttribute("text-anchor", "middle");
    hoverLabel.setAttribute("dominant-baseline", "middle");
    hoverLines.forEach((line, lineIndex) => {
      const tspan = svgElement("tspan", {
        x: point.x,
        dy: lineIndex === 0 ? 0 : 11,
      });
      tspan.textContent = line;
      hoverLabel.append(tspan);
    });
    group.append(hoverLabel);

    const nodeView = { node, point, circle, label, hoverLabel, radius, fill, group, currentPoint: point };
    nodeViews.push(nodeView);
    group.addEventListener("pointerenter", () => {
      hoveredNodeUrl = node.url;
      updateInteractionHighlight();
    });
    group.addEventListener("pointerleave", () => {
      if (hoveredNodeUrl === node.url) hoveredNodeUrl = null;
      updateInteractionHighlight();
    });
    group.addEventListener("focus", () => {
      focusedNodeUrl = node.url;
      updateInteractionHighlight();
    });
    group.addEventListener("blur", () => {
      if (focusedNodeUrl === node.url) focusedNodeUrl = null;
      updateInteractionHighlight();
    });
    group.addEventListener("click", () => showNodeTooltip(node, nodeView.currentPoint));
    group.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        showNodeTooltip(node, nodeView.currentPoint);
      }
    });
    graphLayer.append(group);
  }

  updateGraphTransform();
  startGraphAnimation(nodeViews, edgeViews);
}

function stopGraphAnimation() {
  if (graphAnimationFrame) {
    window.cancelAnimationFrame(graphAnimationFrame);
    graphAnimationFrame = 0;
  }
}

function startGraphAnimation(nodeViews, edgeViews) {
  if (reducedMotionQuery.matches || document.hidden || !nodeViews.length) return;

  const startTime = performance.now();
  let lastFrame = 0;
  const animate = (timestamp) => {
    if (document.hidden || reducedMotionQuery.matches) {
      graphAnimationFrame = 0;
      return;
    }

    if (timestamp - lastFrame >= 32) {
      lastFrame = timestamp;
      const seconds = (timestamp - startTime) / 1000;
      const currentPositions = new Map();
      nodeViews.forEach((view, index) => {
        const phase = index * 2.399;
        const phaseY = phase * 0.73;
        const x = view.point.x + 8 * (Math.sin(seconds * 0.45 + phase) - Math.sin(phase));
        const y = view.point.y + 7 * (Math.cos(seconds * 0.55 + phaseY) - Math.cos(phaseY));
        view.currentPoint = { x, y };
        view.circle.setAttribute("cx", String(x));
        view.circle.setAttribute("cy", String(y));
        if (view.label) {
          view.label.setAttribute("x", String(x));
          view.label.setAttribute("y", String(y - (view.label.children.length > 1 ? 5 : 0)));
          view.label.querySelectorAll("tspan").forEach((line) => {
            line.setAttribute("x", String(x));
          });
        }
        view.hoverLabel.setAttribute(
          "x",
          String(x),
        );
        view.hoverLabel.setAttribute(
          "y",
          String(y - (view.hoverLabel.children.length > 1 ? 5 : 0)),
        );
        view.hoverLabel.querySelectorAll("tspan").forEach((line) => {
          line.setAttribute("x", String(x));
        });
        currentPositions.set(view.node.url, view.currentPoint);
      });

      edgeViews.forEach(({ line, source, target }) => {
        const sourcePoint = currentPositions.get(source);
        const targetPoint = currentPositions.get(target);
        if (!sourcePoint || !targetPoint) return;
        line.setAttribute("x1", String(sourcePoint.x));
        line.setAttribute("y1", String(sourcePoint.y));
        line.setAttribute("x2", String(targetPoint.x));
        line.setAttribute("y2", String(targetPoint.y));
      });
    }

    graphAnimationFrame = window.requestAnimationFrame(animate);
  };
  graphAnimationFrame = window.requestAnimationFrame(animate);
}

function getPositions(nodes, edges, layout) {
  if (layout === "clusters") return clusterPositions(nodes);
  if (layout === "years") return yearPositions(nodes);
  return fitPositions(forcePositions(nodes, edges), 500, 460);
}

function fitPositions(positions, targetWidth, targetHeight) {
  if (!positions.size) return positions;

  const points = [...positions.values()];
  const minX = Math.min(...points.map((point) => point.x));
  const maxX = Math.max(...points.map((point) => point.x));
  const minY = Math.min(...points.map((point) => point.y));
  const maxY = Math.max(...points.map((point) => point.y));
  const scaleX = targetWidth / Math.max(1, maxX - minX);
  const scaleY = targetHeight / Math.max(1, maxY - minY);
  const graphCenterX = (minX + maxX) / 2;
  const graphCenterY = (minY + maxY) / 2;
  const centerX = 600;
  const centerY = 435;
  return new Map(
    [...positions].map(([url, point]) => [
      url,
      {
        ...point,
        x: centerX + (point.x - graphCenterX) * scaleX,
        y: centerY + (point.y - graphCenterY) * scaleY,
      },
    ]),
  );
}

function forcePositions(nodes, edges) {
  const width = 1200;
  const height = 760;
  const centerX = width / 2;
  const centerY = height / 2 + 55;
  const radius = Math.min(width, height) * 0.34;
  const points = nodes.map((node, index) => {
    const angle = nodes.length === 1
      ? 0
      : (2 * Math.PI * index) / nodes.length - Math.PI / 2;
    return {
      node,
      x: centerX + radius * Math.cos(angle),
      y: centerY + radius * Math.sin(angle),
      vx: 0,
      vy: 0,
    };
  });
  const indices = new Map(points.map((point, index) => [point.node.url, index]));
  const links = edges
    .map((edge) => [indices.get(edge.source), indices.get(edge.target)])
    .filter(([source, target]) => source !== undefined && target !== undefined);
  const ideal = Math.max(50, Math.min(115, 690 / Math.sqrt(nodes.length)));

  for (let iteration = 0; iteration < 85; iteration += 1) {
    const cooling = 0.76 * (1 - iteration / 105) + 0.08;
    for (let left = 0; left < points.length; left += 1) {
      for (let right = left + 1; right < points.length; right += 1) {
        const dx = points[right].x - points[left].x;
        const dy = points[right].y - points[left].y;
        const distanceSquared = Math.max(dx * dx + dy * dy, 25);
        const force = (ideal * ideal) / distanceSquared;
        const inverseDistance = 1 / Math.sqrt(distanceSquared);
        const fx = dx * inverseDistance * force;
        const fy = dy * inverseDistance * force;
        points[left].vx -= fx;
        points[left].vy -= fy;
        points[right].vx += fx;
        points[right].vy += fy;
      }
    }

    for (const [sourceIndex, targetIndex] of links) {
      if (sourceIndex === targetIndex) continue;
      const source = points[sourceIndex];
      const target = points[targetIndex];
      const dx = target.x - source.x;
      const dy = target.y - source.y;
      const distance = Math.max(1, Math.sqrt(dx * dx + dy * dy));
      const force = (distance - ideal) * 0.008;
      const fx = (dx / distance) * force;
      const fy = (dy / distance) * force;
      source.vx += fx;
      source.vy += fy;
      target.vx -= fx;
      target.vy -= fy;
    }

    for (const point of points) {
      point.vx += (centerX - point.x) * 0.0015;
      point.vy += (centerY - point.y) * 0.0015;
      point.x = Math.max(90, Math.min(width - 90, point.x + point.vx * cooling));
      point.y = Math.max(100, Math.min(height - 35, point.y + point.vy * cooling));
      point.vx *= 0.82;
      point.vy *= 0.82;
    }
  }
  return new Map(points.map((point) => [point.node.url, point]));
}

function clusterPositions(nodes) {
  const width = 1200;
  const height = 760;
  const groups = new Map();
  for (const node of nodes) {
    const group = clusterFor(node.url);
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group).push(node);
  }
  const clusters = [...groups.entries()].sort((left, right) => left[0] - right[0]);
  const positions = new Map();
  const clusterRadius = Math.min(270, 125 + clusters.length * 22);
  clusters.forEach(([group, members], groupIndex) => {
    const angle = (2 * Math.PI * groupIndex) / clusters.length - Math.PI / 2;
    const centerX = width / 2 + clusterRadius * Math.cos(angle);
    const centerY = height / 2 + 45 + clusterRadius * Math.sin(angle);
    members.forEach((node, index) => {
      const angleInCluster = (2 * Math.PI * index) / members.length;
      const radius = members.length === 1 ? 0 : Math.min(92, 23 + members.length * 6);
      positions.set(node.url, {
        x: centerX + radius * Math.cos(angleInCluster),
        y: centerY + radius * Math.sin(angleInCluster),
        group,
      });
    });
  });
  return positions;
}

function yearPositions(nodes) {
  const width = 1200;
  const height = 760;
  const columns = new Map();
  for (const node of nodes) {
    const match = `${node.url} ${node.title}`.match(/\b(?:19|20)\d{2}\b/);
    const year = match ? match[0] : "Tahun tidak diketahui";
    if (!columns.has(year)) columns.set(year, []);
    columns.get(year).push(node);
  }
  const years = [...columns.keys()].sort((left, right) => left.localeCompare(right));
  const positions = new Map();
  years.forEach((year, columnIndex) => {
    const members = columns.get(year);
    const x = years.length === 1
      ? width / 2
      : 100 + (columnIndex * (width - 200)) / (years.length - 1);
    members.forEach((node, index) => {
      positions.set(node.url, {
        x,
        y: 120 + ((index + 1) * (height - 240)) / (members.length + 1),
        group: year,
      });
    });
  });
  return positions;
}

function clusterFor(value) {
  const path = new URL(value).pathname.split("/").filter(Boolean);
  const key = path[0] || new URL(value).hostname;
  let hash = 0;
  for (let index = 0; index < key.length; index += 1) {
    hash = (hash * 31 + key.charCodeAt(index)) >>> 0;
  }
  return hash % 9;
}

function svgElement(name, attributes = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attributes)) {
    element.setAttribute(key, String(value));
  }
  return element;
}

function showNodeTooltip(node, point) {
  const tooltip = document.querySelector("#graph-tooltip");
  tooltip.replaceChildren();
  const title = document.createElement("strong");
  title.textContent = node.title;
  const url = document.createElement("span");
  url.textContent = node.url;
  const score = document.createElement("span");
  score.className = "tooltip-score";
  score.textContent = `PageRank ${(node.rank * 100).toFixed(2)}%`;
  tooltip.append(title, url, score);

  const rect = graph.getBoundingClientRect();
  const x = point.x * zoomScale + zoomTranslateX;
  const y = point.y * zoomScale + zoomTranslateY;
  tooltip.style.left = `${Math.min(rect.width - 270, Math.max(12, (x / 1200) * rect.width + 12))}px`;
  tooltip.style.top = `${Math.min(rect.height - 105, Math.max(12, (y / 760) * rect.height - 30))}px`;
  tooltip.hidden = false;
}

function renderWarnings(errors) {
  const warningBox = document.querySelector("#crawl-warnings");
  const toggle = document.querySelector("#crawl-warning-toggle");
  const list = document.querySelector("#crawl-warning-list");
  list.replaceChildren();
  if (!errors.length) {
    warningBox.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    list.hidden = true;
    warningBox.classList.remove("is-expanded");
    return;
  }

  toggle.textContent = `Tautan dilewati atau bermasalah (${errors.length}) — lihat detail`;
  for (const error of errors.slice(0, 4)) {
    const item = document.createElement("li");
    item.textContent = error;
    list.append(item);
  }
  if (errors.length > 4) {
    const remainder = document.createElement("li");
    remainder.textContent = `${errors.length - 4} catatan lainnya tidak ditampilkan.`;
    list.append(remainder);
  }
  toggle.setAttribute("aria-expanded", "false");
  list.hidden = true;
  warningBox.classList.remove("is-expanded");
  toggle.onclick = () => {
    const expanded = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(expanded));
    list.hidden = !expanded;
    warningBox.classList.toggle("is-expanded", expanded);
  };
  warningBox.hidden = false;
}

function shortHost(value) {
  try {
    return new URL(value).hostname;
  } catch {
    return value;
  }
}

function shortLabel(title, value) {
  const label = title === value ? shortHost(value) : title;
  return label.length > 38 ? `${label.slice(0, 35)}…` : label;
}

function wrapNodeLabel(value) {
  const words = value.split(/\s+/);
  const lines = [];
  let line = "";
  for (const word of words) {
    if (line && `${line} ${word}`.length > 18) {
      lines.push(line);
      line = word;
    } else {
      line = line ? `${line} ${word}` : word;
    }
  }
  if (line) lines.push(line);
  if (lines.length <= 2) return lines;
  lines[1] = `${lines[1].slice(0, 15)}…`;
  return lines.slice(0, 2);
}

function exportGexf() {
  if (!graphData.nodes.length) return;
  const escapeXml = (value) => String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&apos;");
  const nodes = graphData.nodes.map((node, index) =>
    `<node id="${index}" label="${escapeXml(node.title)}"><attvalues><attvalue for="url" value="${escapeXml(node.url)}"/><attvalue for="pagerank" value="${node.rank}"/></attvalues></node>`,
  );
  const ids = new Map(graphData.nodes.map((node, index) => [node.url, index]));
  const edges = graphData.edges
    .filter((edge) => ids.has(edge.source) && ids.has(edge.target))
    .map((edge, index) =>
      `<edge id="${index}" source="${ids.get(edge.source)}" target="${ids.get(edge.target)}"/>`,
    );
  const gexf = `<?xml version="1.0" encoding="UTF-8"?><gexf xmlns="http://www.gexf.net/1.3" version="1.3"><graph mode="static" defaultedgetype="directed"><attributes class="node"><attribute id="url" title="URL" type="string"/><attribute id="pagerank" title="PageRank" type="double"/></attributes><nodes>${nodes.join("")}</nodes><edges>${edges.join("")}</edges></graph></gexf>`;
  const link = document.createElement("a");
  const downloadUrl = URL.createObjectURL(new Blob([gexf], { type: "application/gexf+xml;charset=utf-8" }));
  link.href = downloadUrl;
  link.download = "webrank-graph.gexf";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
}

document.querySelectorAll(".layout-button").forEach((button) => {
  button.addEventListener("click", () => {
    activeLayout = button.dataset.layout;
    document.querySelectorAll(".layout-button").forEach((item) => {
      item.classList.toggle("active", item === button);
      item.setAttribute("aria-pressed", item === button ? "true" : "false");
    });
    document.querySelector("#graph-tooltip").hidden = true;
    renderGraph();
  });
});

searchInput.addEventListener("input", renderGraph);
titlesRange.addEventListener("input", renderGraph);
importanceRange.addEventListener("input", renderGraph);
exportButton.addEventListener("click", exportGexf);

graph.addEventListener("wheel", (event) => {
  if (!graphLayer) return;
  event.preventDefault();
  const point = screenToGraphPoint(event.clientX, event.clientY);
  if (!point) return;
  const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12;
  zoomAt(point, zoomScale * factor);
}, { passive: false });

graph.addEventListener("pointerdown", (event) => {
  if (!graphLayer || (event.button !== 0 && event.pointerType !== "touch")) return;
  if (event.target.closest?.(".graph-node-group")) return;
  const point = screenToGraphPoint(event.clientX, event.clientY);
  if (!point) return;
  panState = { pointerId: event.pointerId, point, x: zoomTranslateX, y: zoomTranslateY };
  graph.setPointerCapture(event.pointerId);
  graphStage.classList.add("is-panning");
});

graph.addEventListener("pointermove", (event) => {
  if (!panState || panState.pointerId !== event.pointerId) return;
  const point = screenToGraphPoint(event.clientX, event.clientY);
  if (!point) return;
  zoomTranslateX = panState.x + point.x - panState.point.x;
  zoomTranslateY = panState.y + point.y - panState.point.y;
  updateGraphTransform();
});

function stopGraphPan(event) {
  if (!panState || (event && panState.pointerId !== event.pointerId)) return;
  if (graph.hasPointerCapture(panState.pointerId)) {
    graph.releasePointerCapture(panState.pointerId);
  }
  panState = null;
  graphStage.classList.remove("is-panning");
}

graph.addEventListener("pointerup", stopGraphPan);
graph.addEventListener("pointercancel", stopGraphPan);
graph.addEventListener("lostpointercapture", stopGraphPan);

document.querySelector("#zoom-in").addEventListener("click", () => {
  zoomAt({ x: 600, y: 435 }, zoomScale * 1.25);
});
document.querySelector("#zoom-out").addEventListener("click", () => {
  zoomAt({ x: 600, y: 435 }, zoomScale / 1.25);
});
document.querySelector("#zoom-reset").addEventListener("click", resetGraphZoom);

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    stopGraphAnimation();
  } else if (graphData.nodes.length) {
    renderGraph();
  }
});
reducedMotionQuery.addEventListener("change", renderGraph);
