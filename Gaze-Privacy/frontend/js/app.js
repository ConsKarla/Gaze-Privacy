const overlay = document.getElementById("privacy-overlay");
const lockBanner = document.getElementById("lock-banner");
const lockReason = document.getElementById("lock-reason");
const wsBadge = document.getElementById("ws-badge");
const fpsBadge = document.getElementById("fps-badge");
const rulerSlider = document.getElementById("ruler-size");
const deadbandSlider = document.getElementById("deadband-size");
const btnCalibrate = document.getElementById("btn-calibrate");
const btnLockToggle = document.getElementById("btn-lock-toggle");
const btnMouse = document.getElementById("btn-mouse");
const minimapDot = document.getElementById("minimap-dot");

const calScreen = document.getElementById("calibration-screen");
const calBox = document.getElementById("cal-box");
const calTitle = document.getElementById("cal-title");
const calError = document.getElementById("cal-error");
const calDot = document.getElementById("cal-dot");

const TOPBAR_H = 58;
const LERP_FACTOR = 0.22;

// Coordenadas proporcionais idênticas a TARGET_X_POINTS e TARGET_Y_POINTS em backend/config.py
const CAL_STEPS = [
  { key: "center", label: "1 de 5 (Centro)",           xRatio: 0.50, yRatio: 0.50, boxY: 0.24 },
  { key: "top",    label: "2 de 5 (Topo)",             xRatio: 0.50, yRatio: 0.10, boxY: 0.50 },
  { key: "bottom", label: "3 de 5 (Base)",             xRatio: 0.50, yRatio: 0.90, boxY: 0.50 },
  { key: "left",   label: "4 de 5 (Lateral Esquerda)", xRatio: 0.07, yRatio: 0.50, boxY: 0.24 },
  { key: "right",  label: "5 de 5 (Lateral Direita)",  xRatio: 0.93, yRatio: 0.50, boxY: 0.24 },
];

// rawTargetY: alvo bruto do Python | lockedTargetY: travado pela zona morta | currentY: suavizado via LERP
let targetX = 0.5;
let currentX = 0.5;
let rawTargetY = (window.innerHeight - TOPBAR_H) * 0.5;
let lockedTargetY = rawTargetY;
let currentY = rawTargetY;

let currentStatus = "ok";
let mouseMode = false;
let lockEnabled = true;

let calIndex = -1;
let calReqId = 0;
let awaitingReqId = null;
let ws = null;

function posicionarPontoCalibracao() {
  if (calIndex < 0) return;
  const step = CAL_STEPS[calIndex];
  const alturaUtil = window.innerHeight - TOPBAR_H;

  calDot.style.left = `${window.innerWidth * step.xRatio}px`;
  calDot.style.top = `${TOPBAR_H + alturaUtil * step.yRatio}px`;
  calBox.style.top = `${TOPBAR_H + alturaUtil * step.boxY}px`;
  calTitle.textContent = `Calibração — ${step.label}`;
}

window.addEventListener("resize", posicionarPontoCalibracao);

function conectarWS() {
  ws = new WebSocket("ws://localhost:8765");

  ws.onopen = () => {
    wsBadge.textContent = "Conectado";
    wsBadge.className = "badge ok";
  };

  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    fpsBadge.textContent = `FPS: ${data.fps} | Olhos: ${data.eyes}`;

    // Handshake da calibração: avança etapa apenas quando o backend confirma o req_id atual
    if (awaitingReqId !== null && data.cal_done_id === awaitingReqId) {
      awaitingReqId = null;
      calDot.classList.remove("capturing");

      if (data.cal_error) {
        calError.textContent = data.cal_error;
        calIndex = 0;
        posicionarPontoCalibracao();
      } else if (calIndex < CAL_STEPS.length - 1) {
        calIndex++;
        posicionarPontoCalibracao();
      } else {
        calIndex = -1;
        calScreen.style.display = "none";
        overlay.classList.remove("disabled");
      }
    }

    if (mouseMode) return;
    currentStatus = data.status;
    targetX = data.x_ratio;
    const alturaUtil = window.innerHeight - TOPBAR_H;
    rawTargetY = data.y_ratio * alturaUtil;
  };

  ws.onclose = () => {
    wsBadge.textContent = "Aguardando Python...";
    wsBadge.className = "badge warn";
    setTimeout(conectarWS, 1500);
  };
}

conectarWS();

btnLockToggle.addEventListener("click", () => {
  lockEnabled = !lockEnabled;
  btnLockToggle.classList.toggle("active", lockEnabled);
  btnLockToggle.textContent = lockEnabled ? "Bloqueio: ON" : "Bloqueio: OFF";
});

btnMouse.addEventListener("click", () => {
  mouseMode = !mouseMode;
  btnMouse.classList.toggle("active", mouseMode);
  btnMouse.textContent = mouseMode ? "Mouse: ON" : "Mouse";
  if (mouseMode) currentStatus = "ok";
});

window.addEventListener("mousemove", (e) => {
  if (!mouseMode) return;
  targetX = Math.min(1, Math.max(0, e.clientX / window.innerWidth));
  rawTargetY = Math.max(0, e.clientY - TOPBAR_H);
});

function iniciarCalibracao() {
  if (!ws || ws.readyState !== WebSocket.OPEN) {
    alert("Inicie o main.py antes de calibrar.");
    return;
  }
  calIndex = 0;
  awaitingReqId = null;
  calError.textContent = "";
  calDot.classList.remove("capturing");
  calScreen.style.display = "block";
  overlay.classList.add("disabled");
  posicionarPontoCalibracao();
}

function capturarPontoAtual() {
  if (calIndex < 0 || awaitingReqId !== null) return;
  const step = CAL_STEPS[calIndex];
  calReqId++;
  awaitingReqId = calReqId;
  calError.textContent = "";
  calDot.classList.add("capturing");
  ws.send(JSON.stringify({ cmd: "cal_capture", step: step.key, req_id: calReqId }));
}

btnCalibrate.addEventListener("click", iniciarCalibracao);
calScreen.addEventListener("click", capturarPontoAtual);

window.addEventListener("keydown", (e) => {
  if (calIndex >= 0 && e.code === "Space") {
    e.preventDefault();
    capturarPontoAtual();
  } else if (calIndex >= 0 && e.code === "Escape") {
    calIndex = -1;
    awaitingReqId = null;
    calScreen.style.display = "none";
    overlay.classList.remove("disabled");
  }
});

function textoBloqueio(status) {
  if (status === "out_x") return "Olhar desviado para fora das laterais da tela.";
  if (status === "out_y") return "Olhar desviado para fora do topo ou da base da tela.";
  return "Rosto ou olhos não detectados pela câmera.";
}

function renderizar() {
  if (calIndex < 0) {
    const h = window.innerHeight - TOPBAR_H;
    currentX += (targetX - currentX) * LERP_FACTOR;

    // Zona morta: trava a régua durante a leitura horizontal da mesma linha
    if (mouseMode) {
      lockedTargetY = rawTargetY;
    } else {
      const deadbandPx = h * (Number(deadbandSlider.value) / 100);
      if (Math.abs(rawTargetY - lockedTargetY) > deadbandPx) {
        lockedTargetY = rawTargetY;
      }
    }

    currentY += (lockedTargetY - currentY) * LERP_FACTOR;

    // Mini-mapa 2D
    const yNorm = Math.min(1, Math.max(0, currentY / Math.max(1, h)));
    minimapDot.style.left = `${(currentX * 100).toFixed(1)}%`;
    minimapDot.style.top = `${(yNorm * 100).toFixed(1)}%`;
    minimapDot.classList.toggle("alert", !mouseMode && currentStatus !== "ok");

    const deveBloquear = lockEnabled && !mouseMode && currentStatus !== "ok";
    if (deveBloquear) {
      overlay.style.maskImage = "none";
      overlay.style.webkitMaskImage = "none";
      lockBanner.style.display = "block";
      lockReason.textContent = textoBloqueio(currentStatus);
    } else {
      lockBanner.style.display = "none";

      // Recorte dinâmico da faixa nítida via gradiente linear na máscara CSS
      const pct = Number(rulerSlider.value) / 100;
      const halfClear = (h * pct) / 2;
      const fade = Math.max(24, h * 0.07);

      const topFade = Math.max(0, currentY - halfClear - fade);
      const topClear = Math.max(0, currentY - halfClear);
      const botClear = Math.min(h, currentY + halfClear);
      const botFade = Math.min(h, currentY + halfClear + fade);

      const gradiente = `linear-gradient(to bottom,
        black 0px,
        black ${topFade}px,
        transparent ${topClear}px,
        transparent ${botClear}px,
        black ${botFade}px,
        black 100%)`;

      overlay.style.maskImage = gradiente;
      overlay.style.webkitMaskImage = gradiente;
    }
  }
  requestAnimationFrame(renderizar);
}

renderizar();