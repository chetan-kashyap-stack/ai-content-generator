(function () {
  if (!document.querySelector("#view-talk")) return;

  const q = (s) => document.querySelector(s);

  const LANGS = {
    English: "en-US",
    Hindi: "hi-IN",
    Hinglish: "en-IN",
    Spanish: "es-ES",
    French: "fr-FR",
    German: "de-DE",
    Portuguese: "pt-BR",
    Arabic: "ar-SA",
  };
  const STATUS = {
    idle: "Tap the mic and start talking",
    listening: "Listening...",
    thinking: "Thinking...",
    speaking: "Speaking...",
  };
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;

  const avatar = q("#avatar");
  const mouth = q("#av-mouth");
  const status = q("#av-status");
  const mic = q("#mic");
  const log = q("#chat-log");
  const live = q("#live-text");
  const input = q("#talk-input");
  const langSelect = q("#talk-lang");

  let history = [];
  let recognition = null;
  let discard = false;
  let speakToken = 0;
  let mouthTimer = null;
  let busy = false;

  /* ---------- small helpers ---------- */

  function setState(state) {
    avatar.setAttribute("class", "avatar " + state);
    status.textContent = STATUS[state] || "";
  }

  function showError(msg) {
    q("#talk-error").textContent = msg;
  }

  function addMsg(role, text) {
    const d = document.createElement("div");
    d.className = "msg " + role;
    d.textContent = text;
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
  }

  function clean(text) {
    return String(text || "").replace(/[*_#`>~]/g, "").replace(/[ \t]+\n/g, "\n").trim();
  }

  function welcome() {
    addMsg("bot", "Hi, I'm PenAI. Tap the mic and ask me anything, or type below.");
  }

  /* ---------- avatar mouth ---------- */

  function startMouth() {
    clearInterval(mouthTimer);
    mouthTimer = setInterval(() => {
      mouth.style.transform = "scaleY(" + (0.25 + Math.random() * 1.1).toFixed(2) + ")";
    }, 110);
  }

  function stopMouth() {
    clearInterval(mouthTimer);
    mouthTimer = null;
    mouth.style.transform = "scaleY(0.2)";
  }

  /* ---------- speaking (text to speech) ---------- */

  function pickVoice(lang) {
    const voices = window.speechSynthesis.getVoices();
    const l = lang.toLowerCase();
    return (
      voices.find((v) => v.lang.replace("_", "-").toLowerCase() === l) ||
      voices.find((v) => v.lang.toLowerCase().startsWith(l.slice(0, 2))) ||
      null
    );
  }

  function stopSpeaking() {
    speakToken++;
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    stopMouth();
    if (!listening() && !busy) setState("idle");
  }

  function speak(text) {
    if (!("speechSynthesis" in window) || !q("#speak-toggle").checked) {
      setState("idle");
      return;
    }
    const token = ++speakToken;
    window.speechSynthesis.cancel();
    const lang = LANGS[langSelect.value] || "en-US";
    const voice = pickVoice(lang);
    const chunks = text.match(/[^.!?\u0964\n]+[.!?\u0964]*/g) || [text];
    const parts = chunks.map((c) => c.trim()).filter(Boolean);
    let i = 0;

    const next = () => {
      if (token !== speakToken) return;
      if (i >= parts.length) {
        stopMouth();
        setState("idle");
        return;
      }
      const u = new SpeechSynthesisUtterance(parts[i++]);
      u.lang = lang;
      if (voice) u.voice = voice;
      u.onstart = () => {
        if (token === speakToken) {
          setState("speaking");
          startMouth();
        }
      };
      u.onend = next;
      u.onerror = () => {
        if (token === speakToken) {
          stopMouth();
          setState("idle");
        }
      };
      window.speechSynthesis.speak(u);
    };
    next();
  }

  /* ---------- sending to the AI ---------- */

  async function send(text) {
    text = String(text || "").trim();
    if (!text || busy) return;
    stopSpeaking();
    busy = true;
    showError("");
    addMsg("user", text);
    history.push({ role: "user", content: text });
    setState("thinking");

    let reply;
    try {
      const res = await fetch("/api/voice-chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: history.slice(-12), language: langSelect.value }),
      });
      let data = {};
      try {
        data = await res.json();
      } catch (_) {
        /* no body */
      }
      if (!res.ok) throw new Error(data.error || "Something went wrong. Try again.");
      reply = clean(data.reply);
      if (!reply) throw new Error("Got an empty answer. Try again.");
    } catch (err) {
      history.pop();
      busy = false;
      showError(err.message);
      setState("idle");
      return;
    }

    history.push({ role: "assistant", content: reply });
    addMsg("bot", reply);
    busy = false;
    speak(reply);
  }

  /* ---------- listening (speech to text) ---------- */

  function listening() {
    return recognition !== null;
  }

  function startListening() {
    if (!SR) {
      showError("Voice input works in Chrome or Edge. You can type below instead.");
      return;
    }
    if (busy) return;
    stopSpeaking();
    showError("");
    discard = false;

    const rec = new SR();
    recognition = rec;
    rec.lang = LANGS[langSelect.value] || "en-US";
    rec.interimResults = true;
    rec.continuous = false;
    let finalText = "";

    rec.onstart = () => {
      mic.classList.add("on");
      setState("listening");
    };
    rec.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalText += t;
        else interim += t;
      }
      live.textContent = (finalText + interim).trim();
    };
    rec.onerror = (e) => {
      const blocked = "The microphone is blocked. Click the lock icon in the address bar and allow it.";
      const messages = {
        "not-allowed": blocked,
        "service-not-allowed": blocked,
        "no-speech": "I didn't hear anything. Try again.",
        "audio-capture": "No microphone found.",
        network: "Voice recognition needs an internet connection.",
      };
      if (e.error !== "aborted") showError(messages[e.error] || "Voice input failed. Try again or type instead.");
    };
    rec.onend = () => {
      mic.classList.remove("on");
      live.textContent = "";
      recognition = null;
      const text = finalText.trim();
      if (text && !discard) send(text);
      else if (!busy) setState("idle");
    };

    try {
      rec.start();
    } catch (_) {
      recognition = null;
      setState("idle");
    }
  }

  function stopAll() {
    discard = true;
    if (recognition) {
      try {
        recognition.abort();
      } catch (_) {
        /* already stopped */
      }
    }
    stopSpeaking();
    setState("idle");
  }

  /* ---------- events ---------- */

  mic.addEventListener("click", () => {
    if (listening()) recognition.stop();
    else startListening();
  });

  q("#talk-send").addEventListener("click", () => {
    const t = input.value;
    input.value = "";
    send(t);
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const t = input.value;
      input.value = "";
      send(t);
    }
  });

  q("#talk-stop").addEventListener("click", stopSpeaking);

  q("#talk-clear").addEventListener("click", () => {
    stopAll();
    history = [];
    log.innerHTML = "";
    showError("");
    welcome();
  });

  document.querySelectorAll(".nav").forEach((n) =>
    n.addEventListener("click", () => {
      if (n.dataset.view !== "talk") stopAll();
    })
  );

  q("#logout").addEventListener("click", () => {
    stopAll();
    history = [];
    log.innerHTML = "";
    showError("");
    welcome();
  });

  /* ---------- start ---------- */

  langSelect.innerHTML = Object.keys(LANGS)
    .map((l) => "<option>" + l + "</option>")
    .join("");
  if ("speechSynthesis" in window) window.speechSynthesis.getVoices();
  if (!SR) {
    mic.disabled = true;
    mic.title = "Voice input needs Chrome or Edge";
    showError("Voice input needs Chrome or Edge. You can still type below.");
  }
  stopMouth();
  setState("idle");
  welcome();
})();
