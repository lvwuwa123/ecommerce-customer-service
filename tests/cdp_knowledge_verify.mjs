// 知识库管理页面浏览器实测（CDP 驱动本机 Chrome，无需安装依赖，Node 22+）。
//
// 用法（先启动前后端，默认 http://localhost）：
//
//   STAFF_USERNAME=agent2 STAFF_PASSWORD='你的坐席密码' node tests/cdp_knowledge_verify.mjs
//
// 可选环境变量：
//   BASE_URL     站点地址，默认 http://localhost
//   CHROME_PATH  Chrome 可执行文件路径
//   OUT_DIR      截图输出目录，默认当前目录
//
// 覆盖：未登录拦截、登录、三个标签页渲染、知识条目行数与来源列、
// 检索测试命中、删除按钮存在。
import { spawn } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const BASE = process.env.BASE_URL || 'http://localhost'
const STAFF_USER = process.env.STAFF_USERNAME || 'agent2'
const STAFF_PASS = process.env.STAFF_PASSWORD || ''
const CHROME = process.env.CHROME_PATH
  || 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const OUT_DIR = process.env.OUT_DIR || process.cwd()
const PORT = 9333

if (!STAFF_PASS) {
  console.error('请设置 STAFF_PASSWORD 环境变量')
  process.exit(1)
}

const profile = mkdtempSync(join(tmpdir(), 'cdp-kb-'))
const chrome = spawn(CHROME, [
  `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${profile}`,
  '--headless=new', '--disable-gpu', '--no-first-run', '--window-size=1400,900',
  'about:blank',
], { stdio: 'ignore' })

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

async function getWsUrl() {
  for (let i = 0; i < 40; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/list`)
      const list = await res.json()
      const page = list.find((t) => t.type === 'page')
      if (page) return page.webSocketDebuggerUrl
    } catch {}
    await sleep(300)
  }
  throw new Error('Chrome 未就绪')
}

let ws, seq = 0
const pending = new Map()
function send(method, params = {}) {
  const id = ++seq
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params }))
  })
}
async function evalJs(expr) {
  const r = await send('Runtime.evaluate', {
    expression: expr, awaitPromise: true, returnByValue: true,
  })
  return r.result?.value
}
async function shot(name) {
  const r = await send('Page.captureScreenshot', { format: 'png' })
  writeFileSync(join(OUT_DIR, name), Buffer.from(r.data, 'base64'))
}
async function goto(url) {
  await send('Page.navigate', { url })
  await sleep(2200)
}

const result = {}
try {
  ws = new WebSocket(await getWsUrl())
  await new Promise((r) => { ws.onopen = r })
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data)
    if (m.id && pending.has(m.id)) {
      const p = pending.get(m.id); pending.delete(m.id)
      m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result)
    }
  }
  await send('Page.enable')
  await send('Runtime.enable')

  // 1) 未登录访问应被拦到登录页
  await goto(`${BASE}/knowledge`)
  result['1_未登录跳转'] = await evalJs('location.pathname + location.search')

  // 2) 登录
  await goto(`${BASE}/login`)
  await evalJs(`(() => {
    const inputs = [...document.querySelectorAll('input')]
    const u = inputs.find(i => i.type !== 'password')
    const p = inputs.find(i => i.type === 'password')
    const set = (el, v) => {
      el.value = v
      el.dispatchEvent(new Event('input', { bubbles: true }))
    }
    set(u, ${JSON.stringify(STAFF_USER)})
    set(p, ${JSON.stringify(STAFF_PASS)})
  })()`)
  await sleep(400)
  await evalJs(`[...document.querySelectorAll('button')].find(b => /登\\s*录/.test(b.innerText))?.click()`)
  await sleep(2500)

  // 3) 进入知识库页面
  await goto(`${BASE}/knowledge`)
  result['2_进入页面'] = await evalJs('location.pathname')
  result['3_标题'] = await evalJs(`document.querySelector('h1')?.innerText || ''`)
  result['4_三个标签页'] = await evalJs(
    `[...document.querySelectorAll('.el-tabs__item')].map(e => e.innerText)`,
  )
  await shot('knowledge-page-upload.png')

  // 4) 切到知识条目
  await evalJs(`[...document.querySelectorAll('.el-tabs__item')].find(e => e.innerText.includes('知识条目'))?.click()`)
  await sleep(1200)
  result['5_条目行数'] = await evalJs(
    `document.querySelectorAll('.el-table__body-wrapper tbody tr').length`,
  )
  result['6_来源列'] = await evalJs(
    `[...document.querySelectorAll('.el-table__body-wrapper tbody tr')].slice(0,4).map(r => r.innerText.split('\\n').slice(-2,-1)[0] || r.innerText.slice(0,40))`,
  )
  await shot('knowledge-page-items.png')

  // 5) 切到检索测试
  await evalJs(`[...document.querySelectorAll('.el-tabs__item')].find(e => e.innerText.includes('检索测试'))?.click()`)
  await sleep(900)
  await evalJs(`(() => {
    const i = document.querySelector('.search-bar input')
    i.value = '耳机质保多久'
    i.dispatchEvent(new Event('input', { bubbles: true }))
  })()`)
  await sleep(300)
  await evalJs(`[...document.querySelectorAll('button')].find(b => b.innerText.trim() === '检索')?.click()`)
  await sleep(2500)
  result['7_检索命中数'] = await evalJs(`document.querySelectorAll('.hit').length`)
  result['8_首个命中'] = await evalJs(`document.querySelector('.hit')?.innerText.replace(/\\n+/g,' | ').slice(0,150) || ''`)
  await shot('knowledge-page-search.png')

  // 6) 删除按钮存在
  await evalJs(`[...document.querySelectorAll('.el-tabs__item')].find(e => e.innerText.includes('知识条目'))?.click()`)
  await sleep(1000)
  result['9_有删除按钮'] = await evalJs(
    `[...document.querySelectorAll('.el-table__body-wrapper button')].some(b => b.innerText.includes('删除'))`,
  )
} catch (e) {
  result.error = String(e)
} finally {
  console.log(JSON.stringify(result, null, 2))
  try { ws?.close() } catch {}
  chrome.kill()
  await sleep(500)
  try { rmSync(profile, { recursive: true, force: true }) } catch {}
}
