const form = document.getElementById("trip-form");
const submitButton = document.getElementById("submit-btn");
const resultsRegion = document.getElementById("results");
const intro = document.getElementById("intro");
const statusBox = document.getElementById("status");
const errorBox = document.getElementById("error");
const noticeBox = document.getElementById("notice");
const startDate = document.getElementById("start-date");
const endDate = document.getElementById("end-date");
const output = document.getElementById("output");
const destinationList = document.getElementById("destination-list");
const skeletons = document.getElementById("skeletons");

const weights = {
  crime: Number(resultsRegion.dataset.crime),
  weather: Number(resultsRegion.dataset.weather),
  traffic: Number(resultsRegion.dataset.traffic),
};

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function buildSegment(label, weight, factor, lines) {
  const segment = make("div", "segment");
  segment.style.flex = weight;

  const track = make("div", "segment-track");
  const fill = make("div", "segment-fill fill-" + factor.level.toLowerCase());
  track.appendChild(fill);
  segment.appendChild(track);

  const info = make("div", "segment-info");
  const title = make("div", "segment-title");
  title.appendChild(make("span", "", label));
  title.appendChild(make("span", "level level-" + factor.level.toLowerCase(), factor.level + " risk"));
  info.appendChild(title);

  lines.forEach((line) => {
    const node = make("p", "segment-detail");
    if (line.live) {
      node.textContent = line.text;
    } else {
      node.classList.add("estimate");
      node.textContent = line.text + (line.suffix === false ? "" : " (neutral estimate)");
    }
    info.appendChild(node);
  });
  segment.appendChild(info);

  const targetWidth = Math.max(0, Math.min(100, (1 - factor.risk) * 100));
  requestAnimationFrame(() => {
    requestAnimationFrame(() => { fill.style.width = targetWidth + "%"; });
  });

  return segment;
}

function reviewsText(lakh) {
  if (lakh >= 1) return lakh.toFixed(1) + " lakh reviews";
  return Math.round(lakh * 100000).toLocaleString("en-IN") + " reviews";
}

function hoursText(hours) {
  if (hours === 0.5) return "half an hour";
  if (hours === 1) return "1 hour";
  return (Number.isInteger(hours) ? hours : hours.toFixed(1)) + " hours";
}

function factList(d) {
  if (!d) return [];
  const facts = [];
  if (d.rating != null) {
    let text = "Rated " + d.rating.toFixed(1);
    if (d.reviews_lakh != null) text += " (" + reviewsText(d.reviews_lakh) + ")";
    facts.push(text);
  }
  if (d.fee != null) facts.push(d.fee === 0 ? "Free entry" : "Entry INR " + d.fee.toLocaleString("en-IN"));
  if (d.best_time) {
    if (d.best_time === "All") facts.push("Good any time of day");
    else if (d.best_time === "Night") facts.push("Best at night");
    else facts.push("Best in the " + d.best_time.toLowerCase());
  }
  if (d.hours != null) facts.push("About " + hoursText(d.hours));
  if (d.weekly_off) facts.push("Closed " + d.weekly_off + "s");
  return facts;
}

const ART_FOR_CATEGORY = {
  "Hill Station": "Nature", "Wildlife": "Nature", "Lakes & Rivers": "Nature", "Waterfall": "Nature",
  "Island": "Beach", "Museum": "Heritage", "Culture & Experiences": "Heritage", "Market & Shopping": "Heritage",
};

function costText(d) {
  if (!d || d.min_cost == null) return "";
  if (d.spots) return "Spots from INR " + d.min_cost.toLocaleString("en-IN");
  let text = "Min cost INR " + d.min_cost.toLocaleString("en-IN");
  if (d.budget_tier) text += " (" + d.budget_tier + ")";
  return text;
}

function artFor(category) {
  const name = ART_FOR_CATEGORY[category] || category;
  const template = document.getElementById("art-" + name) || document.getElementById("art-default");
  const art = template.content.firstElementChild.cloneNode(true);
  art.setAttribute("preserveAspectRatio", "xMidYMid slice");
  return art;
}

function buildPhoto(result, rank) {
  const figure = make("figure", "result-photo");
  figure.appendChild(artFor(result.art || result.category));
  if (rank) figure.appendChild(make("span", "rank", "#" + rank));
  return figure;
}

function buildResult(result, origin, index, ranked) {
  const article = make("article", "result");
  article.appendChild(buildPhoto(result, ranked ? index + 1 : 0));
  article.style.setProperty("--i", index % 8);

  const body = make("div", "result-body");
  const head = make("div", "result-head");
  const titleBlock = make("div");
  titleBlock.appendChild(make("h3", "result-name", result.destination));
  const meta = make("p", "result-meta");
  meta.appendChild(make("span", "category-tag", result.category));
  meta.appendChild(document.createTextNode(result.location || result.state || ""));
  titleBlock.appendChild(meta);

  let distanceLine = "Distance unavailable";
  if (result.distance) {
    distanceLine = result.distance.text + " from " + origin;
    if (result.distance.method === "straight_line") distanceLine += " in a straight line";
    else distanceLine += " by road";
  }
  titleBlock.appendChild(make("p", "result-distance", distanceLine));
  head.appendChild(titleBlock);

  const score = make("div", "score");
  const value = make("div", "score-value", result.score.toFixed(1));
  value.appendChild(make("small", "", " / 100"));
  score.appendChild(value);
  score.appendChild(make("div", "score-verdict verdict-" + result.verdict.toLowerCase(), result.verdict));
  head.appendChild(score);
  body.appendChild(head);

  const facts = factList(result.details);
  const cost = costText(result.details);
  if (facts.length || cost) {
    const row = make("div", "facts");
    if (cost) row.appendChild(make("span", "fact fact-cost", cost));
    facts.forEach((text) => row.appendChild(make("span", "fact", text)));
    body.appendChild(row);
  }

  const spots = result.details && result.details.spots;
  if (spots && spots.length) {
    const line = make("p", "spots");
    line.appendChild(make("strong", "", "Places to see: "));
    let text = spots.join(", ");
    const extra = result.details.spot_count - spots.length;
    if (extra > 0) text += " and " + extra + " more in our list";
    line.appendChild(document.createTextNode(text));
    body.appendChild(line);
  }

  const bar = make("div", "score-bar");
  const weather = result.weather;
  bar.appendChild(buildSegment("Crime", weights.crime, result.crime, [{ text: result.crime.source, live: true }]));
  bar.appendChild(buildSegment("Weather and air", weights.weather, weather, [
    { text: weather.text, live: weather.live },
    { text: weather.air.text, live: weather.air.live, suffix: false },
  ]));
  bar.appendChild(buildSegment("Traffic", weights.traffic, result.traffic, [{ text: result.traffic.text, live: result.traffic.live }]));
  body.appendChild(bar);
  const advice = result.precautions || [];
  if (advice.length) {
    const box = make("div", "precautions");
    box.appendChild(make("strong", "", "Precautions"));
    const list = make("ul");
    advice.forEach((text) => list.appendChild(make("li", "", text)));
    box.appendChild(list);
    body.appendChild(box);
  }
  article.appendChild(body);

  return article;
}

function tripText(trip) {
  if (!trip) return "";
  const s = new Date(trip.start + "T00:00:00");
  const e = new Date(trip.end + "T00:00:00");
  const month = (d) => d.toLocaleString("en-GB", { month: "short" });
  if (trip.start === trip.end) return s.getDate() + " " + month(s);
  if (s.getMonth() === e.getMonth()) return s.getDate() + " to " + e.getDate() + " " + month(e);
  return s.getDate() + " " + month(s) + " to " + e.getDate() + " " + month(e);
}

let current = null;

function summaryText() {
  const data = current.data;
  let summary;
  if (data.mode === "single") {
    summary = data.results.length > 1 ? data.results.length + " places share that name" : "Safety check for your destination";
  } else {
    const what = current.interests.join(", ").toLowerCase();
    summary = "Showing " + current.shown + " of " + data.total + " " + what + " destinations";
    summary += current.shown > PAGE_SIZE ? ". Each group of " + PAGE_SIZE + " is ranked by safety score" : ", ranked by safety score";
  }
  if (data.trip) summary += ", for " + tripText(data.trip);
  return summary;
}

const PAGE_SIZE = 8;

function renderResults(data, selectedInterests, payload) {
  output.replaceChildren();
  current = { data: data, interests: selectedInterests, payload: payload, shown: data.results.length };

  output.appendChild(make("p", "summary", ""));
  const list = make("div", "result-list");
  const ranked = data.mode !== "single";
  data.results.forEach((result, index) => list.appendChild(buildResult(result, payload.origin, index, ranked)));
  output.appendChild(list);

  const more = make("button", "button more-button", "");
  more.type = "button";
  more.addEventListener("click", loadMore);
  output.appendChild(more);
  const moreStatus = make("p", "more-status", "");
  moreStatus.setAttribute("role", "status");
  output.appendChild(moreStatus);

  output.appendChild(make(
    "p",
    "footnote",
    "Each bar shows how safe that factor is, sized by its weight in the score. Weather, air quality and traffic are fetched when you search, and traffic is always as of now, even when travel dates are chosen. " +
    "Where live data could not be reached, a neutral estimate is used and marked."
  ));

  updateMore(data.has_more);
  output.hidden = false;
}

function updateMore(hasMore) {
  output.querySelector(".summary").textContent = summaryText();
  const more = output.querySelector(".more-button");
  const remaining = current.data.total - current.shown;
  more.hidden = !hasMore;
  more.disabled = false;
  more.textContent = "Show " + Math.min(PAGE_SIZE, remaining) + " more";
}

async function loadMore() {
  const more = output.querySelector(".more-button");
  const moreStatus = output.querySelector(".more-status");
  more.disabled = true;
  more.textContent = "Checking more places...";
  moreStatus.textContent = "";

  try {
    const payload = Object.assign({}, current.payload, { offset: current.shown });
    const response = await fetch("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "failed");

    const list = output.querySelector(".result-list");
    data.results.forEach((result, index) => list.appendChild(buildResult(result, payload.origin, current.shown + index, true)));
    current.shown += data.results.length;
    current.data.total = data.total;
    updateMore(data.has_more);
    moreStatus.textContent = data.results.length + " more places added.";
  } catch (err) {
    updateMore(true);
    moreStatus.textContent = "Could not load more places. Try again.";
  }
}

function setLoading(isLoading) {
  submitButton.disabled = isLoading;
  submitButton.textContent = isLoading ? "Checking..." : "Check safety";
  resultsRegion.setAttribute("aria-busy", String(isLoading));
  skeletons.hidden = !isLoading;
  if (isLoading) {
    output.hidden = true;
    intro.hidden = true;
    statusBox.textContent = "Fetching live weather, air quality and traffic. The first search can take around ten seconds.";
    statusBox.hidden = false;
    errorBox.hidden = true;
  } else {
    statusBox.hidden = true;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const interests = Array.from(form.querySelectorAll('input[name="interests"]:checked')).map((box) => box.value);
  const payload = {
    origin: form.origin.value.trim(),
    destination: form.destination.value.trim(),
    interests: interests,
    start_date: startDate.value,
    end_date: endDate.value,
  };

  setLoading(true);

  try {
    const response = await fetch("/api/recommend", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();

    if (!response.ok) {
      output.hidden = true;
      intro.hidden = output.childElementCount > 0;
      errorBox.textContent = data.error || "The request failed. Try again.";
      errorBox.hidden = false;
      return;
    }

    intro.hidden = true;
    errorBox.hidden = true;
    noticeBox.textContent = data.notice || "";
    noticeBox.hidden = !data.notice;
    renderResults(data, interests, payload);
  } catch (err) {
    output.hidden = true;
    intro.hidden = output.childElementCount > 0;
    errorBox.textContent = "Could not reach the server. Make sure the app is still running in your terminal.";
    errorBox.hidden = false;
  } finally {
    setLoading(false);
  }
});

startDate.addEventListener("change", () => {
  endDate.min = startDate.value || endDate.min;
  if (endDate.value && startDate.value && endDate.value < startDate.value) endDate.value = startDate.value;
});

fetch("/api/destinations")
  .then((response) => response.json())
  .then((names) => {
    names.forEach((name) => {
      const option = document.createElement("option");
      option.value = name;
      destinationList.appendChild(option);
    });
  })
  .catch(() => {});
