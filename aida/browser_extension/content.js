window.addEventListener("message", (event) => {
  if (event.source !== window) {
    return;
  }
  if (!event.data || event.data.type !== "AIDA_COMMAND") {
    return;
  }
  const result = handleCommand(event.data.command);
  window.postMessage(
    {
      type: "AIDA_RESULT",
      id: event.data.id,
      result
    },
    "*"
  );
});

function handleCommand(command) {
  switch (command.action) {
    case "get_emails": {
      const rows = document.querySelectorAll(".zA");
      return Array.from(rows)
        .slice(0, 10)
        .map((row) => ({
          subject: row.querySelector(".bog, .y6")?.innerText || "",
          snippet: row.querySelector(".y2")?.innerText || ""
        }));
    }
    default:
      return null;
  }
}
