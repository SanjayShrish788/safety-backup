const dot = document.getElementById("dot");
const status = document.getElementById("status-text");

chrome.action.getBadgeText({}, (text) => {
  if (chrome.runtime.lastError || text !== "ON") {
    dot.className = "dot off";
    status.textContent = "Disconnected from AIDA";
    return;
  }

  dot.className = "dot";
  status.textContent = "Connected to AIDA";
});
