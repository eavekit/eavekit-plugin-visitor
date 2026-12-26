// 现成页面里反复用到的几样：外框、按钮、再问一次、时间。只给 page.js 用。不写模板：浏览器当场编译模板要放宽内容安全策略，所以用 h()
import { h, onMounted, onUnmounted, reactive } from 'vue'

// 样式跟着页面走，站点不用另外引。颜色都用协议第 10 节的变量
const dress = () => {
  const href = new URL('./page.css', import.meta.url).href
  if (![...document.styleSheets].some(s => s.href === href) && !document.querySelector(`link[href="${href}"]`)) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href }))
}

const MIN = 6e4, HOUR = 60 * MIN, DAY = 24 * HOUR
// 时间按站点的时区写（host.zone），站点没说就按设备的。读完菜单它才准，所以用的时候才取
const clocks = {}, clock = zone => clocks[zone] ??= new Intl.DateTimeFormat('en-CA', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
let site
export const inZone = host => { site = host }
export const stamp = t => { const p = Object.fromEntries(clock(site?.zone).formatToParts(t).map(x => [x.type, x.value])); return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}` }
export const ago = t => {
  const s = Date.now() - t
  return s < MIN ? '刚刚' : s < HOUR ? `${s / MIN | 0} 分钟前` : s < DAY ? `${s / HOUR | 0} 小时前` : s < 30 * DAY ? `${s / DAY | 0} 天前` : stamp(t).slice(0, 10)
}

/** 一页。load() 取数据，view(k) 画，state 是自己要记的。fresh 是切回这个窗口时再取一次 */
export const page = (plugin, title, { state = {}, load, view, fresh = false, leave }) => ({
  name: `Eavekit${plugin[0].toUpperCase()}${plugin.slice(1)}`,
  setup() {
    const s = reactive({ ...state, ready: false, busy: false, wrong: '', said: '', undo: null, ask: '' })
    const say = (said, undo = null) => Object.assign(s, { said, undo })
    const run = async what => {
      if (s.busy) return
      Object.assign(s, { busy: true, wrong: '', said: '', undo: null })
      try { await what() } catch (e) { s.wrong = e.message }
      s.busy = false
    }
    /** 不挡别的操作，搜索、换标签用：后来的结果盖掉先前的 */
    const soon = what => what().then(() => { s.wrong = '' }, e => { s.wrong = e.message })
    const look = () => run(async () => { await load(k); s.ready = true })
    const button = (text, go, more = {}) => h('button', { type: 'button', ...more, disabled: s.busy || more.disabled, onClick: () => { s.ask = s.wrong = ''; return go() } }, text)
    const k = {
      s, say, run, soon, look, button,
      act: (text, what, more) => button(text, () => run(what), more),
      main: (text, what, more) => button(text, () => run(what), { class: 'main', ...more }),
      /** 收不回来的，先问一句。id 在这一页里不能重 */
      sure: (id, text, why, yes, what, more = {}) => s.ask === id
        ? h('span', { class: 'ask', role: 'group', 'aria-label': why }, [h('span', why), button(yes, () => run(what), { class: 'main' }), button('取消', () => {})])
        : h('button', { type: 'button', disabled: s.busy, ...more, onClick: () => { say(''); Object.assign(s, { ask: id, wrong: '' }) } }, text),
      tabs: (now, items, pick) => h('nav', items.map(([key, name]) => h('button', { type: 'button', key, 'aria-pressed': key === now, onClick: () => { s.ask = ''; pick(key) } }, name))),
      none: text => h('p', { class: 'none' }, text),
      row: (key, name, notes, acts = []) => h('li', { key }, [h('div', { class: 'what' }, [h('b', name), ...[notes].flat().filter(Boolean).map(t => typeof t === 'string' ? h('small', t) : t)]), h('div', { class: 'acts' }, acts)]),
      field: (name, more, tag = 'input', inside) => h('label', [h('span', name), h(tag, more, inside)])
    }
    const back = () => { if (!document.hidden && s.ready && !s.busy && !s.ask && !document.activeElement?.matches('input, textarea')) load(k).catch(() => {}) }
    onMounted(() => { dress(); look(); if (fresh) document.addEventListener('visibilitychange', back) })
    onUnmounted(() => { document.removeEventListener('visibilitychange', back); leave?.() })
    return () => h('div', { 'data-plugin': plugin }, [
      h('h2', title),
      h('p', { class: 'wrong', role: 'alert' }, [s.wrong, s.wrong && !s.ready && [' ', button('重试', look)]]),
      h('p', { class: 'said', role: 'status' }, [s.said, s.undo && [' ', button('撤销', () => { const undo = s.undo; run(undo) })]]),
      s.ready && view(k)
    ])
  }
})
