import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const ROOT = process.cwd();
const SCREENSHOTS_DIR = path.join(ROOT, "screenshots");
const SCRIPTS_DIR = path.join(ROOT, "scripts");
const CHROME_PATH = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PYTHON_EXE = path.join(ROOT, ".venv", "Scripts", "python.exe");
const FRONTEND_DIR = path.join(ROOT, "frontend");
const TEMP_PROFILE = path.join(ROOT, ".tmp-chrome-profile");

fs.mkdirSync(SCREENSHOTS_DIR, { recursive: true });
try {
  fs.rmSync(TEMP_PROFILE, { recursive: true, force: true });
} catch {
  // ignore
}
fs.mkdirSync(TEMP_PROFILE, { recursive: true });

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function waitForHttp(url, timeoutMs = 25000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return true;
    } catch {
      // retry
    }
    await sleep(300);
  }
  throw new Error(`Timed out waiting for ${url}`);
}

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
  }

  async connect() {
    await new Promise((resolve, reject) => {
      this.ws.addEventListener("open", resolve, { once: true });
      this.ws.addEventListener("error", reject, { once: true });
    });
    this.ws.addEventListener("message", (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id) {
        const entry = this.pending.get(msg.id);
        if (entry) {
          this.pending.delete(msg.id);
          if (msg.error) entry.reject(new Error(JSON.stringify(msg.error)));
          else entry.resolve(msg.result);
        }
      } else if (msg.method) {
        const handlers = this.listeners.get(msg.method) || [];
        for (const fn of handlers) fn(msg.params);
      }
    });
  }

  on(method, fn) {
    const arr = this.listeners.get(method) || [];
    arr.push(fn);
    this.listeners.set(method, arr);
  }

  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  close() {
    this.ws.close();
  }
}

async function waitForSelector(cdp, selector, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const res = await cdp.send("Runtime.evaluate", {
      expression: `Boolean(document.querySelector(${JSON.stringify(selector)}))`,
      returnByValue: true,
    });
    if (res.result.value) return;
    await sleep(250);
  }
  throw new Error(`Timed out waiting for selector: ${selector}`);
}

async function clickSelector(cdp, selector) {
  await waitForSelector(cdp, selector);
  const res = await cdp.send("Runtime.evaluate", {
    expression: `(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el) return null;
      el.scrollIntoView({ block: 'center' });
      const r = el.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    })()`,
    returnByValue: true,
  });
  const pt = res.result.value;
  if (!pt) throw new Error(`Element not found: ${selector}`);
  await cdp.send("Input.dispatchMouseEvent", {
    type: "mousePressed",
    x: pt.x,
    y: pt.y,
    button: "left",
    clickCount: 1,
  });
  await cdp.send("Input.dispatchMouseEvent", {
    type: "mouseReleased",
    x: pt.x,
    y: pt.y,
    button: "left",
    clickCount: 1,
  });
}

async function typeIntoSelector(cdp, selector, text) {
  await clickSelector(cdp, selector);
  await cdp.send("Runtime.evaluate", {
    expression: `document.querySelector(${JSON.stringify(selector)}).select?.()`,
  });
  await cdp.send("Input.insertText", { text });
}

async function main() {
  const mode = process.argv[2] || "fixed";
  const procs = [];

  try {
    console.log("Starting FastAPI backend...");
    const backend = spawn(
      PYTHON_EXE,
      ["-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "8000"],
      { cwd: ROOT, stdio: "pipe" }
    );
    procs.push(backend);

    console.log("Starting Vite frontend...");
    const frontend = spawn(
      process.execPath,
      [path.join(FRONTEND_DIR, "node_modules", "vite", "bin", "vite.js"), "--host", "127.0.0.1", "--port", "5173"],
      { cwd: FRONTEND_DIR, stdio: "pipe" }
    );
    procs.push(frontend);

    await waitForHttp("http://127.0.0.1:8000/health", 25000);
    await waitForHttp("http://127.0.0.1:5173/", 25000);
    console.log("Both servers ready.");

    console.log("Launching headless Chrome with CDP...");
    const chrome = spawn(
      CHROME_PATH,
      [
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--remote-debugging-port=9222",
        `--user-data-dir=${TEMP_PROFILE}`,
        "--window-size=1440,1160",
        "http://127.0.0.1:5173/",
      ],
      { cwd: ROOT, stdio: "pipe" }
    );
    procs.push(chrome);

    await waitForHttp("http://127.0.0.1:9222/json/list", 15000);
    const targets = await (await fetch("http://127.0.0.1:9222/json/list")).json();
    const pageTarget = targets.find((t) => t.type === "page") || targets[0];

    const cdp = new CDPClient(pageTarget.webSocketDebuggerUrl);
    await cdp.connect();
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Network.enable");
    await cdp.send("Debugger.enable");

    const networkLog = [];
    const reqBodies = new Map();
    const parsedScripts = [];

    cdp.on("Debugger.scriptParsed", (p) => {
      if (p.url && p.url.includes("/src/")) {
        parsedScripts.push({ scriptId: p.scriptId, url: p.url });
      }
    });

    cdp.on("Network.requestWillBeSent", (p) => {
      if (p.request.url.includes("127.0.0.1:8000")) {
        reqBodies.set(p.requestId, {
          url: p.request.url,
          method: p.request.method,
          postData: p.request.postData || null,
        });
      }
    });

    cdp.on("Network.responseReceived", (p) => {
      if (p.response.url.includes("127.0.0.1:8000")) {
        const reqInfo = reqBodies.get(p.requestId) || {};
        networkLog.push({
          requestId: p.requestId,
          url: p.response.url,
          method: reqInfo.method || "GET",
          postData: reqInfo.postData || null,
          status: p.response.status,
          statusText: p.response.statusText,
          mimeType: p.response.mimeType,
        });
      }
    });

    await cdp.send("Page.reload", { ignoreCache: true });
    await sleep(2000);

    if (mode === "bug") {
      const apiScript = parsedScripts.find((s) => s.url.includes("api.ts"));
      let pausedData = null;

      if (apiScript) {
        const srcResp = await cdp.send("Debugger.getScriptSource", { scriptId: apiScript.scriptId });
        const lines = srcResp.scriptSource.split("\n");
        const targetLineIdx = lines.findIndex((l) => l.includes("/ai/similar"));
        if (targetLineIdx >= 0) {
          await cdp.send("Debugger.setBreakpoint", {
            location: { scriptId: apiScript.scriptId, lineNumber: targetLineIdx, columnNumber: 0 },
          });
          console.log(`Breakpoint set at ${apiScript.url}:${targetLineIdx + 1}`);
        }
      }

      const pausePromise = new Promise((resolve) => {
        cdp.on("Debugger.paused", async (params) => {
          const topFrame = params.callFrames[0];
          const scopeVars = [];
          for (const scope of topFrame.scopeChain.slice(0, 2)) {
            if (scope.object?.objectId) {
              const props = await cdp.send("Runtime.getProperties", {
                objectId: scope.object.objectId,
                ownProperties: true,
              });
              for (const prop of props.result.slice(0, 10)) {
                scopeVars.push({
                  scope: scope.type,
                  name: prop.name,
                  value: prop.value?.value ?? prop.value?.description ?? String(prop.value?.type),
                });
              }
            }
          }
          pausedData = {
            functionName: topFrame.functionName || "(anonymous)",
            lineNumber: topFrame.location.lineNumber + 1,
            url: parsedScripts.find((s) => s.scriptId === topFrame.location.scriptId)?.url || "",
            callStack: params.callFrames.slice(0, 5).map((f) => ({
              functionName: f.functionName || "(anonymous)",
              lineNumber: f.location.lineNumber + 1,
              url: parsedScripts.find((s) => s.scriptId === f.location.scriptId)?.url || f.url,
            })),
            scopeVariables: scopeVars,
          };
          await cdp.send("Debugger.resume");
          resolve();
        });
      });

      await typeIntoSelector(
        cdp,
        'input[aria-label="Knowledge base search query"]',
        "VPN certificate expired from home"
      );
      await clickSelector(cdp, '.kb-search-form button[type="submit"]');

      await Promise.race([pausePromise, sleep(4000)]);
      await sleep(1200);

      for (const entry of networkLog) {
        if (entry.status >= 400) {
          try {
            const bodyRes = await cdp.send("Network.getResponseBody", { requestId: entry.requestId });
            entry.responseBody = bodyRes.body;
          } catch {
            // ignore
          }
        }
      }

      const shot = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(path.join(SCREENSHOTS_DIR, "ui_bug_before.png"), Buffer.from(shot.data, "base64"));

      fs.writeFileSync(
        path.join(SCRIPTS_DIR, "cdp_bug_trace.json"),
        JSON.stringify({ pausedData, networkLog }, null, 2)
      );
      console.log("Captured bug mode UI screenshot + CDP breakpoint & Network 422 trace.");
    } else {
      // Click "Suggest Similar for Selected Ticket"
      await clickSelector(cdp, '.ai-header button.btn-primary');
      await sleep(1200);
      await cdp.send("Runtime.evaluate", { expression: "window.scrollTo(0, 0)" });
      await sleep(200);

      const shot1 = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(
        path.join(SCREENSHOTS_DIR, "ui_kb_selected_ticket.png"),
        Buffer.from(shot1.data, "base64")
      );

      // Clear and run free-text KB search
      await clickSelector(cdp, 'input[aria-label="Knowledge base search query"]');
      await cdp.send("Input.dispatchKeyEvent", {
        type: "keyDown",
        modifiers: 2, // Ctrl
        key: "a",
        code: "KeyA",
        windowsVirtualKeyCode: 65,
      });
      await cdp.send("Input.dispatchKeyEvent", {
        type: "keyUp",
        modifiers: 2,
        key: "a",
        code: "KeyA",
        windowsVirtualKeyCode: 65,
      });
      await cdp.send("Input.dispatchKeyEvent", {
        type: "keyDown",
        key: "Backspace",
        code: "Backspace",
        windowsVirtualKeyCode: 8,
      });
      await cdp.send("Input.insertText", {
        text: "API 504 timeout due to N+1 SQL queries on orders",
      });
      await clickSelector(cdp, '.kb-search-form button[type="submit"]');
      await sleep(1200);
      await cdp.send("Runtime.evaluate", { expression: "window.scrollTo(0, 0)" });
      await sleep(200);

      for (const entry of networkLog) {
        if (entry.url.includes("/ai/similar") && entry.status === 200) {
          try {
            const bodyRes = await cdp.send("Network.getResponseBody", { requestId: entry.requestId });
            entry.responseBody = bodyRes.body;
          } catch {
            // ignore
          }
        }
      }

      const shot2 = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(
        path.join(SCREENSHOTS_DIR, "ui_kb_search_fixed.png"),
        Buffer.from(shot2.data, "base64")
      );

      fs.writeFileSync(
        path.join(SCRIPTS_DIR, "cdp_fixed_trace.json"),
        JSON.stringify({ networkLog }, null, 2)
      );
      console.log("Captured fixed mode UI screenshots + CDP Network 200 trace.");
    }

    cdp.close();
  } finally {
    for (const p of procs) {
      try {
        spawn("taskkill", ["/pid", String(p.pid), "/T", "/F"], { stdio: "ignore" });
      } catch {
        // ignore
      }
    }
    await sleep(1500);
    try {
      fs.rmSync(TEMP_PROFILE, { recursive: true, force: true });
    } catch {
      // ignore lingering lock
    }
  }
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
