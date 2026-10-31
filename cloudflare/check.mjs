import assert from "node:assert/strict";
import {test} from "node:test";
import {status, deadline} from "./state.mjs";
import {authorization} from "./oauth.mjs";
import {transaction} from "./feeds.mjs";
import {escape, measure, truncate, wrap} from "./drawing.mjs";

/*//////////////////////////////////////////////////////////////////////*/

test("pc takes priority and expires after a lost heartbeat", () => {
    const now = 1700000000000;
    const state = {pcseen: now, pconline: true, mobilelast: now};
    assert.equal(status(state, now + 89999), "pc");
    assert.equal(status(state, now + 90000), "mobile");
    assert.equal(status({...state, pconline: false}, now), "mobile");
    assert.equal(status({...state, manual: false}, now), "offline");
    assert.equal(status({...state, manual: false}, now + 90000), "mobile");
});

test("mobile expires exactly ten minutes after last use", () => {
    const now = 1700000000000;
    assert.equal(status({mobilelast: now}, now + 599999), "mobile");
    assert.equal(status({mobilelast: now}, now + 600000), "offline");
    assert.equal(status({}, now), "offline");
});

test("mobile goes offline on disconnect or missing background heartbeats", () => {
    const now = 1700000000000;
    const state = {mobilelast: now, mobileseen: now, mobileconnected: true};
    assert.equal(status(state, now + 179999), "mobile");
    assert.equal(status(state, now + 180000), "offline");
    assert.equal(status({...state, mobileconnected: false}, now), "offline");
    assert.equal(status({...state, pcseen: now, pconline: true, mobileconnected: false}, now), "pc");
    assert.equal(status({...state, mobileseen: now + 590000}, now + 599999), "mobile");
    assert.equal(status({...state, mobileseen: now + 590000}, now + 600000), "offline");
});

test("alarms cover pc loss, phone expiry and failed uploads", () => {
    const now = 1700000000000;
    const state = {pcseen: now, mobilelast: now};
    assert.equal(deadline(state, now), now + 90000);
    assert.equal(deadline(state, now + 90000), now + 600000);
    assert.equal(deadline({...state, retryat: now + 30000}, now), now + 30000);
    assert.equal(deadline(state, now + 600000), null);
});

test("oauth upload signature matches the independent oauthlib fixture", async () => {
    const env = {TWITTER_CONSUMER_KEY: "consumer", TWITTER_CONSUMER_SECRET: "secret",
        TWITTER_ACCESS_TOKEN: "token", TWITTER_ACCESS_TOKEN_SECRET: "tokensecret"};
    const header = await authorization("https://api.x.com/1.1/account/update_profile_banner.json",
        {banner: "A+B/="}, env, "fixed", 1700000000000);
    assert.ok(header.includes("oauth_signature=\"BvtLMrNpAuNgp%2Famg2hGkfCnNIg%3D\""));
});

test("follower transaction signing matches the independent python fixture", async () => {
    const seed = {key: "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8gISIjJCUmJygpKissLS4v",
        animation: "abcdef", keyword: "bird", number: 3};
    assert.equal(await transaction(seed, "/i/api/graphql/example/Followers", 1790000000000, 42),
        "KiorKCkuLywtIiMgISYnJCU6Ozg5Pj88PTIzMDE2NzQ1CgsICQ4PDA0CAwABBgcEBTrySyx7CJ5tCX3qv9+/LSIaDKiWKQ");
});

test("feed text stays escaped and long names fit the banner", () => {
    const fonts = [{widths: {}}];
    assert.equal(escape("<svg onload=\"test\">&"), "&lt;svg onload=&quot;test&quot;&gt;&amp;");
    const name = truncate("a".repeat(200), 15, 126, fonts);
    assert.ok(measure(name, 15, fonts) <= 126);
    assert.ok(wrap("one two three four five", 15, 50, fonts).every(row => measure(row, 15, fonts) <= 50));
    assert.equal(measure("🇺🇦", 15, fonts), 15);
});
