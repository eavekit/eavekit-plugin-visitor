<img src="docs/banner.svg" width="100%" alt="访客登录：进门说一声，留言不冒名">

# 访客登录

访客使用邮箱验证码或 GitHub 登录后留言，与后台登录相互独立。浏览文章无需登录，也没有密码。

## 做什么

- 邮箱 6 位验证码，或 GitHub 授权。登录一次管 30 天，到期再来。
- 名字全站不重样。换相似字、加空格、全角半角都算同一个，改过名的旧名字也不让给别人。
- GitHub 不要任何权限，只看公开资料，头像存在自己这里。
- 能改昵称和网址、绑定或更换邮箱、关闭回复通知、退出所有设备、注销。
- 站长能停用一个人，也能点“设为免审核”。
- 和后台登录是两回事：表、Cookie、代码都不共用，访客怎么登录都进不了后台。

不做的：密码、短信、微信登录、实名认证、按邮箱自动合并账号。

## 安装和开关

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Mail(), Comments(), Visitor()])
```

默认关着，照下面的顺序准备好再开：

1. 给访客接口单开一个子域名，例如 `talk.example.com`，和网站在同一个主域名下，都用 https。网关只转 `/v1/visitor`、`/v1/comments`、`/v1/counts`、`/v1/unsubscribe` 这几类，后台的地址不要转。
2. 站点给 `/v1/visitor` 和 `/v1/comments` 放行带 Cookie 的跨域请求，来源只写网站这一个。别的接口不要放行。
3. 填 `visitor_site`、`visitor_home`。`visitor_reserved` 里加上你的名字、常用的网名和看着相近的字，不加就有人能起。
4. 要用邮箱登录，先把邮件插件配好，试发成功。
5. 要用 GitHub 登录，在 GitHub 的 Settings、Developer settings、OAuth Apps 里建一个应用，回调地址填 `https://talk.example.com/v1/visitor/github/done`，把 Client ID 和密钥填进设置。
6. 改 `visitor_on`，同时打开评论的 `comments_login`（必须登录才能写）。不打开的话，访客登录哪天没启动，留言会退回成不登录就能写，还能用别人的名字。

开着却一种登录方式都没配好时，谁也不能留言，不会变成不登录就能写。告警里会说缺什么。

开之前先想好实名这件事：[《互联网跟帖评论服务管理规定》](https://www.gov.cn/xinwen/2022-11/16/content_5727349.htm)要求给注册用户认证真实身份，邮箱和 GitHub 都不算。自己的网站归不归它管，问一下备案的地方。网站的隐私说明也要跟着改。

页面用现成的：`import visitor from 'eavekit-visitor-web/page.js'`，把 `visitor(host)` 放进 `createKit` 的 `plugins`。装了插件管理的站点，在后台装上就有。

要协议 0.1，SQLite 或 PostgreSQL 都行，不用参数。

不要它：把 `visitor_on` 关掉，或者从清单里去掉、重启。评论的 `comments_login` 关着时，留言退回成不用登录就能写；开着时谁也不能留言。

## 依赖

- 要一起装：[安全防护](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x。站点自己给 `vault`、`safety` 的，在 `site.toml` 里写明替代，不然启动时报错，报错里有写法：

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- 一起装更好：[邮件](https://github.com/eavekit/eavekit-plugin-mail)。
- 必须有的，由站点或别的插件提供。站点的 `client_ip` 要能防伪造：

| 能力 | 要有的函数 |
|---|---|
| `vault` | `seal(用途, 文字)`、`open(用途, 密文)`、`tag(用途, 值)`。用途是 `visitor.mail`、`visitor.pkce`、`visitor.code`、`visitor.box`、`ip` |
| `safety` | `limiter(几次, 几秒)`、`banned(db, 谁)`、`strike(db, 谁, 原因)` |

- 有就用的：能力 `mail`，没有就不能用邮箱登录。邮件插件 0.2.3 起，验证码马上发；更早的要等下一轮，最多一分钟。
- 给别人用的：能力 `visitor`，写 `kit.service("visitor")` 拿到，没装时是 `None`。都不提交：

| 函数 | 作用 |
|---|---|
| `on` | 开着没有。开着就要登录才能写，不管登录方式配没配好 |
| `who(db, request)` | 是哪位访客，有 `id`、`name`、`link`、`way`、`trusted`。没登录是空，停用的抛 403 |
| `must(db, request)` | 同上，没登录抛 401 |
| `hold(db, 编号)` | 替他写东西前先调：占住账号，到提交为止他注销不了。已经注销了是假，就别写了 |
| `gone(db, 编号们)` | 谁注销了，留言怎么办。每隔一阵查一次，没听到的事件能补上 |
| `mail_of(db, 编号)` | 回复通知发到哪里。没有邮箱、关了通知或停用了，都是空 |
| `mute(db, 编号)` | 不再给他发通知，退订链接用 |
| `faces(db, 编号们)` | 有头像的，给头像的地址 |
| `cards(db, 编号们)` | 给审核的人看的资料，有邮箱，不能给访客 |

- 发出事件 `visitor.purged(db, 编号, 留言怎么办)`，有人注销时发，第三个是 `keep` 或 `delete`。
- 往公共位置 `monitor.checks` 放了开着却没配好的提醒。
- 会连 `github.com`、`api.github.com` 和 `avatars.githubusercontent.com`。连不上时访客回到原来那页，提示换一种方式。
- `GET /v1/visitor/github` 和 `GET /v1/visitor/github/done` 要写库。站点平时给 GET 只读连接的，这两个要例外。

## 设置

| 键 | 名字 | 默认 | 说明 |
|---|---|---|---|
| `visitor_on` | 访客登录 | 关 | 启用后，登录才能评论 |
| `visitor_site` | 网站地址 | 空 | 比如 `https://www.example.com`，末尾不带斜杠。只接受来自此网站的请求，登录后也只返回此网站 |
| `visitor_home` | 访客接口地址 | 空 | 比如 `https://talk.example.com`，须与网站在同一主域名下 |
| `visitor_days` | 登录有效期（天） | 30 | 1 到 90 |
| `visitor_ways` | 启用的登录方式 | `mail, github` | `mail` 是邮箱验证码，`github` 是 GitHub |
| `visitor_github_id` | GitHub 应用 Client ID | 空 | |
| `visitor_github_secret` | GitHub 应用密钥 | 空 | 加密保存，不会显示 |
| `visitor_reserved` | 保留昵称 | 站长, 管理员 | 多个用逗号分隔。建议填写站长的名字、常用网名和字形相近的写法，默认不含。包含这些文字的昵称也不能使用 |
| `visitor_mails_a_day` | 每日验证码邮件上限 | 200 | 0 到 10000。邮箱服务商有发信上限，请为其他通知预留额度 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `visitor:manage` | 管理访客账号 | 站长 |

## 接口

改东西的都只收从 `visitor_site` 来的。

| 接口 | 谁能调 | 做什么 |
|---|---|---|
| `GET /v1/visitor/me` | 公开 | 现在是谁，开着哪几种登录方式，是否还需设置昵称 |
| `POST /v1/visitor/mail` | 公开，限频 | 发验证码。邮箱注册过没有，回答都一样 |
| `POST /v1/visitor/mail/code` | 公开，凭验证码 | 登录。首次登录的接着设置昵称 |
| `POST /v1/visitor/name` | 公开，凭上一步 | 设置昵称，创建账号 |
| `GET /v1/visitor/github` | 公开 | 跳到 GitHub，`back` 是登录完回哪一页 |
| `GET /v1/visitor/github/done` | 公开，凭一次性的 `state` | GitHub 回来，跳回那一页的 `#comments`。没成的带 `?login=failed`，太频繁的带 `?login=slow` |
| `GET /v1/visitor/face/{pid}` | 公开 | 头像 |
| `POST /v1/visitor/me` | 登录的访客 | 修改昵称、网址，开关回复通知 |
| `POST /v1/visitor/me/mail` | 10 分钟内登录的访客 | 绑定或更换邮箱，先获取验证码 |
| `POST /v1/visitor/me/mail/code` | 10 分钟内登录的访客 | 交验证码，换上新邮箱，给旧邮箱说一声，别的设备都退出 |
| `POST /v1/visitor/out` | 公开 | 退出，`all` 是所有设备 |
| `POST /v1/visitor/gone` | 10 分钟内登录的访客 | 注销，`comments` 是 `keep` 或 `delete` |
| `GET /admin/visitors` | `visitor:manage` | 访客的账号，一次 50 个。`q` 搜索昵称、GitHub 用户名和完整的邮箱 |
| `POST /admin/visitors/{pid}/state` | `visitor:manage` | 停用或恢复，以后免审或照常审 |
| `POST /admin/visitors/{pid}/delete` | `visitor:manage` | 替他注销 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `visitor_people` | 账号 | 有，名字、网址、GitHub 编号和用户名；邮箱加密，另存查重用的指纹 |
| `visitor_names` | 用过的名字 | 有，名字 |
| `visitor_faces` | GitHub 头像 | 有，头像 |
| `visitor_gone` | 注销了的编号，留言是留下还是删掉 | 没有 |
| `visitor_sessions` | 登录状态，只存指纹 | 没有 |
| `visitor_tries` | 登录到一半的，10 分钟后清掉 | 有，邮箱加密，GitHub 编号、用户名和头像地址 |

注销的人，这几张表里马上全删掉，只剩一个对不上人的编号。以前的备份里还有，等备份到期。

## 停用和移除

关掉以后账号都留着，再开就能接着用，登录状态没到期的也还在。

不再要了，先备份，再删这六张表。评论里只剩名字，和以前不用登录时一样。

## 升级记录

### 0.1.4

后台的按钮、提示、报错和设置名换成软件里通行的说法，例如“更早的”改成“加载更多”，“以后免审”改成“设为免审核”。设置的键、存着的值和接口都没有变，不用重新填。

最低要求没有变，没有升级步骤，能直接退回 0.1.3。

### 0.1.3

前端的写法换成 `blocks`，`visitorPlugin({ menus })` 改成 `visitorPlugin({ blocks })`，页面和地址不变。写明了库里哪几列是加密的，换主密钥前站点能自己核对，不用另外记。邮件插件要 0.2.3 以上。带上两张截图，插件管理 0.5.0 起在市场里看得到。页面上的时间按站点设的时区写（`host.zone`），站点没说就按设备的。

要框架 0.1.23，它不再认老写法。没有升级步骤。要退回 0.1.2，框架一起退到 0.1.22。

### 0.1.2

插件管理里多了简介和标签。README 写明去 GitHub 和从那里回来的两个接口是 GET、但会写库，站点别给只读的数据库。没有升级步骤，能直接退回 0.1.1。

### 0.1.1

名字不再收偏旁和笔画符号，它们长得和“站长”的“长”一样。注销时正在发的留言、评论插件没启动时留下的，都会跟着处理，要评论 0.3.1。同一个邮箱加点、加号，发验证码算同一个。换了邮箱，别的设备都退出。后台有现成的页面。多一张表 `visitor_gone`，由 `kit.prepare()` 建好。要框架 0.1.10。自己给 `vault`、`safety` 的站点，升级时在 `site.toml` 加上“依赖”里写的替代。没有升级步骤。

### 0.1.0

第一版，没有升级步骤。

## 动手改

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

只用假的 GitHub 和假邮箱测过。[怎么测](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [怎么发版](https://github.com/eavekit/eavekit/blob/main/docs/release.md)
