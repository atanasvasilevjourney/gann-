const GLYPHS = {
  Sun: "☉", Moon: "☽", Mercury: "☿", Venus: "♀", Mars: "♂",
  Jupiter: "♃", Saturn: "♄", Uranus: "♅", Neptune: "♆", Pluto: "♇",
  MeanNode: "☊", TrueNode: "☊", Rahu: "☊", Ketu: "☋",
};

const COLORS = {
  Sun: "#f0c56a", Moon: "#d5e2f5", Mercury: "#c9c2b2", Venus: "#e7b07a",
  Mars: "#e07a6a", Jupiter: "#e0b15a", Saturn: "#d8c59a", Uranus: "#7fd4e8",
  Neptune: "#6aa7e8", Pluto: "#b48ad6", MeanNode: "#c8b48a", TrueNode: "#c8b48a",
  Rahu: "#c8b48a", Ketu: "#8f8674",
};

const SIGNS = ["♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓"];
const SIGN_NAMES = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"];

const state = {
  natal: null,
  sky: null,
  brief: null,
  gann: null,
  markets: null,
  chart: null,
  marketGroup: "indices",
  marketSymbol: "SPY",
  marketInterval: "1d",
  manual: null,
  highlight: null,
  majorOnly: true,
};

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
}

async function get(path) {
  const res = await fetch(path);
  if (!res.ok) throw new Error("Request failed");
  return res.json();
}

function localDate(date = new Date()) {
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}

function moonPhaseName(angle) {
  const names = ["New moon", "Waxing crescent", "First quarter", "Waxing gibbous", "Full moon", "Waning gibbous", "Last quarter", "Waning crescent"];
  return names[Math.round(((angle % 360) / 360) * 8) % 8];
}

function paintMoon(angle) {
  const disc = document.getElementById("moonDisc");
  const illum = (1 - Math.cos((angle * Math.PI) / 180)) / 2;
  const waxing = angle < 180;
  disc.style.background = waxing
    ? `linear-gradient(90deg, #1a2233 ${Math.max(0, 50 - illum * 50)}%, #e7eef8 50%)`
    : `linear-gradient(90deg, #e7eef8 50%, #1a2233 ${Math.min(100, 50 + illum * 50)}%)`;
  document.getElementById("moonLabel").textContent = moonPhaseName(angle);
}

function startSky() {
  const canvas = document.getElementById("stars");
  const ctx = canvas.getContext("2d");
  const stars = [];
  function resize() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  }
  function seed() {
    stars.length = 0;
    const count = Math.round((canvas.width * canvas.height) / 4500);
    for (let i = 0; i < count; i += 1) {
      stars.push({
        x: Math.random() * canvas.width,
        y: Math.random() * canvas.height,
        r: Math.random() * 1.3 + 0.2,
        a: Math.random() * 0.7 + 0.2,
        tw: Math.random() * Math.PI * 2,
      });
    }
  }
  function frame(time) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    stars.forEach((star) => {
      const alpha = star.a * (0.65 + 0.35 * Math.sin(time / 900 + star.tw));
      ctx.fillStyle = `rgba(255, 244, 220, ${alpha})`;
      ctx.beginPath();
      ctx.arc(star.x, star.y, star.r, 0, Math.PI * 2);
      ctx.fill();
    });
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      requestAnimationFrame(frame);
    }
  }
  resize();
  seed();
  window.addEventListener("resize", () => { resize(); seed(); });
  frame(0);
}

function placeOrrery(sky) {
  const host = document.getElementById("orreryBodies");
  const bodies = sky.planets.filter((planet) => !planet.name.includes("Node"));
  const box = host.parentElement.getBoundingClientRect();
  const placed = bodies.map((planet, index) => {
    const ring = index < 4 ? 0 : index < 7 ? 1 : 2;
    const rx = [90, 160, 235][ring] * Math.min(1, box.width / 720);
    const ry = [46, 75, 105][ring];
    const ang = ((planet.longitude - 90) * Math.PI) / 180;
    return {
      planet,
      ang,
      x: box.width / 2 + Math.cos(ang) * rx,
      y: box.height * 0.46 + Math.sin(ang) * ry,
    };
  });
  for (let pass = 0; pass < 8; pass += 1) {
    for (let i = 0; i < placed.length; i += 1) {
      for (let j = i + 1; j < placed.length; j += 1) {
        const dx = placed[j].x - placed[i].x;
        const dy = placed[j].y - placed[i].y;
        const dist = Math.hypot(dx, dy) || 0.01;
        if (dist < 38) {
          const push = (38 - dist) / 2;
          placed[i].x -= (dx / dist) * push;
          placed[i].y -= (dy / dist) * push;
          placed[j].x += (dx / dist) * push;
          placed[j].y += (dy / dist) * push;
        }
      }
    }
  }
  host.innerHTML = placed.map(({ planet, ang, x, y }) => {
    const outward = Math.cos(ang) >= 0 ? 1 : -1;
    const labelShift = `translate(${outward > 0 ? "12px" : "calc(-100% - 12px)"}, -50%)`;
    return `<button class="planet-orb" type="button" data-name="${escapeHtml(planet.name)}" style="left:${x}px;top:${y}px;background:${COLORS[planet.name] || "#ddd"}" title="${escapeHtml(planet.name)} · ${escapeHtml(planet.sign)} ${escapeHtml(planet.degree_in_sign)}°">${escapeHtml(GLYPHS[planet.name] || planet.name.slice(0, 1))}<span style="transform:${labelShift}">${escapeHtml(planet.name)}</span></button>`;
  }).join("");
}

function drawWheel(natal) {
  const canvas = document.getElementById("wheel");
  const ctx = canvas.getContext("2d");
  const size = canvas.width;
  const cx = size / 2;
  const cy = size / 2;
  ctx.clearRect(0, 0, size, size);

  const glow = ctx.createRadialGradient(cx, cy, 40, cx, cy, 300);
  glow.addColorStop(0, "rgba(231, 201, 138, 0.16)");
  glow.addColorStop(1, "rgba(4, 6, 14, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, size, size);

  ctx.strokeStyle = "rgba(231, 201, 138, 0.8)";
  ctx.lineWidth = 1.4;
  [292, 246, 168, 112].forEach((radius) => {
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.stroke();
  });

  for (let i = 0; i < 12; i += 1) {
    const start = ((i * 30 - 90) * Math.PI) / 180;
    ctx.beginPath();
    ctx.moveTo(cx + Math.cos(start) * 168, cy + Math.sin(start) * 168);
    ctx.lineTo(cx + Math.cos(start) * 292, cy + Math.sin(start) * 292);
    ctx.strokeStyle = "rgba(158, 196, 230, 0.28)";
    ctx.stroke();
    const mid = (((i * 30 + 15) - 90) * Math.PI) / 180;
    ctx.fillStyle = "#e7c98a";
    ctx.font = "22px serif";
    ctx.fillText(SIGNS[i], cx + Math.cos(mid) * 268 - 8, cy + Math.sin(mid) * 268 + 7);
  }

  for (let i = 0; i < 12; i += 1) {
    const cusp = ((natal.ascendant + i * 30 - 90) * Math.PI) / 180;
    ctx.beginPath();
    ctx.moveTo(cx + Math.cos(cusp) * 112, cy + Math.sin(cusp) * 112);
    ctx.lineTo(cx + Math.cos(cusp) * 246, cy + Math.sin(cusp) * 246);
    ctx.strokeStyle = i === 0 ? "rgba(231, 201, 138, 0.95)" : "rgba(231, 201, 138, 0.28)";
    ctx.stroke();
    const mid = ((natal.ascendant + i * 30 + 15 - 90) * Math.PI) / 180;
    ctx.fillStyle = "#c9d4e8";
    ctx.font = "13px Outfit, sans-serif";
    ctx.fillText(String(i + 1), cx + Math.cos(mid) * 226 - 4, cy + Math.sin(mid) * 226 + 4);
  }

  const plotted = natal.planets
    .filter((planet) => planet.name !== "MeanNode")
    .slice()
    .sort((a, b) => a.longitude - b.longitude);
  const lanes = [128, 148, 164];
  const placed = [];
  plotted.forEach((planet) => {
    let lane = 0;
    placed.forEach((other) => {
      const sep = Math.min(Math.abs(planet.longitude - other.longitude), 360 - Math.abs(planet.longitude - other.longitude));
      if (sep < 12 && other.lane === lane) lane = Math.min(lane + 1, lanes.length - 1);
    });
    placed.push({ ...planet, lane });
    const radius = lanes[lane];
    const ang = ((planet.longitude - 90) * Math.PI) / 180;
    const x = cx + Math.cos(ang) * radius;
    const y = cy + Math.sin(ang) * radius;
    ctx.beginPath();
    ctx.fillStyle = COLORS[planet.name] || "#fff";
    ctx.shadowColor = COLORS[planet.name] || "#fff";
    ctx.shadowBlur = state.highlight === planet.name ? 18 : 10;
    ctx.arc(x, y, state.highlight === planet.name ? 11 : 9, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.fillStyle = "#14110c";
    ctx.font = "12px serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(GLYPHS[planet.name] || planet.name.slice(0, 2), x, y + 0.5);
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
  });

  ctx.fillStyle = "#e7c98a";
  ctx.font = "14px Outfit, sans-serif";
  ctx.fillText("ASC", cx + Math.cos(((natal.ascendant - 90) * Math.PI) / 180) * 92 - 12, cy + Math.sin(((natal.ascendant - 90) * Math.PI) / 180) * 92);
}

function renderNatal(natal) {
  state.natal = natal;
  document.getElementById("profile").textContent =
    `${natal.profile.name} · ${natal.profile.birth_date} ${natal.profile.birth_time} · ${natal.profile.city} · ${natal.zodiac} · ASC ${natal.ascendant_sign}`;
  document.getElementById("chartNote").textContent = natal.note + " Hover the wheel for the house under the pointer.";
  document.getElementById("natalList").innerHTML = natal.planets.map((planet) => `
    <button class="row" type="button" data-name="${escapeHtml(planet.name)}">
      <span class="glyph" style="background:${COLORS[planet.name] || "#ddd"}">${escapeHtml(GLYPHS[planet.name] || "•")}</span>
      <span><strong>${escapeHtml(planet.name)}</strong><small>${escapeHtml(planet.meaning)}</small></span>
      <span>${escapeHtml(planet.sign)} ${escapeHtml(planet.degree_in_sign)}°<small>House ${escapeHtml(planet.house)} · ${escapeHtml(planet.house_meaning)}</small></span>
    </button>`).join("");
  drawWheel(natal);
}

function renderSky(sky) {
  state.sky = sky;
  paintMoon(sky.moon_phase_angle);
  placeOrrery(sky);
  document.getElementById("skyGrid").innerHTML = sky.planets.map((planet) => `
    <article class="sky-card">
      <span class="glyph" style="background:${COLORS[planet.name] || "#ddd"}">${escapeHtml(GLYPHS[planet.name] || "•")}</span>
      <strong>${escapeHtml(planet.name)}</strong>
      <small>${escapeHtml(planet.sign)} ${escapeHtml(planet.degree_in_sign)}° · ${escapeHtml(planet.longitude)}°</small>
      <small>${escapeHtml(planet.meaning)}</small>
      <span class="badge ${planet.retrograde ? "rx" : "dx"}">${planet.retrograde ? "Retrograde" : "Direct"}</span>
    </article>`).join("");
  renderAspects();
}

function renderAspects() {
  const aspects = state.sky.aspects.filter((aspect) => !state.majorOnly || ["conjunction", "opposition", "trine", "square"].includes(aspect.aspect));
  document.getElementById("aspects").innerHTML = aspects.slice(0, 24).map((aspect) => `
    <div class="aspect">
      <div><strong>${escapeHtml(aspect.body_a)} ${escapeHtml(aspect.aspect)} ${escapeHtml(aspect.body_b)}</strong><small>${escapeHtml(aspect.meaning)}</small></div>
      <span>orb ${escapeHtml(aspect.orb)}°</span>
    </div>`).join("") || `<p class="note">No major aspects inside the current orb.</p>`;
}

function sessionMinute(stamp) {
  const [hour, minute] = stamp.split(":").map(Number);
  return hour * 60 + minute;
}

function renderTiming(data) {
  document.getElementById("timingNote").textContent = `${data.session}. ${data.note}`;
  const start = 9 * 60 + 30;
  const end = 16 * 60;
  document.getElementById("timeline").innerHTML = data.windows.map((window) => {
    const pct = ((sessionMinute(window.eastern) - start) / (end - start)) * 100;
    return `<span class="tick" style="left:${Math.max(0, Math.min(100, pct))}%" title="${escapeHtml(window.eastern)} ${escapeHtml(window.label)}"></span>`;
  }).join("");
  const rows = data.windows.length ? data.windows : [{ eastern: "—", pacific: "—", label: "No timed window", note: data.note }];
  document.getElementById("windows").innerHTML = rows.map((window) => `
    <article class="window">
      <strong>${escapeHtml(window.eastern)} ET · ${escapeHtml(window.pacific)} PT</strong>
      <div>${escapeHtml(window.label)}</div>
      <small>${escapeHtml(window.note)}</small>
    </article>`).join("");
}

function buildStrip(targetId, selected) {
  const start = new Date(`${selected}T12:00:00`);
  const mondayOffset = (start.getDay() + 6) % 7;
  start.setDate(start.getDate() - mondayOffset);
  const labels = ["Mon", "Tue", "Wed", "Thu", "Fri"];
  document.getElementById(targetId).innerHTML = labels.map((label, index) => {
    const day = new Date(start);
    day.setDate(start.getDate() + index);
    const iso = localDate(day);
    return `<button type="button" class="chip ${iso === selected ? "active" : ""}" data-day="${iso}">${label} ${iso.slice(8)}</button>`;
  }).join("");
}

function renderBrief(data) {
  state.brief = data;
  document.getElementById("briefDate").value = data.date;
  document.getElementById("briefNote").textContent = data.note;
  document.getElementById("briefUpdated").textContent = `Window ${data.window_start} to ${data.window_end}. Updated ${data.generated_at.replace("T", " ").replace("+00:00", " UTC")}.`;
  buildStrip("briefStrip", data.date);
  const current = data.current;
  document.getElementById("briefNow").innerHTML = `
    <p class="eyebrow">${escapeHtml(current.phase)} · Moon in ${escapeHtml(current.moon_sign)}</p>
    <h3>${escapeHtml(current.title)}</h3>
    <p>${escapeHtml(current.body)}</p>
    <small>${escapeHtml(current.watch)}</small>`;
  document.getElementById("briefList").innerHTML = data.changes.map((item) => `
    <article class="brief-card ${escapeHtml(item.status)}">
      <div class="brief-meta">
        <span>${escapeHtml(item.date)}</span>
        <span>${escapeHtml(item.label)}</span>
        <span>${escapeHtml(item.status)}</span>
      </div>
      <h3>${escapeHtml(item.title)}</h3>
      <p>${escapeHtml(item.text || item.body)}</p>
      <small>${escapeHtml(item.watch)}</small>
    </article>`).join("") || `<p class="note">No cycle change in this imaging window.</p>`;
}

function renderGann(data) {
  state.gann = data;
  document.getElementById("gannDate").value = data.date;
  document.getElementById("gannSymbol").value = data.symbol;
  document.getElementById("gannAnchorDate").value = data.anchor_date;
  document.getElementById("gannAnchorPrice").value = data.anchor_price;
  document.getElementById("gannNote").textContent = data.note;
  const nearest = data.nearest_square || {};
  const gannDigits = Number(data.anchor_price) > 20 ? 2 : 4;
  const fmt = (value) => value == null || value === "" ? "" : Number(value).toFixed(gannDigits);
  const closeText = data.last_close == null ? "anchor price" : `last close ${fmt(data.last_close)}`;
  const fan = Object.entries(data.gann_fan || {}).map(([name, price]) => `${name} ${fmt(price)}`).join(" · ");
  document.getElementById("gannNow").innerHTML = `
    <p class="eyebrow">${escapeHtml(data.symbol)} · anchor ${escapeHtml(data.anchor_date)}</p>
    <h3>Square of Nine from ${escapeHtml(fmt(data.anchor_price))}</h3>
    <p>Using ${escapeHtml(closeText)}. Nearest Square of Nine level ${escapeHtml(fmt(nearest.price))} at ${escapeHtml(nearest.angle_deg)}° ${escapeHtml(nearest.direction)} (${escapeHtml(nearest.distance_pct)}% away).</p>
    <p>${fan ? `Gann fan on the last bar: ${escapeHtml(fan)}.` : "Fan rays need market bars for this symbol."}</p>
    <small>${escapeHtml(nearest.watch || data.note)}</small>`;
  document.getElementById("gannSquare").innerHTML = (data.nearby_square || []).map((row) => `
    <div class="gann-row">
      <strong>${escapeHtml(fmt(row.price))}</strong>
      <span>${escapeHtml(row.angle_deg)}°</span>
      <span>${escapeHtml(row.direction)}</span>
      <span>${escapeHtml(row.angle_class)} · turn ${escapeHtml(row.turn)}</span>
    </div>`).join("") || `<p class="note">No Square of Nine level near the reference price.</p>`;
  const geometry = data.geometry;
  const geometryCards = geometry ? geometry.projections.map((item) => `
    <article class="brief-card ahead">
      <div class="brief-meta"><span>${escapeHtml(item.date || "beyond loaded bars")}</span><span>Geometric projection</span><span>x${escapeHtml(item.multiple)}</span></div>
      <h3>${escapeHtml(item.rounded_candles)} candles from the swing start</h3>
      <p>Last swing ${escapeHtml(geometry.start_date)} to ${escapeHtml(geometry.end_date)} covered ${escapeHtml(geometry.delta_bars)} bars and ${escapeHtml(geometry.delta_price)} points. Distance ${escapeHtml(geometry.distance)}, angle ${escapeHtml(geometry.angle_deg)}°.</p>
      <small>${escapeHtml(geometry.watch)}</small>
    </article>`) : [];
  const cycleCards = (data.cycles || []).slice(0, 18).map((item) => `
    <article class="brief-card ${item.date === data.date ? "today" : item.date < data.date ? "passed" : "ahead"}">
      <div class="brief-meta"><span>${escapeHtml(item.date)}</span><span>${escapeHtml(item.source)}</span><span>${escapeHtml(item.bars_or_days)} days</span></div>
      <h3>${escapeHtml(item.source.replaceAll("_", " "))} cycle</h3>
      <p>Counted ${escapeHtml(item.bars_or_days)} calendar days from the anchor ${escapeHtml(data.anchor_date)}. This is a time window.</p>
      <small>Watch point only. Confirm with price. This is not a trade call.</small>
    </article>`);
  const squareTimeCards = (data.square_time || []).slice(0, 8).map((item) => `
    <article class="brief-card ahead">
      <div class="brief-meta"><span>${escapeHtml(item.date)}</span><span>Square of Nine time</span><span>${escapeHtml(item.angle_deg)}°</span></div>
      <h3>${escapeHtml(item.bars_or_days)} days · ${escapeHtml(item.angle_deg)}°</h3>
      <p>Square of Nine time rotation from the anchor. The date is a watch window.</p>
      <small>Watch point only. Confirm with price. This is not a trade call.</small>
    </article>`);
  document.getElementById("gannCycles").innerHTML = [...geometryCards, ...squareTimeCards, ...cycleCards].join("")
    || `<p class="note">No Gann cycle or projection in this window.</p>`;
  const combined = (data.combined || []).filter((item) => item.astro && item.astro.length);
  document.getElementById("gannCombined").innerHTML = combined.map((item) => `
    <article class="brief-card ${item.date === data.date ? "today" : ""}">
      <div class="brief-meta"><span>${escapeHtml(item.date)}</span><span>Gann and astro</span></div>
      <h3>${escapeHtml(item.gann)}</h3>
      <p>Astro cycle changes within one day: ${escapeHtml(item.astro.join("; "))}.</p>
      <small>${escapeHtml(item.watch)}</small>
    </article>`).join("") || `<p class="note">No Gann date in this window sits within one day of an astro cycle change.</p>`;
}

function fitPriceCanvas(canvas) {
  const cssWidth = Math.max(canvas.clientWidth || 1100, 320);
  const cssHeight = Math.round(cssWidth * 460 / 1100);
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(cssWidth * ratio);
  canvas.height = Math.round(cssHeight * ratio);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  return { ctx, width: cssWidth, height: cssHeight };
}

function drawPriceChart(chart) {
  const canvas = document.getElementById("priceChart");
  const fitted = fitPriceCanvas(canvas);
  const ctx = fitted.ctx;
  const width = fitted.width;
  const height = fitted.height;
  ctx.clearRect(0, 0, width, height);
  const bars = chart.bars || [];
  if (!bars.length) return;
  const pad = { left: 68, right: 78, top: 22, bottom: 36 };
  const prices = bars.flatMap((bar) => [bar.high, bar.low]);
  let min = Math.min(...prices);
  let max = Math.max(...prices);
  const padPrice = Math.max((max - min) * 0.06, 1e-6);
  min -= padPrice;
  max += padPrice;
  const span = Math.max(max - min, 1e-6);
  const xAt = (index) => pad.left + (index + 0.5) * ((width - pad.left - pad.right) / bars.length);
  const yAt = (price) => pad.top + ((max - price) / span) * (height - pad.top - pad.bottom);
  const priceText = (price) => Number(price).toFixed(price > 20 ? 2 : 4);
  const labeled = [];
  const canLabel = (y) => labeled.every((other) => Math.abs(other - y) >= 13);
  ctx.strokeStyle = "rgba(231, 214, 176, 0.12)";
  ctx.fillStyle = "#b7c0d4";
  ctx.font = "12px Outfit, sans-serif";
  for (let step = 0; step <= 4; step += 1) {
    const price = max - (span * step) / 4;
    const y = yAt(price);
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(width - pad.right, y);
    ctx.stroke();
    ctx.fillText(priceText(price), 6, y + 4);
  }
  const boxLevels = chart.box && chart.box.price_levels ? chart.box.price_levels : {};
  ["0", "4/8", "8/8", "1/3", "2/3"].forEach((label) => {
    const price = boxLevels[label];
    if (price == null || price < min || price > max) return;
    const y = yAt(price);
    ctx.strokeStyle = "rgba(183, 192, 212, 0.35)";
    ctx.setLineDash([6, 5]);
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(width - pad.right, y);
    ctx.stroke();
    ctx.setLineDash([]);
  });
  const boxTimes = chart.box && chart.box.time_levels ? chart.box.time_levels : {};
  ["1/3", "4/8", "2/3", "8/8"].forEach((label) => {
    const stamp = boxTimes[label];
    if (!stamp) return;
    const barIndex = bars.findIndex((bar) => bar.time >= stamp);
    if (barIndex < 0) return;
    const x = xAt(barIndex);
    ctx.strokeStyle = "rgba(183, 192, 212, 0.4)";
    ctx.setLineDash([3, 4]);
    ctx.beginPath();
    ctx.moveTo(x, pad.top);
    ctx.lineTo(x, height - pad.bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#b7c0d4";
    ctx.fillText(label, x + 3, height - pad.bottom - 6);
  });
  const readingLevels = [...((chart.reading && chart.reading.upside) || []), ...((chart.reading && chart.reading.downside) || [])];
  readingLevels.filter((level) => level.price >= min && level.price <= max).forEach((level) => {
    const y = yAt(level.price);
    ctx.strokeStyle = "rgba(231, 201, 138, 0.28)";
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(width - pad.right, y);
    ctx.stroke();
  });
  (chart.planetary_lines || []).filter((line) => line.price >= min && line.price <= max).forEach((line) => {
    const y = yAt(line.price);
    ctx.strokeStyle = "rgba(142, 224, 192, 0.35)";
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(width - pad.right, y);
    ctx.stroke();
  });
  (chart.degree_price || []).filter((level) => level.price >= min && level.price <= max).forEach((level) => {
    const y = yAt(level.price);
    ctx.strokeStyle = "rgba(201, 182, 255, 0.45)";
    ctx.setLineDash([1, 4]);
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(width - pad.right, y);
    ctx.stroke();
    ctx.setLineDash([]);
    if (canLabel(y)) {
      labeled.push(y);
      ctx.fillStyle = "#c9b6ff";
      ctx.fillText(level.body.slice(0, 3), width - pad.right + 6, y + 3);
    }
  });
  const candle = Math.max(2, ((width - pad.left - pad.right) / bars.length) * 0.62);
  bars.forEach((bar, index) => {
    const x = xAt(index);
    const up = bar.close >= bar.open;
    ctx.strokeStyle = up ? "#8ee0c0" : "#ef8d8d";
    ctx.fillStyle = up ? "#8ee0c0" : "#ef8d8d";
    ctx.beginPath();
    ctx.moveTo(x, yAt(bar.high));
    ctx.lineTo(x, yAt(bar.low));
    ctx.stroke();
    const top = yAt(Math.max(bar.open, bar.close));
    const bottom = yAt(Math.min(bar.open, bar.close));
    ctx.fillRect(x - candle / 2, top, candle, Math.max(1, bottom - top));
  });
  (chart.square_of_nine || []).filter((level) => level.price >= min && level.price <= max).forEach((level) => {
    const y = yAt(level.price);
    ctx.strokeStyle = level.angle_class === "CARDINAL" ? "rgba(158, 216, 255, 0.85)" : "rgba(231, 201, 138, 0.7)";
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(width - pad.right, y);
    ctx.stroke();
    ctx.setLineDash([]);
    if (canLabel(y)) {
      labeled.push(y);
      ctx.fillStyle = "#e7c98a";
      ctx.fillText(`So9 ${Math.round(level.angle_deg)}°`, width - pad.right + 6, y - 2);
    }
  });
  const fanColors = {
    "8x1": "#7fb4d8",
    "4x1": "#9ed8ff",
    "3x1": "#b7c0d4",
    "2x1": "#9ed8ff",
    "1x1": "#e7c98a",
    "1x2": "#8ee0c0",
    "1x3": "#a8d8c4",
    "1x4": "#c9b6ff",
    "1x8": "#d7c6ff",
  };
  (chart.fans || []).forEach((fan) => {
    ctx.strokeStyle = fanColors[fan.name] || "#ddd";
    ctx.lineWidth = fan.name === "1x1" ? 2 : 1;
    ctx.beginPath();
    let started = false;
    fan.points.forEach((point) => {
      const barIndex = bars.findIndex((bar) => bar.time === point.time);
      if (barIndex < 0 || point.price < min || point.price > max) {
        started = false;
        return;
      }
      const x = xAt(barIndex);
      const y = yAt(point.price);
      if (!started) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
      started = true;
    });
    ctx.stroke();
    ctx.lineWidth = 1;
  });
  (chart.astro_cycles || []).forEach((cycle) => {
    const barIndex = bars.findIndex((bar) => bar.time >= cycle.date);
    if (barIndex < 0) return;
    const x = xAt(barIndex);
    ctx.strokeStyle = cycle.kind.includes("eclipse") ? "rgba(231, 201, 138, 0.85)" : "rgba(158, 216, 255, 0.28)";
    ctx.beginPath();
    ctx.moveTo(x, pad.top);
    ctx.lineTo(x, height - pad.bottom);
    ctx.stroke();
  });
  ((chart.geometry && chart.geometry.projections) || []).forEach((item) => {
    if (!item.date) return;
    const barIndex = bars.findIndex((bar) => bar.time >= item.date);
    if (barIndex < 0) return;
    const x = xAt(barIndex);
    ctx.strokeStyle = "rgba(201, 182, 255, 0.75)";
    ctx.setLineDash([2, 3]);
    ctx.beginPath();
    ctx.moveTo(x, pad.top);
    ctx.lineTo(x, height - pad.bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#c9b6ff";
    ctx.fillText(`x${item.multiple}`, x + 3, pad.top + 12);
  });
  ((chart.ellipse && chart.ellipse.projections) || []).forEach((item) => {
    if (!item.date) return;
    const barIndex = bars.findIndex((bar) => bar.time >= item.date);
    if (barIndex < 0) return;
    const x = xAt(barIndex);
    ctx.strokeStyle = "rgba(142, 224, 192, 0.7)";
    ctx.beginPath();
    ctx.moveTo(x, pad.top);
    ctx.lineTo(x, height - pad.bottom);
    ctx.stroke();
    ctx.fillStyle = "#8ee0c0";
    ctx.fillText(`${Math.round(item.angle_deg)}°`, x + 3, pad.top + 24);
  });
  ((chart.vibration && chart.vibration.hits) || []).forEach((item) => {
    const barIndex = bars.findIndex((bar) => bar.time >= item.date);
    if (barIndex < 0) return;
    const x = xAt(barIndex);
    ctx.strokeStyle = "rgba(239, 141, 141, 0.55)";
    ctx.setLineDash([1, 3]);
    ctx.beginPath();
    ctx.moveTo(x, pad.top);
    ctx.lineTo(x, height - pad.bottom);
    ctx.stroke();
    ctx.setLineDash([]);
  });
  ctx.fillStyle = "#b7c0d4";
  ctx.fillText(bars[0].time, pad.left, height - 12);
  ctx.fillText(bars[bars.length - 1].time, width - pad.right - 78, height - 12);
}

function renderMarketReading(chart) {
  const reading = chart.reading;
  const host = document.getElementById("marketReading");
  if (!reading) {
    host.innerHTML = "";
    return;
  }
  const digits = chart.last_close > 20 ? 2 : 4;
  const levelList = (rows) => (rows || []).map((row) =>
    `<li><strong>${escapeHtml(Number(row.price).toFixed(digits))}</strong> ${escapeHtml(row.label)}</li>`
  ).join("") || "<li>No level on this side of the last close.</li>";
  const score = reading.score || {};
  const moon = reading.moon;
  const windows = (reading.windows || []).slice(0, 12).map((item) =>
    `<li>${escapeHtml(item.date)} · score ${escapeHtml(item.score)}</li>`
  ).join("") || "<li>No forward window scored 60 in the next 30 days.</li>";
  host.innerHTML = `
    <article class="reading-card">
      <h3>Market reading</h3>
      <p>${escapeHtml(reading.trend_text || "")}</p>
      <p>${reading.swing ? `Latest confirmed swing: ${escapeHtml(reading.swing.kind)} at ${escapeHtml(Number(reading.swing.price).toFixed(digits))} on ${escapeHtml(reading.swing.date)}.` : "No confirmed swing yet."}</p>
      <p>Score ${escapeHtml(score.score)} · ${escapeHtml(score.confirmation || "")} on ${escapeHtml(score.date || chart.date)}. ${(score.reasons || []).map((reason) => escapeHtml(reason)).join(" · ")}</p>
      ${moon ? `<p>${escapeHtml(moon.label)}: ${escapeHtml(moon.perigee_km)} km at ${escapeHtml(moon.perigee_time)}.</p>` : ""}
      <small>${escapeHtml(reading.note)}</small>
    </article>
    <div class="reading-grid">
      <article class="reading-card"><h3>Upside levels</h3><ul>${levelList(reading.upside)}</ul></article>
      <article class="reading-card"><h3>Downside levels</h3><ul>${levelList(reading.downside)}</ul></article>
    </div>
    <article class="reading-card"><h3>Upcoming windows</h3><ul>${windows}</ul></article>`;
}

function renderMarketChart(chart) {
  state.chart = chart;
  state.marketSymbol = chart.symbol;
  state.marketInterval = chart.interval || state.marketInterval;
  document.querySelectorAll("#marketIntervals [data-interval]").forEach((button) => {
    button.classList.toggle("active", button.dataset.interval === state.marketInterval);
  });
  renderMarketReading(chart);
  document.getElementById("marketDate").value = chart.date;
  document.getElementById("marketTitle").textContent = `${chart.symbol} · ${Number(chart.last_close).toFixed(chart.last_close > 20 ? 2 : 4)}`;
  document.getElementById("marketNote").textContent =
    `${chart.symbol} last ${Number(chart.last_close).toFixed(chart.last_close > 20 ? 2 : 4)}, Square of Nine anchored at ${Number(chart.anchor_price).toFixed(chart.anchor_price > 20 ? 2 : 4)} on ${chart.anchor_date}, scale ${chart.square_scale}. Fan ${chart.fan_direction || ""} from ${chart.fan_anchor_date}. ${chart.note}`;
  document.querySelectorAll("#marketGroups [data-group]").forEach((button) => {
    button.classList.toggle("active", button.dataset.group === chart.group);
  });
  document.querySelectorAll("#marketSymbols [data-symbol]").forEach((button) => {
    button.classList.toggle("active", button.dataset.symbol === chart.symbol);
  });
  drawPriceChart(chart);
  const priceDigits = chart.last_close > 20 ? 2 : 4;
  document.getElementById("marketSquare").innerHTML = (chart.square_of_nine || []).map((row) => `
    <div class="gann-row">
      <strong>${escapeHtml(Number(row.price).toFixed(priceDigits))}</strong>
      <span>${escapeHtml(row.angle_deg)}°</span>
      <span>${escapeHtml(row.direction)}</span>
      <span>${escapeHtml(row.angle_class)}</span>
    </div>`).join("") || `<p class="note">No Square of Nine level inside the chart range.</p>`;
  const geometry = ((chart.geometry && chart.geometry.projections) || []).map((item) => `
    <article class="brief-card ahead">
      <div class="brief-meta"><span>${escapeHtml(item.date || "ahead")}</span><span>Geometric projection</span><span>x${escapeHtml(item.multiple)}</span></div>
      <h3>${escapeHtml(item.candles)} candles</h3>
      <p>Projected from the last completed swing on ${escapeHtml(chart.symbol)}.</p>
      <small>${escapeHtml(chart.note)}</small>
    </article>`);
  const cycles = (chart.gann_cycles || []).slice(0, 8).map((item) => `
    <article class="brief-card">
      <div class="brief-meta"><span>${escapeHtml(item.date)}</span><span>${escapeHtml(item.source)}</span><span>${escapeHtml(item.bars_or_days)} days</span></div>
      <h3>${escapeHtml(item.source.replaceAll("_", " "))} cycle</h3>
      <p>Gann time count from the chart anchor.</p>
      <small>${escapeHtml(chart.note)}</small>
    </article>`);
  const degrees = (chart.degree_price || []).slice(0, 6).map((item) => `
    <article class="brief-card">
      <div class="brief-meta"><span>${escapeHtml(item.body)}</span><span>Degree price</span></div>
      <h3>${escapeHtml(Number(item.price).toFixed(priceDigits))}</h3>
      <p>${escapeHtml(item.body)} at ${escapeHtml(item.longitude)}° mapped onto this market's price block.</p>
      <small>${escapeHtml(chart.note)}</small>
    </article>`);
  const planets = (chart.planetary_lines || []).slice(0, 6).map((item) => `
    <article class="brief-card">
      <div class="brief-meta"><span>${escapeHtml(item.body)}</span><span>Planetary price line</span><span>harmonic ${escapeHtml(item.harmonic)}</span></div>
      <h3>${escapeHtml(Number(item.price).toFixed(priceDigits))}</h3>
      <p>${escapeHtml(item.body)} longitude harmonic mapped onto this market's price.</p>
      <small>${escapeHtml(chart.note)}</small>
    </article>`);
  const ellipse = ((chart.ellipse && chart.ellipse.projections) || []).map((item) => `
    <article class="brief-card ahead">
      <div class="brief-meta"><span>${escapeHtml(item.date || "ahead")}</span><span>Ellipse arc</span><span>${escapeHtml(item.angle_deg)}°</span></div>
      <h3>${escapeHtml(item.arc_bars)} bars</h3>
      <p>Arc length from the last swing. The same elapsed time is ${escapeHtml(item.bars_15m_from_4h)} bars on a 15-minute chart if the swing was measured on 4-hour bars.</p>
      <small>${escapeHtml(chart.note)}</small>
    </article>`);
  const vibration = ((chart.vibration && chart.vibration.hits) || []).slice(0, 6).map((item) => `
    <article class="brief-card">
      <div class="brief-meta"><span>${escapeHtml(item.date)}</span><span>Mercury–Pluto vibration</span><span>${escapeHtml(item.separation)}°</span></div>
      <h3>${escapeHtml(item.separation)}°</h3>
      <p>Returns to the ${escapeHtml(chart.vibration.separation)}° Mercury–Pluto angle measured at the chart anchor.</p>
      <small>${escapeHtml(chart.note)}</small>
    </article>`);
  const ascendant = ((chart.ascendant && chart.ascendant.milestones) || []).map((item) => `
    <article class="brief-card">
      <div class="brief-meta"><span>${escapeHtml(item.time)}</span><span>Ascendant</span><span>${escapeHtml(item.degrees)}°</span></div>
      <h3>${escapeHtml(item.ascendant)}°</h3>
      <p>Ascendant moved ${escapeHtml(item.degrees)}° from the daily-open reference in ${escapeHtml(chart.ascendant.city)}.</p>
      <small>${escapeHtml(chart.note)}</small>
    </article>`);
  document.getElementById("marketWindows").innerHTML = [...geometry, ...ellipse, ...cycles, ...vibration, ...ascendant, ...degrees, ...planets].join("")
    || `<p class="note">No projection window on this chart.</p>`;
}

function renderMarketControls(catalog) {
  state.markets = catalog;
  document.getElementById("marketGroups").innerHTML = Object.entries(catalog.labels).map(([key, label]) =>
    `<button type="button" class="chip ${key === state.marketGroup ? "active" : ""}" data-group="${key}">${escapeHtml(label)}</button>`
  ).join("");
  const symbols = catalog.groups[state.marketGroup] || [];
  document.getElementById("marketSymbols").innerHTML = symbols.map((symbol) =>
    `<button type="button" class="chip ${symbol === state.marketSymbol ? "active" : ""}" data-symbol="${symbol}">${escapeHtml(symbol)}</button>`
  ).join("");
}

function renderManual(manual) {
  state.manual = manual;
  const houses = Object.entries(manual.houses).map(([key, value]) => `<tr><td>${escapeHtml(key)}</td><td>${escapeHtml(value)}</td></tr>`).join("");
  const planets = Object.entries(manual.planets).map(([key, value]) => `<tr><td>${escapeHtml(key)}</td><td>${escapeHtml(value)}</td></tr>`).join("");
  const aspects = Object.entries(manual.aspects).map(([key, value]) => `<tr><td>${escapeHtml(key)}</td><td>${escapeHtml(value)}</td></tr>`).join("");
  document.getElementById("manualBody").innerHTML = `
    <article class="glass manual-card"><h3>Clock</h3><p>${escapeHtml(manual.gann_note)}</p><p>${escapeHtml(manual.moon_note)}</p></article>
    <article class="glass manual-card"><h3>Houses</h3><table>${houses}</table></article>
    <article class="glass manual-card"><h3>Planets</h3><table>${planets}</table></article>
    <article class="glass manual-card"><h3>Aspects</h3><table>${aspects}</table></article>`;
}

function showTab(name) {
  document.querySelectorAll(".tab").forEach((button) => button.classList.toggle("active", button.dataset.tab === name));
  document.querySelectorAll(".panel").forEach((panel) => panel.classList.toggle("active", panel.dataset.panel === name));
  history.replaceState(null, "", `#${name}`);
  window.scrollTo(0, 0);
  if (name === "markets") {
    loadMarketChart(document.getElementById("marketDate").value || localDate(), state.marketSymbol).catch((error) => {
      document.getElementById("marketNote").textContent = error.message;
    });
  }
}

function bindWheel() {
  const canvas = document.getElementById("wheel");
  const tip = document.getElementById("wheelTip");
  canvas.addEventListener("mousemove", (event) => {
    if (!state.natal) return;
    const rect = canvas.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / rect.width) * canvas.width;
    const y = ((event.clientY - rect.top) / rect.height) * canvas.height;
    const dx = x - canvas.width / 2;
    const dy = y - canvas.height / 2;
    const radius = Math.hypot(dx, dy);
    if (radius < 112 || radius > 292) {
      tip.hidden = true;
      return;
    }
    const longitude = ((Math.atan2(dy, dx) * 180) / Math.PI + 90 + 360) % 360;
    const house = Math.floor(((longitude - state.natal.ascendant + 360) % 360) / 30) + 1;
    const sign = SIGN_NAMES[Math.floor(longitude / 30)];
    const meaning = state.natal.houses[house - 1];
    tip.hidden = false;
    tip.style.left = `${event.clientX - rect.left + 12}px`;
    tip.style.top = `${event.clientY - rect.top + 12}px`;
    tip.textContent = `House ${house} · ${meaning.meaning} · ${sign}`;
  });
  canvas.addEventListener("mouseleave", () => { tip.hidden = true; });
}

function buildDayStrip(selected) {
  buildStrip("dayStrip", selected);
}

async function loadChart() {
  const zodiac = document.querySelector("[data-zodiac].active").dataset.zodiac;
  renderNatal(await get(`/api/natal?zodiac=${zodiac}`));
}

async function loadTiming(day) {
  document.getElementById("timingDate").value = day;
  buildDayStrip(day);
  renderTiming(await get(`/api/timing?date=${day}`));
}

async function loadBrief(day) {
  renderBrief(await get(`/api/brief?date=${day}&span=21`));
}

async function loadMarketChart(day, symbol) {
  const requestId = (state.chartRequest || 0) + 1;
  state.chartRequest = requestId;
  if (!state.markets) renderMarketControls(await get("/api/markets"));
  if (requestId !== state.chartRequest) return;
  state.marketSymbol = symbol || state.marketSymbol;
  const group = Object.entries(state.markets.groups).find(([, symbols]) => symbols.includes(state.marketSymbol));
  if (group) state.marketGroup = group[0];
  renderMarketControls(state.markets);
  const chart = await get(`/api/chart?symbol=${encodeURIComponent(state.marketSymbol)}&date=${day}&interval=${encodeURIComponent(state.marketInterval)}`);
  if (requestId !== state.chartRequest) return;
  renderMarketChart(chart);
}

async function loadGann(day) {
  const symbol = document.getElementById("gannSymbol").value || "SPY";
  const anchorDate = document.getElementById("gannAnchorDate").value;
  const anchorPrice = document.getElementById("gannAnchorPrice").value;
  const params = new URLSearchParams({ date: day, symbol, span: "90" });
  if (anchorDate) params.set("anchor_date", anchorDate);
  if (anchorPrice) params.set("anchor_price", anchorPrice);
  renderGann(await get(`/api/gann?${params.toString()}`));
}

async function refreshSkyImage() {
  const today = localDate();
  const sky = await get(`/api/sky?date=${today}`);
  renderSky(sky);
  if (document.getElementById("briefDate").value === today || !state.brief) {
    await loadBrief(today);
  }
}

function tickClock() {
  const now = new Date();
  document.getElementById("clockDate").textContent = now.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
  document.getElementById("clockTime").textContent = now.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

async function boot() {
  startSky();
  tickClock();
  setInterval(tickClock, 30000);
  bindWheel();

  document.querySelectorAll(".tab").forEach((button) => {
    button.addEventListener("click", () => showTab(button.dataset.tab));
  });
  document.querySelectorAll("[data-zodiac]").forEach((button) => {
    button.addEventListener("click", async () => {
      document.querySelectorAll("[data-zodiac]").forEach((item) => item.classList.toggle("active", item === button));
      await loadChart();
    });
  });
  document.getElementById("natalList").addEventListener("click", (event) => {
    const row = event.target.closest(".row");
    if (!row || !state.natal) return;
    state.highlight = row.dataset.name;
    document.querySelectorAll(".row").forEach((item) => item.classList.toggle("lit", item === row));
    drawWheel(state.natal);
  });
  document.getElementById("majorOnly").addEventListener("click", () => {
    state.majorOnly = !state.majorOnly;
    document.getElementById("majorOnly").classList.toggle("on", state.majorOnly);
    document.getElementById("majorOnly").textContent = state.majorOnly ? "Major only" : "All major aspects";
    renderAspects();
  });
  document.getElementById("timingDate").addEventListener("change", (event) => loadTiming(event.target.value));
  document.getElementById("dayStrip").addEventListener("click", (event) => {
    const chip = event.target.closest("[data-day]");
    if (chip) loadTiming(chip.dataset.day);
  });
  document.getElementById("briefDate").addEventListener("change", (event) => loadBrief(event.target.value));
  document.getElementById("briefStrip").addEventListener("click", (event) => {
    const chip = event.target.closest("[data-day]");
    if (chip) loadBrief(chip.dataset.day);
  });
  document.getElementById("marketIntervals").addEventListener("click", (event) => {
    const chip = event.target.closest("[data-interval]");
    if (!chip) return;
    state.marketInterval = chip.dataset.interval;
    loadMarketChart(document.getElementById("marketDate").value || localDate(), state.marketSymbol).catch((error) => {
      document.getElementById("marketNote").textContent = error.message;
    });
  });
  document.getElementById("marketDate").addEventListener("change", (event) => {
    loadMarketChart(event.target.value, state.marketSymbol).catch((error) => {
      document.getElementById("marketNote").textContent = error.message;
    });
  });
  document.getElementById("marketGroups").addEventListener("click", (event) => {
    const chip = event.target.closest("[data-group]");
    if (!chip || !state.markets) return;
    state.marketGroup = chip.dataset.group;
    state.marketSymbol = state.markets.groups[state.marketGroup][0];
    loadMarketChart(document.getElementById("marketDate").value || localDate(), state.marketSymbol).catch((error) => {
      document.getElementById("marketNote").textContent = error.message;
    });
  });
  document.getElementById("marketSymbols").addEventListener("click", (event) => {
    const chip = event.target.closest("[data-symbol]");
    if (!chip) return;
    loadMarketChart(document.getElementById("marketDate").value || localDate(), chip.dataset.symbol).catch((error) => {
      document.getElementById("marketNote").textContent = error.message;
    });
  });
  document.getElementById("gannForm").addEventListener("submit", (event) => {
    event.preventDefault();
    loadGann(document.getElementById("gannDate").value || localDate()).catch((error) => {
      document.getElementById("gannNote").textContent = error.message;
    });
  });
  document.getElementById("briefList").addEventListener("click", (event) => {
    const card = event.target.closest(".brief-card");
    if (card) {
      const day = card.querySelector(".brief-meta span")?.textContent;
      if (day) loadBrief(day);
    }
  });
  window.addEventListener("resize", () => {
    if (state.sky) placeOrrery(state.sky);
    if (state.chart) drawPriceChart(state.chart);
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") refreshSkyImage().catch(() => {});
  });
  setInterval(() => { refreshSkyImage().catch(() => {}); }, 5 * 60 * 1000);

  const hash = location.hash.replace("#", "");
  if (["chart", "brief", "gann", "markets", "sky", "timing", "manual"].includes(hash)) showTab(hash);

  const today = localDate();
  document.getElementById("majorOnly").classList.add("on");
  await Promise.all([
    loadChart(),
    get(`/api/sky?date=${today}`).then(renderSky),
    loadBrief(today),
    loadGann(today).catch(() => {}),
    loadTiming(today),
    get("/api/manual").then(renderManual),
  ]);
}

boot().catch((error) => {
  document.querySelector("main").insertAdjacentHTML("afterbegin", `<p class="note">The terminal could not load sky data. ${escapeHtml(error.message)}</p>`);
});
