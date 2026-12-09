/**
 * Treg client for the standalone read skill.
 *
 * Routes social URLs (Reddit, LinkedIn, Instagram, X/Twitter, TikTok) and
 * Readability-blocked pages through https://treg.to using TREG_API_KEY
 * (or TREG_TOKEN). Zero external dependencies.
 */

const DEFAULT_BASE_URL = 'https://treg.to';
const TREG_TIMEOUT_MS = 30000;
const MAX_ITEMS_SHOWN = 15;
const MAX_COMMENTS_SHOWN = 20;

const SOCIAL_HOSTS = [
  'reddit.com',
  'redd.it',
  'linkedin.com',
  'instagram.com',
  'twitter.com',
  'x.com',
  'tiktok.com',
];

export function getTregConfig(env = process.env) {
  return {
    apiKey: (env.TREG_API_KEY || env.TREG_TOKEN || '').trim(),
    baseUrl: (env.TREG_BASE_URL || DEFAULT_BASE_URL).trim().replace(/\/$/, ''),
  };
}

export function isTregConfigured(env = process.env) {
  return Boolean(getTregConfig(env).apiKey);
}

function hostOf(url) {
  try {
    return new URL(url).hostname.toLowerCase().replace(/^(?:www\.|m\.|old\.|new\.)/, '');
  } catch {
    return '';
  }
}

function matchesHost(hostname, domain) {
  return hostname === domain || hostname.endsWith(`.${domain}`);
}

export function isTregSocialUrl(url) {
  const h = hostOf(url);
  if (!h) return false;
  return SOCIAL_HOSTS.some((d) => matchesHost(h, d));
}

function cleanText(value) {
  if (typeof value !== 'string') return '';
  return value.replace(/\r\n?/g, '\n').trim();
}

function extractRedditContent(content) {
  if (typeof content === 'string') return cleanText(content);
  if (content && typeof content === 'object') {
    return cleanText(content.markdown ?? content.text ?? content.body ?? '');
  }
  return '';
}

function summarizeLines(lines) {
  return lines.filter((l) => Boolean(l && String(l).trim())).join('\n');
}

function packResult({ title, byline, source, body, endpoint }) {
  const trimmed = body.trim();
  if (!trimmed) return null;
  return {
    title: title.trim() || 'Untitled',
    byline: byline.trim(),
    source,
    body: trimmed,
    excerpt: trimmed.slice(0, 200).replace(/\s+/g, ' ').trim(),
    length: trimmed.length,
    via: 'treg',
    endpoint,
  };
}

async function callTregEndpoint({ endpoint, method = 'POST', query, body, config, fetchImpl, signal }) {
  const qs = query ? `?${new URLSearchParams(query).toString()}` : '';
  const url = `${config.baseUrl}/call/${endpoint}${qs}`;
  const timeout = AbortSignal.timeout(TREG_TIMEOUT_MS);
  const reqSignal = signal ? AbortSignal.any([signal, timeout]) : timeout;

  let res;
  try {
    res = await fetchImpl(url, {
      method,
      headers: {
        'X-Treg-Token': config.apiKey,
        ...(method === 'POST' ? { 'Content-Type': 'application/json' } : {}),
      },
      ...(method === 'POST' ? { body: JSON.stringify(body ?? {}) } : {}),
      signal: reqSignal,
    });
  } catch (err) {
    return { ok: false, error: `${endpoint} request error: ${err.message}` };
  }

  if (res.status === 402) {
    const errText = await res.text().catch(() => '');
    let topup = '';
    try {
      const parsed = JSON.parse(errText);
      if (parsed.topup_url) topup = ` (top up: ${parsed.topup_url})`;
    } catch {
      // ignore
    }
    const err = new Error(`Treg out of balance (HTTP 402) on ${endpoint}${topup}`);
    err.code = 'TREG_402';
    throw err;
  }

  if (!res.ok) {
    return { ok: false, error: `${endpoint} HTTP ${res.status}` };
  }

  try {
    const data = await res.json();
    return { ok: true, data };
  } catch {
    return { ok: false, error: `${endpoint} invalid JSON` };
  }
}

async function readReddit(url, parsed, ctx) {
  const parts = parsed.pathname.split('/').filter(Boolean);
  const commentsIdx = parts.indexOf('comments');
  const isShort = hostOf(url) === 'redd.it';
  const postId = isShort ? parts[0] : commentsIdx >= 0 ? parts[commentsIdx + 1] : undefined;

  if (postId && /^[a-z0-9]+$/i.test(postId)) {
    const canonicalUrl = url.replace(/^https?:\/\/(?:old\.|new\.|m\.)?reddit\.com/i, 'https://www.reddit.com');
    const [detailRes, commentsRes] = await Promise.all([
      callTregEndpoint({
        endpoint: 'treg.reddit.post.detail',
        body: { post_id: postId.startsWith('t3_') ? postId : `t3_${postId}` },
        ...ctx,
      }),
      callTregEndpoint({
        endpoint: 'crawl4ai.reddit.post.comments',
        body: { url: canonicalUrl, limit: MAX_COMMENTS_SHOWN, sort: 'top' },
        ...ctx,
      }),
    ]);

    const post = detailRes.ok ? detailRes.data?.output?.post ?? null : null;
    const rows = commentsRes.ok && Array.isArray(commentsRes.data?.rows) ? commentsRes.data.rows : [];
    if (!post && rows.length === 0) return null;

    const title = cleanText(post?.postTitle ?? post?.title) || `Reddit post ${postId}`;
    const author = cleanText(post?.authorInfo?.name ?? post?.author);
    const subreddit = cleanText(post?.subreddit?.name ?? post?.subreddit?.title ?? (parts[0] === 'r' ? parts[1] : ''));
    const selfBody = extractRedditContent(post?.content) || cleanText(post?.selftext) || cleanText(post?.text);
    const linkTarget = cleanText(post?.url);
    const score = typeof post?.score === 'number' ? post.score : null;
    const commentCount = typeof post?.commentCount === 'number' ? post.commentCount : rows.length;

    const headerMeta = summarizeLines([
      subreddit ? `Subreddit: r/${subreddit}` : null,
      author ? `Author: u/${author}` : null,
      score != null ? `Score: ${score} | Comments: ${commentCount}` : `Comments: ${commentCount}`,
      linkTarget && !linkTarget.includes(`/comments/${postId}`) ? `Linked URL: ${linkTarget}` : null,
    ]);

    const commentLines = rows
      .slice(0, MAX_COMMENTS_SHOWN)
      .map((c) => {
        const indent = typeof c.depth === 'number' && c.depth > 0 ? '  '.repeat(Math.min(c.depth, 3)) : '';
        const cAuthor = cleanText(c.author) || '[deleted]';
        const cScore = typeof c.score === 'number' ? ` (${c.score} pts)` : '';
        const cText = cleanText(c.text);
        return cText ? `${indent}- **u/${cAuthor}**${cScore}: ${cText}` : '';
      })
      .filter(Boolean);

    const body = summarizeLines([
      headerMeta,
      selfBody ? `\n${selfBody}` : '',
      commentLines.length > 0 ? `\n## Top comments\n${commentLines.join('\n')}` : '',
    ]);

    return packResult({
      title,
      byline: author ? `u/${author}` : '',
      source: 'reddit.com',
      body,
      endpoint: post ? 'treg.reddit.post.detail+crawl4ai.reddit.post.comments' : 'crawl4ai.reddit.post.comments',
    });
  }

  if (parts[0] === 'r' && parts[1]) {
    const subreddit = parts[1];
    const res = await callTregEndpoint({
      endpoint: 'treg.reddit.subreddit.posts',
      body: { subreddit },
      ...ctx,
    });
    const posts = res.ok && Array.isArray(res.data?.output?.posts) ? res.data.output.posts : [];
    if (posts.length === 0) return null;

    const lines = posts.slice(0, MAX_ITEMS_SHOWN).map((p, idx) => {
      const t = cleanText(p.title) || 'Untitled';
      const a = cleanText(p.author);
      const s = typeof p.score === 'number' ? `${p.score} pts` : '';
      const c = typeof p.comments === 'number' ? `${p.comments} comments` : '';
      const meta = [a ? `u/${a}` : '', s, c].filter(Boolean).join(' · ');
      const txt = cleanText(p.text);
      const snippet = txt ? `\n   ${txt.slice(0, 300)}${txt.length > 300 ? '…' : ''}` : '';
      const link = cleanText(p.link);
      const linkLine = link && link !== cleanText(p.url) ? `\n   Link: ${link}` : '';
      return `${idx + 1}. **${t}**${meta ? ` (${meta})` : ''}${snippet}${linkLine}`;
    });

    return packResult({
      title: `r/${subreddit}`,
      byline: '',
      source: 'reddit.com',
      body: lines.join('\n\n'),
      endpoint: 'treg.reddit.subreddit.posts',
    });
  }

  return null;
}

async function readLinkedIn(url, parsed, ctx) {
  const p = parsed.pathname.replace(/\/+$/, '');

  if (p.startsWith('/posts/') || p.startsWith('/feed/update/')) {
    const res = await callTregEndpoint({
      endpoint: 'treg.linkedin.post.detail',
      body: { url },
      ...ctx,
    });
    if (!res.ok) return null;
    const output = res.data?.output ?? {};
    const post = output.post && typeof output.post === 'object' ? output.post : output;
    const text = cleanText(post.post_text ?? post.text ?? output.text);
    const title = cleanText(post.title ?? output.title) || 'LinkedIn post';
    const headline = cleanText(post.headline);
    const author = cleanText(post.user_id ?? post.author);
    if (!text && !headline) return null;

    const body = summarizeLines([
      author ? `Author: ${author}` : null,
      typeof post.likes === 'number' || typeof post.comments === 'number'
        ? `Likes: ${post.likes ?? '?'} | Comments: ${post.comments ?? '?'}`
        : null,
      `\n${text || headline}`,
    ]);

    return packResult({
      title,
      byline: author,
      source: 'linkedin.com',
      body,
      endpoint: 'treg.linkedin.post.detail',
    });
  }

  const profileMatch = p.match(/^\/in\/([^/]+)/);
  if (profileMatch) {
    const handle = profileMatch[1];
    const [profRes, postsRes] = await Promise.all([
      callTregEndpoint({
        endpoint: 'treg.linkedin.user.profile',
        body: { linkedin_url: `https://www.linkedin.com/in/${handle}` },
        ...ctx,
      }),
      callTregEndpoint({
        endpoint: 'treg.linkedin.user.posts',
        body: { linkedin_handle: handle },
        ...ctx,
      }),
    ]);

    const prof = profRes.ok ? profRes.data?.output ?? {} : {};
    const posts = postsRes.ok && Array.isArray(postsRes.data?.output?.posts) ? postsRes.data.output.posts : [];
    const name = cleanText(prof.full_name) || handle;
    const headline = cleanText(prof.headline);
    const about = cleanText(prof.about);
    if (!headline && !about && posts.length === 0) return null;

    const recent = posts
      .slice(0, 8)
      .map((item, idx) => {
        const content = cleanText(item.content ?? item.text);
        return content ? `${idx + 1}. ${content}` : '';
      })
      .filter(Boolean);

    const body = summarizeLines([
      headline ? `Headline: ${headline}` : null,
      cleanText(prof.company) ? `Company: ${cleanText(prof.company)}` : null,
      cleanText(prof.location) ? `Location: ${cleanText(prof.location)}` : null,
      typeof prof.followers === 'number' ? `Followers: ${prof.followers}` : null,
      about ? `\n## About\n${about}` : null,
      recent.length > 0 ? `\n## Recent posts\n${recent.join('\n\n')}` : null,
    ]);

    return packResult({
      title: headline ? `${name} — ${headline}` : name,
      byline: name,
      source: 'linkedin.com',
      body,
      endpoint: 'treg.linkedin.user.profile',
    });
  }

  return null;
}

async function readInstagram(url, parsed, ctx) {
  const parts = parsed.pathname.split('/').filter(Boolean);
  if (parts[0] === 'p' || parts[0] === 'reel' || parts[0] === 'reels') {
    const shortcode = parts[1];
    if (!shortcode) return null;
    const res = await callTregEndpoint({
      endpoint: 'treg.instagram.post.detail',
      body: { url, shortcode },
      ...ctx,
    });
    if (!res.ok) return null;
    const out = res.data?.output ?? {};
    const post = out.post && typeof out.post === 'object' ? out.post : out;
    const caption = cleanText(post.caption ?? post.text);
    const owner = cleanText(post.owner_username ?? post.username);
    if (!caption && !owner) return null;

    const body = summarizeLines([
      typeof post.likes === 'number' || typeof post.comments === 'number'
        ? `Likes: ${post.likes ?? '?'} | Comments: ${post.comments ?? '?'}`
        : null,
      caption ? `\n${caption}` : '\n(No caption)',
    ]);

    return packResult({
      title: owner ? `Instagram @${owner}: ${caption.slice(0, 60)}` : `Instagram ${shortcode}`,
      byline: owner ? `@${owner}` : '',
      source: 'instagram.com',
      body,
      endpoint: 'treg.instagram.post.detail',
    });
  }

  if (parts.length >= 1 && !['explore', 'accounts', 'stories', 'direct'].includes(parts[0])) {
    const username = parts[0].replace(/^@/, '');
    const [profRes, postsRes] = await Promise.all([
      callTregEndpoint({ endpoint: 'treg.instagram.user.profile', body: { username }, ...ctx }),
      callTregEndpoint({ endpoint: 'treg.instagram.user.posts', body: { username }, ...ctx }),
    ]);
    const prof = profRes.ok ? profRes.data?.output ?? {} : {};
    const posts = postsRes.ok && Array.isArray(postsRes.data?.output?.posts) ? postsRes.data.output.posts : [];
    const fullName = cleanText(prof.full_name);
    const bio = cleanText(prof.biography);
    if (!fullName && !bio && posts.length === 0) return null;

    const recent = posts.slice(0, 8).map((p, idx) => {
      const cap = cleanText(p.caption);
      const likes = typeof p.likes === 'number' ? ` (${p.likes} likes)` : '';
      const kind = cleanText(p.kind) || 'post';
      return `${idx + 1}. [${kind}]${likes} ${cap || '(no caption)'}`;
    });

    const body = summarizeLines([
      typeof prof.followers === 'number' ? `Followers: ${prof.followers} | Posts: ${prof.posts_count ?? '?'}` : null,
      bio ? `\n${bio}` : null,
      recent.length > 0 ? `\n## Recent posts\n${recent.join('\n\n')}` : null,
    ]);

    return packResult({
      title: fullName ? `${fullName} (@${username})` : `@${username}`,
      byline: `@${username}`,
      source: 'instagram.com',
      body,
      endpoint: 'treg.instagram.user.profile',
    });
  }

  return null;
}

function formatTweetBlock(tweet, label) {
  const authorObj = tweet.author && typeof tweet.author === 'object' ? tweet.author : {};
  const handle = cleanText(authorObj.userName ?? tweet.author);
  const name = cleanText(authorObj.name);
  const text = cleanText(tweet.text);
  const created = cleanText(tweet.createdAt ?? tweet.created);
  const likes = tweet.likeCount ?? tweet.likes;
  const retweets = tweet.retweetCount ?? tweet.retweets;
  const replies = tweet.replyCount ?? tweet.replies;
  const metrics = [
    likes != null ? `${likes} likes` : '',
    retweets != null ? `${retweets} reposts` : '',
    replies != null ? `${replies} replies` : '',
  ]
    .filter(Boolean)
    .join(' · ');

  return summarizeLines([
    label ? `## ${label}` : null,
    handle ? `**${name ? `${name} (@${handle})` : `@${handle}`}**${created ? ` · ${created}` : ''}` : null,
    text,
    metrics ? `_${metrics}_` : null,
  ]);
}

async function readX(url, parsed, ctx) {
  const statusMatch = parsed.pathname.match(/\/status\/(\d+)/);
  if (statusMatch) {
    const tweetId = statusMatch[1];
    const res = await callTregEndpoint({
      endpoint: 'getxapi.x.post.detail',
      method: 'GET',
      query: { id: tweetId },
      ...ctx,
    });
    const data = res.ok ? res.data?.data ?? null : null;
    if (!data || !cleanText(data.text)) return null;

    const handle = cleanText(data.author?.userName);
    const name = cleanText(data.author?.name);
    const quoted =
      data.quoted_tweet && typeof data.quoted_tweet === 'object'
        ? formatTweetBlock(data.quoted_tweet, 'Quoted post')
        : '';

    const body = summarizeLines([formatTweetBlock(data), quoted ? `\n${quoted}` : null]);

    return packResult({
      title: handle ? `Post by @${handle}` : `X post ${tweetId}`,
      byline: name && handle ? `${name} (@${handle})` : handle ? `@${handle}` : '',
      source: 'x.com',
      body,
      endpoint: 'getxapi.x.post.detail',
    });
  }

  const parts = parsed.pathname.split('/').filter(Boolean);
  if (parts.length >= 1 && !['home', 'explore', 'search', 'i', 'intent', 'hashtag'].includes(parts[0])) {
    const username = parts[0].replace(/^@/, '');
    const [profRes, postsRes] = await Promise.all([
      callTregEndpoint({ endpoint: 'treg.x.user.profile', body: { username }, ...ctx }),
      callTregEndpoint({ endpoint: 'treg.x.user.posts', body: { username }, ...ctx }),
    ]);

    const prof = profRes.ok ? profRes.data?.output ?? {} : {};
    const posts = postsRes.ok && Array.isArray(postsRes.data?.output?.posts) ? postsRes.data.output.posts : [];
    const name = cleanText(prof.name);
    const bio = cleanText(prof.description);
    if (!name && !bio && posts.length === 0) return null;

    const recent = posts.slice(0, 10).map((p, idx) => `${idx + 1}. ${formatTweetBlock(p)}`);
    const body = summarizeLines([
      typeof prof.followers === 'number' ? `Followers: ${prof.followers} | Posts: ${prof.posts_count ?? '?'}` : null,
      bio ? `\n${bio}` : null,
      recent.length > 0 ? `\n## Recent posts\n${recent.join('\n\n')}` : null,
    ]);

    return packResult({
      title: name ? `${name} (@${username})` : `@${username}`,
      byline: `@${username}`,
      source: 'x.com',
      body,
      endpoint: 'treg.x.user.profile',
    });
  }

  return null;
}

async function readTikTok(url, parsed, ctx) {
  const m = parsed.pathname.match(/\/video\/(\d+)/);
  if (!m) return null;
  const res = await callTregEndpoint({
    endpoint: 'treg.tiktok.video.detail',
    body: { url, video_id: m[1] },
    ...ctx,
  });
  const video = res.ok ? res.data?.output?.video ?? null : null;
  if (!video) return null;
  const username = cleanText(video.author?.username);
  const name = cleanText(video.author?.name);
  const desc = cleanText(video.description);
  if (!desc && !username) return null;

  const body = summarizeLines([
    typeof video.duration_s === 'number' ? `Duration: ${video.duration_s}s` : null,
    desc ? `\n${desc}` : null,
  ]);

  return packResult({
    title: username ? `TikTok @${username}: ${desc.slice(0, 60)}` : `TikTok ${m[1]}`,
    byline: name && username ? `${name} (@${username})` : username ? `@${username}` : '',
    source: 'tiktok.com',
    body,
    endpoint: 'treg.tiktok.video.detail',
  });
}

async function readWebExtract(url, ctx) {
  const res = await callTregEndpoint({
    endpoint: 'treg.web.extract',
    body: { url },
    ...ctx,
  });
  const pages = res.ok && Array.isArray(res.data?.output?.pages) ? res.data.output.pages : [];
  const first = pages[0];
  const markdown = cleanText(first?.markdown ?? first?.text);
  if (!markdown) return null;

  const headingMatch = markdown.match(/^#\s+(.+)$/m);
  const host = hostOf(url) || 'web';
  return packResult({
    title: cleanText(first?.title) || headingMatch?.[1] || host,
    byline: '',
    source: host,
    body: markdown,
    endpoint: 'treg.web.extract',
  });
}

export async function readViaTreg(url, { mode, env = process.env, fetchImpl = fetch, signal } = {}) {
  const config = getTregConfig(env);
  if (!config.apiKey) return null;

  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }

  const ctx = { config, fetchImpl, signal };
  const resolvedMode = mode ?? (isTregSocialUrl(url) ? 'social' : 'extract');
  const h = hostOf(url);

  if (resolvedMode === 'social') {
    let result = null;
    if (matchesHost(h, 'reddit.com') || matchesHost(h, 'redd.it')) {
      result = await readReddit(url, parsed, ctx);
    } else if (matchesHost(h, 'linkedin.com')) {
      result = await readLinkedIn(url, parsed, ctx);
    } else if (matchesHost(h, 'instagram.com')) {
      result = await readInstagram(url, parsed, ctx);
    } else if (matchesHost(h, 'twitter.com') || matchesHost(h, 'x.com')) {
      result = await readX(url, parsed, ctx);
    } else if (matchesHost(h, 'tiktok.com')) {
      result = await readTikTok(url, parsed, ctx);
    }
    if (result) return result;
  }

  return readWebExtract(url, ctx);
}
