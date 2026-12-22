let currentGame = null;
const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");

document.getElementById("logoutBtn").onclick = async () => {
  await fetch("/api/auth/logout", { method: "POST" });
  window.location.href = "/login";
};

const tabPlay = document.getElementById("tabPlay"), tabLeaderboard = document.getElementById("tabLeaderboard");
const playSection = document.getElementById("playSection"), historySection = document.getElementById("historySection");
tabPlay.onclick = () => { tabPlay.classList.add("active"); tabLeaderboard.classList.remove("active"); playSection.classList.remove("hidden"); historySection.classList.add("hidden"); };
tabLeaderboard.onclick = () => { tabLeaderboard.classList.add("active"); tabPlay.classList.remove("active"); historySection.classList.remove("hidden"); playSection.classList.add("hidden"); loadHistory(); };

function buildKeyboard() {
  const kb = document.getElementById("keyboard");
  kb.innerHTML = "";
  ALPHABET.forEach((letter) => {
    const btn = document.createElement("button");
    btn.className = "key-btn";
    btn.textContent = letter;
    btn.dataset.letter = letter.toLowerCase();
    btn.onclick = () => submitGuess(letter.toLowerCase());
    kb.appendChild(btn);
  });
}

async function startNewGame() {
  const res = await fetch("/api/game/new", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pack: document.getElementById("packSelect").value }),
  });
  currentGame = await res.json();
  renderGame(currentGame);
}

async function submitGuess(letter) {
  if (!currentGame || currentGame.status !== "playing") return;
  if (currentGame.guessed_letters.includes(letter)) return;
  const res = await fetch("/api/game/guess", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ game_id: currentGame.game_id, letter }),
  });
  currentGame = await res.json();
  renderGame(currentGame);
  if (currentGame.status !== "playing") loadHistory();
}

document.getElementById("hintBtn").onclick = async () => {
  if (!currentGame || currentGame.status !== "playing") return;
  const res = await fetch(`/api/game/hint/${currentGame.game_id}`, { method: "POST" });
  currentGame = await res.json();
  renderGame(currentGame);
};

function renderGame(g) {
  document.getElementById("wordDisplay").textContent = g.masked_word;
  document.getElementById("wrongCounter").textContent = `Wrong: ${g.wrong_guesses} / ${g.max_wrong}`;
  document.getElementById("kpiCategory").textContent = g.category;
  document.getElementById("kpiPack").textContent = `${g.word_length} letters · ${g.pack} pack`;

  for (let i = 1; i <= 6; i++) {
    document.getElementById(`part${i}`).classList.toggle("hidden", i > g.wrong_guesses);
  }

  const hintBox = document.getElementById("hintBox");
  if (g.hint) { hintBox.textContent = `Hint: ${g.hint}`; hintBox.classList.remove("hidden"); }
  else { hintBox.classList.add("hidden"); }

  const banner = document.getElementById("gameBanner");
  if (g.status === "won") {
    banner.textContent = `Victory! You guessed '${g.revealed_word}' (+${g.score} pts). Click New Game to play again.`;
    banner.className = "alert alert-success";
  } else if (g.status === "lost") {
    banner.textContent = `Game Over! The secret word was '${g.revealed_word}'. Try again!`;
    banner.className = "alert alert-error";
  } else {
    banner.className = "alert hidden";
  }

  const revealedChars = new Set(g.masked_word.toLowerCase().replace(/\s+/g, "").split(""));
  document.querySelectorAll(".key-btn").forEach((btn) => {
    const ch = btn.dataset.letter;
    btn.disabled = g.status !== "playing" || g.guessed_letters.includes(ch);
    btn.classList.remove("hit", "miss");
    if (g.guessed_letters.includes(ch)) {
      btn.classList.add(revealedChars.has(ch) ? "hit" : "miss");
    }
  });
}

async function loadHistory() {
  const res = await fetch("/api/history");
  if (!res.ok) return;
  const data = await res.json();
  const games = data.games || [];
  const wins = games.filter((g) => g.status === "won").length;
  const totalScore = games.reduce((s, g) => s + Number(g.score || 0), 0);

  document.getElementById("kpiPlayed").textContent = games.length;
  document.getElementById("kpiWinRate").textContent = games.length ? `${((wins / games.length) * 100).toFixed(1)}%` : "0%";
  document.getElementById("kpiScore").textContent = totalScore;

  const lbBody = document.getElementById("leaderboardBody");
  lbBody.innerHTML = "";
  (data.leaderboard || []).forEach((row, idx) => {
    lbBody.innerHTML += `<tr><td>#${idx + 1}</td><td><strong>${row.username}</strong></td><td>${row.games_played}</td><td>${row.wins}</td><td><strong>${row.total_score}</strong></td></tr>`;
  });

  const mgBody = document.getElementById("myGamesBody");
  mgBody.innerHTML = "";
  games.forEach((g) => {
    mgBody.innerHTML += `<tr><td><strong>${g.secret_word.toUpperCase()}</strong></td><td>${g.category}</td><td>${g.wrong_guesses}/6</td><td><span class="status-pill ${g.status}">${g.status.toUpperCase()}</span></td><td>${g.score}</td><td class="muted">${g.finished_at || g.created_at}</td></tr>`;
  });
}

document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
  if (/^[a-zA-Z]$/.test(e.key)) submitGuess(e.key.toLowerCase());
});

document.getElementById("newGameBtn").onclick = startNewGame;
buildKeyboard();
startNewGame();
loadHistory();
