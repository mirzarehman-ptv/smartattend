// SmartAttend desktop shell (Electron).
// Starts the local SmartAttend service and shows it in a window.
// If desktop.json in the app data folder contains {"serverUrl": "http://10.0.0.5:8765"},
// it connects to that central server instead of starting a local one.
const { app, BrowserWindow, shell, Menu } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const http = require("http");
const net = require("net");
const path = require("path");

let server = null;
let win = null;

function readDesktopConfig() {
  try { return JSON.parse(fs.readFileSync(path.join(app.getPath("userData"), "desktop.json"), "utf8")); }
  catch { return {}; }
}

function freePort(preferred) {
  return new Promise((resolve) => {
    const s = net.createServer();
    s.once("error", () => { const t = net.createServer(); t.listen(0, "127.0.0.1", () => { const p = t.address().port; t.close(() => resolve(p)); }); });
    s.listen(preferred, "127.0.0.1", () => s.close(() => resolve(preferred)));
  });
}

function waitFor(url, ms = 30000) {
  const end = Date.now() + ms;
  return new Promise((resolve, reject) => {
    const tick = () => {
      http.get(url, (r) => { r.resume(); resolve(); }).on("error", () => {
        if (Date.now() > end) reject(new Error("SmartAttend service did not start"));
        else setTimeout(tick, 300);
      });
    };
    tick();
  });
}

function startServer(port) {
  const dataDir = path.join(app.getPath("userData"), "data");
  fs.mkdirSync(dataDir, { recursive: true });
  const env = { ...process.env, SMARTATTEND_PORT: String(port), SMARTATTEND_DATA: dataDir };
  if (app.isPackaged) {
    const exe = path.join(process.resourcesPath, "server", process.platform === "win32" ? "smartattend-server.exe" : "smartattend-server");
    server = spawn(exe, [], { env, windowsHide: true });
  } else {
    env.SMARTATTEND_FRONTEND = path.join(__dirname, "..", "frontend");
    const py = process.platform === "win32" ? "python" : "python3";
    server = spawn(py, [path.join(__dirname, "..", "backend", "app.py")], { env, cwd: path.join(__dirname, "..", "backend") });
  }
  server.stdout?.on("data", (d) => process.stdout.write(d));
  server.stderr?.on("data", (d) => process.stderr.write(d));
}

async function createWindow() {
  win = new BrowserWindow({
    width: 1440, height: 900, minWidth: 980, minHeight: 640, show: false,
    title: "SmartAttend", backgroundColor: "#0B111C", icon: path.join(__dirname, "build", "icon.png"),
    webPreferences: { contextIsolation: true, sandbox: true },
  });
  // macOS needs an Edit menu for copy and paste to work; Windows gets no menu bar
  Menu.setApplicationMenu(process.platform === "darwin"
    ? Menu.buildFromTemplate([{ role: "appMenu" }, { role: "editMenu" }, { role: "viewMenu" }, { role: "windowMenu" }])
    : null);
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: "deny" }; });

  const cfg = readDesktopConfig();
  let url = cfg.serverUrl;
  try {
    if (!url) {
      const port = await freePort(8765);
      startServer(port);
      url = `http://127.0.0.1:${port}`;
    }
    await waitFor(url + "/");
    await win.loadURL(url);
  } catch (e) {
    await win.loadURL("data:text/html," + encodeURIComponent(
      `<body style="font-family:Segoe UI,sans-serif;padding:40px;color:#15211C"><h2>SmartAttend could not start</h2>
       <p>${e.message}. ${cfg.serverUrl ? "Check that the central server " + cfg.serverUrl + " is reachable." : "Close the app and open it again. If it keeps happening, send the log to IT."}</p></body>`));
  }
  win.maximize();        // open using the whole screen
  win.show();
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
  app.whenReady().then(createWindow);
  app.on("window-all-closed", () => app.quit());
  app.on("activate", () => { if (!BrowserWindow.getAllWindows().length) createWindow(); });
  app.on("quit", () => { if (server) server.kill(); });
}
