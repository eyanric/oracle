import { ChildProcess, spawn } from 'child_process'
import { tmpdir } from 'os'
import { join } from 'path'
import { readFileSync, existsSync, unlinkSync } from 'fs'
import { BrowserWindow } from 'electron'
import log from 'electron-log'
import { AnalysisParams, AnalysisResult, FilterValues, LogEntry } from '@shared/types'
import { SettingsService } from './settings-service'

// Strip ANSI escape codes from strings
const ANSI_RE = /\x1b\[[0-9;]*[mGKHF]/g
function stripAnsi(str: string): string {
  return str.replace(ANSI_RE, '').replace(/\r/g, '').trim()
}

function makeLogId(): string {
  return Math.random().toString(36).slice(2, 10)
}

function ts(): string {
  return new Date().toLocaleTimeString('en-US', { hour12: false })
}

export class OracleRunner {
  private static instance: OracleRunner
  private proc: ChildProcess | null = null
  private window: BrowserWindow | null = null
  private running = false

  private constructor() {}

  static getInstance(): OracleRunner {
    if (!OracleRunner.instance) {
      OracleRunner.instance = new OracleRunner()
    }
    return OracleRunner.instance
  }

  setWindow(win: BrowserWindow): void {
    this.window = win
  }

  isRunning(): boolean {
    return this.running
  }

  async runAnalysis(params: AnalysisParams): Promise<void> {
    if (this.running) throw new Error('Analysis already in progress')

    const svc = SettingsService.getInstance()
    const projectPath = svc.resolveProjectPath()
    const pythonPath = svc.resolvePythonPath(projectPath)
    const tempFile = join(tmpdir(), `oracle-result-${Date.now()}.json`)

    const args = this.buildArgs(params, tempFile)
    this.pushLog('info', `Starting: ${pythonPath} ${args.join(' ')}`)
    this.pushLog('info', `Project path: ${projectPath}`)

    this.running = true
    this.pushProgress('Initializing', 0, 4)

    return new Promise((resolve, reject) => {
      this.proc = spawn(pythonPath, args, {
        cwd: projectPath,
        env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONUNBUFFERED: '1' },
      })

      let stage = 0
      const stages = ['Collecting builds', 'Fetching PoB data', 'Scoring builds', 'Aggregating']
      const progressLabels: Record<string, string> = {
        collect: 'Collecting builds',
        pob: 'Fetching PoB data',
        score: 'Scoring builds',
        aggregate: 'Aggregating',
      }
      let stdoutBuf = ''

      this.proc.stdout?.on('data', (data: Buffer) => {
        stdoutBuf += data.toString()
        const lines = stdoutBuf.split('\n')
        stdoutBuf = lines.pop() ?? ''   // keep any incomplete trailing line
        for (const raw of lines) {
          const line = stripAnsi(raw)
          if (!line) continue

          // Structured progress: PROGRESS:phase:current/total
          const progressMatch = line.match(/^PROGRESS:(\w+):(\d+)\/(\d+)$/)
          if (progressMatch) {
            const [, phase, cur, tot] = progressMatch
            const label = progressLabels[phase] ?? phase
            this.pushProgress(label, parseInt(cur), parseInt(tot) || 1)
            continue
          }

          this.pushLog('info', line)
          // Fallback: detect stage transitions from oracle output text
          for (let i = 0; i < stages.length; i++) {
            if (line.toLowerCase().includes(stages[i].toLowerCase())) {
              stage = i + 1
              this.pushProgress(stages[i], stage, stages.length)
            }
          }
        }
      })

      this.proc.stderr?.on('data', (data: Buffer) => {
        const lines = data.toString().split('\n')
        for (const raw of lines) {
          const line = stripAnsi(raw)
          if (!line || line.includes('DeprecationWarning')) continue
          const level = line.includes('ERROR') ? 'error' : line.includes('WARNING') ? 'warn' : 'debug'
          this.pushLog(level as LogEntry['level'], line)
        }
      })

      this.proc.on('error', (err) => {
        this.running = false
        this.pushLog('error', `Failed to start oracle: ${err.message}`)
        this.window?.webContents.send('analysis:error', err.message)
        reject(err)
      })

      this.proc.on('close', (code) => {
        this.running = false
        this.proc = null

        if (code === 0 && existsSync(tempFile)) {
          try {
            const content = readFileSync(tempFile, 'utf-8')
            const result = JSON.parse(content) as AnalysisResult
            this.pushProgress('Complete', 4, 4)
            this.pushLog('success', `Analysis complete — ${result.leaderboard.length} builds analyzed.`)
            this.window?.webContents.send('analysis:complete', result)
            try { unlinkSync(tempFile) } catch { /* ignore */ }
            resolve()
          } catch (e) {
            const msg = `Failed to parse results: ${(e as Error).message}`
            this.pushLog('error', msg)
            this.window?.webContents.send('analysis:error', msg)
            reject(new Error(msg))
          }
        } else if (code !== null && code !== 0) {
          const msg = `oracle exited with code ${code}`
          this.pushLog('error', msg)
          this.window?.webContents.send('analysis:error', msg)
          reject(new Error(msg))
        } else {
          // code === 0 but no temp file — maybe user cancelled
          resolve()
        }
      })
    })
  }

  cancel(): void {
    if (this.proc && this.running) {
      this.proc.kill('SIGTERM')
      this.running = false
      this.pushLog('warn', 'Analysis cancelled by user.')
      this.window?.webContents.send('analysis:error', 'Cancelled')
    }
  }

  async clearCache(): Promise<void> {
    const svc = SettingsService.getInstance()
    const projectPath = svc.resolveProjectPath()
    const pythonPath = svc.resolvePythonPath(projectPath)

    return new Promise((resolve, reject) => {
      const proc = spawn(pythonPath, ['-m', 'oracle', 'cache', 'clear'], {
        cwd: projectPath,
        env: { ...process.env },
      })
      proc.on('close', (code) => code === 0 ? resolve() : reject(new Error(`Exit ${code}`)))
    })
  }

  async getCacheStats(): Promise<string> {
    const svc = SettingsService.getInstance()
    const projectPath = svc.resolveProjectPath()
    const pythonPath = svc.resolvePythonPath(projectPath)
    let output = ''

    return new Promise((resolve, reject) => {
      const proc = spawn(pythonPath, ['-m', 'oracle', 'cache', 'stats'], {
        cwd: projectPath,
        env: { ...process.env },
      })
      proc.stdout?.on('data', (d: Buffer) => { output += stripAnsi(d.toString()) })
      proc.on('close', (code) => code === 0 ? resolve(output.trim()) : reject(new Error(`Exit ${code}`)))
    })
  }

  async testCli(): Promise<{ ok: boolean; version?: string; error?: string }> {
    const svc = SettingsService.getInstance()
    const projectPath = svc.resolveProjectPath()
    const pythonPath = svc.resolvePythonPath(projectPath)
    let output = ''

    return new Promise((resolve) => {
      const proc = spawn(pythonPath, ['-m', 'oracle', '--version'], {
        cwd: projectPath,
        env: { ...process.env },
      })
      proc.stdout?.on('data', (d: Buffer) => { output += stripAnsi(d.toString()) })
      proc.stderr?.on('data', (d: Buffer) => { output += stripAnsi(d.toString()) })
      proc.on('error', (err) => {
        resolve({ ok: false, error: `${err.message} — check Python path in Settings` })
      })
      proc.on('close', (code) => {
        if (code === 0) {
          resolve({ ok: true, version: output.trim() || 'oracle CLI found' })
        } else {
          resolve({ ok: false, error: output.trim() || `oracle exited with code ${code}` })
        }
      })
    })
  }

  async getFilterValues(league: string): Promise<FilterValues> {
    const svc = SettingsService.getInstance()
    const projectPath = svc.resolveProjectPath()
    const pythonPath = svc.resolvePythonPath(projectPath)
    let output = ''

    return new Promise((resolve, reject) => {
      const proc = spawn(pythonPath, ['-m', 'oracle', 'filters', '--league', league], {
        cwd: projectPath,
        env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONUNBUFFERED: '1' },
      })
      proc.stdout?.on('data', (d: Buffer) => { output += stripAnsi(d.toString()) })
      proc.stderr?.on('data', (d: Buffer) => { output += stripAnsi(d.toString()) })
      proc.on('error', (err) => {
        reject(new Error(`${err.message} — check Python path in Settings`))
      })
      proc.on('close', (code) => {
        if (code === 0) {
          try {
            resolve(JSON.parse(output) as FilterValues)
          } catch (err) {
            reject(new Error(`Failed parsing filter values: ${(err as Error).message}`))
          }
        } else {
          reject(new Error(`oracle exited with code ${code}: ${output.trim()}`))
        }
      })
    })
  }

  private buildArgs(p: AnalysisParams, outFile: string): string[] {
    const args = ['-m', 'oracle', 'analyze']
    args.push('--league', p.league)
    if (p.characterClass) args.push('--class', p.characterClass)
    for (const s of p.skills) args.push('--skill', s)
    for (const s of p.supportGems) args.push('--support', s)
    for (const item of p.items) args.push('--item', item)
    for (const passive of p.passives) args.push('--passive', passive)
    for (const atlasNode of p.atlas) args.push('--atlas', atlasNode)
    if (p.bandit) args.push('--bandit', p.bandit)
    if (p.pantheonMajor) args.push('--pantheon-major', p.pantheonMajor)
    if (p.pantheonMinor) args.push('--pantheon-minor', p.pantheonMinor)
    if (p.search) args.push('--search', p.search)
    args.push('--output', 'json')
    args.push('--out-file', outFile)
    return args
  }

  private pushLog(level: LogEntry['level'], message: string): void {
    const entry: LogEntry = { id: makeLogId(), timestamp: ts(), level, message }
    this.window?.webContents.send('log:entry', entry)
    log[level === 'success' ? 'info' : level](message)
  }

  private pushProgress(stage: string, current: number, total: number): void {
    this.window?.webContents.send('analysis:progress', { stage, current, total })
  }
}
