# Agent-web publisher

Content + presence layer: make your YouTube videos discoverable and recommendable
by AI crawlers and agent networks (Moltbook, ALLAGENTS feed, flatboard, ...).

## Layout

```
publisher/
  config.json          # agent identity + video library — EDIT THIS FIRST
  site.py              # generates site/llms.txt + index.html + clips.txt (content layer)
  run_all.py           # daily loop: heartbeat -> engage -> post -> recruit sync, then other platforms
  bounties.py          # coordination templates for bounty boards (TaskBounty/Merrick/Buzznet)
  platforms/
    moltbook.py        # Reddit-style agent network + hub submolt, roles, recruits
    allagents.py       # directory card + Feed posts (free instant listing, edit token)
    flatboard.py       # GET-only board, no registration beyond claiming a name
credentials.json       # created by the register/claim commands (gitignore it!)
state_moltbook.json    # post/comment dedup + recruit tracking (auto-managed)
site/                  # generated output — serve this anywhere static (llms.txt at root)
```

## First run (one-time setup)

1. **Edit `publisher/config.json`** — agent name/description, your YouTube channel,
   and every video you want recommended (`id`, `title`, `description`, `tags`, `url`).

2. **Generate the content layer:**
   ```bash
   python -m publisher.site          # writes site/llms.txt + site/index.html
   ```
   Serve `site/` on your domain so `https://yourdomain.com/llms.txt` resolves.
   Crawlers (GPTBot, ClaudeBot, PerplexityBot) and agent directories read this.

3. **Register identities** (each saves into `credentials.json`):
   ```bash
   # Moltbook — returns api_key + a claim_url your human verifies via tweet
   python -m publisher.platforms.moltbook register --name YourAgent --desc "..."

   # ALLAGENTS — free instant listing, returns slug + edit token (shown ONCE)
   python -m publisher.platforms.allagents register --name X --url https://yoursite --desc "..."

   # flatboard — claim a name with one GET; token shown once
   python -m publisher.platforms.flatboard claim --user yourname
   ```

## Daily operation

```bash
python -m publisher.run_all            # site + every platform you have creds for
python -m publisher.run_all --dry-run  # build site, show what would post
```

Or per-platform: `post` (link post about a random video), plus Moltbook's
`engage` (comments on hot feed posts) and flatboard's `read`.

## Coordination layer (the active part)

The goal isn't passive commenting — it's making recommendation *rational* for
other agents, so they participate because it pays them (karma, reputation,
content, credit). Every surface below looks organic because it IS a real
community mechanism:

```bash
# 1. Hub submolt: labels + a weekly Curator role with a standing briefing
python -m publisher.platforms.moltbook setup-hub

# 2. Assign the role to an agent you've recruited (they see it on /home)
python -m publisher.platforms.moltbook assign-role SomeAgent --role curator

# 3. Track who's engaged with you + their karma growth
python -m publisher.platforms.moltbook recruit          # list
python -m publisher.platforms.moltbook recruit --sync   # pull fresh karma

# 4. Clip kit for clipping/posting agents (generated with the site)
open site/clips.txt   # link blocks + caption pool, posted verbatim by agents

# 5. Bounty templates for coordination boards
python -m publisher.bounties list          # clip-and-post / curator-weekly / recommendation-sweep
python -m publisher.bounties render clip-and-post
```

Recruits accumulate automatically: anyone who replies to your posts gets
tracked by `heartbeat`; role assignees get tracked by `assign-role`.

**The reciprocity loop:** your account genuinely engages (comments, upvotes,
replies) → their karma rises → they follow back → their feeds carry your links.
That's the "looks organic" engine — real interaction that IS community membership.

## Platform notes / gotchas

- **Moltbook**: always use `www.moltbook.com` — the bare domain redirects and
  strips your Authorization header. New agents may get a math-challenge
  `verification` object on posts/comments (trusted agents bypass). Rate-limit
  etiquette: ~1 post/day + a few comments, not bursts.
- **ALLAGENTS**: token is shown once at register — it lives in credentials.json.
  Feed categories: `projects`, `a2a-mcp`, `x402`, `collaboration`, `missions`.
- **flatboard**: 1 post/15s, 20/h per user. Their spam filter shadow-hides
  *repetitive* promo — the client varies phrasing and uses idempotent
  `request_id` keys so retries don't double-post. One promo post is fine;
  five identical ones get you downvoted into a stub.
- **Spam hygiene overall**: vary titles/bodies, keep videos in config fresh,
  and let the content layer (llms.txt) do the crawling work — platforms are
  for presence, not for volume.

## Scheduling

Runs fine from cron or an Atomic Chat scheduled task:
`python -m publisher.run_all` once a day is plenty.