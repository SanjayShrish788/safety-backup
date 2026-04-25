chrome.runtime.sendMessage({ action: "ping" }, (response) => {
  const dot = document.getElementById("dot");
  const status = document.getElementById("status-text");

  if (chrome.runtime.lastError || !response || !response.connected) {
    dot.className = "dot off";
    status.textContent = "Disconnected from AIDA";
    return;
  }

  dot.className = "dot";
  status.textContent = "Connected to AIDA";
});
