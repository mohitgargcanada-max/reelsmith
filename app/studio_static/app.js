const state = {
  data: null,
  selectedMood: "neutral",
  mediaFiles: [],
  pollTimer: null,
  renderPollTimer: null,
  heroPollTimer: null,
  waveTime: 0,
};

const el = (id) => document.getElementById(id);
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

function moodById(id) {
  return (state.data?.moods || []).find((item) => item.id === id) || (state.data?.moods || [])[0];
}

function setLog(lines) {
  const output = Array.isArray(lines) ? lines.join("\n") : String(lines || "");
  el("jobLog").textContent = output || "Studio online.";
}

function setProgress(progress, stage) {
  const pct = Math.round(clamp(progress || 0, 0, 1) * 100);
  el("progressBar").style.width = `${pct}%`;
  el("jobPercent").textContent = `${pct}%`;
  el("jobStage").textContent = stage || "Idle";
}

function estimateChunks(text) {
  const maxChars = state.data?.max_text_chars || 220;
  const length = (text || "").replace(/\s+/g, " ").trim().length;
  return Math.max(1, Math.ceil(length / maxChars));
}

function updateChunkBadge() {
  const count = estimateChunks(el("scriptText").value);
  el("chunkBadge").textContent = `${count} clip${count === 1 ? "" : "s"}`;
}

function populateOwners() {
  const owners = state.data?.owners || [];
  const ownerSelect = el("ownerSelect");
  ownerSelect.innerHTML = "";
  const all = new Option("All voices", "__all__");
  ownerSelect.add(all);
  owners.forEach((owner) => ownerSelect.add(new Option(owner, owner)));
}

function populateReferences() {
  const owner = el("ownerSelect").value;
  const references = (state.data?.references || []).filter((item) => owner === "__all__" || item.owner === owner);
  const referenceSelect = el("referenceSelect");
  referenceSelect.innerHTML = "";
  if (!references.length) {
    referenceSelect.add(new Option("No reference files found", ""));
    return;
  }
  references.forEach((item) => {
    const label = `${item.label} (${item.size_mb} MB)`;
    referenceSelect.add(new Option(label, item.filename));
  });
}

function populateOutputs() {
  const select = el("outputSelect");
  const current = select.value;
  select.innerHTML = "";
  select.add(new Option("Select generated voice", ""));
  (state.data?.outputs || []).forEach((item) => {
    const duration = item.duration_seconds ? ` - ${item.duration_seconds}s` : "";
    select.add(new Option(`${item.filename}${duration}`, item.filename));
  });
  if ([...select.options].some((opt) => opt.value === current)) {
    select.value = current;
  }
}

function populateReels() {
  const select = el("reelSelect");
  if (!select) return;
  const current = select.value;
  select.innerHTML = "";
  select.add(new Option("Select rendered reel", ""));
  (state.data?.reels || []).forEach((item) => {
    select.add(new Option(`${item.filename} - ${item.size_mb} MB`, item.filename));
  });
  if ([...select.options].some((opt) => opt.value === current)) {
    select.value = current;
  }
}

function populateTemplates() {
  const select = el("templateSelect");
  select.innerHTML = "";
  (state.data?.templates || []).forEach((item) => select.add(new Option(item.label, item.id)));
}

function populateHeroModels() {
  const select = el("heroModelSelect");
  if (!select) return;
  const current = select.value;
  select.innerHTML = "";
  (state.data?.hero_model_tiers || []).forEach((item) => select.add(new Option(item.label, item.id)));
  if ([...select.options].some((opt) => opt.value === current)) select.value = current;
}

function applyCloudAvailability() {
  const cloud = state.data?.cloud || {};
  const cloudVoiceOption = [...(el("voiceEngineSelect")?.options || [])].find((opt) => opt.value === "cloud");
  if (cloudVoiceOption) {
    cloudVoiceOption.disabled = !cloud.elevenlabs;
    cloudVoiceOption.textContent = cloud.elevenlabs
      ? "Cloud - ElevenLabs (her cloned voice)"
      : "Cloud - ElevenLabs (set ELEVENLABS_API_KEY on server)";
  }
  const aiScriptBtn = el("aiScriptBtn");
  if (aiScriptBtn) {
    aiScriptBtn.disabled = !cloud.openrouter;
    aiScriptBtn.title = cloud.openrouter ? "" : "Set OPENROUTER_API_KEY on the server to enable this";
  }
  const generateHeroBtn = el("generateHeroBtn");
  if (generateHeroBtn) {
    generateHeroBtn.disabled = !cloud.veo;
    generateHeroBtn.title = cloud.veo ? "" : "Set GEMINI_API_KEY on the server to enable this";
  }
}

const SETTINGS_PROVIDER_IDS = ["openrouter", "elevenlabs", "veo"];
const settingsState = {};

function settingsRow(providerId) {
  return document.querySelector(`.settings-row[data-provider="${providerId}"]`);
}

function renderSettingsRow(providerId) {
  const row = settingsRow(providerId);
  if (!row) return;
  const info = settingsState[providerId] || { configured: false, masked: null, editing: false };
  const input = row.querySelector('[data-role="input"]');
  const editBtn = row.querySelector('[data-role="edit"]');
  const saveBtn = row.querySelector('[data-role="save"]');
  const testBtn = row.querySelector('[data-role="test"]');
  const status = row.querySelector('[data-role="status"]');

  const editing = info.editing || !info.configured;
  input.disabled = !editing;
  input.type = editing ? "password" : "text";
  input.value = editing ? "" : info.masked || "";
  editBtn.hidden = editing;
  saveBtn.hidden = !editing;
  testBtn.disabled = !info.configured;
  status.textContent = info.configured ? "Configured" : "Not configured";
  status.className = `settings-status ${info.configured ? "ok" : "missing"}`;
}

async function loadSettings() {
  try {
    const response = await fetch("/api/settings");
    if (!response.ok) throw new Error(await response.text());
    const body = await response.json();
    SETTINGS_PROVIDER_IDS.forEach((providerId) => {
      const data = body.providers?.[providerId] || { configured: false, masked: null };
      settingsState[providerId] = { configured: data.configured, masked: data.masked, editing: false };
      renderSettingsRow(providerId);
    });
  } catch (error) {
    setLog(`Could not load API key settings:\n${error.message}`);
  }
}

function openSettings() {
  el("settingsOverlay").hidden = false;
  loadSettings();
}

function closeSettings() {
  el("settingsOverlay").hidden = true;
}

function bindSettingsRow(providerId) {
  const row = settingsRow(providerId);
  if (!row) return;
  const input = row.querySelector('[data-role="input"]');
  const editBtn = row.querySelector('[data-role="edit"]');
  const saveBtn = row.querySelector('[data-role="save"]');
  const testBtn = row.querySelector('[data-role="test"]');
  const message = row.querySelector('[data-role="message"]');

  editBtn.addEventListener("click", () => {
    settingsState[providerId] = { ...(settingsState[providerId] || {}), editing: true };
    message.textContent = "";
    message.className = "settings-message";
    renderSettingsRow(providerId);
    input.focus();
  });

  saveBtn.addEventListener("click", async () => {
    const value = input.value.trim();
    if (!value) {
      message.textContent = "Paste a key first.";
      message.className = "settings-message error";
      return;
    }
    saveBtn.disabled = true;
    message.textContent = "Saving...";
    message.className = "settings-message";
    try {
      const response = await fetch(`/api/settings/${providerId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ api_key: value }),
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => null);
        throw new Error(detail?.detail || "Save failed");
      }
      const body = await response.json();
      settingsState[providerId] = { configured: body.configured, masked: body.masked, editing: false };
      renderSettingsRow(providerId);
      message.textContent = "Saved.";
      message.className = "settings-message ok";
      await refreshBootstrap();
    } catch (error) {
      message.textContent = error.message;
      message.className = "settings-message error";
    } finally {
      saveBtn.disabled = false;
    }
  });

  testBtn.addEventListener("click", async () => {
    testBtn.disabled = true;
    message.textContent = "Testing...";
    message.className = "settings-message";
    try {
      const response = await fetch(`/api/settings/${providerId}/test`, { method: "POST" });
      const body = await response.json().catch(() => null);
      if (!response.ok) throw new Error(body?.detail || "Test failed");
      message.textContent = body.message || "Working.";
      message.className = "settings-message ok";
    } catch (error) {
      message.textContent = error.message;
      message.className = "settings-message error";
    } finally {
      testBtn.disabled = false;
    }
  });
}

function populateMoods() {
  const list = el("moodList");
  list.innerHTML = "";
  (state.data?.moods || []).forEach((mood) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = `mood-card${mood.id === state.selectedMood ? " active" : ""}`;
    card.dataset.mood = mood.id;
    card.innerHTML = `<strong>${mood.label}</strong><span>${mood.line}</span>`;
    card.addEventListener("click", () => selectMood(mood.id, true));
    list.appendChild(card);
  });
}

function selectMood(id, writeScript = false) {
  state.selectedMood = id;
  const mood = moodById(id);
  document.querySelectorAll(".mood-card").forEach((card) => card.classList.toggle("active", card.dataset.mood === id));
  el("monitorMood").textContent = mood.label;
  el("monitorLine").textContent = mood.line;
  el("previewMood").textContent = mood.label;
  el("meterPacing").value = mood.pacing;
  el("meterWarmth").value = mood.warmth;
  el("meterEnergy").value = mood.energy;
  el("meterClarity").value = mood.clarity;
  el("expressionRange").value = mood.exaggeration;
  el("stabilityRange").value = mood.cfg_weight;
  syncRangeLabels();
  if (writeScript) {
    el("scriptText").value = mood.script;
    updateCaptionPreview();
    updateChunkBadge();
  }
}

function syncRangeLabels() {
  el("expressionValue").textContent = Number(el("expressionRange").value).toFixed(2);
  el("stabilityValue").textContent = Number(el("stabilityRange").value).toFixed(2);
}

function updateCaptionPreview() {
  const text = el("scriptText").value.trim() || "Your narration will preview here.";
  const first = text.split(/[.!?]/).find(Boolean) || text;
  const caption = first.length > 94 ? `${first.slice(0, 91)}...` : first;
  el("previewCaption").textContent = caption;
  el("captionPreview").textContent = caption;
  updateChunkBadge();
}

function updatePacePreview() {
  const value = el("paceSelect").value;
  const seconds = value === "fast" ? 12 : value === "calm" ? 30 : 18;
  el("previewDuration").textContent = `${seconds} sec`;
}

async function refreshBootstrap() {
  const response = await fetch("/api/bootstrap");
  if (!response.ok) throw new Error(`Bootstrap failed: ${response.status}`);
  state.data = await response.json();
  el("enginePill").textContent = state.data.engine?.name || "Chatterbox CPU";
  populateOwners();
  populateReferences();
  populateOutputs();
  populateReels();
  populateTemplates();
  populateMoods();
  populateHeroModels();
  applyCloudAvailability();
  if (!moodById(state.selectedMood)) state.selectedMood = "neutral";
  selectMood(state.selectedMood, false);
  const libraryStats = el("libraryStats");
  if (libraryStats) {
    libraryStats.textContent = `${state.data.references.length} reference files, ${state.data.outputs.length} generated voices, and ${state.data.reels?.length || 0} rendered reels are ready.`;
  }
  setLog(["Studio online.", `References: ${state.data.references.length}`, `Outputs: ${state.data.outputs.length}`, `Reels: ${state.data.reels?.length || 0}`]);
}

function selectedOutputUrl(filename) {
  const item = (state.data?.outputs || []).find((output) => output.filename === filename);
  return item?.url || (filename ? `/output/${encodeURIComponent(filename)}` : "");
}

function selectedReelUrl(filename) {
  const item = (state.data?.reels || []).find((output) => output.filename === filename);
  return item?.url || (filename ? `/output/${encodeURIComponent(filename)}` : "");
}

function showCancelButton(id, jobId) {
  const btn = el(id);
  if (!btn) return;
  btn.hidden = false;
  btn.dataset.jobId = jobId;
}

function hideCancelButton(id) {
  const btn = el(id);
  if (!btn) return;
  btn.hidden = true;
  delete btn.dataset.jobId;
}

async function cancelJobById(jobId) {
  if (!jobId) return;
  try {
    await fetch(`/api/jobs/${jobId}/cancel`, { method: "POST" });
  } catch (error) {
    setLog(`Cancel request failed:\n${error.message}`);
  }
}

async function startGenerate() {
  const reference = el("referenceSelect").value;
  const text = el("scriptText").value.trim();
  if (!reference) {
    setLog("Add or select a reference voice first.");
    return;
  }
  if (!text) {
    setLog("Narration text is required.");
    return;
  }

  const seedValue = Number(el("seedInput").value);
  const payload = {
    reference,
    text,
    mood: state.selectedMood,
    custom_mood: el("customMood").value,
    exaggeration: Number(el("expressionRange").value),
    cfg_weight: Number(el("stabilityRange").value),
    seed: Number.isFinite(seedValue) ? seedValue : null,
    output_name: el("outputName").value,
    allow_long: el("allowLongCheck").checked,
    voice_engine: el("voiceEngineSelect").value,
  };

  el("generateBtn").disabled = true;
  el("voiceStatus").className = "status-dot busy";
  el("voiceStatus").textContent = "Running";
  setProgress(0.01, "Queued for CPU generation");
  setLog("Starting voice job...");

  try {
    const response = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(await response.text());
    const body = await response.json();
    showCancelButton("cancelVoiceBtn", body.job_id);
    pollJob(body.job_id);
  } catch (error) {
    el("generateBtn").disabled = false;
    el("voiceStatus").className = "status-dot error";
    el("voiceStatus").textContent = "Error";
    setLog(`Generation request failed:\n${error.message}`);
    setProgress(1, "Failed");
  }
}

async function pollJob(jobId) {
  window.clearTimeout(state.pollTimer);
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    if (!response.ok) throw new Error(await response.text());
    const job = await response.json();
    setProgress(job.progress || 0, job.stage || job.status);
    setLog(job.logs || []);

    if (job.status === "complete") {
      el("generateBtn").disabled = false;
      hideCancelButton("cancelVoiceBtn");
      el("voiceStatus").className = "status-dot ready";
      el("voiceStatus").textContent = "Ready";
      if (job.audio_url) {
        el("voicePlayer").src = job.audio_url;
        el("voicePlayer").load();
      }
      await refreshBootstrap();
      if (job.output) {
        el("outputSelect").value = job.output;
      }
      setLog([...(job.logs || []), `Duration: ${job.duration_seconds}s`, `Elapsed: ${job.elapsed_seconds}s`]);
      return;
    }

    if (job.status === "cancelled") {
      el("generateBtn").disabled = false;
      hideCancelButton("cancelVoiceBtn");
      el("voiceStatus").className = "status-dot error";
      el("voiceStatus").textContent = "Cancelled";
      setLog([...(job.logs || []), "Cancelled by user"]);
      return;
    }

    if (job.status === "error") {
      el("generateBtn").disabled = false;
      hideCancelButton("cancelVoiceBtn");
      el("voiceStatus").className = "status-dot error";
      el("voiceStatus").textContent = "Error";
      setLog([...(job.logs || []), job.error || "Generation failed"]);
      return;
    }

    state.pollTimer = window.setTimeout(() => pollJob(jobId), 1600);
  } catch (error) {
    el("generateBtn").disabled = false;
    el("voiceStatus").className = "status-dot error";
    el("voiceStatus").textContent = "Error";
    setLog(`Job polling failed:\n${error.message}`);
  }
}

function renderMedia(files) {
  state.mediaFiles = [...files];
  const grid = el("mediaGrid");
  grid.innerHTML = "";
  if (!state.mediaFiles.length) return;

  state.mediaFiles.slice(0, 9).forEach((file, index) => {
    const tile = document.createElement("div");
    tile.className = "media-tile";
    const url = URL.createObjectURL(file);
    const media = file.type.startsWith("video/") ? document.createElement("video") : document.createElement("img");
    media.src = url;
    if (media.tagName === "VIDEO") {
      media.muted = true;
      media.playsInline = true;
    }
    const name = document.createElement("span");
    name.textContent = file.name;
    tile.append(media, name);
    grid.appendChild(tile);
    if (index === 0) updatePhoneMedia(file, url);
  });
}

function updatePhoneMedia(file, url) {
  const target = el("previewMedia");
  target.innerHTML = "";
  const node = file.type.startsWith("video/") ? document.createElement("video") : document.createElement("img");
  node.src = url;
  if (node.tagName === "VIDEO") {
    node.muted = true;
    node.autoplay = true;
    node.loop = true;
    node.playsInline = true;
  }
  target.appendChild(node);
}

async function preparePlan() {
  const payload = {
    voice_track: el("outputSelect").value,
    media_names: state.mediaFiles.map((file) => file.name),
    product_brief: el("productBrief").value,
    template: el("templateSelect").value,
    caption_style: el("captionStyle").value,
    caption_position: el("captionPosition").value,
    fps: Number(el("fpsInput").value) || 30,
    output_name: el("reelOutputName").value,
  };
  const response = await fetch("/api/reel-plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const plan = await response.json();
  el("planOutput").textContent = JSON.stringify(plan, null, 2);
}

function setRenderProgress(progress, stage) {
  const pct = Math.round(clamp(progress || 0, 0, 1) * 100);
  el("renderProgressBar").style.width = `${pct}%`;
  el("renderJobPercent").textContent = `${pct}%`;
  el("renderJobStage").textContent = stage || "Waiting for render";
}

async function startRender() {
  const voiceTrack = el("outputSelect").value;
  if (!voiceTrack) {
    setLog("Select a generated voice track before rendering the reel.");
    return;
  }
  if (!state.mediaFiles.length) {
    setLog("Add product photos or phone clips before rendering the reel.");
    return;
  }

  const form = new FormData();
  form.append("voice_track", voiceTrack);
  form.append("product_brief", el("productBrief").value);
  form.append("script", el("scriptText").value);
  form.append("template", el("templateSelect").value);
  form.append("caption_style", el("captionStyle").value);
  form.append("caption_position", el("captionPosition").value);
  form.append("fps", String(Number(el("fpsInput").value) || 30));
  form.append("output_name", el("reelOutputName").value);
  state.mediaFiles.forEach((file) => form.append("media_files", file, file.name));

  el("renderBtn").disabled = true;
  setRenderProgress(0.01, "Uploading media");
  setLog("Starting MP4 render...");

  try {
    const response = await fetch("/api/render-reel", {
      method: "POST",
      body: form,
    });
    if (!response.ok) throw new Error(await response.text());
    const body = await response.json();
    showCancelButton("cancelRenderBtn", body.job_id);
    pollRenderJob(body.job_id);
  } catch (error) {
    el("renderBtn").disabled = false;
    setRenderProgress(1, "Render request failed");
    setLog(`Render request failed:\n${error.message}`);
  }
}

async function pollRenderJob(jobId) {
  window.clearTimeout(state.renderPollTimer);
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    if (!response.ok) throw new Error(await response.text());
    const job = await response.json();
    setRenderProgress(job.progress || 0, job.stage || job.status);
    setLog(job.logs || []);

    if (job.status === "complete") {
      el("renderBtn").disabled = false;
      hideCancelButton("cancelRenderBtn");
      if (job.video_url) {
        el("reelPlayer").src = job.video_url;
        el("reelPlayer").load();
        el("reelDownload").href = job.video_url;
        el("reelDownload").hidden = false;
      }
      await refreshBootstrap();
      if (job.output) {
        el("reelSelect").value = job.output;
      }
      el("planOutput").textContent = JSON.stringify({
        status: "Reel ready",
        output: job.output,
        duration_seconds: job.duration_seconds,
        elapsed_seconds: job.elapsed_seconds,
        url: job.video_url,
      }, null, 2);
      setLog([...(job.logs || []), `Duration: ${job.duration_seconds}s`, `Elapsed: ${job.elapsed_seconds}s`]);
      return;
    }

    if (job.status === "cancelled") {
      el("renderBtn").disabled = false;
      hideCancelButton("cancelRenderBtn");
      setLog([...(job.logs || []), "Cancelled by user"]);
      return;
    }

    if (job.status === "error") {
      el("renderBtn").disabled = false;
      hideCancelButton("cancelRenderBtn");
      setLog([...(job.logs || []), job.error || "Render failed"]);
      return;
    }

    state.renderPollTimer = window.setTimeout(() => pollRenderJob(jobId), 1600);
  } catch (error) {
    el("renderBtn").disabled = false;
    setRenderProgress(1, "Render polling failed");
    setLog(`Render polling failed:\n${error.message}`);
  }
}

async function generateAiScript() {
  const brief = el("productBrief").value.trim();
  if (!brief) {
    setLog("Add brand/product notes in the Brief card first.");
    return;
  }
  const payload = {
    product_brief: brief,
    mood: state.selectedMood,
    custom_mood: el("customMood").value,
    reviewer_model: el("scriptReviewerModel").value.trim(),
  };

  const btn = el("aiScriptBtn");
  btn.disabled = true;
  btn.textContent = "Writing...";
  setLog("Asking OpenRouter for a script draft...");

  try {
    const response = await fetch("/api/suggest-script", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => null);
      throw new Error(detail?.detail || (await response.text().catch(() => "Request failed")));
    }
    const body = await response.json();
    el("scriptText").value = body.script;
    updateCaptionPreview();
    el("aiScriptHashtags").textContent = (body.hashtags || []).join(" ");
    setLog(`Script drafted with ${body.model}.`);
  } catch (error) {
    setLog(`AI script generation failed:\n${error.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate with AI";
  }
}

function setHeroProgress(progress, stage) {
  const pct = Math.round(clamp(progress || 0, 0, 1) * 100);
  el("heroProgressBar").style.width = `${pct}%`;
  el("heroJobPercent").textContent = `${pct}%`;
  el("heroJobStage").textContent = stage || "Idle";
}

async function addHeroClipToMedia(url, filename) {
  try {
    const response = await fetch(url);
    const blob = await response.blob();
    const file = new File([blob], filename, { type: blob.type || "video/mp4" });
    renderMedia([file, ...state.mediaFiles]);
  } catch (error) {
    setLog(`Hero clip generated, but could not attach it to Media automatically:\n${error.message}\nDownload it from Playback and add it to Media manually.`);
  }
}

async function pollHeroJob(jobId) {
  window.clearTimeout(state.heroPollTimer);
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    if (!response.ok) throw new Error(await response.text());
    const job = await response.json();
    setHeroProgress(job.progress || 0, job.stage || job.status);
    setLog(job.logs || []);

    if (job.status === "complete") {
      el("generateHeroBtn").disabled = false;
      hideCancelButton("cancelHeroBtn");
      if (job.video_url) {
        el("heroPreview").src = job.video_url;
        el("heroPreview").hidden = false;
        el("heroPreview").load();
        await addHeroClipToMedia(job.video_url, job.output || `hero_${jobId}.mp4`);
      }
      setLog([...(job.logs || []), "Hero clip added to Media as the first scene."]);
      return;
    }

    if (job.status === "cancelled") {
      el("generateHeroBtn").disabled = false;
      hideCancelButton("cancelHeroBtn");
      setLog([...(job.logs || []), "Cancelled by user"]);
      return;
    }

    if (job.status === "error") {
      el("generateHeroBtn").disabled = false;
      hideCancelButton("cancelHeroBtn");
      setLog([...(job.logs || []), job.error || "Hero clip generation failed"]);
      return;
    }

    state.heroPollTimer = window.setTimeout(() => pollHeroJob(jobId), 1600);
  } catch (error) {
    el("generateHeroBtn").disabled = false;
    setLog(`Hero clip polling failed:\n${error.message}`);
  }
}

async function startGenerateHero() {
  const prompt = el("heroPromptText").value.trim();
  const sourceFiles = el("heroSourceInput").files;
  if (!prompt) {
    setLog("Describe the motion/scene for the hero clip first.");
    return;
  }
  if (!sourceFiles.length) {
    setLog("Add a source photo for the hero clip.");
    return;
  }

  const form = new FormData();
  form.append("hero_prompt", prompt);
  form.append("hero_duration", el("heroDurationSelect").value);
  form.append("hero_model", el("heroModelSelect").value);
  form.append("source_image", sourceFiles[0], sourceFiles[0].name);
  const avatarFiles = el("heroAvatarInput").files;
  if (avatarFiles.length) form.append("avatar_image", avatarFiles[0], avatarFiles[0].name);

  el("generateHeroBtn").disabled = true;
  el("heroPreview").hidden = true;
  setHeroProgress(0.01, "Queued for AI hero clip (Veo)");
  setLog("Starting AI hero clip generation (bills your Gemini API key)...");

  try {
    const response = await fetch("/api/generate-hero", { method: "POST", body: form });
    if (!response.ok) throw new Error(await response.text());
    const body = await response.json();
    showCancelButton("cancelHeroBtn", body.job_id);
    pollHeroJob(body.job_id);
  } catch (error) {
    el("generateHeroBtn").disabled = false;
    setHeroProgress(1, "Hero clip request failed");
    setLog(`Hero clip request failed:\n${error.message}`);
  }
}

async function emergencyStop() {
  if (!window.confirm("This immediately ends the Reel Studio server process - every running job stops. You'll need to restart it with start-reel-studio.ps1. Continue?")) {
    return;
  }
  setLog("Sending emergency stop...");
  try {
    await fetch("/api/emergency-stop", { method: "POST" });
    setLog("Server is stopping now. Restart it with start-reel-studio.ps1.");
  } catch (error) {
    setLog("Server connection dropped - it has stopped. Restart it with start-reel-studio.ps1.");
  }
}

function drawWave() {
  const canvas = el("waveCanvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const width = canvas.width;
  const height = canvas.height;
  ctx.clearRect(0, 0, width, height);
  ctx.strokeStyle = "rgba(148, 163, 184, 0.20)";
  ctx.lineWidth = 1;
  for (let x = 0; x < width; x += 32) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, height);
    ctx.stroke();
  }
  ctx.strokeStyle = "#22C55E";
  ctx.lineWidth = 3;
  ctx.beginPath();
  for (let x = 0; x < width; x += 3) {
    const y = height / 2 + Math.sin((x + state.waveTime) / 24) * 18 + Math.sin((x + state.waveTime) / 11) * 7;
    if (x === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.stroke();

  ctx.strokeStyle = "rgba(248, 250, 252, 0.58)";
  ctx.lineWidth = 2;
  for (let x = 22; x < width; x += 44) {
    const top = 16 + Math.abs(Math.sin((x + state.waveTime) / 30)) * 10;
    ctx.beginPath();
    ctx.moveTo(x, top);
    ctx.lineTo(x, height - top);
    ctx.stroke();
  }
  state.waveTime += 1.8;
  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    requestAnimationFrame(drawWave);
  }
}

function bindEvents() {
  el("refreshBtn").addEventListener("click", refreshBootstrap);
  el("settingsBtn").addEventListener("click", openSettings);
  el("settingsCloseBtn").addEventListener("click", closeSettings);
  el("settingsOverlay").addEventListener("click", (event) => {
    if (event.target === el("settingsOverlay")) closeSettings();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !el("settingsOverlay").hidden) closeSettings();
  });
  SETTINGS_PROVIDER_IDS.forEach(bindSettingsRow);
  el("startVoiceBtn").addEventListener("click", () => el("voice").scrollIntoView({ behavior: "smooth", block: "start" }));
  el("ownerSelect").addEventListener("change", populateReferences);
  el("sampleTextBtn").addEventListener("click", () => selectMood(state.selectedMood, true));
  el("scriptText").addEventListener("input", updateCaptionPreview);
  el("expressionRange").addEventListener("input", syncRangeLabels);
  el("stabilityRange").addEventListener("input", syncRangeLabels);
  el("paceSelect").addEventListener("change", updatePacePreview);
  el("captionStyle").addEventListener("change", updateCaptionPreview);
  el("captionPosition").addEventListener("change", updateCaptionPreview);
  el("generateBtn").addEventListener("click", startGenerate);
  el("cancelVoiceBtn").addEventListener("click", () => cancelJobById(el("cancelVoiceBtn").dataset.jobId));
  el("aiScriptBtn").addEventListener("click", generateAiScript);
  el("planBtn").addEventListener("click", preparePlan);
  el("renderBtn").addEventListener("click", startRender);
  el("cancelRenderBtn").addEventListener("click", () => cancelJobById(el("cancelRenderBtn").dataset.jobId));
  el("generateHeroBtn").addEventListener("click", startGenerateHero);
  el("cancelHeroBtn").addEventListener("click", () => cancelJobById(el("cancelHeroBtn").dataset.jobId));
  el("emergencyStopBtn").addEventListener("click", emergencyStop);
  el("outputSelect").addEventListener("change", () => {
    const url = selectedOutputUrl(el("outputSelect").value);
    if (url) el("voicePlayer").src = url;
  });
  el("reelSelect").addEventListener("change", () => {
    const url = selectedReelUrl(el("reelSelect").value);
    if (!url) return;
    el("reelPlayer").src = url;
    el("reelPlayer").load();
    el("reelDownload").href = url;
    el("reelDownload").hidden = false;
  });

  const input = el("mediaInput");
  input.addEventListener("change", () => renderMedia(input.files));

  const drop = el("mediaDrop");
  ["dragenter", "dragover"].forEach((eventName) => drop.addEventListener(eventName, (event) => {
    event.preventDefault();
    drop.classList.add("dragging");
  }));
  ["dragleave", "drop"].forEach((eventName) => drop.addEventListener(eventName, (event) => {
    event.preventDefault();
    drop.classList.remove("dragging");
  }));
  drop.addEventListener("drop", (event) => renderMedia(event.dataTransfer.files));
}

async function init() {
  bindEvents();
  setProgress(0, "Idle");
  setRenderProgress(0, "Waiting for render");
  syncRangeLabels();
  updateCaptionPreview();
  updatePacePreview();
  try {
    await refreshBootstrap();
  } catch (error) {
    setLog(`Could not load studio library:\n${error.message}`);
  }
  drawWave();
}

document.addEventListener("DOMContentLoaded", init);




