// 用户管理页面浏览器实测（CDP 驱动本机 Chrome，无需安装依赖，Node 22+）。
//
// 用法（先启动前后端，默认 http://localhost）：
//
//   STAFF_USERNAME=agent2 STAFF_PASSWORD='你的坐席密码' node tests/cdp_users_verify.mjs
//
// 可选环境变量：
//   BASE_URL     站点地址，默认 http://localhost
//   CHROME_PATH  Chrome 可执行文件路径
//   OUT_DIR      截图输出目录，默认当前目录
//
// 覆盖：未登录拦截、列表渲染、搜索/重置、新建、编辑、重置密码弹窗、
//       自己行停用按钮禁用、无删除按钮、策略提示、停用/启用切换。
const CHROME = process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const BASE = (process.env.BASE_URL || 'http://localhost').replace(/\/$/, '')
const OUT = process.env.OUT_DIR || process.cwd()
const USERNAME = process.env.STAFF_USERNAME || ''
const PASSWORD = process.env.STAFF_PASSWORD || ''

if (!USERNAME || !PASSWORD) {
  console.error('请先设置环境变量 STAFF_USERNAME 与 STAFF_PASSWORD（不要把密码写进代码）')
  process.exit(2)
}

import { spawn } from 'node:child_process'
import { setTimeout as delay } from 'node:timers/promises'
import fs from 'node:fs'

const PORT = 9345
const chrome = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--no-sandbox', `--remote-debugging-port=${PORT}`,
  '--user-data-dir=' + OUT + '/.cdp-profile-users', '--window-size=1400,900', 'about:blank',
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
const nav = async (url) => { await send('Page.navigate', { url }); await delay(2500) }
const shot = async (name) => {
  const r = await send('Page.captureScreenshot', { format: 'png' })
  fs.writeFileSync(`${OUT}/${name}`, Buffer.from(r.result.data, 'base64'))
}

await send('Page.enable')
await send('Runtime.enable')

const result = {}

// 1. 未登录访问 /users → 跳登录（若浏览器 profile 里已有 token 会直接进入，忽略此项）
await nav(`${BASE}/users`)
result['1_未登录跳转'] = await evalJs('location.pathname + location.search')

// 2. 登录
await nav(`${BASE}/login`)
result['2_登录后跳转'] = await evalJs(`(async () => {
  const inputs = document.querySelectorAll('input')
  const setVal = (el, v) => {
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set
    setter.call(el, v)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  }
  setVal(inputs[0], ${JSON.stringify(USERNAME)})
  setVal(inputs[1], ${JSON.stringify(PASSWORD)})
  await new Promise(r => setTimeout(r, 300))
  const btn = [...document.querySelectorAll('button')].find(b => b.innerText.replace(/\\s/g,'') === '登录')
  if (!btn) return '未找到登录按钮'
  btn.click()
  await new Promise(r => setTimeout(r, 2500))
  return location.pathname + location.search
})()`)

// 3. 用户管理页
await nav(`${BASE}/users`)
result['3_URL'] = await evalJs('location.pathname')
result['3_标题'] = await evalJs("document.querySelector('h1')?.innerText || ''")
result['3_行数'] = await evalJs("document.querySelectorAll('.el-table__body-wrapper tbody tr').length")
result['3_含当前账号'] = await evalJs(`document.body.innerText.includes(${JSON.stringify(USERNAME)})`)
result['3_含导航'] = await evalJs("document.body.innerText.includes('坐席后台') && document.body.innerText.includes('数据看板')")
result['3_共N个用户'] = await evalJs("(document.body.innerText.match(/共 \\d+ 个用户/) || [''])[0]")

// 4. 搜索与重置
result['4_搜索'] = await evalJs(`(async () => {
  const input = document.querySelector('.toolbar input')
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set
  setter.call(input, ${JSON.stringify(USERNAME)})
  input.dispatchEvent(new Event('input', { bubbles: true }))
  await new Promise(r => setTimeout(r, 200))
  const btn = [...document.querySelectorAll('.toolbar button')].find(b => b.innerText.includes('查询'))
  btn.click()
  await new Promise(r => setTimeout(r, 1200))
  return document.querySelectorAll('.el-table__body-wrapper tbody tr').length + ' 行 / ' + (document.body.innerText.match(/共 \\d+ 个用户/) || [''])[0]
})()`)

result['4_重置'] = await evalJs(`(async () => {
  const btn = [...document.querySelectorAll('.toolbar button')].find(b => b.innerText.includes('重置'))
  btn.click()
  await new Promise(r => setTimeout(r, 1200))
  return document.querySelectorAll('.el-table__body-wrapper tbody tr').length + ' 行'
})()`)

// 5. 新建用户
result['5_新建'] = await evalJs(`(async () => {
  const btn = [...document.querySelectorAll('button')].find(b => b.innerText.includes('新建用户'))
  btn.click()
  await new Promise(r => setTimeout(r, 800))
  const inputs = document.querySelectorAll('.el-dialog input')
  const setVal = (el, v) => {
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set
    setter.call(el, v)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  }
  setVal(inputs[0], 'uitest1')
  setVal(inputs[1], 'UiTest12345')
  setVal(inputs[2], '界面测试')
  setVal(inputs[3], 'uitest1@example.com')
  await new Promise(r => setTimeout(r, 300))
  const save = [...document.querySelectorAll('.el-dialog button')].find(b => b.innerText.includes('保存'))
  save.click()
  await new Promise(r => setTimeout(r, 2000))
  return {
    rows: document.querySelectorAll('.el-table__body-wrapper tbody tr').length,
    hasNew: document.body.innerText.includes('uitest1') && document.body.innerText.includes('界面测试'),
  }
})()`)

await shot('users-page-list.png')

// 6. 编辑该用户（改名）
result['6_编辑'] = await evalJs(`(async () => {
  const row = [...document.querySelectorAll('.el-table__body-wrapper tbody tr')].find(r => r.innerText.includes('uitest1'))
  if (!row) return '未找到新建的行'
  ;[...row.querySelectorAll('button')].find(b => b.innerText.includes('编辑')).click()
  await new Promise(r => setTimeout(r, 800))
  const inputs = document.querySelectorAll('.el-dialog input')
  const setVal = (el, v) => {
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set
    setter.call(el, v)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  }
  setVal(inputs[2], '界面测试-已改名')
  await new Promise(r => setTimeout(r, 300))
  ;[...document.querySelectorAll('.el-dialog button')].find(b => b.innerText.includes('保存')).click()
  await new Promise(r => setTimeout(r, 2000))
  return document.body.innerText.includes('界面测试-已改名')
})()`)

// 7. 重置密码弹窗
result['7_重置密码弹窗'] = await evalJs(`(async () => {
  const row = [...document.querySelectorAll('.el-table__body-wrapper tbody tr')].find(r => r.innerText.includes('uitest1'))
  if (!row) return '未找到行'
  ;[...row.querySelectorAll('button')].find(b => b.innerText.includes('重置密码')).click()
  await new Promise(r => setTimeout(r, 800))
  const title = document.querySelector('.el-dialog__title')?.innerText || ''
  const inputs = document.querySelectorAll('.el-dialog input').length
  ;[...document.querySelectorAll('.el-dialog button')].find(b => b.innerText.includes('取消')).click()
  await new Promise(r => setTimeout(r, 600))
  return { title, inputs }
})()`)

// 8. 自己行的停用按钮应禁用；不应存在删除按钮；应有策略提示
result['8_自己行停用禁用'] = await evalJs(`(() => {
  const row = [...document.querySelectorAll('.el-table__body-wrapper tbody tr')].find(r => r.innerText.includes(${JSON.stringify(USERNAME)}))
  if (!row) return '未找到当前账号行'
  const btn = [...row.querySelectorAll('button')].find(b => b.innerText.includes('停用'))
  return btn ? btn.disabled : '无停用按钮'
})()`)
result['8_无删除按钮'] = await evalJs(`![...document.querySelectorAll('.el-table__body-wrapper tbody tr button')].some(b => b.innerText.trim() === '删除')`)
result['8_有策略提示'] = await evalJs("document.body.innerText.includes('账号不支持删除')")

// 9. 停用 → 启用（走页面确认框）
result['9_停用'] = await evalJs(`(async () => {
  const row = [...document.querySelectorAll('.el-table__body-wrapper tbody tr')].find(r => r.innerText.includes('uitest1'))
  if (!row) return '未找到行'
  const btn = [...row.querySelectorAll('button')].find(b => b.innerText.trim() === '停用')
  if (!btn) return '未找到停用按钮'
  btn.click()
  await new Promise(r => setTimeout(r, 900))
  const confirm = [...document.querySelectorAll('.el-message-box__btns button')].find(b => b.innerText.includes('停用'))
  if (!confirm) return '未找到确认按钮'
  confirm.click()
  await new Promise(r => setTimeout(r, 2000))
  const r2 = [...document.querySelectorAll('.el-table__body-wrapper tbody tr')].find(r => r.innerText.includes('uitest1'))
  return { stillThere: !!r2, tagDisabled: r2 ? r2.innerText.includes('停用') : null }
})()`)

result['9_启用'] = await evalJs(`(async () => {
  const row = [...document.querySelectorAll('.el-table__body-wrapper tbody tr')].find(r => r.innerText.includes('uitest1'))
  if (!row) return '未找到行'
  const btn = [...row.querySelectorAll('button')].find(b => b.innerText.trim() === '启用')
  if (!btn) return '未找到启用按钮'
  btn.click()
  await new Promise(r => setTimeout(r, 900))
  ;[...document.querySelectorAll('.el-message-box__btns button')].find(b => b.innerText.includes('启用')).click()
  await new Promise(r => setTimeout(r, 2000))
  const r2 = [...document.querySelectorAll('.el-table__body-wrapper tbody tr')].find(r => r.innerText.includes('uitest1'))
  return { tagActive: r2 ? r2.innerText.includes('启用') : null }
})()`)

await shot('users-page-after.png')

console.log(JSON.stringify(result, null, 2))
ws.close()
chrome.kill()
process.exit(0)
