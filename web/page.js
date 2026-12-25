// 现成的访客账号页，在后台安装时由插件管理加载。网站上的登录框由网站画，照 index.js 写
import { h } from 'vue'
import { definePlugin } from 'eavekit-web'
import { createVisitors, visitorPlugin } from './index.js'
import { ago, page, stamp } from './parts.js'

export const createPage = host => {
  const visitors = createVisitors(host)
  let timer
  const load = async ({ s }) => { const q = s.words.trim(), got = await visitors.load({ q }); if (q === s.words.trim()) Object.assign(s, got) }
  const more = ({ s }) => async () => { const got = await visitors.load({ q: s.words.trim(), before: s.next }); Object.assign(s, { items: [...s.items, ...got.items], next: got.next }) }
  const set = (k, p, state, text) => async () => { Object.assign(p, await visitors.set(p.id, state)); k.say(text) }
  const remove = (k, p, comments) => async () => { await visitors.remove(p.id, comments); await load(k); k.say(`${p.name}的账号注销了`) }
  return page('visitor', '访客', {
    state: { words: '', items: [], next: null, total: 0 }, load, leave: () => clearTimeout(timer),
    view: k => [
      h('p', `一共 ${k.s.total} 个账号`),
      h('input', { type: 'search', maxlength: 200, placeholder: '搜名字、GitHub 用户名和完整的邮箱', 'aria-label': '搜访客', value: k.s.words, onInput: e => { k.s.words = e.target.value; clearTimeout(timer); timer = setTimeout(() => k.soon(() => load(k)), 300) } }),
      k.s.items.length ? h('ul', k.s.items.map(p => k.row(p.id, p.name, [
        [p.way === 'github' ? `GitHub 用户 ${p.github}` : '邮箱验证过', p.mail, p.trusted && '免审'].filter(Boolean).join('，'), `${stamp(p.created).slice(0, 10)} 来的，${ago(p.seen)}登录过`, p.blocked && h('small', { class: 'bad' }, '停用了，不能留言')
      ], [
        !p.blocked && k.act(p.trusted ? '照常审' : '以后免审', set(k, p, { trusted: !p.trusted }, p.trusted ? `${p.name}以后照常审` : `${p.name}以后直接公开`)),
        p.blocked ? k.act('恢复', set(k, p, { blocked: false }, `${p.name}又能留言了`)) : k.sure(`block ${p.id}`, '停用', '停用以后不能留言', '停用', set(k, p, { blocked: true }, `${p.name}不能留言了`)),
        k.sure(`keep ${p.id}`, '注销，留下留言', '账号删掉就找不回来了，留言去掉名字留着', '注销', remove(k, p, 'keep')),
        k.sure(`all ${p.id}`, '注销，留言也删', '账号和留言都删掉，找不回来', '都删掉', remove(k, p, 'delete'))
      ]))) : k.none(k.s.words ? '没找到' : '还没有人登录过'),
      k.s.next && k.act('更早的', more(k))
    ]
  })
}

export default host => definePlugin(visitorPlugin({ menus: [{ path: '/visitors', title: '访客', component: createPage(host) }] }))
