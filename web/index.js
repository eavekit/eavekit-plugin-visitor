// 访客登录的前端：只有逻辑，样子由站点画。visitorPlugin 给后台用，createVisitor 给网站的留言框用
import { definePlugin } from 'eavekit-web'
import { words } from './text.js'

export const visitorPlugin = ({ blocks = [] } = {}) => definePlugin({ name: 'visitor', protocol: '0.1', blocks })

// host.api 见协议第 10 节。站长管账号用
export const createVisitors = ({ api }) => ({
  load: ({ q = '', before } = {}) => api.get('/admin/visitors', { ...q && { q }, ...before && { before } }),
  set: (id, state) => api.post(`/admin/visitors/${id}/state`, state), // { trusted } 或 { blocked }
  remove: (id, comments) => api.post(`/admin/visitors/${id}/delete`, { comments })
})

// base 是访客接口的地址，例如 https://talk.example.com。出错抛 Error，message 能直接给访客看。
// lang 是网站现在的语言，例如 'en'，会变的传函数；不传就照浏览器的语言，连不上时的提示是中文
export const createVisitor = (base, { fetch = globalThis.fetch.bind(globalThis), lang = '' } = {}) => {
  const now = () => typeof lang === 'function' ? lang() : lang, t = words({ get lang () { return now() } })
  const call = async (path, body) => {
    const got = await fetch(`${base}/v1/visitor${path}`, {
      credentials: 'include',
      headers: { ...now() && { 'accept-language': now() }, ...body && { 'content-type': 'application/json' } },
      ...body && { method: 'POST', body: JSON.stringify(body) }
    })
    const data = await got.json().catch(() => ({}))
    if (got.ok) return data
    const plain = typeof data.detail === 'string'
    throw Object.assign(new Error(plain ? data.detail : got.status === 422 ? t('bad.input') : t('bad.net')), { status: got.status })
  }
  return {
    /** { on, ways, me, step, hint }。step 是 name 时还差起名字 */
    me: () => call('/me'),
    sendCode: mail => call('/mail', { mail }),
    enterCode: code => call('/mail/code', { code }),
    setName: name => call('/name', { name }),
    /** 去 GitHub 的地址，本页直接跳。back 是现在这页的路径 */
    github: back => `${base}/v1/visitor/github?back=${encodeURIComponent(back)}`,
    face: path => path ? base + path : '',
    change: data => call('/me', data),
    newMail: mail => call('/me/mail', { mail }),
    newMailCode: code => call('/me/mail/code', { code }),
    leave: (all = false) => call('/out', { all }),
    remove: comments => call('/gone', { comments }) // keep 留下留言，delete 一起删掉
  }
}
