// 干净浏览器环境验证：未登录访问后台页面必须被拦到登录页，用户侧首页仍可匿名访问。
//
// 用法：
//   node tests/cdp_users_clean_check.mjs
//
// 可选环境变量：
//   BASE_URL     站点地址，默认 http://localhost
//   CHROME_PATH  Chrome 可执行文件路径
//   OUT_DIR      Chrome profile 输出目录，默认当前目录
const CHROME = process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const BASE = (process.env.BASE_URL || 'http://localhost').replace(/\/$/, '')
const OUT = process.env.OUT_DIR || process.cwd()

import { spawn } from 'node:child_process'
import { setTimeout as delay } from 'node:timers/promises'

const PORT = 9351
const chrome = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--no-sandbox', `--remote-debugging-port=${PORT}`,
  '--user-data-dir=' + OUT + '/.cdp-profile-users-clean', '--window-size=1400,900', 'about:blank',
], { stdio: 'ignore' })

async function getWs() {
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/list`)
      const list = await r.json()
      const page = list.find((t) => t.type === 'page')
      if (page) return page.webSocketDebuggerUrl
    } catch {}
    await delay(300)
  }
  throw new Error('CDP 未就绪')
}

const ws = new WebSocket(await getWs())
await new Promise((r) => (ws.onopen = r))
let id = 0
const pending = new Map()
ws.onmessage = (e) => {
  const m = JSON.parse(e.data)
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id) }
}
const send = (method, params = {}) =>
  new Promise((res) => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })) })
const evalJs = async (expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })
  return r.result?.result?.value
}

await send('Page.enable')
await send('Runtime.enable')

const out = {}
await send('Page.navigate', { url: `${BASE}/users` })
await delay(3000)
out['未登录访问/users'] = await evalJs('location.pathname + location.search')
out['是否登录页'] = await evalJs("document.body.innerText.includes('客服后台登录')")

// 用户侧首页仍可匿名访问
await send('Page.navigate', { url: `${BASE}/` })
await delay(2500)
out['用户侧首页'] = await evalJs('location.pathname')

console.log(JSON.stringify(out, null, 2))
ws.close()
chrome.kill()
process.exit(0)
