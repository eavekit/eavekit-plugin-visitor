<img src="docs/banner.svg" width="100%" alt="访客登录：进门说一声，留言不冒名">

# 访客登录

简体中文 | [English](README.en.md)

[![版本](https://img.shields.io/badge/%E7%89%88%E6%9C%AC-0.1.7-blue)](https://github.com/eavekit/eavekit-plugin-visitor/releases/latest)
[![测试](https://github.com/eavekit/eavekit-plugin-visitor/actions/workflows/check.yml/badge.svg?event=pull_request)](https://github.com/eavekit/eavekit-plugin-visitor/actions/workflows/check.yml)
[![框架](https://img.shields.io/badge/%E6%A1%86%E6%9E%B6-%E2%89%A5%200.1.33-blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/badge/Python-%E2%89%A5%203.12-blue)](https://www.python.org/downloads/)

访客使用邮箱验证码或 GitHub 登录后留言，与后台登录相互独立。

## 做什么

- 使用邮箱 6 位验证码或 GitHub 授权登录，登录有效期 30 天。
- 昵称在全站唯一。替换相似字、添加空格、全角和半角都视为同一个昵称，修改昵称后，旧昵称也不能被他人使用。
- GitHub 登录不申请任何权限，只读取公开资料，头像保存在本站。
- 访客可以修改昵称和网址、绑定或更换邮箱、关闭回复通知、退出所有设备和注销。
- 站长可以停用账号，也可以设为免审核。
- 数据表、Cookie 和代码都与后台登录分开，访客无法通过登录进入后台。
- 界面支持简体中文和英文。

不支持：密码、短信、微信登录、实名认证、按邮箱自动合并账号。

## 安装和开关

需要协议 0.1、框架 0.1.33，支持 SQLite、PostgreSQL、MySQL 和 MariaDB，创建插件时无需参数。

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Mail(), Comments(), Visitor()])
```

默认停用，按以下顺序准备后再启用：

1. 为访客接口设置单独的子域名，例如 `talk.example.com`，与网站在同一主域名下，都使用 https。网关只转发 `/v1/visitor`、`/v1/comments`、`/v1/counts`、`/v1/unsubscribe`，不要转发后台的地址。
2. 站点允许 `/v1/visitor` 和 `/v1/comments` 接收带 Cookie 的跨域请求，来源只填写网站地址。不要对其他接口允许。
3. 填写 `visitor_site` 和 `visitor_home`。在 `visitor_reserved` 中添加站长的名字、常用网名和字形相近的写法，否则他人可以使用这些昵称。
4. 需要邮箱登录时，先配置邮件插件，并确认测试邮件发送成功。
5. 需要 GitHub 登录时，在 GitHub 的 Settings、Developer settings、OAuth Apps 中创建应用，回调地址填写 `https://talk.example.com/v1/visitor/github/done`，将 Client ID 和密钥填入设置。
6. 启用 `visitor_on`，同时启用评论的 `comments_login`（登录后才能评论）。没有启用后者时，如果访客登录没有启动，无需登录即可评论，也可以使用他人的昵称。

已启用但没有配置任何登录方式时，所有人都无法评论，不会变为无需登录即可评论，告警中会说明缺少的设置。

启用前需要考虑实名要求：[《互联网跟帖评论服务管理规定》](https://www.gov.cn/xinwen/2022-11/16/content_5727349.htm)要求认证注册用户的真实身份，邮箱和 GitHub 都不满足。自己的网站是否适用，请咨询备案机构。网站的隐私说明也需要相应修改。

安装了插件管理的站点，在后台安装后即可使用。自行接入页面时：

```js
import visitor from 'eavekit-visitor-web/page.js'
```

将 `visitor(host)` 放进 `createKit` 的 `plugins`。

停用：关闭 `visitor_on`；或从清单中移除插件，然后重启。评论的 `comments_login` 关闭时，恢复为无需登录即可评论；启用时，所有人都无法评论。

## 依赖

- 要一起装：[安全防护](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x。站点自行提供 `vault`、`safety` 时，在 `site.toml` 中写明替代，否则启动时报错，报错中有写法：

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- 一起装更好：[邮件](https://github.com/eavekit/eavekit-plugin-mail)。
- 必需：以下能力，由站点或其他插件提供。站点的 `client_ip` 必须能防止伪造：

| 能力 | 需要的函数 |
|---|---|
| `vault` | `seal(用途, 文字)`、`open(用途, 密文)`、`tag(用途, 值)`。用途为 `visitor.mail`、`visitor.pkce`、`visitor.code`、`visitor.box`、`ip` |
| `safety` | `limiter(次数, 秒数)`、`banned(db, 谁)`、`strike(db, 谁, 原因)` |

- 可选：能力 `mail`，没有时不能使用邮箱登录。邮件插件 0.2.3 起立即发送验证码，更早的版本需要等待下一轮，最长一分钟。
- 提供给其他插件：能力 `visitor`，通过 `kit.service("visitor")` 获取，未安装时为 `None`。这些函数都不提交事务：

| 函数 | 作用 |
|---|---|
| `on` | 是否启用。启用时需要登录才能评论，与登录方式是否已配置无关 |
| `who(db, request)` | 返回当前访客，包含 `id`、`name`、`link`、`way`、`trusted`。未登录时为空，账号已停用时抛出 403 |
| `must(db, request)` | 同上，未登录时抛出 401 |
| `hold(db, 编号)` | 以访客身份写入内容之前调用：锁定账号，提交之前该访客无法注销。已经注销时返回假，此时不要写入 |
| `gone(db, 编号们)` | 返回已注销的访客和评论的处理方式。定期查询可以补上遗漏的事件 |
| `mail_of(db, 编号)` | 返回接收回复通知的邮箱。没有邮箱、关闭了通知或账号已停用时为空 |
| `mute(db, 编号)` | 停止向该访客发送通知，供退订链接使用 |
| `faces(db, 编号们)` | 返回头像地址，只包含有头像的访客 |
| `cards(db, 编号们)` | 返回供审核人员查看的资料，包含邮箱，不能提供给访客 |

- 发送事件 `visitor.purged(db, 编号, 留言怎么办)`：访客注销时发送，第三个参数为 `keep` 或 `delete`。
- 提供给其他插件：已启用但没有配置完成时，在 `monitor.checks` 中报告。
- 外部连接：连接 `github.com`、`api.github.com` 和 `avatars.githubusercontent.com`。无法连接时，访客返回原来的页面，并提示更换登录方式。
- `GET /v1/visitor/github` 和 `GET /v1/visitor/github/done` 会写入数据库。站点为 GET 请求使用只读连接时，需要排除这两个接口。

## 设置

| 键 | 名称 | 默认 | 说明 |
|---|---|---|---|
| `visitor_on` | 访客登录 | 关 | 启用后，登录才能评论 |
| `visitor_site` | 网站地址 | 空 | 例如 `https://www.example.com`，末尾不带斜杠。只接受来自此网站的请求，登录后也只返回此网站 |
| `visitor_home` | 访客接口地址 | 空 | 例如 `https://talk.example.com`，须与网站在同一主域名下 |
| `visitor_days` | 登录有效期 | 30 | 单位为天，1 到 90 |
| `visitor_ways` | 启用的登录方式 | `mail, github` | `mail` 是邮箱验证码，`github` 是 GitHub |
| `visitor_github_id` | GitHub 应用 Client ID | 空 | |
| `visitor_github_secret` | GitHub 应用密钥 | 空 | 加密保存 |
| `visitor_reserved` | 保留昵称 | 站长, 管理员 | 多个用逗号分隔。建议填写站长的名字、常用网名和字形相近的写法，默认不含。包含这些文字的昵称也不能使用 |
| `visitor_mails_a_day` | 每日验证码邮件上限 | 200 | 0 到 10000。邮箱服务商有发信上限，请为其他通知预留额度 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `visitor:manage` | 管理访客账号 | 站长 |

## 接口

会修改数据的接口只接受来自 `visitor_site` 的请求。

| 接口 | 谁能调 | 做什么 |
|---|---|---|
| `GET /v1/visitor/me` | 公开 | 返回当前访客、启用的登录方式和是否需要设置昵称 |
| `POST /v1/visitor/mail` | 公开，限制频率 | 发送验证码。无论邮箱是否注册过，返回的内容都相同 |
| `POST /v1/visitor/mail/code` | 公开，凭验证码 | 登录。首次登录时继续设置昵称 |
| `POST /v1/visitor/name` | 公开，凭上一步 | 设置昵称，创建账号 |
| `GET /v1/visitor/github` | 公开 | 跳转到 GitHub，`back` 为登录后返回的页面 |
| `GET /v1/visitor/github/done` | 公开，凭一次性的 `state` | 从 GitHub 返回后，跳转到原页面的 `#comments`。失败时带有 `?login=failed`，过于频繁时带有 `?login=slow` |
| `GET /v1/visitor/face/{pid}` | 公开 | 返回头像 |
| `POST /v1/visitor/me` | 登录的访客 | 修改昵称和网址，启用或关闭回复通知 |
| `POST /v1/visitor/me/mail` | 10 分钟内登录的访客 | 绑定或更换邮箱，先获取验证码 |
| `POST /v1/visitor/me/mail/code` | 10 分钟内登录的访客 | 提交验证码并更换邮箱，通知旧邮箱，其他设备全部退出登录 |
| `POST /v1/visitor/out` | 公开 | 退出登录，`all` 表示所有设备 |
| `POST /v1/visitor/gone` | 10 分钟内登录的访客 | 注销，`comments` 为 `keep` 或 `delete` |
| `GET /admin/visitors` | `visitor:manage` | 列出访客账号，每次 50 个。`q` 搜索昵称、GitHub 用户名和完整的邮箱 |
| `POST /admin/visitors/{pid}/state` | `visitor:manage` | 停用或恢复账号，设为或取消免审核 |
| `POST /admin/visitors/{pid}/delete` | `visitor:manage` | 代为注销 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `visitor_people` | 账号 | 有，昵称、网址、GitHub 编号和用户名；邮箱加密，另外保存查重使用的指纹 |
| `visitor_names` | 使用过的昵称 | 有，昵称 |
| `visitor_faces` | GitHub 头像 | 有，头像 |
| `visitor_gone` | 已注销的编号，以及保留或删除评论 | 没有 |
| `visitor_sessions` | 登录状态，只保存指纹 | 没有 |
| `visitor_tries` | 未完成的登录，10 分钟后清除 | 有，邮箱加密，GitHub 编号、用户名和头像地址 |

访客注销后，这些表中的内容立即删除，只保留一个无法对应到个人的编号。以前的备份中仍有数据，直到备份到期。

## 停用和移除

停用后账号保留，重新启用后可以继续使用，未到期的登录状态也保留。

不再使用时，先备份，再删除这六张表。评论中只保留昵称，与无需登录时相同。

## 开发

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

只使用模拟的 GitHub 和邮箱测试过。

[测试方法](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [发版方法](https://github.com/eavekit/eavekit/blob/main/docs/release.md)

## 升级记录

### 0.1.7

各版本的更新内容、升级方法和能否回退，见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

[Apache-2.0](LICENSE)
