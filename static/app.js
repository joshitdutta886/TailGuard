// ---------- Pop-up alerts (every page) ----------
// Checks the server every 2 seconds and shows new alerts in the bottom-right corner.

async function checkAlerts() {
  const lastSeen = sessionStorage.getItem("lastAlert");
  const response = await fetch(`/api/alerts?after=${lastSeen || 0}`);
  const data = await response.json();

  // On the first visit (or after the app restarts) don't replay old alerts
  if (lastSeen !== null && data.latest >= Number(lastSeen)) {
    data.alerts.forEach(showAlert);
  }
  sessionStorage.setItem("lastAlert", data.latest);
}

function showAlert(alert) {
  const toast = document.createElement("div");
  toast.className = `toast ${alert.kind}`;
  toast.innerHTML = `
    <b>${alert.kind === "tailgating" ? "Tailgating" : "Loitering"}, ${alert.severity.toLowerCase()}</b>
    <p>${alert.title}</p>
    <small>${alert.when} into ${alert.file}</small>`;
  document.getElementById("toasts").prepend(toast);
  setTimeout(() => toast.remove(), 8000);
}

checkAlerts();
setInterval(checkAlerts, 2000);


// ---------- Recording page ----------

const video = document.getElementById("video");

function playFrom(seconds) {
  video.currentTime = Math.max(0, seconds - 1);  // start a second early for context
  video.play();
  video.scrollIntoView({ behavior: "smooth", block: "center" });
}

if (video) {
  // "Watch" buttons and the marks on the scrubber
  document.querySelectorAll("[data-play]").forEach((button) => {
    button.addEventListener("click", () => playFrom(Number(button.dataset.play)));
  });

  // Move the line on the scrubber along with the video
  const playhead = document.getElementById("playhead");
  video.addEventListener("timeupdate", () => {
    playhead.style.left = `${(100 * video.currentTime) / video.duration}%`;
  });

  // Coming from "Watch" on another page: /recordings/1?t=12.5
  const startAt = new URLSearchParams(location.search).get("t");
  if (startAt) video.addEventListener("loadedmetadata", () => playFrom(Number(startAt)), { once: true });
}

// While a recording is being analysed, show progress.
// Reload the page when a new alert is saved or the analysis finishes.
const progress = document.getElementById("progress");
if (progress) {
  const alertsShown = document.querySelectorAll(".alert-row").length;
  setInterval(async () => {
    const response = await fetch(progress.dataset.statusUrl);
    const data = await response.json();
    document.getElementById("progress-bar").style.width = `${data.progress}%`;
    progress.textContent = `Analysing, ${data.progress}% done. Alerts are saved as they happen.`;
    if (data.status !== "processing" || data.events !== alertsShown) location.reload();
  }, 2000);
}


// ---------- Mark the door page ----------

const canvas = document.getElementById("door-canvas");

if (canvas) {
  const frame = document.getElementById("door-frame");
  const input = document.getElementById("door-input");
  const saveButton = document.getElementById("door-save");
  const hint = document.getElementById("door-hint");
  let corners = [];  // each corner is [x, y] as a fraction of the image size

  function draw() {
    canvas.width = frame.naturalWidth;
    canvas.height = frame.naturalHeight;
    const ctx = canvas.getContext("2d");
    const points = corners.map(([x, y]) => [x * canvas.width, y * canvas.height]);

    ctx.strokeStyle = "#0d5c58";
    ctx.fillStyle = "rgba(13, 92, 88, 0.18)";
    ctx.lineWidth = 3;

    if (points.length === 4) {
      // Same shape the detector uses: the door plus the floor down to the bottom edge
      const sorted = [...points].sort((a, b) => a[1] - b[1]);
      const [topLeft, topRight] = sorted.slice(0, 2).sort((a, b) => a[0] - b[0]);
      const [bottomLeft, bottomRight] = sorted.slice(2).sort((a, b) => a[0] - b[0]);
      const zone = [topLeft, topRight, bottomRight, [bottomRight[0], canvas.height],
                    [bottomLeft[0], canvas.height], bottomLeft];
      ctx.beginPath();
      zone.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.beginPath();  // the door line people step over
      ctx.lineWidth = 5;
      ctx.moveTo(...bottomLeft);
      ctx.lineTo(...bottomRight);
      ctx.stroke();
    }

    points.forEach(([x, y]) => {
      ctx.beginPath();
      ctx.arc(x, y, 9, 0, 2 * Math.PI);
      ctx.fillStyle = "#ffffff";
      ctx.fill();
      ctx.lineWidth = 3;
      ctx.stroke();
    });

    input.value = JSON.stringify(corners);
    saveButton.disabled = corners.length !== 4;
    hint.textContent = corners.length === 4 ? "Door marked" : `${corners.length} of 4 corners`;
  }

  canvas.addEventListener("click", (event) => {
    if (corners.length === 4) return;
    const box = canvas.getBoundingClientRect();
    corners.push([(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height]);
    draw();
  });

  document.getElementById("door-reset").addEventListener("click", () => {
    corners = [];
    draw();
  });

  const lastButton = document.getElementById("door-last");
  if (lastButton) {
    lastButton.addEventListener("click", () => {
      corners = JSON.parse(lastButton.dataset.door);
      draw();
    });
  }

  if (frame.complete) draw();
  else frame.addEventListener("load", draw);
}
