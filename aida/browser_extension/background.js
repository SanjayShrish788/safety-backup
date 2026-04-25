let ws = null;
let isConnected = false;
const serverUrl = "ws://localhost:8765";

function updateIcon(connected) {
  chrome.action.setBadgeText({ text: connected ? "ON" : "OFF" });
  chrome.action.setBadgeBackgroundColor({
    color: connected ? "#7c3aed" : "#666666"
  });
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function getActiveTab() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tabs.length) {
    throw new Error("No active tab found");
  }
  return tabs[0];
}

function extractScriptResult(results) {
  if (!results || !results.length) {
    return null;
  }
  if (results[0].result !== undefined) {
    return results[0].result;
  }
  return null;
}

async function waitForLoad() {
  await sleep(1500);
}

async function executeCommand(command) {
  const { action, params = {} } = command;

  try {
    switch (action) {
      case "navigate": {
        const tab = await getActiveTab();
        await chrome.tabs.update(tab.id, { url: params.url });
        await waitForLoad();
        return { success: true, url: params.url };
      }

      case "get_url": {
        const tab = await getActiveTab();
        return { url: tab.url || "" };
      }

      case "get_title": {
        const tab = await getActiveTab();
        return { title: tab.title || "" };
      }

      case "execute_script": {
        const tab = await getActiveTab();
        const results = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (script) => {
            return (0, eval)(script);
          },
          args: [params.script]
        });
        return { result: extractScriptResult(results) };
      }

      case "get_text": {
        const tab = await getActiveTab();
        const results = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: () => document.body ? document.body.innerText : ""
        });
        return { text: extractScriptResult(results) || "" };
      }

      case "click": {
        const tab = await getActiveTab();
        const results = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (selector, text) => {
            let element = null;
            if (selector) {
              element = document.querySelector(selector);
            } else if (text) {
              const all = document.querySelectorAll("*");
              for (const candidate of all) {
                const value = (candidate.innerText || "").trim();
                if (
                  value &&
                  value.toLowerCase().includes(text.toLowerCase()) &&
                  candidate.children.length === 0
                ) {
                  element = candidate;
                  break;
                }
              }
            }
            if (!element) {
              return "not found";
            }
            element.click();
            return "clicked";
          },
          args: [params.selector || null, params.text || null]
        });
        return { success: extractScriptResult(results) === "clicked" };
      }

      case "type": {
        const tab = await getActiveTab();
        const results = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (selector, value) => {
            const element = document.querySelector(selector);
            if (!element) {
              return "not found";
            }
            element.focus();
            element.value = value;
            element.dispatchEvent(new Event("input", { bubbles: true }));
            element.dispatchEvent(new Event("change", { bubbles: true }));
            return "typed";
          },
          args: [params.selector, params.value]
        });
        return { success: extractScriptResult(results) === "typed" };
      }

      case "press_key": {
        const tab = await getActiveTab();
        const results = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (key) => {
            const target = document.activeElement || document.body;
            target.dispatchEvent(
              new KeyboardEvent("keydown", {
                key,
                bubbles: true
              })
            );
            target.dispatchEvent(
              new KeyboardEvent("keyup", {
                key,
                bubbles: true
              })
            );
            return true;
          },
          args: [params.key]
        });
        return { success: Boolean(extractScriptResult(results)) };
      }

      case "scroll": {
        const tab = await getActiveTab();
        const results = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (amount) => {
            window.scrollBy(0, amount);
            return true;
          },
          args: [params.amount || 500]
        });
        return { success: Boolean(extractScriptResult(results)) };
      }

      case "get_html": {
        const tab = await getActiveTab();
        const results = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: (selector) => {
            const element = selector ? document.querySelector(selector) : document.body;
            return element ? element.innerHTML : "";
          },
          args: [params.selector || null]
        });
        return { html: extractScriptResult(results) || "" };
      }

      case "wait_for_element": {
        const tab = await getActiveTab();
        for (let index = 0; index < 20; index += 1) {
          const results = await chrome.scripting.executeScript({
            target: { tabId: tab.id },
            func: (selector) => Boolean(document.querySelector(selector)),
            args: [params.selector]
          });
          if (extractScriptResult(results)) {
            return { found: true };
          }
          await sleep(500);
        }
        return { found: false };
      }

      case "new_tab":
        await chrome.tabs.create({ url: params.url || "about:blank" });
        return { success: true };

      case "ping":
        return { pong: true, status: "AIDA Bridge Active", connected: isConnected };

      default:
        return { error: `Unknown action: ${action}` };
    }
  } catch (error) {
    return { error: error.message || String(error) };
  }
}

function connect() {
  try {
    ws = new WebSocket(serverUrl);

    ws.onopen = () => {
      isConnected = true;
      updateIcon(true);
      console.log("AIDA Bridge: Connected to AIDA");
    };

    ws.onclose = () => {
      isConnected = false;
      updateIcon(false);
      ws = null;
      setTimeout(connect, 3000);
    };

    ws.onerror = (error) => {
      console.log("AIDA Bridge: Connection error", error);
    };

    ws.onmessage = async (event) => {
      const command = JSON.parse(event.data);
      const result = await executeCommand(command);
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(
          JSON.stringify({
            id: command.id,
            result
          })
        );
      }
    };
  } catch (error) {
    console.log("AIDA Bridge: Failed to connect", error);
    setTimeout(connect, 3000);
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message && message.action === "ping") {
    sendResponse({
      pong: true,
      connected: isConnected,
      status: isConnected ? "Connected to AIDA" : "Disconnected from AIDA"
    });
    return false;
  }

  return false;
});

connect();
