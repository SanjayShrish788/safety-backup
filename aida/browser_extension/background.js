// AIDA Bridge - Stable WebSocket Connection
const SERVER_URL = "ws://localhost:8765";
let ws = null;
let isConnected = false;
let reconnectTimer = null;
let isConnecting = false;
let retryCount = 0;

const FAST_RETRY_MS = 2000;
const SLOW_RETRY_MS = 5000;
const FAST_RETRY_LIMIT = 15;

function getRetryDelay() {
  return retryCount < FAST_RETRY_LIMIT ? FAST_RETRY_MS : SLOW_RETRY_MS;
}

// -- Connection -------------------------------------------------

function connect() {
  // Prevent multiple simultaneous connections.
  if (isConnecting || (ws && ws.readyState === WebSocket.OPEN)) {
    return;
  }

  isConnecting = true;
  clearTimeout(reconnectTimer);

  try {
    ws = new WebSocket(SERVER_URL);

    ws.onopen = () => {
      isConnecting = false;
      isConnected = true;
      retryCount = 0;
      updateBadge(true);
      console.log("AIDA: Connected!");
    };

    ws.onclose = () => {
      isConnecting = false;
      isConnected = false;
      ws = null;
      updateBadge(false);
      retryCount += 1;
      const delay = getRetryDelay();
      console.log(`AIDA: Disconnected. Retry in ${delay / 1000}s (attempt ${retryCount})`);
      reconnectTimer = setTimeout(connect, delay);
    };

    ws.onerror = () => {
      isConnecting = false;
      // onclose will handle reconnect.
    };

    ws.onmessage = async (event) => {
      try {
        const command = JSON.parse(event.data);
        const result = await handleCommand(command);
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(
            JSON.stringify({
              id: command.id,
              result: result
            })
          );
        }
      } catch (e) {
        console.error("AIDA message error:", e);
      }
    };
  } catch (e) {
    isConnecting = false;
    retryCount += 1;
    reconnectTimer = setTimeout(connect, getRetryDelay());
  }
}

// -- Command Handler --------------------------------------------

async function handleCommand(command) {
  const { action, params = {} } = command;

  try {
    switch (action) {
      case "screenshot": {
        const tab = await getActiveTab();
        const dataUrl = await chrome.tabs.captureVisibleTab(tab.windowId, {
          format: "png",
          quality: 85
        });
        const base64 = dataUrl.split(",")[1];
        // Return both keys for compatibility with existing Python bridge.
        return {
          data: base64,
          screenshot: base64,
          width: tab.width || 1280,
          height: tab.height || 800,
          url: tab.url,
          title: tab.title
        };
      }

      case "click_at":
      case "click": {
        const tab = await getActiveTab();
        await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (x, y) => {
            const el = document.elementFromPoint(x, y);
            if (el) {
              el.focus();
              ["mousedown", "mouseup", "click"].forEach((type) => {
                el.dispatchEvent(
                  new MouseEvent(type, {
                    bubbles: true,
                    cancelable: true,
                    clientX: x,
                    clientY: y,
                    view: window
                  })
                );
              });
              return `clicked ${el.tagName}`;
            }
            return "no element found";
          },
          args: [params.x, params.y]
        });
        await sleep(500);
        return { success: true };
      }

      case "type_text":
      case "type": {
        const tab = await getActiveTab();
        await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (x, y, text) => {
            let el = document.activeElement;
            if (!el || (typeof x === "number" && typeof y === "number")) {
              const pointed = document.elementFromPoint(x, y);
              if (pointed) {
                pointed.focus();
                el = pointed;
              }
            }
            if (!el) return "no active element";

            const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
              window.HTMLInputElement.prototype,
              "value"
            )?.set;

            if (
              nativeInputValueSetter &&
              (el.tagName === "INPUT" || el.tagName === "TEXTAREA")
            ) {
              nativeInputValueSetter.call(el, text);
              el.dispatchEvent(new Event("input", { bubbles: true }));
              el.dispatchEvent(new Event("change", { bubbles: true }));
            } else if (el.isContentEditable) {
              el.innerText = text;
              el.dispatchEvent(new Event("input", { bubbles: true }));
            } else {
              el.value = text;
              el.dispatchEvent(new Event("input", { bubbles: true }));
            }
            return `typed: ${text}`;
          },
          args: [params.x, params.y, params.text || ""]
        });
        await sleep(300);
        return { success: true };
      }

      case "press_key":
      case "key": {
        const tab = await getActiveTab();
        await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (key) => {
            const el = document.activeElement || document.body;
            ["keydown", "keypress", "keyup"].forEach((type) => {
              el.dispatchEvent(
                new KeyboardEvent(type, {
                  key: key,
                  code: key,
                  bubbles: true,
                  cancelable: true
                })
              );
            });
            if (key === "Enter") {
              const form = el.closest("form");
              if (form) form.submit();
            }
            return `pressed ${key}`;
          },
          args: [params.key]
        });
        await sleep(300);
        return { success: true };
      }

      case "navigate": {
        const tab = await getActiveTab();
        await chrome.tabs.update(tab.id, {
          url: params.url
        });
        await sleep(2500);
        return { success: true, url: params.url };
      }

      case "scroll": {
        const tab = await getActiveTab();
        await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (amount) => {
            window.scrollBy({
              top: amount,
              behavior: "smooth"
            });
          },
          args: [params.amount || params.delta || 500]
        });
        await sleep(500);
        return { success: true };
      }

      case "get_text": {
        const tab = await getActiveTab();
        const result = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: () => document.body.innerText.substring(0, 10000)
        });
        return { text: result[0].result };
      }

      case "execute_script": {
        const tab = await getActiveTab();
        const result = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: new Function(`return (async () => { ${params.script || ""} })()`)
        });
        return { result: result[0].result };
      }

      case "get_url": {
        const tab = await getActiveTab();
        return { url: tab.url };
      }

      case "get_title": {
        const tab = await getActiveTab();
        return { title: tab.title };
      }

      case "new_tab": {
        const tab = await chrome.tabs.create({
          url: params.url || "about:blank"
        });
        await sleep(1500);
        return { tabId: tab.id, success: true };
      }

      case "ping":
        return {
          pong: true,
          connected: true,
          version: "1.0"
        };

      default:
        return {
          error: `Unknown action: ${action}`
        };
    }
  } catch (e) {
    return { error: e.message };
  }
}

// -- Helpers ----------------------------------------------------

async function getActiveTab() {
  const tabs = await chrome.tabs.query({
    active: true,
    currentWindow: true
  });
  if (!tabs || !tabs[0]) {
    throw new Error("No active tab found");
  }
  return tabs[0];
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function updateBadge(connected) {
  chrome.action.setBadgeText({
    text: connected ? "ON" : ""
  });
  chrome.action.setBadgeBackgroundColor({
    color: connected ? "#7c3aed" : "#666666"
  });
}

// -- Start ------------------------------------------------------

connect();
