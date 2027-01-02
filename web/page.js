// 现成的访客账号页，在后台安装时由插件管理加载。网站上的登录框由网站画，照 index.js 写
import { h } from 'vue'
import { createVisitors, visitorPlugin } from './index.js'
import { ago, inZone, page, stamp, t } from './parts.js'
import { words } from './text.js'

export const createPage = host => {
  inZone(host)
  const visitors = createVisitors(host)
  let timer
  const load = async ({ s }) => { const q = s.words.trim(), got = await visitors.load({ q }); if (q === s.words.trim()) Object.assign(s, got) }
  const more = ({ s }) => async () => { const got = await visitors.load({ q: s.words.trim(), before: s.next }); Object.assign(s, { items: [...s.items, ...got.items], next: got.next }) }
  const set = (k, p, state, text) => async () => { Object.assign(p, await visitors.set(p.id, state)); k.say(text) }
  const remove = (k, p, comments) => async () => { await visitors.remove(p.id, comments); await load(k); k.say(t('gone.said', { name: p.name })) }
  return page('visitor', () => t('page.title'), {
    state: { words: '', items: [], next: null, total: 0 }, load, leave: () => clearTimeout(timer),
    view: k => [
      h('p', t('total', { n: k.s.total })),
      h('input', { type: 'search', maxlength: 200, placeholder: t('search.hint'), 'aria-label': t('search'), value: k.s.words, onInput: e => { k.s.words = e.target.value; clearTimeout(timer); timer = setTimeout(() => k.soon(() => load(k)), 300) } }),
      k.s.items.length ? h('ul', k.s.items.map(p => k.row(p.id, p.name, [
        [p.way === 'github' ? t('github', { name: p.github }) : t('mail'), p.mail, p.trusted && t('trusted')].filter(Boolean).join(t('sep')), t('seen', { day: stamp(p.created).slice(0, 10), ago: ago(p.seen) }), p.blocked && h('small', { class: 'bad' }, t('blocked'))
      ], [
        !p.blocked && k.act(p.trusted ? t('untrust') : t('trust'), set(k, p, { trusted: !p.trusted }, p.trusted ? t('untrust.said', { name: p.name }) : t('trust.said', { name: p.name }))),
        p.blocked ? k.act(t('enable'), set(k, p, { blocked: false }, t('enable.said', { name: p.name }))) : k.sure(`block ${p.id}`, t('disable'), t('disable.why'), t('disable'), set(k, p, { blocked: true }, t('disable.said', { name: p.name }))),
        k.s.ask === `gone ${p.id}`
          ? h('span', { class: 'ask', role: 'group', 'aria-label': t('gone.ask', { name: p.name }) }, [h('span', t('gone.why')), k.main(t('gone.keep'), remove(k, p, 'keep')), k.act(t('gone.all'), remove(k, p, 'delete')), k.button(t('cancel'), () => {})])
          : k.button(t('gone'), () => { k.say(''); k.s.ask = `gone ${p.id}` })
      ]))) : k.none(k.s.words ? t('no.match') : t('none')),
      k.s.next && k.act(t('more'), more(k))
    ]
  })
}

export default host => visitorPlugin({ blocks: [{ id: 'all', path: '/visitors', title: '访客登录', label: () => words(host)('page.title'), perm: 'visitor:manage', component: createPage(host), fits: ['page'] }] }) // i18n: 旧版框架只认 title
