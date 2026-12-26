// 访客登录的前端：只有逻辑，样子由站点画。visitorPlugin 给后台用，createVisitor 给网站的留言框用
import { definePlugin } from 'eavekit-web'

export const visitorPlugin = ({ blocks = [] } = {}) => definePlugin({ name: 'visitor', protocol: '0.1', blocks })

// host.api 见协议第 10 节。站长管账号用
export const createVisitors = ({ api }) => ({
  load: ({ q = '', before } = {}) => api.get('/admin/visitors', { ...q && { q }, ...before && { before } }),
  set: (id, state) => api.post(`/admin/visitors/${id}/state`, state), // { trusted } 或 { blocked }
  remove: (id, comments) => api.post(`/admin/visitors/${id}/delete`, { comments })
})

// base 是访客接口的地址，例如 https://talk.example.com。出错抛 Error，message 能直接给访客看
export const createVisitor = (base, { fetch = globalThis.fetch.bind(globalThis) } = {}) => {
  const call = async (path, body) => {
    const got = await fetch(`${base}/v1/visitor${path}`, {
      credentials: 'include',
      ...body && { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }
    })
    const data = await got.json().catch(() => ({}))
    if (got.ok) return data
    const plain = typeof data.detail === 'string'
    throw Object.assign(new Error(plain ? data.detail : got.status === 422 ? '填写内容有误，请检查' : '连接失败，请稍后重试'), { status: got.status })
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
