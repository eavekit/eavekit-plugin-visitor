// 现成的访客账号页，在后台安装时由插件管理加载。网站上的登录框由网站画，照 index.js 写
import { h } from 'vue'
import { createVisitors, visitorPlugin } from './index.js'
import { ago, inZone, page, stamp } from './parts.js'

export const createPage = host => {
  inZone(host)
  const visitors = createVisitors(host)
  let timer
  const load = async ({ s }) => { const q = s.words.trim(), got = await visitors.load({ q }); if (q === s.words.trim()) Object.assign(s, got) }
  const more = ({ s }) => async () => { const got = await visitors.load({ q: s.words.trim(), before: s.next }); Object.assign(s, { items: [...s.items, ...got.items], next: got.next }) }
  const set = (k, p, state, text) => async () => { Object.assign(p, await visitors.set(p.id, state)); k.say(text) }
  const remove = (k, p, comments) => async () => { await visitors.remove(p.id, comments); await load(k); k.say(`已注销 ${p.name} 的账号`) }
  return page('visitor', '访客登录', {
    state: { words: '', items: [], next: null, total: 0 }, load, leave: () => clearTimeout(timer),
    view: k => [
      h('p', `共 ${k.s.total} 个账号`),
      h('input', { type: 'search', maxlength: 200, placeholder: '搜索昵称、GitHub 用户名或完整邮箱', 'aria-label': '搜索访客', value: k.s.words, onInput: e => { k.s.words = e.target.value; clearTimeout(timer); timer = setTimeout(() => k.soon(() => load(k)), 300) } }),
      k.s.items.length ? h('ul', k.s.items.map(p => k.row(p.id, p.name, [
        [p.way === 'github' ? `GitHub 用户 ${p.github}` : '邮箱已验证', p.mail, p.trusted && '免审核'].filter(Boolean).join('，'), `${stamp(p.created).slice(0, 10)} 注册，上次登录：${ago(p.seen)}`, p.blocked && h('small', { class: 'bad' }, '已停用，无法评论')
      ], [
        !p.blocked && k.act(p.trusted ? '取消免审核' : '设为免审核', set(k, p, { trusted: !p.trusted }, p.trusted ? `已取消 ${p.name} 的免审核` : `${p.name} 的评论将直接公开`)),
        p.blocked ? k.act('启用', set(k, p, { blocked: false }, `已启用 ${p.name} 的账号`)) : k.sure(`block ${p.id}`, '停用', '停用后，此账号无法评论', '停用', set(k, p, { blocked: true }, `已停用 ${p.name} 的账号`)),
        k.s.ask === `gone ${p.id}`
          ? h('span', { class: 'ask', role: 'group', 'aria-label': `注销 ${p.name}` }, [h('span', '账号注销后无法恢复，请选择如何处理评论'), k.main('保留评论并匿名', remove(k, p, 'keep')), k.act('同时删除评论', remove(k, p, 'delete')), k.button('取消', () => {})])
          : k.button('注销', () => { k.say(''); k.s.ask = `gone ${p.id}` })
      ]))) : k.none(k.s.words ? '未找到匹配的访客' : '暂无访客'),
      k.s.next && k.act('加载更多', more(k))
    ]
  })
}

export default host => visitorPlugin({ blocks: [{ id: 'all', path: '/visitors', title: '访客登录', perm: 'visitor:manage', component: createPage(host), fits: ['page'] }] })
