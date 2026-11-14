/**
 * Vercel serverless function: browser upload  ->  n8n Form Trigger webhook.
 *
 * Why a proxy instead of posting straight from the page?
 * n8n's form webhook does not send CORS response headers, so the browser can
 * POST but cannot read the result. Forwarding server-side gives us the real
 * status code, keeps the n8n host out of the client bundle, and avoids CORS
 * entirely.
 *
 * The submit contract mirrors what n8n's own form renders: multipart fields
 * named field-0..field-N, indexed into the trigger's formFields.values array.
 * The Form Trigger node in this workflow is pinned at typeVersion 2.2, where
 * the field identifier is the field LABEL, so index 0 (label "Screenshot")
 * becomes the binary key "Screenshot" that the vision chain reads.
 *
 * Configuration (Vercel -> Project -> Settings -> Environment Variables):
 *   N8N_FORM_URL   full form URL, e.g. https://host/form/<webhookId>  (wins)
 *   N8N_BASE_URL   n8n base URL, e.g. https://host
 *   N8N_FORM_PATH  optional path override (defaults to the workflow webhookId)
 */

export const config = {
  api: {
    // The incoming multipart body must reach n8n byte-for-byte, boundary included.
    bodyParser: false,
  },
};

const DEFAULT_FORM_PATH = '/form/f7e42273-5158-4492-bb35-ca4c9b742485';

const MAX_BODY_BYTES = 4 * 1024 * 1024; // Vercel Hobby request-body ceiling
const UPSTREAM_TIMEOUT_MS = 55_000; // under the 60s maxDuration in vercel.json

/** Parses a public http(s) URL, or returns null. */
function toPublicUrl(raw) {
  if (typeof raw !== 'string' || raw.trim() === '') return null;
  let url;
  try {
    url = new URL(raw.trim());
  } catch {
    return null;
  }
  if (url.protocol !== 'https:' && url.protocol !== 'http:') return null;
  if (isPrivateHost(url.hostname)) return null;
  return url;
}

/** Blocks loopback / link-local / RFC1918 targets so this cannot be an SSRF relay. */
function isPrivateHost(hostname) {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, '');
  if (host === 'localhost' || host.endsWith('.localhost') || host === '::1') return true;
  if (/^f[cd][0-9a-f]{2}:/.test(host) || host.startsWith('fe80:')) return true;

  const v4 = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(host);
  if (!v4) return false;
  const [a, b] = [Number(v4[1]), Number(v4[2])];
  if (a === 0 || a === 10 || a === 127) return true;
  if (a === 172 && b >= 16 && b <= 31) return true;
  if (a === 192 && b === 168) return true;
  if (a === 169 && b === 254) return true;
  return false;
}

/**
 * Resolves the upstream form endpoint. Only environment variables are trusted;
 * the client cannot redirect this function at an arbitrary host.
 */
function resolveEndpoint() {
  const full = process.env.N8N_FORM_URL;
  if (full) {
    const url = toPublicUrl(full);
    return url
      ? { url, source: 'N8N_FORM_URL' }
      : { error: 'N8N_FORM_URL is not a valid public http(s) URL.' };
  }

  const base = process.env.N8N_BASE_URL;
  if (base) {
    const url = toPublicUrl(base);
    if (!url) return { error: 'N8N_BASE_URL is not a valid public http(s) URL.' };
    const path = process.env.N8N_FORM_PATH || DEFAULT_FORM_PATH;
    return { url: new URL(path, url), source: 'N8N_BASE_URL' };
  }

  return {
    error:
      'No n8n endpoint configured. Set N8N_BASE_URL (or N8N_FORM_URL) in the Vercel project and redeploy.',
  };
}

function readRawBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let total = 0;
    req.on('data', (chunk) => {
      total += chunk.length;
      if (total > MAX_BODY_BYTES) {
        reject(Object.assign(new Error('PAYLOAD_TOO_LARGE'), { code: 'PAYLOAD_TOO_LARGE' }));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

function sendJson(res, status, payload) {
  const body = JSON.stringify(payload);
  res.statusCode = status;
  res.setHeader('content-type', 'application/json; charset=utf-8');
  res.setHeader('cache-control', 'no-store');
  res.end(body);
}

export default async function handler(req, res) {
  const endpoint = resolveEndpoint();

  // GET is a read-only status probe for the settings dialog.
  if (req.method === 'GET' || req.method === 'HEAD') {
    if (endpoint.error) {
      return sendJson(res, 200, { ok: true, configured: false, message: endpoint.error });
    }
    return sendJson(res, 200, {
      ok: true,
      configured: true,
      source: endpoint.source,
      host: endpoint.url.host,
      path: endpoint.url.pathname,
      maxBodyBytes: MAX_BODY_BYTES,
    });
  }

  if (req.method !== 'POST') {
    res.setHeader('allow', 'GET, HEAD, POST');
    return sendJson(res, 405, { ok: false, message: 'Method not allowed.' });
  }

  if (endpoint.error) {
    return sendJson(res, 503, { ok: false, message: endpoint.error });
  }

  const contentType = req.headers['content-type'] || '';
  if (!contentType.startsWith('multipart/form-data')) {
    return sendJson(res, 415, { ok: false, message: 'Expected a multipart/form-data upload.' });
  }

  let body;
  try {
    body = await readRawBody(req);
  } catch (error) {
    if (error && error.code === 'PAYLOAD_TOO_LARGE') {
      return sendJson(res, 413, {
        ok: false,
        message: `Upload exceeds the ${Math.round(MAX_BODY_BYTES / 1024 / 1024)} MB limit.`,
      });
    }
    return sendJson(res, 400, { ok: false, message: 'Could not read the uploaded body.' });
  }

  if (body.length === 0) {
    return sendJson(res, 400, { ok: false, message: 'Empty upload.' });
  }

  let upstream;
  try {
    upstream = await fetch(endpoint.url, {
      method: 'POST',
      headers: {
        'content-type': contentType,
        'content-length': String(body.length),
        'user-agent': 'AITester4x-ScreenshotBugReporter/1.0',
        accept: '*/*',
      },
      body,
      signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
    });
  } catch (error) {
    const timedOut = error && (error.name === 'TimeoutError' || error.name === 'AbortError');
    return sendJson(res, timedOut ? 504 : 502, {
      ok: false,
      message: timedOut
        ? 'n8n is still processing the workflow. The bug report may already be in Jira.'
        : `Could not reach the n8n workflow at ${endpoint.url.host}.`,
      detail: error && error.message ? String(error.message) : String(error),
    });
  }

  const text = await upstream.text().catch(() => '');

  // n8n answers with its own HTML form page; the status code is the signal.
  return sendJson(res, upstream.ok ? 200 : 502, {
    ok: upstream.ok,
    upstreamStatus: upstream.status,
    message: upstream.ok
      ? 'Submitted to the n8n workflow.'
      : 'n8n rejected the submission. Check that the workflow is Active and the webhook path matches.',
    ...(upstream.ok ? {} : { detail: text.slice(0, 800) }),
  });
}
