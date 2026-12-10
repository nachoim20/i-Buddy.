"use strict";

const modes = document.querySelector("#modes");
const usbMode = document.querySelector("#usb-mode");
const scenes = [...document.querySelectorAll(".scene")];
const stopButton = document.querySelector("#stop");
const exitButton = document.querySelector("#exit");
const statusText = document.querySelector("#status");
const progress = document.querySelector("#progress");
const buddy = document.querySelector("#buddy");
const modeLabel = document.querySelector("#mode-label");
const headStatus = document.querySelector("#head-status");
const heartStatus = document.querySelector("#heart-status");
const motorStatus = document.querySelector("#motor-status");
const tip = document.querySelector("#tip");
const teamsPanel = document.querySelector("#teams-panel");
const teamsStatus = document.querySelector("#teams-status");
const resumeCallButton = document.querySelector("#resume-call");
const sceneNames = {
  espectro: "Espectro", latido: "Latido doble", celebracion: "Celebración",
  baile: "Baile RGB", aleteo: "Aleteo neón", ola: "Ola de luces",
  "llamada-entrante": "Llamada entrante",
};
const teamsNames = { actividad: "actividad no leída", insignia: "novedad no leída", notificacion: "aviso general", mensaje: "mensaje del chat", mencion: "mención", llamada: "llamada", reaccion: "reacción" };
const colors = ["apagada", "roja", "verde", "amarilla", "azul", "magenta", "cian", "blanca"];
const selectedMode = () => modes.querySelector("input:checked").value;

let state = { busy: false, usb_supported: true };
let requesting = false;
let requestNumber = 0;
let disconnected = false;
let closed = false;

function displayStatus(message, error = false) {
  if (statusText.textContent !== message) statusText.textContent = message;
  statusText.classList.toggle("error", error);
}

function render() {
  const mode = selectedMode();
  const showingRun = state.busy || mode === state.mode;
  const outputs = showingRun ? (state.outputs || 0) : mode === "usb" ? (state.usb_outputs || 0) : 0;
  const color = colors[(outputs >> 4) & 7];
  const heart = Boolean(outputs & 0x80);
  const wings = outputs & 8 ? "up" : outputs & 4 ? "down" : "off";
  const torso = outputs & 1 ? "left" : outputs & 2 ? "right" : "off";
  buddy.dataset.head = color;
  buddy.dataset.heart = String(heart);
  buddy.dataset.wings = wings;
  buddy.dataset.torso = torso;
  headStatus.textContent = color[0].toUpperCase() + color.slice(1);
  heartStatus.textContent = heart ? "Encendido" : "Apagado";
  motorStatus.textContent = wings !== "off" ? "Alas" :
    { left: "Torso a la izquierda", right: "Torso a la derecha", off: "En reposo" }[torso];

  modeLabel.textContent = (state.busy ? state.mode : mode) === "usb" ? "USB real" : "Simulación";
  modes.disabled = closed || state.busy || requesting;
  usbMode.disabled = !state.usb_supported;
  for (const button of scenes) {
    button.disabled = closed || state.busy || requesting || disconnected;
    button.classList.toggle("active", state.busy && state.scene === button.dataset.scene);
  }
  stopButton.disabled = closed || requesting || disconnected;
  exitButton.disabled = closed || requesting || disconnected;
  progress.max = showingRun ? (state.total || 1) : 1;
  progress.value = showingRun ? (state.progress || 0) : 0;
  tip.hidden = mode === "usb";
  teamsPanel.hidden = closed || !state.teams_status || state.teams_status === "desactivado";
  resumeCallButton.hidden = !state.teams_call_active || !state.teams_call_paused;
  resumeCallButton.disabled = requesting || disconnected;
  let teamsMessage = "Teams · Iniciando el lector de notificaciones…";
  if (state.teams_status === "escuchando") {
    const last = state.teams_event ? ` Último aviso: ${teamsNames[state.teams_event]}.` : "";
    const pending = state.teams_pending ? " Hay un aviso en espera." : "";
    const source = state.teams_activity_available || state.teams_badge_available ?
      "avisos y novedades no leídas" : "avisos de Windows";
    teamsMessage = `Teams · Escuchando ${source} para el i-Buddy USB.${last}${pending}`;
  } else if (state.teams_status === "error") {
    teamsMessage = `Teams · ${state.teams_error}`;
  }
  if (state.teams_call_active) {
    teamsMessage += state.teams_call_paused ? " Llamada en curso. Efecto pausado." :
      ` Llamada en curso. Luz roja y un aleteo cada ${state.teams_call_interval_s || 30} s.`;
  } else if (state.teams_call_ringing) {
    teamsMessage += " Llamada entrante.";
  } else if (state.teams_call_probe) {
    teamsMessage += " Detección de llamadas activa.";
  }
  if (teamsStatus.textContent !== teamsMessage) teamsStatus.textContent = teamsMessage;
  teamsStatus.classList.toggle("error", state.teams_status === "error");

  if (closed) {
    displayStatus("i-Buddy cerrado. Podés volver a abrirlo desde el escritorio.");
  } else if (disconnected) {
    displayStatus("Se perdió la conexión con el servidor local.", true);
  } else if (state.busy) {
    const sequence = state.scene?.startsWith("teams:") ? "Teams" : (sceneNames[state.scene] || "Apagado");
    displayStatus(sequence + (state.step ? ` · ${state.step}` : " · Preparando"));
  } else if (showingRun && state.result === "error") {
    displayStatus(state.error, true);
  } else if (showingRun && state.result) {
    const ending = state.result === "detenido" ? "Secuencia detenida." : "Secuencia terminada.";
    const writes = state.mode === "usb" ? ` Windows aceptó ${state.reports} informes HID.` : "";
    displayStatus((state.scene === "apagar" ? "Apagado completo." : ending) + writes);
  } else {
    displayStatus(mode === "usb" ? "Conectá el i-Buddy y elegí una secuencia." : "Listo para simular.");
  }
}

async function poll() {
  if (closed) return;
  const number = requestNumber;
  try {
    if (!requesting) {
      const response = await fetch("/api/state", { cache: "no-store" });
      if (!response.ok) throw new Error("Servidor inaccesible");
      const snapshot = await response.json();
      if (number === requestNumber && !requesting && !closed) {
        state = snapshot;
        disconnected = false;
        render();
      }
    }
  } catch {
    if (number === requestNumber) {
      disconnected = true;
      render();
    }
  } finally {
    if (!closed) window.setTimeout(poll, state.busy ? 80 : 650);
  }
}

async function command(action, scene) {
  if (requesting || closed) return;
  requesting = true;
  requestNumber += 1;
  render();
  let message = "";
  try {
    const response = await fetch(`/api/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: selectedMode(), scene }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    if (action === "exit") {
      closed = true;
      state = { ...state, busy: false, mode: null, outputs: 0, progress: 0 };
    } else {
      state = result;
    }
  } catch (error) {
    message = error instanceof TypeError ? "Se perdió la conexión con el servidor local." : error.message;
  } finally {
    requesting = false;
    render();
    if (message) displayStatus(message, true);
  }
}

for (const button of scenes) {
  button.addEventListener("click", () => command("play", button.dataset.scene));
}
stopButton.addEventListener("click", () => command("stop"));
resumeCallButton.addEventListener("click", () => command("resume-call"));
exitButton.addEventListener("click", () => command("exit"));
modes.addEventListener("change", render);
poll();
