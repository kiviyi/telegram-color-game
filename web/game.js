const status = document.querySelector("#status");
const scoreLabel = document.querySelector("#score");
const tapButton = document.querySelector("#tap-button");
const shareButton = document.querySelector("#share-button");

let score = 0;

tapButton.addEventListener("click", () => {
  score += 1;
  scoreLabel.textContent = `Score: ${score}`;
  shareButton.hidden = false;
});

shareButton.addEventListener("click", () => {
  // Telegram Game API is injected only when the page is opened as a Telegram Game.
  if (window.TelegramGameProxy?.shareScore) {
    window.TelegramGameProxy.shareScore();
  } else {
    status.textContent = "Score sharing is available when opened from Telegram.";
  }
});

// Notify Telegram about the current score for the game leaderboard, when supported.
function reportScore() {
  if (window.TelegramGameProxy?.receiveEvent) {
    window.TelegramGameProxy.receiveEvent("game_over", score);
  }
}

window.addEventListener("beforeunload", reportScore);
