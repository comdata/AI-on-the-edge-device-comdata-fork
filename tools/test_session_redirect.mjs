// Self-check for the session-expired redirect in sd-card/html/global.js.
// Run: node --test tools/test_session_redirect.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('../sd-card/html/global.js', import.meta.url), 'utf8');
const block = source.match(/let loginRedirectPending = false;[\s\S]*?\n}\n/);
assert.ok(block, 'redirect helper not found in global.js');

function loadHelper(window) {
  // Each load gets its own pending flag, like a fresh page.
  const factory = new Function('window', `${block[0]}\nreturn redirectToLoginAfterSessionExpired;`);
  return factory(window);
}

function fakeWindow({ pathname = '/dashboard.html', search = '?tab=1', hash = '#top', topSelf = true, topAssign } = {}) {
  const calls = [];
  const location = { pathname, search, hash, assign: (url) => calls.push(url) };
  const win = { location, top: null };
  win.top = topSelf ? win : { location: { assign: topAssign || ((url) => calls.push('top:' + url)) } };
  return { win, calls };
}

test('redirects to the login form and keeps the current page', () => {
  const { win, calls } = fakeWindow();
  const redirect = loadHelper(win);
  assert.equal(redirect(), undefined);
  assert.deepEqual(calls, ['/login?next=' + encodeURIComponent('/dashboard.html?tab=1#top')]);
});

test('redirects the top window when the page runs in a frame', () => {
  const { win, calls } = fakeWindow({ topSelf: false });
  const redirect = loadHelper(win);
  redirect();
  assert.deepEqual(calls, ['top:/login?next=' + encodeURIComponent('/dashboard.html?tab=1#top')]);
});

test('falls back to the own frame when the top window is not reachable', () => {
  const { win, calls } = fakeWindow({
    topAssign: () => {
      throw new Error('cross origin');
    },
  });
  const redirect = loadHelper(win);
  assert.doesNotThrow(redirect);
  assert.equal(calls.length, 1);
  assert.ok(calls[0].startsWith('/login?next='));
});

test('does not redirect on the login page itself', () => {
  const { win, calls } = fakeWindow({ pathname: '/login' });
  const redirect = loadHelper(win);
  redirect();
  assert.deepEqual(calls, []);
});

test('redirects only once', () => {
  const { win, calls } = fakeWindow();
  const redirect = loadHelper(win);
  redirect();
  redirect();
  assert.equal(calls.length, 1);
});
