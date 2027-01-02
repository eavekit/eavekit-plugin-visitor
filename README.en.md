<img src="docs/banner.svg" width="100%" alt="Visitor Login: say hello at the door, and nobody can post in your name">

# Visitor Login

[简体中文](README.md) | English

[![Version](https://img.shields.io/github/v/release/eavekit/eavekit-plugin-visitor?label=Version)](https://github.com/eavekit/eavekit-plugin-visitor/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/eavekit/eavekit-plugin-visitor/check.yml?event=pull_request&label=Tests)](https://github.com/eavekit/eavekit-plugin-visitor/actions/workflows/check.yml)
[![Framework](https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-visitor%2Fmain%2Fpyproject.toml&search=eavekit%3E%3D%28%5B0-9.%5D%2B%29&replace=%E2%89%A5%20$1&label=Framework&color=blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-visitor%2Fmain%2Fpyproject.toml&label=Python)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/eavekit/eavekit-plugin-visitor?label=License)](LICENSE)

Visitors sign in with an email code or GitHub to comment. It's separate from signing in to the admin panel.

## What it does

- Sign in with a 6-digit email code or GitHub, and stay signed in for 30 days.
- Names are unique across the site. Swapping in look-alike characters, adding spaces, or changing between full-width and half-width still counts as the same name. After someone changes their name, nobody else can take the old one.
- GitHub sign-in asks for no permissions and reads only public information. Avatars are stored on your site.
- Visitors can change their name and web address, link or change their email, turn off reply notifications, sign out of all devices and delete their account.
- The owner can disable an account or let it skip moderation.
- Tables, cookies and code are all separate from the admin panel's sign-in, so visitors can't get into the admin panel by signing in here.
- Available in Simplified Chinese and English.

It doesn't support passwords, text messages, WeChat sign-in, real-name verification or merging accounts by email automatically.

## Install and turn on

Requires protocol 0.1 and framework 0.1.33. Supports SQLite, PostgreSQL, MySQL and MariaDB. Creating the plugin takes no arguments.

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Mail(), Comments(), Visitor()])
```

It's off by default. Prepare in this order, then turn it on:

1. Give the visitor API its own subdomain, for example `talk.example.com`, under the same main domain as your website, both with https. Have your gateway forward only `/v1/visitor`, `/v1/comments`, `/v1/counts` and `/v1/unsubscribe`, and never the admin panel's addresses.
2. Have your site allow cross-origin requests with cookies to `/v1/visitor` and `/v1/comments`, from your website's address only. Don't allow them for other routes.
3. Fill in `visitor_site` and `visitor_home`. Add the owner's name, usual nicknames and look-alike spellings to `visitor_reserved`. Otherwise other people can use those names.
4. For email sign-in, configure the Mail plugin first and make sure a test email arrives.
5. For GitHub sign-in, create an app on GitHub under Settings, Developer settings, OAuth Apps. Enter `https://talk.example.com/v1/visitor/github/done` as the callback URL, and put the client ID and secret in the settings.
6. Turn on `visitor_on`, and also `comments_login` (“Sign in to comment”) in Comments. Without the second one, if Visitor Login didn't start, people could comment without signing in, and under someone else's name.

If it's on but no sign-in method is configured, nobody can comment. It doesn't fall back to commenting without signing in, and Alerts tells you which settings are missing.

Before you turn it on, think about real-name rules: China's [Provisions on the Administration of Internet Post Comments Services](https://www.gov.cn/xinwen/2022-11/16/content_5727349.htm) require the real identity of registered users to be verified, and neither email nor GitHub does that. Ask the authority your site is registered with whether they apply to you. Your site's privacy notice needs updating too.

On a site with Plugin Manager, install it from the admin panel and it's ready to use. To add the page yourself:

```js
import visitor from 'eavekit-visitor-web/page.js'
```

Put `visitor(host)` in the `plugins` of `createKit`.

To stop using it, turn off `visitor_on`. Or remove the plugin from the list and restart. If `comments_login` in Comments is off, people can then comment without signing in again. If it's on, nobody can comment.

## Dependencies

- Install together with: [Safeguards](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x. If your site provides `vault` and `safety` itself, say so in `site.toml`. Otherwise startup fails with an error that shows how to write it:

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- Works better with: [Mail](https://github.com/eavekit/eavekit-plugin-mail).
- Required: the capabilities below, from the site or another plugin. The site's `client_ip` must be protected against forgery:

| Capability | Functions needed |
|---|---|
| `vault` | `seal(purpose, text)`, `open(purpose, sealed)`, `tag(purpose, value)`. The purposes are `visitor.mail`, `visitor.pkce`, `visitor.code`, `visitor.box` and `ip` |
| `safety` | `limiter(count, seconds)`, `banned(db, who)`, `strike(db, who, reason)` |

- Optional: the `mail` capability. Without it, people can't sign in by email. Since Mail 0.2.3, codes are sent right away. Earlier versions wait for the next round, up to a minute.
- For other plugins: the `visitor` capability, from `kit.service("visitor")`, which is `None` if it isn't installed. None of these functions commits the transaction:

| Function | What it's for |
|---|---|
| `on` | Whether it's on. If so, people have to sign in to comment, whether or not a sign-in method is configured |
| `who(db, request)` | Returns the current visitor with `id`, `name`, `link`, `way` and `trusted`. Empty if not signed in. Raises 403 if the account is disabled |
| `must(db, request)` | The same, but raises 401 if not signed in |
| `hold(db, id)` | Call this before writing something as a visitor. It locks the account, so the visitor can't delete it until you commit. Returns false if it's already deleted, and then don't write |
| `gone(db, ids)` | Returns which visitors have deleted their account and what to do with their comments. Check regularly to catch events you missed |
| `mail_of(db, id)` | Returns the email address for reply notifications. Empty if there's none, notifications are off or the account is disabled |
| `mute(db, id)` | Stops notifications to this visitor. Used by unsubscribe links |
| `faces(db, ids)` | Returns avatar addresses, only for visitors who have one |
| `cards(db, ids)` | Returns details for moderators, including email addresses. Never pass them to visitors |

- Sends the event `visitor.purged(db, id, comments)` when a visitor deletes their account. The third argument is `keep` or `delete`.
- For other plugins: if it's on but not fully configured, `monitor.checks` reports it.
- Outside connections: connects to `github.com`, `api.github.com` and `avatars.githubusercontent.com`. If they can't be reached, the visitor goes back to the page they came from and is asked to sign in another way.
- `GET /v1/visitor/github` and `GET /v1/visitor/github/done` write to the database. If your site uses a read-only connection for GET requests, leave these two out.

## Settings

| Key | Name | Default | Description |
|---|---|---|---|
| `visitor_on` | Visitor login | Off | Visitors must sign in to comment |
| `visitor_site` | Website address | Empty | For example `https://www.example.com`, with no slash at the end. Only requests from this website are accepted, and people are only sent back here after signing in |
| `visitor_home` | Visitor API address | Empty | For example `https://talk.example.com`. Must be under the same main domain as your website |
| `visitor_days` | Stay signed in for | 30 | In days, 1 to 90 |
| `visitor_ways` | Sign-in methods | `mail, github` | `mail` is an email code and `github` is GitHub |
| `visitor_github_id` | GitHub app client ID | Empty | |
| `visitor_github_secret` | GitHub app client secret | Empty | Stored encrypted |
| `visitor_reserved` | Reserved names | `站长, 管理员` (“Owner, Administrator”) | Separate with commas. We recommend adding the owner's name, usual nicknames and look-alike spellings, which aren't included by default. Names that contain any of these can't be used either |
| `visitor_mails_a_day` | Daily limit for code emails | 200 | 0 to 10000. Email providers limit how much you can send, so leave room for other notifications |

## Permissions

| Key | What it allows | Suggested for |
|---|---|---|
| `visitor:manage` | Manage visitor accounts | The owner |

## API

Routes that change data accept only requests from `visitor_site`.

| Route | Who can call it | What it does |
|---|---|---|
| `GET /v1/visitor/me` | Public | Returns the current visitor, the sign-in methods that are on and whether a name still has to be chosen |
| `POST /v1/visitor/mail` | Public, rate limited | Sends a code. The answer is the same whether or not the email address is registered |
| `POST /v1/visitor/mail/code` | Public, with the code | Signs in. The first time, the visitor goes on to choose a name |
| `POST /v1/visitor/name` | Public, after the previous step | Sets the name and creates the account |
| `GET /v1/visitor/github` | Public | Redirects to GitHub. `back` is the page to return to after signing in |
| `GET /v1/visitor/github/done` | Public, with a one-time `state` | After GitHub, redirects to `#comments` on the original page, with `?login=failed` on failure and `?login=slow` if it's too often |
| `GET /v1/visitor/face/{pid}` | Public | Returns an avatar |
| `POST /v1/visitor/me` | Signed-in visitors | Changes the name and web address, and turns reply notifications on or off |
| `POST /v1/visitor/me/mail` | Visitors who signed in within 10 minutes | Links or changes the email address. Gets a code first |
| `POST /v1/visitor/me/mail/code` | Visitors who signed in within 10 minutes | Submits the code and changes the address, notifies the old one and signs out all other devices |
| `POST /v1/visitor/out` | Public | Signs out. `all` means all devices |
| `POST /v1/visitor/gone` | Visitors who signed in within 10 minutes | Deletes the account. `comments` is `keep` or `delete` |
| `GET /admin/visitors` | `visitor:manage` | Lists visitor accounts, 50 at a time. `q` searches names, GitHub usernames and full email addresses |
| `POST /admin/visitors/{pid}/state` | `visitor:manage` | Disables or restores an account, or lets it skip moderation or not |
| `POST /admin/visitors/{pid}/delete` | `visitor:manage` | Deletes an account for the visitor |

## Tables

| Table | What it stores | Personal data |
|---|---|---|
| `visitor_people` | Accounts | Yes: name, web address, GitHub ID and username. The email address is encrypted, and a fingerprint is kept to find duplicates |
| `visitor_names` | Names that have been used | Yes, names |
| `visitor_faces` | GitHub avatars | Yes, avatars |
| `visitor_gone` | IDs of deleted accounts, and whether to keep or delete their comments | No |
| `visitor_sessions` | Sign-ins, only as fingerprints | No |
| `visitor_tries` | Unfinished sign-ins, cleared after 10 minutes | Yes: the encrypted email address, and the GitHub ID, username and avatar address |

When a visitor deletes their account, everything about them in these tables is deleted right away. Only an ID that can't be traced to a person is kept. Earlier backups still have the data until they expire.

## Disable and remove

Accounts are kept after you disable the plugin, and work again when you turn it back on. Sign-ins that haven't expired are kept too.

If you no longer need it, back up first, then drop these six tables. Comments keep only the name, just like comments posted without signing in.

## Development

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

It has been tested only with a simulated GitHub and simulated email.

[Testing](https://github.com/eavekit/eavekit/blob/main/docs/en/test-a-plugin.md) · [Releasing](https://github.com/eavekit/eavekit/blob/main/docs/release.md) (Chinese)

## Upgrade notes

For what changed in each version, how to upgrade and whether you can roll back, see [CHANGELOG.md](CHANGELOG.md) (Chinese).

## License

[Apache-2.0](LICENSE)
