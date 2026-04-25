let ws = null;
let isConnected = false;
let reconnectTimeout = null;
const SERVER_URL = "ws://localhost:8765";

function updateBadge(connected) {
  chrome.action.setBadgeText({ text: connected ? "ON" : "OFF" });
  chrome.action.setBadgeBackgroundColor({
    color: connected ? "#7c3aed" : "#666"
  });
}

function connect() {
  // Do not create duplicate sockets when already connected.
  if (ws && ws.readyState === WebSocket.OPEN) {
    console.log("Already connected");
    return;
  }

  if (ws && ws.readyState === WebSocket.CONNECTING) {
    ws.close();
  }

  try {
    ws = new WebSocket(SERVER_URL);
  } catch (e) {
    if (reconnectTimeout) {
      clearTimeout(reconnectTimeout);
    }
    reconnectTimeout = setTimeout(connect, 5000);
    return;
  }

  ws.onopen = () => {
    isConnected = true;
    if (reconnectTimeout) {
      clearTimeout(reconnectTimeout);
      reconnectTimeout = null;
    }
    updateBadge(true);
    console.log("AIDA: Connected");
  };

  ws.onclose = () => {
    isConnected = false;
    updateBadge(false);
    if (reconnectTimeout) {
      clearTimeout(reconnectTimeout);
    }
    reconnectTimeout = setTimeout(connect, 5000);
  };

  ws.onerror = () => {
    isConnected = false;
    updateBadge(false);
    // Let onclose drive reconnect timing to avoid duplicate loops.
  };

  ws.onmessage = async (event) => {
    const command = JSON.parse(event.data);
    let result = null;

    try {
      result = await handleCommand(command);
    } catch (error) {
      result = { error: error.message };
    }

    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(
        JSON.stringify({
          id: command.id,
          result
        })
      );
    }
  };
}

async function handleCommand(command) {
  const { action, params } = command;
  const tabs = await chrome.tabs.query({
    active: true,
    currentWindow: true
  });
  const tabId = tabs[0].id;

  switch (action) {
    case "screenshot": {
      const dataUrl = await chrome.tabs.captureVisibleTab(
        null,
        { format: "png", quality: 90 }
      );
      const base64 = dataUrl.split(",")[1];
      return {
        screenshot: base64,
        url: tabs[0].url,
        title: tabs[0].title,
        width: screen.width,
        height: screen.height
      };
    }

    case "click":
      await chrome.scripting.executeScript({
        target: { tabId },
        func: (x, y) => {
          const element = document.elementFromPoint(x, y);
          if (element) {
            element.click();
            element.dispatchEvent(
              new MouseEvent("mousedown", {
                bubbles: true,
                clientX: x,
                clientY: y
              })
            );
            element.dispatchEvent(
              new MouseEvent("mouseup", {
                bubbles: true,
                clientX: x,
                clientY: y
              })
            );
            element.dispatchEvent(
              new MouseEvent("click", {
                bubbles: true,
                clientX: x,
                clientY: y
              })
            );
            return `${element.tagName} clicked`;
          }
          return "no element at position";
        },
        args: [params.x, params.y]
      });
      await sleep(500);
      return { success: true };

    case "type":
      await chrome.scripting.executeScript({
        target: { tabId },
        func: (x, y, text) => {
          const element = document.elementFromPoint(x, y);
          if (element) {
            element.focus();
            if (element.tagName === "INPUT" || element.tagName === "TEXTAREA") {
              element.value = "";
              element.dispatchEvent(
                new Event("input", { bubbles: true })
              );
            }
            for (const char of text) {
              element.dispatchEvent(
                new KeyboardEvent("keydown", {
                  key: char,
                  bubbles: true
                })
              );
              if (element.tagName === "INPUT" || element.tagName === "TEXTAREA") {
                element.value += char;
              } else {
                document.execCommand("insertText", false, char);
              }
              element.dispatchEvent(
                new KeyboardEvent("keyup", {
                  key: char,
                  bubbles: true
                })
              );
              element.dispatchEvent(
                new Event("input", { bubbles: true })
              );
            }
            element.dispatchEvent(
              new Event("change", { bubbles: true })
            );
            return `typed: ${text}`;
          }
          return "no element found";
        },
        args: [params.x, params.y, params.text]
      });
      await sleep(300);
      return { success: true };

    case "key":
      await chrome.scripting.executeScript({
        target: { tabId },
        func: (key) => {
          const element = document.activeElement;
          element.dispatchEvent(
            new KeyboardEvent("keydown", {
              key,
              code: key === "Enter" ? "Enter" : key,
              keyCode: key === "Enter" ? 13 : 0,
              bubbles: true
            })
          );
          element.dispatchEvent(
            new KeyboardEvent("keyup", {
              key,
              bubbles: true
            })
          );
          if (key === "Enter" && element.tagName === "FORM") {
            element.submit();
          }
        },
        args: [params.key]
      });
      await sleep(300);
      return { success: true };

    case "scroll":
      await chrome.scripting.executeScript({
        target: { tabId },
        func: (x, y, deltaY) => {
          window.scrollBy(0, deltaY);
        },
        args: [
          params.x || 0,
          params.y || 0,
          params.delta || 500
        ]
      });
      await sleep(300);
      return { success: true };

    case "navigate":
      await chrome.tabs.update({ url: params.url });
      await sleep(2000);
      return { success: true, url: params.url };

    case "get_url":
      return { url: tabs[0].url };

    case "get_text": {
      const textResult = await chrome.scripting.executeScript({
        target: { tabId },
        func: () => document.body.innerText
      });
      return { text: textResult[0].result };
    }

    case "execute_script": {
      const scriptResult = await chrome.scripting.executeScript({
        target: { tabId },
        func: (script) => (0, eval)(script),
        args: [params.script]
      });
      return { result: scriptResult[0].result };
    }

    case "new_tab":
      await chrome.tabs.create({
        url: params.url || "about:blank",
        active: true
      });
      await sleep(1500);
      return { success: true };

    case "ping":
      return { pong: true };

    default:
      return { error: `Unknown action: ${action}` };
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

connect();
