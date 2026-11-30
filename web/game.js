const telegram = window.Telegram?.WebApp;
const status = document.querySelector("#status");
const scoreLabel = document.querySelector("#score");
const tapButton = document.querySelector("#tap-button");

let score = 0;

if (telegram) {
  telegram.ready();
  telegram.expand();
}

async function authenticate() {
  if (!telegram?.initData) {
    status.textContent = "Preview mode. Open this game from your Telegram bot to authenticate.";
    return;
  }

  try {
    const response = await fetch("/api/auth", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ initData: telegram.initData }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Authentication failed");
    const name = result.user?.first_name;
    status.textContent = name ? `Welcome, ${name}!` : "Connected to Telegram.";
  } catch (error) {
    status.textContent = error.message;
  }
}

tapButton.addEventListener("click", () => {
  score += 1;
  scoreLabel.textContent = `Score: ${score}`;
  telegram?.HapticFeedback?.impactOccurred("light");
});

authenticate();
