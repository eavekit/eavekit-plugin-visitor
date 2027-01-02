import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readdirSync } from 'node:fs'
import { register } from 'node:module'
import { test } from 'node:test'

// 检查时不装 eavekit-web，给最小的替身。认不认得由框架那边拿真的再查一遍
const stub = 'data:text/javascript,' + encodeURIComponent('export const definePlugin = x => x')
// 取文字的那份用 vendor 里真的
const vendor = new URL('../vendor/', import.meta.url), file = readdirSync(vendor).filter(x => x.startsWith('eavekit-web-')).sort().at(-1)
const i18n = 'data:text/javascript,' + encodeURIComponent(execFileSync('tar', ['-xzOf', file, 'package/i18n.js'], { cwd: vendor, encoding: 'utf8' }))
const fake = JSON.stringify({ 'eavekit-web': stub, 'eavekit-web/i18n.js': i18n })
register('data:text/javascript,' + encodeURIComponent(`const fake = ${fake}; export const resolve = (name, at, next) => fake[name] ? { url: fake[name], shortCircuit: true } : next(name, at)`))
const { createVisitor, createVisitors, visitorPlugin } = await import('./index.js')

const answer = (status, data) => ({ ok: status < 400, status, json: async () => data })

test('报名字和版本', () => {
  assert.deepEqual(visitorPlugin(), { name: 'visitor', protocol: '0.1', blocks: [] })
})
test('每次都带上登录状态，只有改东西的才发正文', async () => {
  const sent = [], it = createVisitor('https://talk.example.com', { fetch: async (url, how) => { sent.push([url, how]); return answer(200, { on: true }) } })
  assert.deepEqual(await it.me(), { on: true })
  await it.sendCode('a@example.com')
  assert.equal(sent[0][1].credentials, 'include')
  assert.equal(sent[0][1].method, undefined)
  assert.equal(sent[1][0], 'https://talk.example.com/v1/visitor/mail')
  assert.equal(sent[1][1].body, '{"mail":"a@example.com"}')
})
test('出错的话能直接给访客看', async () => {
  const it = said => createVisitor('', { fetch: async () => said })
  await assert.rejects(it(answer(429, { detail: '等一会儿' })).sendCode('a'), { message: '等一会儿', status: 429 })
  await assert.rejects(it(answer(422, { detail: [{}] })).sendCode('a'), { message: '填写内容有误，请检查' })
  await assert.rejects(it({ ok: false, status: 502, json: async () => { throw 1 } }).me(), { message: '连接失败，请稍后重试' })
})
test('英文网站：提示换成英文，语言也告诉接口；不说语言就不带', async () => {
  const sent = [], it = more => createVisitor('', { fetch: async (url, how) => { sent.push(how.headers); return answer(500, {}) }, ...more })
  await assert.rejects(it({ lang: () => 'en' }).sendCode('a'), { message: "Couldn't connect. Try again later" })
  await assert.rejects(it({}).me(), { message: '连接失败，请稍后重试' })
  assert.deepEqual(sent, [{ 'accept-language': 'en', 'content-type': 'application/json' }, {}])
})
test('去 GitHub 的地址带着现在这页', () => {
  assert.equal(createVisitor('https://t.example.com').github('/posts/甲/'), 'https://t.example.com/v1/visitor/github?back=%2Fposts%2F%E7%94%B2%2F')
})
test('站长的几个动作', async () => {
  const sent = [], it = createVisitors({ api: { get: async (...a) => sent.push(a), post: async (...a) => sent.push(a) } })
  await it.load({ q: '甲' })
  await it.set('a', { trusted: true })
  await it.remove('a', 'keep')
  assert.deepEqual(sent, [['/admin/visitors', { q: '甲' }], ['/admin/visitors/a/state', { trusted: true }], ['/admin/visitors/a/delete', { comments: 'keep' }]])
})
