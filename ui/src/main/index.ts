import { app, BrowserWindow, shell, ipcMain } from 'electron'
import { join } from 'path'
import { mkdirSync } from 'fs'
import log from 'electron-log'
import { registerIpcHandlers } from './ipc'
import { SettingsService } from './settings-service'

log.transports.file.level = 'info'
log.transports.console.level = 'info'

// Keep Chromium user/session/cache files out of OneDrive-synced folders where
// file locking can cause cache move/create failures on Windows.
const userDataPath = join(app.getPath('appData'), 'oracle-desktop')
mkdirSync(userDataPath, { recursive: true })
app.setPath('userData', userDataPath)

const runtimeCachePath = join(userDataPath, 'session-cache')
mkdirSync(runtimeCachePath, { recursive: true })
app.setPath('sessionData', runtimeCachePath)
app.commandLine.appendSwitch('disk-cache-dir', runtimeCachePath)
app.commandLine.appendSwitch('disable-gpu-shader-disk-cache')

let mainWindow: BrowserWindow | null = null

function createWindow(): void {
  const settings = SettingsService.getInstance()

  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1100,
    minHeight: 700,
    frame: false,
    titleBarStyle: 'hidden',
    backgroundColor: '#0A0C12',
    show: false,
    webPreferences: {
      preload: join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  })

  // Persist window position
  const pos = settings.getWindowPos()
  if (pos) {
    mainWindow.setBounds(pos)
  }

  mainWindow.on('ready-to-show', () => {
    mainWindow?.show()
  })

  mainWindow.on('maximize', () => {
    mainWindow?.webContents.send('window:maximized')
  })

  mainWindow.on('unmaximize', () => {
    mainWindow?.webContents.send('window:unmaximized')
  })

  mainWindow.on('close', () => {
    if (mainWindow) {
      settings.saveWindowPos(mainWindow.getBounds())
    }
  })

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url)
    return { action: 'deny' }
  })

  if (process.env['ELECTRON_RENDERER_URL']) {
    mainWindow.loadURL(process.env['ELECTRON_RENDERER_URL'])
  } else {
    mainWindow.loadFile(join(__dirname, '../renderer/index.html'))
  }

  registerIpcHandlers(mainWindow)
}

app.whenReady().then(() => {
  createWindow()

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})
