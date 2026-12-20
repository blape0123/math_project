"use strict";

const state = {
  config: null,
  activeCase: "experiment",
  comparison: null,
  animation: null,
  timer: null,
  paused: false,
  intervalRequest: 0,
  activeGraphRequest: 0,
  viewports: {},
  graphSamples: {},
  customExpression: "x^3 - x - 2",
};

const elements = {
  formula: document.getElementById("formula"),
  derivative: document.getElementById("derivative"),
  note: document.getElementById("note"),
  customInput: document.getElementById("custom-input"),
  expression: document.getElementById("expression"),
  tolerance: document.getElementById("tolerance"),
  left: document.getElementById("left"),
  right: document.getElementById("right"),
  initial: document.getElementById("initial"),
  status: document.getElementById("status"),
  results: document.getElementById("results"),
  resultSummary: document.getElementById("result-summary"),
  animationHelp: document.getElementById("animation-help"),
  graph: document.getElementById("function-graph"),
  performance: document.getElementById("performance-graph"),
};

function currentCase() {
  return state.config.cases[state.activeCase];
}

function currentViewport() {
  return state.viewports[state.activeCase];
}

function currentExpression() {
  return state.activeCase === "custom" ? state.customExpression : currentCase().expression;
}

function setStatus(message, isError = false) {
  elements.status.textContent = message;
  elements.status.classList.toggle("error", isError);
}

function refreshCase() {
  stopTimer();
  state.comparison = null;
  state.animation = null;
  state.paused = false;
  const item = currentCase();
  elements.customInput.hidden = state.activeCase !== "custom";
  if (state.activeCase === "custom") {
    elements.expression.value = state.customExpression;
    updateCustomFormula();
  } else {
    elements.formula.textContent = item.formula;
    elements.derivative.textContent = item.derivative;
    elements.note.textContent = item.note;
  }
  elements.left.value = item.left;
  elements.right.value = item.right;
  elements.initial.value = item.initial;
  elements.results.innerHTML = '<tr><td colspan="7">비교 버튼을 눌러 계산을 시작하세요.</td></tr>';
  elements.resultSummary.textContent = "결과를 계산하면 두 방법이 어떻게 달랐는지 쉬운 말로 요약해 드립니다.";
  document.querySelectorAll(".tab-button").forEach(button => {
    const active = button.dataset.case === state.activeCase;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  updateAnimationHelp();
  updateZoomLabel();
  drawPerformance();
  refreshInterval();
  loadGraphSamples();
  drawGraph();
}

function updateCustomFormula() {
  elements.formula.textContent = `f(x) = ${state.customExpression || "함수식을 입력하세요"}`;
  elements.derivative.textContent = "뉴턴법 도함수는 수치 미분으로 근사합니다.";
  elements.note.textContent = "수학 함수식으로 x와 근을 찾을 구간을 직접 정할 수 있습니다.";
}

async function refreshInterval() {
  if (!elements.left.value.trim() || !elements.right.value.trim()) {
    setStatus("구간의 시작 a와 끝 b에 숫자를 입력해 주세요.", true);
    return;
  }
  const left = Number(elements.left.value);
  const right = Number(elements.right.value);
  if (state.comparison && (state.comparison.left !== left || state.comparison.right !== right)) {
    invalidateComparison();
  }
  if (!Number.isFinite(left) || !Number.isFinite(right) || left >= right) {
    setStatus("구간의 양 끝점에 유효한 실수를 입력하고 a < b인지 확인하세요.", true);
    return;
  }
  const data = state.comparison;
  if (data && data.left === left && data.right === right) {
    showInterval(data);
    return;
  }
  const requestId = ++state.intervalRequest;
  const params = new URLSearchParams({
    case: state.activeCase,
    left: String(left),
    right: String(right),
  });
  if (state.activeCase === "custom") params.set("expression", state.customExpression);
  try {
    const response = await fetch(`/api/interval?${params}`);
    const interval = await response.json();
    if (!response.ok) throw new Error(interval.error || "구간 함수값을 계산하지 못했습니다.");
    if (requestId === state.intervalRequest && state.activeCase === interval.case) showInterval(interval);
  } catch (error) {
    if (requestId === state.intervalRequest) setStatus(error.message, true);
  }
}

function invalidateComparison() {
  state.comparison = null;
  state.animation = null;
  state.paused = false;
  stopTimer();
  elements.results.innerHTML = '<tr><td colspan="7">비교 버튼을 눌러 계산을 시작하세요.</td></tr>';
  elements.resultSummary.textContent = "결과를 계산하면 두 방법이 어떻게 달랐는지 쉬운 말로 요약해 드립니다.";
  drawPerformance();
  drawGraph();
}

async function loadGraphSamples() {
  if (!state.config) return;
  const requestId = ++state.activeGraphRequest;
  const viewport = currentViewport();
  const params = new URLSearchParams({
    case: state.activeCase,
    expression: currentExpression(),
    x_min: String(viewport.x_min),
    x_max: String(viewport.x_max),
  });
  try {
    const response = await fetch(`/api/graph?${params}`);
    const graph = await response.json();
    if (!response.ok) throw new Error(graph.error || "그래프를 계산하지 못했습니다.");
    if (requestId !== state.activeGraphRequest || state.activeCase !== params.get("case")) return;
    state.graphSamples[state.activeCase] = graph.samples;
    if (viewport.auto_y) {
      viewport.y_min = graph.y_min;
      viewport.y_max = graph.y_max;
    }
    updateZoomLabel();
    drawGraph();
  } catch (error) {
    if (requestId === state.activeGraphRequest) {
      state.graphSamples[state.activeCase] = [];
      drawGraph();
      setStatus(error.message, true);
    }
  }
}

function updateZoomLabel() {
  const viewport = currentViewport();
  document.getElementById("zoom-range").textContent =
    `x축 표시 범위: ${formatNumber(viewport.x_min)}부터 ${formatNumber(viewport.x_max)}까지`;
}

function changeZoom(factor) {
  const viewport = currentViewport();
  const xCenter = (viewport.x_min + viewport.x_max) / 2;
  const yCenter = (viewport.y_min + viewport.y_max) / 2;
  const xSpan = Math.min(1e6, Math.max(1e-6, (viewport.x_max - viewport.x_min) * factor));
  const ySpan = Math.min(1e12, Math.max(1e-9, (viewport.y_max - viewport.y_min) * factor));
  const nextXMin = xCenter - xSpan / 2;
  const nextXMax = xCenter + xSpan / 2;
  if (Math.abs(nextXMin) > 1e6 || Math.abs(nextXMax) > 1e6) {
    setStatus("그래프 범위는 x = -1,000,000부터 1,000,000 사이에서 확대·축소할 수 있습니다.", true);
    return;
  }
  viewport.x_min = nextXMin;
  viewport.x_max = nextXMax;
  viewport.y_min = yCenter - ySpan / 2;
  viewport.y_max = yCenter + ySpan / 2;
  viewport.auto_y = false;
  loadGraphSamples();
}

function resetZoom() {
  const item = currentCase();
  state.viewports[state.activeCase] = {
    x_min: item.x_min,
    x_max: item.x_max,
    y_min: item.y_min,
    y_max: item.y_max,
    auto_y: state.activeCase === "custom",
  };
  loadGraphSamples();
}

function showInterval(data) {
  let explanation;
  if (data.f_left === 0 || data.f_right === 0) {
    explanation = "구간 끝점 중 하나에서 함수값이 0이므로 그 끝점이 근입니다.";
  } else if (data.has_root) {
    explanation = "양 끝 함수값의 부호가 다릅니다. 함수가 이어져 있으므로 그 사이에 함수값이 0인 점, 즉 근이 적어도 하나 있습니다.";
  } else {
    explanation = "양 끝 함수값의 부호가 같습니다. 이 구간에서는 사잇값 정리만으로 근이 있다고 보장할 수 없습니다.";
  }
  const text = `사잇값 정리 확인: f(a) = ${formatNumber(data.f_left)}, f(b) = ${formatNumber(data.f_right)}. ${explanation}`;
  const uniqueness = data.unique_in_experiment_interval
    ? (data.has_root
      ? " 이 구간에서는 f'(x) > 0이라 함수가 계속 증가하므로 근은 하나뿐입니다."
      : " 이 구간에서는 f'(x) > 0이라 함수가 계속 증가하므로 근은 있어도 하나입니다.")
    : "";
  const extra = state.activeCase === "break_even"
    ? " 이 가상 손익분기점 모델의 근은 약 38입니다."
    : state.activeCase === "custom"
      ? " 뉴턴법은 도함수를 수치적으로 근사합니다."
      : "";
  setStatus(text + uniqueness + extra);
}

function updateAnimationHelp() {
  if (!elements.animationHelp) return;
  const method = document.querySelector('input[name="method"]:checked')?.value || "bisection";
  elements.animationHelp.textContent = method === "bisection"
    ? "이분법: 주황색 선은 현재 구간, 빨간 표시와 점은 구간의 가운데 값입니다. 매 단계 구간이 좁아집니다."
    : "뉴턴법: 주황색 점에서 보라색 접선을 그립니다. 접선이 x축과 만나는 빨간 점이 다음 근삿값입니다.";
}

function readInput() {
  if (![elements.left, elements.right, elements.initial].every(input => input.value.trim())) {
    throw new Error("구간의 양 끝점과 뉴턴법 첫 추측값을 모두 입력해 주세요.");
  }
  const left = Number(elements.left.value);
  const right = Number(elements.right.value);
  const initial = Number(elements.initial.value);
  const tolerance = Number(elements.tolerance.value);
  if (![left, right, initial, tolerance].every(Number.isFinite)) {
    throw new Error("구간과 초기값에 유효한 실수를 입력해 주세요.");
  }
  if (left >= right) throw new Error("이분법 구간은 왼쪽 끝점이 오른쪽 끝점보다 작아야 합니다.");
  const data = { case: state.activeCase, left, right, initial, tolerance };
  if (state.activeCase === "custom") {
    if (!state.customExpression.trim()) throw new Error("함수식을 입력해 주세요.");
    data.expression = state.customExpression;
  }
  return data;
}

async function compare() {
  const button = document.getElementById("compare");
  button.disabled = true;
  state.intervalRequest += 1;
  stopTimer();
  state.animation = null;
  state.paused = false;
  try {
    const response = await fetch("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(readInput()),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "계산 요청에 실패했습니다.");
    state.comparison = data;
    showInterval(data);
    renderResults(data);
    drawPerformance();
    drawGraph();
    return true;
  } catch (error) {
    setStatus(error.message, true);
    return false;
  } finally {
    button.disabled = false;
  }
}

function renderResults(data) {
  const rows = [
    ["bisection", "이분법", "bisection-color"],
    ["newton", "뉴턴법", "newton-color"],
  ];
  elements.results.replaceChildren();
  for (const [key, label, color] of rows) {
    const result = data.results[key];
    const cells = [
      label,
      result.converged ? "수렴" : "실패",
      String(result.iterations),
      result.root === null ? "-" : formatNumber(result.root),
      result.absolute_error === null ? "기준값 없음" : formatNumber(result.absolute_error),
      result.relative_error === null ? "기준값 없음" : formatNumber(result.relative_error),
      result.average_time_ms === null ? "측정 불가" : formatNumber(result.average_time_ms),
    ];
    const row = document.createElement("tr");
    cells.forEach((value, index) => {
      const cell = document.createElement("td");
      cell.textContent = value;
      if (index === 0) cell.className = color;
      row.appendChild(cell);
    });
    elements.results.appendChild(row);
  }
  const failures = rows
    .map(([key, label]) => data.results[key].converged ? null : `${label}: ${data.results[key].message}`)
    .filter(Boolean);
  if (failures.length) setStatus(elements.status.textContent + "  " + failures.join(" / "));
  explainResults(data);
}

function explainResults(data) {
  const bisection = data.results.bisection;
  const newton = data.results.newton;
  if (bisection.converged && newton.converged) {
    const fewer = bisection.iterations === newton.iterations
      ? `두 방법 모두 ${bisection.iterations}번 계산했습니다.`
      : `${bisection.iterations < newton.iterations ? "이분법" : "뉴턴법"}이 계산 횟수는 더 적었습니다 (${bisection.iterations}회와 ${newton.iterations}회).`;
    elements.resultSummary.textContent =
      `두 방법 모두 근에 도달했습니다. ${fewer} 찾은 값은 이분법 ${formatNumber(bisection.root)}, 뉴턴법 ${formatNumber(newton.root)}입니다. 어느 방법이 더 적합한지는 계산 횟수뿐 아니라 시작 구간·초기값과 실패 가능성도 함께 살펴보세요.`;
    return;
  }
  if (bisection.converged || newton.converged) {
    const successful = bisection.converged ? "이분법" : "뉴턴법";
    const failed = bisection.converged ? newton : bisection;
    const failedName = bisection.converged ? "뉴턴법" : "이분법";
    elements.resultSummary.textContent =
      `${successful}은 근삿값 ${formatNumber((bisection.converged ? bisection : newton).root)}을 찾았습니다. ${failedName}은 성공하지 못했습니다: ${failed.message}`;
    return;
  }
  elements.resultSummary.textContent =
    `두 방법 모두 멈췄습니다. 이분법: ${bisection.message} 뉴턴법: ${newton.message} 입력한 구간과 초기값을 확인해 보세요.`;
}

function formatNumber(value) {
  if (value === null || value === undefined || !Number.isFinite(value)) return "-";
  if (value !== 0 && (Math.abs(value) < 1e-4 || Math.abs(value) >= 1e7)) {
    return value.toExponential(4);
  }
  return value.toPrecision(6).replace(/(\.\d*?[1-9])0+$|\.0+$/, "$1");
}

function resizeCanvas(canvas) {
  const ratio = window.devicePixelRatio || 1;
  const width = Math.max(320, Math.floor(canvas.clientWidth));
  const height = Math.max(150, Math.floor(canvas.clientHeight));
  if (canvas.width !== Math.floor(width * ratio) || canvas.height !== Math.floor(height * ratio)) {
    canvas.width = Math.floor(width * ratio);
    canvas.height = Math.floor(height * ratio);
  }
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  return { context, width, height };
}

function axisTicks(minimum, maximum, targetCount = 6) {
  const rawStep = (maximum - minimum) / targetCount;
  const magnitude = 10 ** Math.floor(Math.log10(rawStep));
  const unit = rawStep / magnitude;
  const step = (unit <= 1 ? 1 : unit <= 2 ? 2 : unit <= 5 ? 5 : 10) * magnitude;
  const ticks = [];
  for (let value = Math.ceil(minimum / step) * step; value <= maximum && ticks.length < 100; value += step) {
    ticks.push(Number(value.toPrecision(12)));
  }
  return ticks;
}

function drawGraph() {
  if (!state.config) return;
  const { context: ctx, width, height } = resizeCanvas(elements.graph);
  const item = currentCase();
  const viewport = currentViewport();
  const samples = state.graphSamples[state.activeCase] || item.samples;
  const margin = { left: 58, right: 16, top: 27, bottom: 36 };
  const plot = {
    left: margin.left,
    right: width - margin.right,
    top: margin.top,
    bottom: height - margin.bottom,
  };
  const px = x => plot.left + (x - viewport.x_min) / (viewport.x_max - viewport.x_min) * (plot.right - plot.left);
  const py = y => plot.bottom - (y - viewport.y_min) / (viewport.y_max - viewport.y_min) * (plot.bottom - plot.top);

  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#24292f";
  ctx.font = "bold 12px sans-serif";
  ctx.fillText("함수 그래프 (근은 f(x) = 0인 곳)", 10, 17);
  ctx.font = "11px sans-serif";
  ctx.strokeStyle = "#eceff2";
  ctx.fillStyle = "#57606a";
  ctx.lineWidth = 1;
  for (const tick of axisTicks(viewport.x_min, viewport.x_max)) {
    const x = px(tick);
    ctx.beginPath();
    ctx.moveTo(x, plot.top);
    ctx.lineTo(x, plot.bottom);
    ctx.stroke();
    ctx.textAlign = "center";
    ctx.fillText(String(tick), x, plot.bottom + 17);
  }
  for (const value of axisTicks(viewport.y_min, viewport.y_max, 5)) {
    const y = py(value);
    ctx.beginPath();
    ctx.moveTo(plot.left, y);
    ctx.lineTo(plot.right, y);
    ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillText(formatNumber(value), plot.left - 7, y + 4);
  }

  const axisY = viewport.y_min <= 0 && viewport.y_max >= 0 ? py(0) : viewport.y_min > 0 ? plot.bottom : plot.top;
  const axisX = viewport.x_min <= 0 && viewport.x_max >= 0 ? px(0) : viewport.x_min > 0 ? plot.left : plot.right;
  ctx.strokeStyle = "#454d56";
  ctx.lineWidth = 1.3;
  ctx.beginPath();
  ctx.moveTo(plot.left, axisY);
  ctx.lineTo(plot.right, axisY);
  ctx.moveTo(axisX, plot.top);
  ctx.lineTo(axisX, plot.bottom);
  ctx.stroke();
  ctx.textAlign = "right";
  ctx.fillText("x", plot.right, axisY - 7);
  ctx.textAlign = "left";
  ctx.fillText("f(x)", axisX + 6, plot.top + 10);

  ctx.save();
  ctx.beginPath();
  ctx.rect(plot.left, plot.top, plot.right - plot.left, plot.bottom - plot.top);
  ctx.clip();
  ctx.strokeStyle = "#2463a6";
  ctx.lineWidth = 2;
  ctx.beginPath();
  let started = false;
  for (const [xValue, yValue] of samples) {
    if (yValue === null) {
      started = false;
      continue;
    }
    const x = px(xValue);
    const y = py(yValue);
    if (!started) {
      ctx.moveTo(x, y);
      started = true;
    } else {
      ctx.lineTo(x, y);
    }
  }
  ctx.stroke();

  const reference = state.comparison?.reference ?? item.reference;
  if (reference !== null && reference >= viewport.x_min && reference <= viewport.x_max) {
    const x = px(reference);
    ctx.strokeStyle = "#388e3c";
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(x, plot.top);
    ctx.lineTo(x, plot.bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#388e3c";
    ctx.beginPath();
    ctx.arc(x, axisY, 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.textAlign = "left";
    ctx.fillText("근", x + 6, axisY - 8);
  }
  drawAnimation(ctx, px, py, plot, axisY, viewport);
  ctx.restore();
}

function drawAnimation(ctx, px, py, plot, axisY, viewport) {
  const animation = state.animation;
  if (!animation || animation.index === 0) return;
  const row = animation.result.history[animation.index - 1];
  ctx.save();
  ctx.lineWidth = 2;
  if (animation.method === "bisection") {
    const leftX = px(row.left);
    const rightX = px(row.right);
    const middleX = px(row.midpoint);
    ctx.strokeStyle = "#d97800";
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(leftX, axisY);
    ctx.lineTo(rightX, axisY);
    ctx.stroke();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#c62828";
    ctx.beginPath();
    ctx.moveTo(middleX, axisY - 9);
    ctx.lineTo(middleX, axisY + 9);
    ctx.stroke();
    ctx.fillStyle = "#c62828";
    ctx.beginPath();
    ctx.arc(middleX, py(row.value), 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillText(`현재 구간 [${formatNumber(row.left)}, ${formatNumber(row.right)}]`, plot.left + 8, plot.top + 15);
  } else {
    const oldX = row.old;
    const oldY = row.value;
    const tangentLeft = oldY + row.derivative * (viewport.x_min - oldX);
    const tangentRight = oldY + row.derivative * (viewport.x_max - oldX);
    ctx.strokeStyle = "#8e44ad";
    ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.moveTo(px(viewport.x_min), py(tangentLeft));
    ctx.lineTo(px(viewport.x_max), py(tangentRight));
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#e67e22";
    ctx.beginPath();
    ctx.arc(px(oldX), py(oldY), 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#c62828";
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(px(row.new), plot.top);
    ctx.lineTo(px(row.new), plot.bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#c62828";
    ctx.beginPath();
    ctx.arc(px(row.new), axisY, 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#6c3483";
    ctx.fillText(`xₙ = ${formatNumber(row.old)} → xₙ₊₁ = ${formatNumber(row.new)}`, plot.left + 8, plot.top + 15);
  }
  ctx.restore();
}

function drawPerformance() {
  if (!state.config) return;
  const { context: ctx, width, height } = resizeCanvas(elements.performance);
  const split = Math.floor(width * 0.63);
  const left = 58;
  const right = split - 16;
  const top = 33;
  const bottom = height - 27;
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#24292f";
  ctx.font = "bold 12px sans-serif";
  ctx.fillText("반복에 따른 절대 오차 (위쪽일수록 오차가 큼)", 10, 17);
  ctx.font = "10px sans-serif";
  ctx.fillStyle = "#b35c00";
  ctx.fillText("● 이분법", left + 4, top - 8);
  ctx.fillStyle = "#205da8";
  ctx.fillText("● 뉴턴법", left + 70, top - 8);
  ctx.strokeStyle = "#555";
  ctx.beginPath();
  ctx.moveTo(left, top);
  ctx.lineTo(left, bottom);
  ctx.lineTo(right, bottom);
  ctx.stroke();
  ctx.fillStyle = "#57606a";
  ctx.textAlign = "center";
  ctx.fillText("반복 횟수", (left + right) / 2, height - 5);

  const comparison = state.comparison;
  const reference = comparison?.reference ?? currentCase().reference;
  const data = [];
  if (comparison && reference !== null) {
    for (const method of ["bisection", "newton"]) {
      const result = comparison.results[method];
      if (!result.converged) continue;
      result.history.forEach((row, index) => {
        const estimate = row.midpoint ?? row.new;
        const error = Math.abs(estimate - reference);
        data.push({ method, iteration: index + 1, error });
      });
    }
  }
  if (!data.length) {
    ctx.textAlign = "center";
    ctx.fillText("비교 실행 후 반복별 오차가 표시됩니다.", (left + right) / 2, (top + bottom) / 2);
  } else {
    const minimumLog = Math.min(-14, ...data.map(item => Math.log10(Math.max(item.error, 1e-15))));
    let maximumLog = Math.max(-1, ...data.map(item => Math.log10(Math.max(item.error, 1e-15))));
    if (maximumLog - minimumLog < 1) maximumLog = minimumLog + 1;
    const maxIteration = Math.max(...data.map(item => item.iteration));
    for (let tick = 0; tick <= 4; tick += 1) {
      const y = bottom - tick / 4 * (bottom - top);
      ctx.strokeStyle = "#eceff2";
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(right, y);
      ctx.stroke();
      const value = minimumLog + tick / 4 * (maximumLog - minimumLog);
      ctx.fillStyle = "#57606a";
      ctx.textAlign = "right";
      ctx.fillText(`10^${value.toFixed(0)}`, left - 5, y + 3);
    }
    for (const [method, color] of [["bisection", "#d97800"], ["newton", "#2463a6"]]) {
      const points = data.filter(item => item.method === method);
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      points.forEach((item, index) => {
        const x = left + item.iteration / maxIteration * (right - left);
        const logError = Math.log10(Math.max(item.error, 1e-15));
        const y = bottom - (logError - minimumLog) / (maximumLog - minimumLog) * (bottom - top);
        if (index === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
        ctx.fillRect(x - 2, y - 2, 4, 4);
      });
      ctx.stroke();
    }
  }

  const barLeft = split + 18;
  const barRight = width - 18;
  ctx.fillStyle = "#57606a";
  ctx.textAlign = "left";
  ctx.fillText("평균 실행 시간 (ms, 100회)", barLeft, top - 8);
  ctx.strokeStyle = "#555";
  ctx.beginPath();
  ctx.moveTo(barLeft, bottom);
  ctx.lineTo(barRight, bottom);
  ctx.stroke();
  if (!comparison) {
    ctx.textAlign = "center";
    ctx.fillText("아직 측정되지 않음", (barLeft + barRight) / 2, (top + bottom) / 2);
    return;
  }
  const timings = [
    ["이분법", comparison.results.bisection.average_time_ms, "#d97800"],
    ["뉴턴법", comparison.results.newton.average_time_ms, "#2463a6"],
  ].filter((item) => item[1] !== null);
  if (!timings.length) {
    ctx.textAlign = "center";
    ctx.fillText("측정 불가", (barLeft + barRight) / 2, (top + bottom) / 2);
    return;
  }
  if (timings.length === 1) {
    ctx.textAlign = "center";
    ctx.fillText(`${timings[0][0]}: ${formatNumber(timings[0][1])} ms`, (barLeft + barRight) / 2, (top + bottom) / 2);
    return;
  }
  const largest = Math.max(...timings.map(item => item[1])) || 1;
  const available = Math.max(20, barRight - barLeft - 52);
  timings.forEach(([label, value, color], index) => {
    const y = top + 20 + index * 36;
    ctx.fillStyle = "#444";
    ctx.textAlign = "left";
    ctx.fillText(label, barLeft, y + 11);
    const start = barLeft + 44;
    const end = start + value / largest * available;
    ctx.fillStyle = color;
    ctx.fillRect(start, y, end - start, 14);
    ctx.fillStyle = "#333";
    ctx.fillText(formatNumber(value), Math.min(end + 4, barRight - 28), y + 11);
  });
}

async function startAnimation() {
  const method = document.querySelector('input[name="method"]:checked').value;
  try {
    if (!state.comparison && !(await compare())) return;
    const result = state.comparison.results[method];
    if (!result.history.length) {
      setStatus(result.message, true);
      return;
    }
    stopTimer();
    state.animation = { method, result, index: 0 };
    state.paused = false;
    drawGraph();
    animationStep();
  } catch (error) {
    setStatus(error.message, true);
  }
}

function restartAnimation() {
  if (!state.animation) {
    startAnimation();
    return;
  }
  stopTimer();
  state.animation.index = 0;
  state.paused = false;
  drawGraph();
  animationStep();
}

function animationStep() {
  if (!state.animation || state.paused) return;
  const { method, result } = state.animation;
  if (state.animation.index >= result.history.length) {
    setStatus(`애니메이션 완료: ${result.message}`);
    stopTimer();
    return;
  }
  state.animation.index += 1;
  setStatus(`${method === "bisection" ? "이분법" : "뉴턴법"} 애니메이션: ${state.animation.index} / ${result.iterations}회 반복`);
  drawGraph();
  const delay = Math.max(100, 1100 - Number(document.getElementById("speed").value) * 100);
  state.timer = window.setTimeout(animationStep, delay);
}

function stopTimer() {
  if (state.timer !== null) {
    window.clearTimeout(state.timer);
    state.timer = null;
  }
}

function pauseAnimation() {
  if (!state.animation) return;
  if (state.paused) {
    state.paused = false;
    animationStep();
  } else {
    state.paused = true;
    stopTimer();
  }
}

function reset() {
  stopTimer();
  state.animation = null;
  state.comparison = null;
  state.paused = false;
  elements.results.innerHTML = '<tr><td colspan="7">비교 버튼을 눌러 계산을 시작하세요.</td></tr>';
  elements.resultSummary.textContent = "결과를 계산하면 두 방법이 어떻게 달랐는지 쉬운 말로 요약해 드립니다.";
  drawGraph();
  drawPerformance();
  refreshInterval();
}

async function initialize() {
  try {
    const response = await fetch("/api/config");
    if (!response.ok) throw new Error("실험 설정을 불러오지 못했습니다.");
    state.config = await response.json();
    for (const [key, item] of Object.entries(state.config.cases)) {
      state.viewports[key] = {
        x_min: item.x_min,
        x_max: item.x_max,
        y_min: item.y_min,
        y_max: item.y_max,
        auto_y: key === "custom",
      };
    }
    state.customExpression = state.config.cases.custom.expression;
    document.querySelectorAll(".tab-button").forEach(button => {
      button.addEventListener("click", () => {
        state.activeCase = button.dataset.case;
        refreshCase();
      });
    });
    document.getElementById("compare").addEventListener("click", compare);
    document.getElementById("start").addEventListener("click", () => startAnimation());
    document.getElementById("pause").addEventListener("click", pauseAnimation);
    document.getElementById("restart").addEventListener("click", restartAnimation);
    document.getElementById("reset").addEventListener("click", reset);
    document.getElementById("zoom-in").addEventListener("click", () => changeZoom(0.75));
    document.getElementById("zoom-out").addEventListener("click", () => changeZoom(1 / 0.75));
    document.getElementById("zoom-reset").addEventListener("click", resetZoom);
    elements.graph.addEventListener("wheel", event => {
      event.preventDefault();
      changeZoom(event.deltaY < 0 ? 0.8 : 1.25);
    }, { passive: false });
    elements.expression.addEventListener("input", () => {
      state.customExpression = elements.expression.value;
      updateCustomFormula();
    });
    elements.expression.addEventListener("change", () => {
      state.customExpression = elements.expression.value.trim();
      updateCustomFormula();
      invalidateComparison();
      state.viewports.custom = {
        x_min: currentCase().x_min,
        x_max: currentCase().x_max,
        y_min: currentCase().y_min,
        y_max: currentCase().y_max,
        auto_y: true,
      };
      refreshInterval();
      loadGraphSamples();
    });
    document.querySelectorAll('input[name="method"]').forEach(input => {
      input.addEventListener("change", updateAnimationHelp);
    });
    elements.left.addEventListener("change", refreshInterval);
    elements.right.addEventListener("change", refreshInterval);
    elements.initial.addEventListener("change", invalidateComparison);
    elements.tolerance.addEventListener("change", invalidateComparison);
    window.addEventListener("resize", () => {
      drawGraph();
      drawPerformance();
    });
    refreshCase();
  } catch (error) {
    setStatus(error.message, true);
  }
}

initialize();
